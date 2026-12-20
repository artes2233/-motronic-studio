"""P01: archived native cap/re-wake through actual host stack, not new VM."""
import unittest,csv
from pathlib import Path
from test_integrated_1554 import Test as Harness
from ownership import Mode,OwnershipError
from ads_link import IdleWitness
from status_1554 import STATUS_QUERIES
from quality009e import Monitor009e
ROOT=Path(__file__).parent/'cap_fixture'
def table(d,n):
 with (d/(n+'.csv')).open() as f:return list(csv.DictReader(f,delimiter=';'))
def hx(s):return int(s,16)
KEY='flag_byte_009e'
class Cap(unittest.TestCase):
 def replay(self,case):
  b=Harness().init();d=ROOT/case
  w=table(d,'wire');rr=table(d,'snapshot_read');lc=table(d,'lifecycle')
  tx=[r for r in table(d,'client') if r['event']=='TX']
  stop=[r for r in table(d,'client') if r['event']=='STOP']
  close=next(int(r['cycle']) for r in lc if r['event']=='native_closed')
  close_stop=max(int(r['cycle']) for r in stop if int(r['cycle'])<close)
  indices=[i for i in range(len(w)-2) if [x['decoded'] for x in w[i:i+3]]==['85','0','129']]
  self.assertEqual(indices,[0,1527])
  old=None;total=0;oldmonitor=None
  for ep,(start,end) in enumerate(zip(indices,indices[1:]+[len(w)]),1):
   group=[r for r in rr if int(r['epoch'])==ep]
   s=int(w[start]['start']);bit=int(w[start]['bit'])
   if ep==2:
    b.b.t=close_stop
    self.assertEqual(b.m.phase,'NEUTRAL')
    self.assertEqual(oldmonitor.read(b.b.t,max_age=10**9).state,'UNKNOWN')
    with self.assertRaises(OwnershipError): b.m.acquire(Mode.ONLINE_READ_ONLY,b.idle())
    # Native close PC26B0 is archive-only peer clearance evidence.
    b.b.t=close;b.r.peer_clear=True
    for r in lc:
     if r['event']!='native_gate_reject':continue
     b.b.t=int(r['cycle']);n=len(b.b.wakes);claims=b.r.claims
     with self.assertRaisesRegex(ValueError,'DEFER_HIGH_SPEED'):
      b.m.acquire(Mode.ONLINE_READ_ONLY,IdleWitness(b.b.t,'independent-speed',True,hx(r['cd'])))
     self.assertEqual((len(b.b.wakes),b.r.claims,b.r.peer_clear),(n,claims,True))
   b.b.t=s-2;l=b.m.acquire(Mode.ONLINE_READ_ONLY,b.idle())
   self.assertIsNot(l,old)
   m=Monitor009e(b.m,l)
   self.assertEqual(m.read(b.b.t,max_age=10**9).state,'UNKNOWN')
   b.at(int(w[start]['sample_stop']),'sync55',tuple(s+i*bit for i in range(10)))
   pending=None;i=0
   for row in w[start+1:end]:
    t=int(row['sample_stop']);b.at(t,'byte',int(row['decoded']))
    if b.link.state=='DRAIN_CLOSE':
     self.assertEqual((ep,b.link.core.request),(1,(3,0,6,3)))
     b.at(close_stop,'tx_done',b.link.ticket)
     self.assertFalse(b.r.peer_clear)
     self.assertFalse(b.link.core.values)
     continue
    self.assertEqual(b.link.state,'LINK',b.link.reason)
    if b.link.core.state!='READY':continue
    if pending:
     key,p,seq=pending;fresh,o=b.m.read(l,t,key,0)
     self.assertEqual((fresh,o.payload,o.epoch),('FRESH',p,ep))
     self.assertEqual(b.link.core.seq,seq+1)
     if key==KEY:
      v=m.read(t,max_age=10**9)
      self.assertEqual(v.raw,p[0])
      if ep==2:self.assertIsNone(v.observed_changed_mask)
     if ep==2 and key=='hlm_adc0':self.assertEqual(o.values['adc0'].value,777)
     pending=None;total+=1
    if i==len(group):
     if ep==1:
      b.b.t=b.link.not_before
      self.assertFalse(b.m.ask(l,b.b.t,'hlm_adc0'))
      self.assertTrue(b.m.graceful(l,b.b.t))
     continue
    r=group[i];cmd,a=map(hx,(r['command'],r['address']));p=bytes(map(hx,r['data_hex'].split()))
    key='hlm_adc0' if cmd==8 else 'rpm_load_group' if a==0xcd else next(k for k,q in STATUS_QUERIES.items() if q.addr==a)
    b.b.t=b.link.not_before;self.assertTrue(b.m.ask(l,b.b.t,key));pending=(key,p,hx(r['seq']));i+=1
   self.assertEqual((i,pending),(len(group),None))
   old=l;oldmonitor=m
  self.assertEqual([x[1] for x in b.b.all],[hx(r['data']) for r in tx])
  self.assertEqual(total,133)
  print(case,'133 native archived replies,',len(tx),'TX bytes,',sum(r['event']=='native_gate_reject' for r in lc),'high-speed host preflight refusals; new ADC0=777')
 def test_low(self):self.replay('low')
 def test_high(self):self.replay('high')
if __name__=='__main__':unittest.main(verbosity=2)
