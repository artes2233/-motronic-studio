import bisect,csv,json,unittest
from pathlib import Path
from decimal import Decimal
from normal_profile import NormalDME31,decode_payload,decode_candidate_frame,NONLIVE,META

ROOT=Path(__file__).parent/'fixtures'
def rows(p,n):
 with (p/(n+'.csv')).open() as f:return list(csv.DictReader(f,delimiter=';'))
def real_wire_payloads(path,kind):
 rr=rows(path,'snapshot_read'); ww=rows(path,'wire')
 ts=[int(x['sample_stop']) for x in ww]
 tt=[x for x in rows(path,'client') if x['event']=='TX'];times=[int(x['cycle']) for x in tt]
 names={2:'tps_adc2',3:'ubatt_adc3',7:'iat_selector7',8:'ect_selector8'}
 for r in rr:
  if kind=='ADC':
   cmd,src,typ=tuple(int(r[k],16) for k in ('command','param'))+(0xfb,)
   if cmd!=8 or src not in names:continue
   key=names[src]
  else:
   cmd,src,typ=(int(r[k],16) for k in ('command','address','reply'))
   if cmd!=1 or src!=0xae:continue
   key='ignition_ae'
  end=int(r['response_cycle']);j=bisect.bisect_right(ts,end)-1
  assert 0<=end-int(ww[j]['start'])-10*int(ww[j]['bit'])<=240, (path,r,ww[j])
  z=ww[j-5:j+1];start=int(z[0]['start']);k=bisect.bisect_left(times,start)
  seq=int(r['seq'],16);a=bytes(int(x,16) for x in r['data_hex'].split())
  assert len(a)==2
  assert bytes(int(x['decoded']) for x in z)==bytes([5,seq,typ])+a+b'\3'
  assert {x['wire_result'] for x in z}=={'OK'}
  q=(4,seq-1,8,src,3) if kind=='ADC' else (6,seq-1,1,2,0,0xae,3)
  assert tuple(int(x['data'],16) for x in tt[k-len(q):k])==q
  yield key,a,decode_payload(key,a)

