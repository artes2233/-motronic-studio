from collections import Counter
import unittest
import test_ownership
from test_status_1554 import ROOT,csvrows,hx
from ads_link import P15_L
from ownership import Mode,OwnershipError
from integrated_1554 import Normal1554Link,Normal1554Switch,Poller1554,CYCLE1554,CYCLE
from status_1554 import STATUS_QUERIES

class Test(unittest.TestCase):
 def init(self):
  b=test_ownership.Test();b.init()
  b.link=Normal1554Link(b.b,source_profile='DIOLUM_DME31_NORMAL',wake_route=P15_L,
   known_rates=(10000,),ticks_per_second=3200000,witness_ttl=3000,first_timeout=500000,
   inter_timeout=210000,sync_timeout=20000,ack_delay=3200,key_ack_delay=3200,block_gap=80000)
  b.m=Normal1554Switch(b.link,b.r)
  return b
 def test_exact_archived_ads_replay(self):
  total=0
  for d in sorted(p for p in ROOT.iterdir() if p.is_dir()):
   b=self.init();w=csvrows(d/'wire.csv');rr=csvrows(d/'snapshot_read.csv')
   s=int(w[0]['start']);bit=int(w[0]['bit']);b.b.t=s-2
   l=b.m.acquire(Mode.ONLINE_READ_ONLY,b.idle())
   b.at(int(w[0]['sample_stop']),'sync55',tuple(s+i*bit for i in range(10)))
   pending=None;i=0
   for line in w[1:]:
    t=int(line['sample_stop']);b.at(t,'byte',int(line['decoded']))
    self.assertEqual(b.link.state,'LINK',b.link.reason)
    if b.link.core.state!='READY':continue
    if pending:
     key,p=pending; fresh,o=b.m.read(l,t,key,0)
     self.assertEqual((fresh,o.payload),('FRESH',p))
     pending=None
    if i==len(rr):continue
    r=rr[i];cmd,a=map(hx,(r['command'],r['address']));p=bytes(map(hx,r['data_hex'].split()))
    key=('hlm_adc0' if cmd==8 else 'rpm_load_group' if a==0xcd else next(k for k,q in STATUS_QUERIES.items() if q.addr==a))
    b.b.t=b.link.not_before
    self.assertTrue(b.m.ask(l,b.b.t,key));pending=(key,p);i+=1
   self.assertEqual((i,pending),(42,None));total+=i
   self.assertEqual([x[1] for x in b.b.all],[hx(r['data']) for r in csvrows(d/'client.csv') if r['event']=='TX'])
  self.assertEqual(total,168)
 def test_opt_in_20_slots_factory_excluded_and_reserved_close(self):
  b=self.init();f=b.boot(Mode.FACTORY_READ_ONLY);before=len(b.b.all)
  for k in STATUS_QUERIES:
   with self.assertRaises(OwnershipError):b.m.ask(f,b.link.not_before,k)
  self.assertEqual(len(b.b.all),before)
  b=self.init();l=b.boot(Mode.ONLINE_READ_ONLY)
  self.assertEqual(Poller1554(b.m,l).cycle,CYCLE)
  poll=Poller1554(b.m,l,include_status=True)
  self.assertEqual(len(poll.cycle),20)
  self.assertEqual(tuple(k for k in CYCLE1554 if k not in STATUS_QUERIES),CYCLE)
  names=[]
  for i in range(127):
   t=b.link.not_before;b.b.t=t
   key=poll.step(t);names.append(key);core=b.link.core
   req=core.request;q=core.query
   self.assertIn(q.command,(1,8))
   if i==126:self.assertFalse(poll.request_dtc())
   for x in (*(x^255 for x in req[:-1]),q.size+3,req[1]+1,q.reply,*bytes(q.size),3):
    t+=8000;b.at(t,'byte',x)
  self.assertEqual(tuple(names),(CYCLE1554*7)[:127])
  b.b.t=b.link.not_before
  self.assertEqual(poll.step(b.b.t),'CLOSE')
  self.assertEqual(b.link.core.request,(3,0,6,3))
  print('20-slot simulated schedule, 127 reads:',Counter(names))
if __name__=='__main__':unittest.main(verbosity=2)
