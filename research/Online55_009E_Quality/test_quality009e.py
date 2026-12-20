import unittest
from pathlib import Path
import test_integrated_1554 as harness
from test_status_1554 import csvrows,hx
from ownership import Mode,OwnershipError
from status_1554 import decode_status,STATUS_QUERIES
from quality009e import Monitor009e

ROOT=Path(__file__).parent/'new_009e_fixture'
KEY='flag_byte_009e'
class Test(unittest.TestCase):
 def test_all_raw_values_no_physical_labels(self):
  for raw in range(256):
   d=decode_status(KEY,bytes([raw]))
   self.assertEqual(set(d),{'raw_009e','raw_bit6','raw_bit7','quality'})
   self.assertEqual((d['raw_009e'].value,d['raw_bit6'].value,d['raw_bit7'].value),(raw,(raw>>6)&1,raw>>7))
   self.assertIn(b'B25_MODELED_PIN0_DEBOUNCE_C05C_WITNESS',d['quality'].value)
   self.assertNotIn(b'NO_CONTROLLED_TRANSITION_WITNESS',d['quality'].value)
  for p in (b'',b'12'):
   with self.assertRaises(ValueError):decode_status(KEY,p)
 def test_native_archive_through_ads(self):
  b=harness.Test().init();w=csvrows(ROOT/'wire.csv');rr=csvrows(ROOT/'snapshot_read.csv')
  s=int(w[0]['start']);bit=int(w[0]['bit']);b.b.t=s-2
  l=b.m.acquire(Mode.ONLINE_READ_ONLY,b.idle())
  m=Monitor009e(b.m,l)
  b.at(int(w[0]['sample_stop']),'sync55',tuple(s+i*bit for i in range(10)))
  self.assertEqual(m.read(b.b.t,max_age=8_000_000).state,'UNKNOWN')
  pending=None;i=0;got=[];masks=[];ages=[];proof=[]
  for line in (ROOT/'native.log').read_text().splitlines():
   v=line.split(',')
   if v[0]=='STATUS_PROOF' and hx(v[7])==0x9e:
    self.assertEqual(hx(v[2]),0x2c5a)
    proof.append((int(v[1]),hx(v[8])))
  for line in w[1:]:
   t=int(line['sample_stop']);b.at(t,'byte',int(line['decoded']))
   self.assertEqual(b.link.state,'LINK',b.link.reason)
   if b.link.core.state!='READY':continue
   if pending:
    key,p=pending;fresh,o=b.m.read(l,t,key,0)
    self.assertEqual((fresh,o.payload),('FRESH',p))
    if key==KEY:
     v=m.read(t,max_age=8_000_000)
     self.assertEqual((v.state,v.raw,v.received),('FRESH',p[0],t))
     self.assertEqual(v,m.read(t,max_age=8_000_000))
     t_read,raw=proof[len(got)];self.assertEqual(raw,p[0])
     ages.append(t-t_read);got.append(v.raw);masks.append(v.observed_changed_mask)
    pending=None
   if i==len(rr):continue
   r=rr[i];cmd,a=map(hx,(r['command'],r['address']));p=bytes(map(hx,r['data_hex'].split()))
   key=('hlm_adc0' if cmd==8 else 'rpm_load_group' if a==0xcd else next(k for k,q in STATUS_QUERIES.items() if q.addr==a))
   b.b.t=b.link.not_before
   self.assertTrue(b.m.ask(l,b.b.t,key));pending=(key,p);i+=1
  self.assertEqual((i,pending),(42,None))
  self.assertEqual([x[1] for x in b.b.all],[hx(r['data']) for r in csvrows(ROOT/'client.csv') if r['event']=='TX'])
  self.assertEqual(got,[248,56,56,120,56,248,248])
  self.assertEqual(masks,[None,192,0,64,64,192,0])
  self.assertTrue(all(x>0 for x in ages))
  print('42 archive replies, 511 exact TX bytes; 009E values',got,'sample XOR',masks,'read-to-receipt model cycles',ages)
  b.b.t+=1
  self.assertEqual(m.read(b.b.t,max_age=0).state,'STALE')
  b.m.force_release(l)
  self.assertEqual(m.read(b.b.t,max_age=8_000_000).state,'UNKNOWN')
 def test_timeout_and_freshness_restart(self):
  b=harness.Test().init();l=b.boot(Mode.ONLINE_READ_ONLY);m=Monitor009e(b.m,l)
  def response(raw):
   t=b.link.not_before;b.b.t=t;self.assertTrue(b.m.ask(l,t,KEY))
   req=b.link.core.request
   for x in (*(v^255 for v in req[:-1]),4,req[1]+1,0xfe,raw,3):
    t+=8000;b.at(t,'byte',x)
   return t
  t=response(0xf8);self.assertIsNone(m.read(t,max_age=200000).observed_changed_mask)
  b.b.t=t+1;self.assertEqual(m.read(b.b.t,max_age=0).state,'STALE')
  t=response(0x38);self.assertIsNone(m.read(t,max_age=200000).observed_changed_mask)
  t=response(0x78);self.assertEqual(m.read(t,max_age=200000).observed_changed_mask,0x40)
  t=b.link.not_before;b.b.t=t;self.assertTrue(b.m.ask(l,t,KEY))
  b.b.t=t+500001;b.m.tick(b.b.t)
  self.assertEqual(m.read(b.b.t,max_age=200000).state,'UNKNOWN')
  # Another lease, even with equal raw, never continues old history.
  b.r.peer_clear=True
  l2=b.boot(Mode.ONLINE_READ_ONLY)
  self.assertEqual(m.read(b.b.t,max_age=200000).state,'UNKNOWN')
  self.assertEqual(Monitor009e(b.m,l2).read(b.b.t,max_age=200000).state,'UNKNOWN')
 def test_factory_owner_and_query_unchanged(self):
  b=harness.Test().init();l=b.boot(Mode.FACTORY_READ_ONLY)
  before=len(b.b.all)
  with self.assertRaises(ValueError):Monitor009e(b.m,l)
  with self.assertRaises(OwnershipError):b.m.ask(l,b.link.not_before,KEY)
  self.assertEqual(len(b.b.all),before)
  q=STATUS_QUERIES[KEY];self.assertEqual((q.command,q.addr,q.size,q.reply),(1,0x9e,1,0xfe))
if __name__=='__main__':unittest.main(verbosity=2)