class Tests(unittest.TestCase):
 def test_native_archive_bytes(self):
  counts={k:0 for k in ('ADC','AE')}; sensors=set(); mux=[]
  for kind in counts:
   for path in sorted((ROOT/kind).iterdir()):
    for key,a,v in real_wire_payloads(path,kind):
     counts[kind]+=1;sensors.add(key)
     if key in ('iat_selector7','ect_selector8'):
      self.assertIn('MUX_CHANNEL_SENSOR_ID_UNVERIFIED',v.quality)
      if path.name=='mux_b25':mux.append(v.values['raw'].value)
     if key=='ignition_ae':
      self.assertEqual(v.values['raw'].value,a[0])
  self.assertEqual(sensors,{'tps_adc2','ubatt_adc3','iat_selector7','ect_selector8','ignition_ae'})
  self.assertEqual(mux,[840,852])
  self.assertEqual(counts['ADC'],16)
  self.assertTrue(counts['AE']>=12)
  print('archived-only decoded frames',counts)
 def test_nominal_and_rails(self):
  tests=[('ignition_ae',b'\x64\xff','3.00'),
         ('tps_adc2',b'\x01\x4d','1.665'),
         ('ubatt_adc3',b'\x01\xbc','7.559100'),
         ('iat_selector7',b'\x03\x48','6'),
         ('ect_selector8',b'\x03\x54','4')]
  for field,p,expect in tests:
   self.assertEqual(Decimal(decode_payload(field,p).values['display'].value),Decimal(expect))
  self.assertIn('ADC_RAIL_NO_PHYSICAL_VALIDITY',decode_payload('ect_selector8',b'\x00\x00').quality)
  self.assertEqual(decode_payload('ect_selector8',b'\x00\x00').values['display'].value,194)
  self.assertIn('ADC_RAIL_NO_PHYSICAL_VALIDITY',decode_payload('iat_selector7',b'\x03\xff').quality)
  with self.assertRaises(ValueError):decode_payload('tps_adc2',b'\x04\x00')
  with self.assertRaises(ValueError):decode_payload('ignition_ae',b'\xff')
 def test_candidate_no_inferred_simultaneous_flags(self):
  a=decode_candidate_frame('flags_b6_candidate',bytes.fromhex('0403fe0203'),3)
  self.assertEqual({k:v.value for k,v in a.values.items()},{'raw_00b6':2,'S_LL':1,'S_VL':0})
  self.assertIn('NON_ATOMIC',a.quality)
  a=decode_candidate_frame('flags_9e_candidate',bytes.fromhex('0405fed803'),5)
  self.assertEqual({k:v.value for k,v in a.values.items()},{'raw_009e':216,'S_KO':1,'S_AC':1,'S_FS':1,'S_ZWE':1})
  a=decode_candidate_frame('flags_8cf_candidate',bytes.fromhex('0407fe0203'),7)
  self.assertEqual({k:v.value for k,v in a.values.items()},{'raw_08cf':2,'S_TEV':1})
  a=decode_candidate_frame('speed_prg_candidate',bytes.fromhex('0509fe40ff03'),9)
  self.assertEqual(a.values['display'].value,Decimal('73.984'))
  for b in ('0508fe40ff03','0509fd40ff03','0509fe40ff04','0409fe4003'):
   with self.assertRaises(ValueError):decode_candidate_frame('speed_prg_candidate',bytes.fromhex(b),9)
 def synthetic_boot(self):
  sent=[]; v=NormalDME31(sent.append,first_timeout=100,inter_timeout=20,profile='bosch_405_verified_family')
  f=object()
  v.begin_observed_wake(0,f,idle_confirmed=True)
  for b in [0x55,0,0x81,13,1,0xf6,*b'5040021620',3]:
   v.receive(v.time+1,b,f)
  return v,f,sent
 def test_host_only_named_verified_queries(self):
  v,f,sent=self.synthetic_boot()
  size=len(sent)
  for key in NONLIVE|{'cmd02_write','arbitrary_address','raw_send'}:
   with self.assertRaises(ValueError):v.request_read(v.time+1,key)
  self.assertEqual(len(sent),size)
  vectors=[('ignition_ae',(6,2,1,2,0,0xae,3),0xfe,b'\x64\x52'),
           ('tps_adc2',(4,4,8,2,3),0xfb,b'\x01\x4d'),
           ('ubatt_adc3',(4,6,8,3,3),0xfb,b'\x01\xbc'),
           ('iat_selector7',(4,8,8,7,3),0xfb,b'\x03\x48'),
           ('ect_selector8',(4,10,8,8,3),0xfb,b'\x03\x54')]
  for key,req,typ,p in vectors:
   self.assertTrue(v.request_read(v.time+1,key));self.assertEqual(v.request,req)
   for x in req[:-1]:v.receive(v.time+1,x^255,f)
   for x in (5,req[1]+1,typ,*p,3):v.receive(v.time+1,x,f)
   status,o=v.observation(v.time,key,max_age=0)
   self.assertEqual(status,'FRESH');self.assertIn(b'UNCALIBRATED',o.values['quality'].value)
   self.assertEqual(v.observation(v.time+1,key,max_age=0)[0],'STALE')
  v.end('transport loss')
  self.assertEqual(v.observation(v.time,'ignition_ae',max_age=10),('UNKNOWN',None))
 def test_pinned_table_not_ratio(self):
  self.assertEqual(len(META['ntc']),1024)
  self.assertEqual(META['ntc_alias_rows'],3072)
  self.assertEqual(META['matrix']['ZW']['ZELLE'],'0x00AE')
  self.assertIn('08CF',META['digital_01_xsend'])
if __name__=='__main__':unittest.main(verbosity=2)
