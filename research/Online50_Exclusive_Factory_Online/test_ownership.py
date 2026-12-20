import csv,pathlib,threading,unittest
from ads_link import AdsLink,Event,IdleWitness,P15_L
from ownership import Switch,LinkSense,Mode,OwnershipError,EXTENSIONS_ENABLED
from fake_base import Fake,make

def table(p,n):
    with (p/(n+'.csv')).open() as f:return list(csv.DictReader(f,delimiter=';'))

class Relay:
    def __init__(self):
        self.internal=False;self.external=False;self.detached=True;self.peer_clear=True
        self.high=True;self.reject_release=False;self.claims=0
    def sense(self):return LinkSense(self.high,self.detached,self.peer_clear)
    def claim_internal(self):
        if self.external or not self.detached or not self.high or not self.peer_clear:return False
        self.internal=True;self.claims+=1;self.peer_clear=False;return True
    def release_internal(self):
        if self.reject_release:return False
        self.internal=False;return self.high
    def expose_external_factory(self):
        if self.internal or not self.high:return False
        self.external=True;return True
    def withdraw_external_factory(self):
        if not self.detached:return False
        self.external=False;return True
class GuardBoard(Fake):
    def __init__(self,relay):
        super().__init__();self.relay=relay
    def wake(self,*args):
        assert self.relay.internal and not self.relay.external
        self.relay.high=False;return super().wake(*args)
    def enqueue(self,*args):
        assert self.relay.internal and not self.relay.external
        return super().enqueue(*args)
    def release(self,g):
        super().release(g)
        self.relay.high=True

