import unittest,copy,json,base64,sys,os
from pathlib import Path
from adapter import *
SOURCE=Path(os.environ['ENGINE01_ZIP'])
class Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.doc=build(SOURCE)
 def test_valid(self):self.assertTrue(validate(self.doc))
 def test_counts(self):self.assertEqual([len(f['records']) for f in self.doc['files'].values()],[2000,1500])
 def test_original_bytes(self):
  with zipfile.ZipFile(SOURCE) as z:
   for k,v in self.doc['files'].items():self.assertEqual(base64.b64decode(v['payload']),z.read(k))
 def test_time(self):
  for f in self.doc['files'].values():
   for i,r in enumerate(f['records']):self.assertEqual((r['seq'],r['t_start_ns'],r['t_end_ns']),(i+1,i*STEP_NS,(i+1)*STEP_NS))
 def test_air_basis(self):
  r=self.doc['files']['scenario.csv']['records'];self.assertEqual(r[0]['air_speed_basis_rpm'],'0');self.assertTrue(all(b['air_speed_basis_rpm']==a['values']['rpm'] for a,b in zip(r,r[1:])))
 def test_repeat_zero(self):
  r=self.doc['files']['scenario.csv']['records'];self.assertGreater(sum(Decimal(x['values']['rpm'])==0 for x in r),1);self.assertEqual(len({x['seq'] for x in r}),2000)
 def test_distinct_clocks(self):
  self.assertEqual(self.doc['manifest']['time_domain'],'independent_model_time_per_file');self.assertIsNone(self.doc['manifest']['map_marker'])
 def test_json_roundtrip(self):self.assertTrue(validate(json.loads(json.dumps(self.doc))))
 def deny(self,fn):
  d=copy.deepcopy(self.doc);fn(d)
  with self.assertRaises(ValueError):validate(d)
 def test_false_live(self):self.deny(lambda d:d['manifest'].update(physical_measurement=True))
 def test_false_ecu(self):self.deny(lambda d:d['manifest'].update(ecu_execution=True))
 def test_stock_schema(self):self.deny(lambda d:d['manifest'].update(schema='motronic405-share/v1'))
 def test_cross_clock(self):self.deny(lambda d:d['manifest'].update(time_domain='shared'))
 def test_marker(self):self.deny(lambda d:d['manifest'].update(map_marker={'cell':1}))
 def test_source_sha(self):self.deny(lambda d:d['manifest'].update(source_archive_sha256='0'*64))
 def test_projection(self):self.deny(lambda d:d['files']['scenario.csv']['records'][0]['values'].update(rpm='999'))
 def test_missing_row(self):self.deny(lambda d:d['files']['scenario.csv']['records'].pop())
 def test_timestamp(self):self.deny(lambda d:d['files']['scenario.csv']['records'][0].update(t_end_ns=0))
 def test_payload(self):self.deny(lambda d:d['files']['scenario.csv'].update(payload=base64.b64encode(b'x').decode()))
 def test_missing_value(self):self.deny(lambda d:d['files']['scenario.csv']['records'][0]['values'].pop('rpm'))
 def test_rehashed_payload(self):
  d=copy.deepcopy(self.doc);f=d['files']['scenario.csv'];raw=base64.b64decode(f['payload']).replace(b'10.742958658702937',b'10.742958658702938',1);f.update(payload=base64.b64encode(raw).decode(),sha256=digest(raw),bytes=len(raw),records=rows('scenario.csv',raw))
  with self.assertRaisesRegex(ValueError,'MEMBER_SOURCE_SHA'):validate(d)
 def test_csv_nan(self):
  raw=base64.b64decode(self.doc['files']['scenario.csv']['payload']);raw=raw.replace(b'10.742958658702937',b'NaN',1)
  with self.assertRaisesRegex(ValueError,'NONFINITE'):rows('scenario.csv',raw)
if __name__=='__main__':unittest.main(verbosity=2)
