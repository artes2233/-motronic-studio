from bisect import bisect_right
import csv,json,unittest
from pathlib import Path
from types import MappingProxyType
from dme31 import Query, Value
from status_1554 import DME31Status1554,STATUS_QUERIES,decode_status
ROOT=Path(__file__).parent/'fixtures'

def csvrows(p):
 with p.open() as f:return list(csv.DictReader(f,delimiter=';'))
def hx(x):return int(x,16)

# The consolidated 20-slot policy already supports /CD count=6. A test-only
# adapter supplies this exact existing query to the standalone Online52 core.
# Production code neither invents nor enables it on a standalone core.
class CorpusCore(DME31Status1554):
 def __init__(self,*a,**kw):
  super().__init__(*a,**kw)
  self.queries=MappingProxyType(dict(self.queries,rpm_load_group=Query(1,0xcd,6,0xfe)))
 def decode(self,k,p):
  if k=='rpm_load_group':return {'captured_bytes':Value(bytes(p),'bytes','fixture exact comparison')}
  return super().decode(k,p)

ARGS=dict(first_timeout=500000,inter_timeout=210000,profile='bosch_405_verified_family')
class Test(unittest.TestCase):
 def test_native_replay_full_session(self):
  replay={}
  for d in sorted(p for p in ROOT.iterdir() if p.is_dir()):
   w=csvrows(d/'wire.csv'); snaps=csvrows(d/'snapshot_read.csv'); stops=[int(r['sample_stop']) for r in w]
   txwant=[(int(r['cycle']),hx(r['data'])) for r in csvrows(d/'client.csv') if r['event']=='TX']
   proof=[r.strip().split(',') for r in (d/'read_pc.csv').read_text().splitlines()]
   assert len(snaps)==42
   assert all(r['wire_result']=='OK' and r['decoded']==r['sent'] for r in w)
   tx=[];v=CorpusCore(tx.append,optional_1554_status=True,**ARGS)
   fence=object();v.begin_observed_wake(stops[0]-1,fence,idle_confirmed=True)
   first=17 # 3 keywords + complete ECU F6 frame, all actual RX bytes
   feed=lambda i:v.receive(stops[i],int(w[i]['decoded']),fence)
   for j in range(first):feed(j)
   self.assertEqual(v.state,'READY')
   self.assertEqual(v.identity,b'5040021620')
   data={k:[] for k in STATUS_QUERIES}
   for idx,r in enumerate(snaps):
    a,cmd,s,typ=(hx(r[k]) for k in ('address','command','seq','reply'))
    p=bytes(map(hx,r['data_hex'].split()));end=int(r['response_cycle'])
    key=('hlm_adc0' if cmd==8 else 'rpm_load_group' if a==0xcd else
          next(k for k,q in STATUS_QUERIES.items() if q.addr==a))
    self.assertEqual(r['epoch'],'1')
    self.assertTrue(v.request_read(v.time+1,key))
    req=bytes(v.request)
    expected=bytes([4,s-1,8,0,3]) if cmd==8 else bytes([6,s-1,1,len(p),a>>8,a&255,3])
    self.assertEqual(req,expected)
    k=bisect_right(stops,end);block=w[k-len(p)-4:k]
    self.assertEqual(k-first,len(req)-1+len(p)+4)
    self.assertEqual(bytes(int(r['decoded']) for r in block),bytes((len(p)+3,s,typ))+p+b'\3')
    self.assertTrue(0<=end-int(block[-1]['start'])-10*int(block[-1]['bit'])<=240)
    self.assertEqual(bytes(int(r['decoded']) for r in w[first:k-len(block)]),bytes(x^255 for x in req[:-1]))
    for j in range(first,k):feed(j)
    fresh,o=v.observation(v.time,key,max_age=0)
    self.assertEqual((fresh,o.payload),('FRESH',p))
    self.assertEqual(v.observation(v.time+1,key,max_age=0)[0],'STALE')
    if key in STATUS_QUERIES:
     begin=int(block[0]['start'])
     pc,addr={0x842:(0x2cb4,0x4642),0x8cf:(0x2cb4,0x46cf),0xb6:(0x2c5a,0xb6),0x9e:(0x2c5a,0x9e)}[a]
     rs=[tuple(hx(row[j]) for j in (2,6,7,8)) for row in proof if (int(snaps[idx-1]['response_cycle']) if idx else 0)<int(row[1])<begin]
     self.assertEqual(rs,[(pc,1,addr+i,b) for i,b in enumerate(p)])
     self.assertIn(b'ARCHIVED_NATIVE_WIRE_AND_READ_PC',o.values['quality'].value)
     data[key].append(p)
     if a==0x842:
      self.assertEqual(o.values['speed_count'].value,p[0])
      self.assertEqual(o.values['adc6_norm_neighbor'].value,p[1])
      self.assertNotIn('display',o.values)
    first=k
   self.assertEqual(first,len(w)); self.assertEqual(tx,[b for _,b in txwant]);self.assertEqual(v.completed,42)
   v.end('transport loss')
   self.assertEqual(v.observation(v.time,'road_count_0842',max_age=100),('UNKNOWN',None))
   print(d.name,len(snaps),len(tx),'TX bytes')
   replay[d.name]=data
  self.assertEqual([p[0] for p in replay['speed']['road_count_0842']],[0,8,0,0,19,19,0])
  self.assertEqual([p[0] for p in replay['adc2']['flag_byte_00b6']],[0,2,2,1,0,0,0])
  self.assertTrue(all(p[1]==0xc2 for d in replay.values() for p in d['road_count_0842']))
  self.assertTrue(all(p==b'\xf8' for d in replay.values() for p in d['flag_byte_009e']))
  self.assertTrue(all(p[0]&2 for d in replay.values() for p in d['flag_byte_08cf']))
  evidence=json.loads((ROOT/'b25_report.json').read_text())
  self.assertEqual(evidence['speed']['model_rises'],73)
  self.assertEqual(evidence['speed']['native_isr_execs'],73)
 def test_scope_and_bounds(self):
  sent=[]
  v=DME31Status1554(sent.append,**ARGS)
  self.assertFalse(STATUS_QUERIES.keys() & v.queries.keys())
  for k in STATUS_QUERIES:
   with self.assertRaises(ValueError):v.request_read(v.time+1,k)
  w=DME31Status1554(sent.append,optional_1554_status=True,**ARGS)
  for key in ('cmd02_write','clear_dtc','set_co','arbitrary_addr','speed_prg_candidate'):
   with self.assertRaises(ValueError):w.request_read(w.time+1,key)
  self.assertEqual(sent,[])
  for key,q in STATUS_QUERIES.items():
   self.assertEqual((q.command,q.reply),(1,0xfe))
   for n in [0,q.size+1,256]:
    with self.assertRaises(ValueError):decode_status(key,bytes(n))
  self.assertEqual(decode_status('road_count_0842',b'\xff\x00')['speed_count'].value,255)
 def test_invalid_reply_does_not_publish(self):
  for answer in [(4,), (5,5,0xfe,0,0xc2,3), (5,3,0xfd,0,0xc2,3),(5,3,0xfe,0,0xc2,4)]:
   v=DME31Status1554(lambda _:None,optional_1554_status=True,**ARGS);f=object()
   v.begin_observed_wake(0,f,idle_confirmed=True)
   for b in [0x55,0,0x81,13,1,0xf6,*b'5040021620',3]:v.receive(v.time+1,b,f)
   v.request_read(v.time+1,'road_count_0842')
   for b in (*(x^255 for x in v.request[:-1]),*answer):v.receive(v.time+1,b,f)
   self.assertEqual(v.state,'FENCED')
   self.assertEqual(v.observation(v.time,'road_count_0842',max_age=100),('UNKNOWN',None))
if __name__=='__main__':unittest.main(verbosity=2)