class Test(unittest.TestCase):
    def init(self):
        self.r=Relay();self.b=GuardBoard(self.r);self.link=make(self.b);self.m=Switch(self.link,self.r)
    def idle(self):return IdleWitness(self.b.t,'manual-operator',True)
    def at(self,t,kind,b,token=None):
        self.b.t=t
        self.m.ingest(Event(self.link.generation if token is None else token,t,kind,b))
    def boot(self,mode):
        l=self.m.acquire(mode,self.idle())
        t=self.b.t+5000
        self.at(t,'sync55',tuple(t-4000+i*320 for i in range(10)))
        for x in [0,0x81,13,1,0xf6,*b'5040021620',3]:
            t+=8000;self.at(t,'byte',x)
        assert self.link.core.state=='READY'
        return l
    def query(self,l,key,reply):
        t=self.link.not_before
        self.b.t=t
        self.assertTrue(self.m.ask(l,t,key))
        f=self.link.core.request; seq=f[1]+1
        for b in [*(x^255 for x in f[:-1]),5,seq,*reply,3]:
            t+=8000;self.at(t,'byte',b)
        return t
    def healthy(self,l,*,complete=True):
        t=self.link.not_before;self.b.t=t
        self.assertTrue(self.m.graceful(l,t))
        for x in (3,self.link.core.seq&255,6):
            t+=8000;self.at(t,'byte',x^255)
        assert self.m.phase=='CLOSING' and self.link.state=='DRAIN_CLOSE'
        if complete:
            t+=8000;self.at(t,'tx_done',self.link.ticket)
        return t
    def test_alternating_owners_and_peer_clearance(self):
        self.init();f=self.boot(Mode.FACTORY_READ_ONLY)
        before=len(self.b.all)
        with self.assertRaises(OwnershipError):self.m.ask(f,self.link.not_before,'airflow_457c')
        self.assertEqual(len(self.b.all),before)
        t=self.query(f,'speed_display',(0xfe,0x21,0))
        self.assertEqual(self.m.read(f,t,'speed_display',0)[1].values['rpm_display'].value,1320)
        g=self.link.generation
        t=self.healthy(f,complete=False)
        with self.assertRaises(OwnershipError):self.m.acquire(Mode.ONLINE_READ_ONLY,self.idle())
        self.at(t+8000,'tx_done',self.link.ticket)
        self.assertTrue(self.r.high and not self.b.pending)
        with self.assertRaises(OwnershipError):self.m.acquire(Mode.ONLINE_READ_ONLY,self.idle())
        self.r.peer_clear=True
        o=self.boot(Mode.ONLINE_READ_ONLY)
        self.assertNotEqual(self.link.generation,g)
        t=self.query(o,'airflow_457c',(0xfd,0x3a,0))
        self.assertEqual(self.m.read(o,t,'airflow_457c',0)[1].values['airflow_457c'].value,58)
        with self.assertRaises(OwnershipError):self.m.ask(f,t,'speed_display')
        self.healthy(o);self.r.peer_clear=True
        f2=self.boot(Mode.FACTORY_READ_ONLY);self.assertIsNot(f,f2)
        with self.assertRaises(OwnershipError): self.m.read(f2,self.b.t,'airflow_457c',0)
    def test_concurrent_threads_one_owner_and_one_pulse(self):
        self.init();ok=[];blocked=[];bar=threading.Barrier(2)
        def worker(mode):
            bar.wait()
            try:ok.append(self.m.acquire(mode,self.idle()))
            except OwnershipError:blocked.append(mode)
        ts=[threading.Thread(target=worker,args=(m,)) for m in Mode]
        for t in ts:t.start()
        for t in ts:t.join()
        self.assertEqual((len(ok),len(blocked),self.r.claims,len(self.b.wakes)),(1,1,1,1))
        with self.assertRaises(OwnershipError):self.m.yield_external_factory()
    def test_external_passthrough_blocks_local_and_never_tx(self):
        self.init();self.m.yield_external_factory();self.r.detached=False
        sent=len(self.b.all)
        self.at(self.b.t,'byte',0x55,token='OEM-port')
        self.assertEqual(len(self.b.all),sent)
        self.assertTrue(self.r.external and self.r.high and not self.r.internal)
        with self.assertRaises(OwnershipError):self.m.acquire(Mode.ONLINE_READ_ONLY,self.idle())
        with self.assertRaises(OwnershipError):self.m.take_back()
        self.r.detached=True;self.r.peer_clear=False;self.m.take_back()
        with self.assertRaises(OwnershipError):self.m.acquire(Mode.FACTORY_READ_ONLY,self.idle())
        self.r.peer_clear=True;f=self.boot(Mode.FACTORY_READ_ONLY)
        self.assertIsNotNone(f);self.assertFalse(self.r.external)
    def test_fault_z_stale_rx_and_quarantine(self):
        self.init();l=self.boot(Mode.ONLINE_READ_ONLY);g=self.link.generation
        t=self.link.not_before;self.assertTrue(self.m.ask(l,t,'airflow_457c'))
        self.at(t+1,'loss',None)
        self.assertEqual(self.m.phase,'NEUTRAL');self.assertTrue(self.r.high)
        self.assertFalse(self.b.pending);self.assertFalse(self.link.core.values)
        self.r.peer_clear=True;o=self.boot(Mode.FACTORY_READ_ONLY)
        self.r.reject_release=True
        self.at(self.b.t+1,'byte',0x55,token=g)
        self.assertEqual(self.m.phase,'QUARANTINED');self.assertFalse(self.b.pending)
        with self.assertRaises(OwnershipError):self.m.ask(o,self.b.t,'speed_display')
        self.r.peer_clear=True
        with self.assertRaises(OwnershipError):self.m.yield_external_factory()
        self.assertFalse(EXTENSIONS_ENABLED)
    def test_competing_external_presence_cancels_pending_internal_bytes(self):
        self.init();lease=self.boot(Mode.ONLINE_READ_ONLY)
        t=self.link.not_before
        self.assertTrue(self.m.ask(lease,t,'speed_display'));n=len(self.b.all)
        self.r.detached=False
        self.at(t+1,'byte',0xf9)
        self.assertEqual(len(self.b.all),n);self.assertFalse(self.b.pending)
        self.assertTrue(self.r.high);self.assertEqual(self.m.phase,'NEUTRAL')
        with self.assertRaises(OwnershipError): self.m.acquire(Mode.FACTORY_READ_ONLY,self.idle())
    def test_recorded_native_online_and_close_bytes_under_owner(self):
        self.init()
        p=pathlib.Path(__file__).parent/'native'
        wire=table(p,'wire'); life=table(p,'lifecycle'); cmd=table(p,'snapshot_read')
        cmd=[x for x in cmd if x['epoch']=='1']
        bound=next(int(x['cycle']) for x in life if x['event']=='closed')
        b=wire[0];start=int(b['start']);bit=int(b['bit'])
        self.b.t=start-2;lease=self.m.acquire(Mode.ONLINE_READ_ONLY,self.idle())
        self.at(int(b['sample_stop']),'sync55',tuple(start+i*bit for i in range(10)))
        names={3:'airflow_457c',8:'hlm_adc0',7:'dtc_first',9:'dtc_next'};i=0
        for row in wire[1:]:
            t=int(row['sample_stop'])
            if t>=bound:break
            self.at(t,'byte',int(row['decoded']))
            if self.link.state=='DRAIN_CLOSE':
                self.at(bound,'tx_done',self.link.ticket);break
            if self.link.core.state!='READY':continue
            self.b.t=self.link.not_before
            if i==len(cmd):
                self.assertTrue(self.m.graceful(lease,self.b.t));continue
            key=names[int(cmd[i]['command'],16)]
            self.assertTrue(self.m.ask(lease,self.b.t,key));i+=1
        recorded=[int(x['data'],16) for x in table(p,'client') if x['event']=='TX' and int(x['cycle'])<bound]
        self.assertEqual([b for _,b,_,_ in self.b.all],recorded)
        self.assertEqual((i,len(recorded),self.m.phase),(8,110,'NEUTRAL'))
        self.r.peer_clear=True; self.b.t+=1000
        self.boot(Mode.FACTORY_READ_ONLY)
if __name__=='__main__':unittest.main(verbosity=2)
