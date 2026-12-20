import unittest
from pathlib import Path
from test_ownership import Test,table,Relay,GuardBoard
from fake_base import make
from ads_link import Event,IdleWitness
from ownership import Mode,OwnershipError
from coordinated import CoordinatedCore,CoordinatedSwitch,Poller,CYCLE,EXTRA
from normal_profile import NONLIVE

class Integration(Test):
    def init(self):
        self.r=Relay();self.b=GuardBoard(self.r);self.link=make(self.b,core_class=CoordinatedCore);self.m=CoordinatedSwitch(self.link,self.r)
    def test_exact_archive_full_stack(self):
        total=chars=0
        for group in ('group_native','fixtures/AE'):
            for path in sorted(Path(group).iterdir()):
                self.init();wire=table(path,'wire');cmd=table(path,'snapshot_read');b=wire[0];start=int(b['start']);bit=int(b['bit']);self.b.t=start-2
                lease=self.m.acquire(Mode.ONLINE_READ_ONLY,self.idle());self.at(int(b['sample_stop']),'sync55',tuple(start+i*bit for i in range(10)))
                i=0;pending=None
                for row in wire[1:]:
                    t=int(row['sample_stop']);self.at(t,'byte',int(row['decoded']))
                    if self.link.core.state!='READY':continue
                    if pending:
                        key,expected=pending;self.assertEqual(self.m.read(lease,t,key,0)[1].payload,expected);total+=1;pending=None
                    if i==len(cmd):continue
                    c=cmd[i];op=int(c['command'],16);addr=int(c['address'],16);p=bytes(int(x,16) for x in c['data_hex'].split());i+=1
                    if op==8:key='hlm_adc0'
                    elif addr==0xae:key='ignition_ae'
                    elif addr==0xcd:key=('rpm_load_group' if op==1 else 'rpm_load_group_fd') if len(p)==6 else 'speed_display'
                    else:key='load_display' if op==1 else 'load_display_fd_check'
                    self.b.t=self.link.not_before;self.assertTrue(self.m.ask(lease,self.b.t,key));pending=(key,p)
                self.assertEqual(i,len(cmd));self.assertIsNone(pending)
                recorded=[int(x['data'],16) for x in table(path,'client') if x['event']=='TX'];self.assertEqual([b for _,b,_,_ in self.b.all],recorded);chars+=len(recorded)
        print('full stack exact replay',total,'responses',chars,'TX bytes')
    def response(self,poller,key,typ,p):
        f=self.link.core.request;t=self.b.t
        for b in [*(x^255 for x in f[:-1]),len(p)+3,f[1]+1,typ,*p,3]:t+=8000;self.at(t,'byte',b)
        return self.link.not_before
    def next(self,p):
        t=self.link.not_before;self.b.t=t;return p.step(t)
    def test_scheduler_lease_and_budget(self):
        self.init();lease=self.boot(Mode.ONLINE_READ_ONLY);p=Poller(self.m,lease);count=0
        while count<127:
            key=self.next(p);self.assertEqual(key,CYCLE[count%len(CYCLE)]);f=self.link.core.request;self.assertIn(f[2],(1,3,8));q=self.link.core.query
            raw=b'\x21\x0a\x00\x3e\x00\x93' if q.size==6 else b'\x01\x11';self.response(p,key,q.reply,raw);count+=1
        self.assertEqual(self.next(p),'CLOSE');self.assertEqual(self.link.core.request,(3,0,6,3));t=self.b.t
        for b in (252,255,249):t+=8000;self.at(t,'byte',b)
        self.at(t+8000,'tx_done',self.link.ticket);self.assertEqual(p.step(self.b.t),'NO_OWNER');self.assertFalse(self.link.core.values)
        self.r.peer_clear=True;self.m.yield_external_factory();sent=len(self.b.all);self.assertEqual(p.step(self.b.t),'NO_OWNER');self.assertEqual(len(self.b.all),sent)
        print('scheduled reads',count,'plus distinct close; no auto-wake')
    def test_dtc_transaction_and_partial_limit(self):
        self.init();lease=self.boot(Mode.ONLINE_READ_ONLY);p=Poller(self.m,lease,dtc_budget=3);self.assertTrue(p.request_dtc());self.assertEqual(self.next(p),'dtc_first');self.response(p,'dtc_first',0xfc,b'\x29\x72\x21\x23\x32');self.assertEqual(self.next(p),'dtc_next');self.response(p,'dtc_next',0xfc,b'\x55\x68\x21\x1e\x32');self.assertEqual(self.next(p),'dtc_next');self.response(p,'dtc_next',9,b'');self.assertEqual(self.next(p),'rpm_load_group');self.assertEqual(p.dtc(self.b.t,max_age=10**7)[0],'COMPLETE');self.assertEqual(len(p.dtc_result),2);self.assertEqual(p.dtc(self.b.t,max_age=0)[0],'STALE');self.assertLess(p.dtc_result[0].received,p.dtc_result[1].received)
        self.at(self.b.t+1,'loss',None);self.assertEqual(p.dtc(self.b.t,max_age=10**7),('UNKNOWN',None))
        self.init();lease=self.boot(Mode.ONLINE_READ_ONLY);p=Poller(self.m,lease,dtc_budget=2);p.request_dtc();self.assertEqual(self.next(p),'dtc_first');self.response(p,'dtc_first',0xfc,b'12345');self.assertEqual(self.next(p),'dtc_next');self.response(p,'dtc_next',0xfc,b'67890');self.assertEqual(self.next(p),'CLOSE');self.assertEqual(p.dtc_state,'PARTIAL_LIMIT');self.assertIsNone(p.dtc_result)
    def test_timeout_pending_and_no_rewake(self):
        self.init();lease=self.boot(Mode.ONLINE_READ_ONLY);p=Poller(self.m,lease)
        self.assertEqual(self.next(p),'rpm_load_group');deadline=self.link.core.deadline
        self.b.t=deadline;self.assertEqual(p.step(deadline),'NO_OWNER');self.assertFalse(self.link.core.values)
        self.assertEqual(p.dtc(deadline,max_age=10),('UNKNOWN',None));self.assertEqual(len(self.b.wakes),1)
        self.assertFalse(self.b.pending)
    def test_new_allowlist_not_factory(self):
        self.init();l=self.boot(Mode.FACTORY_READ_ONLY);sent=len(self.b.all)
        for key in EXTRA|NONLIVE|{'cmd02_write','raw_send'}:
            with self.assertRaises(OwnershipError):self.m.ask(l,self.link.not_before,key)
        self.assertEqual(len(self.b.all),sent)
        with self.assertRaises(OwnershipError):Poller(self.m,l)
if __name__=='__main__':unittest.main(verbosity=2)
