import gzip,json,pathlib,tempfile,unittest
from native_ui_window import *
G=ROOT/'native_full_export.jsonl.gz'; S=ROOT/'native_full_summary.json'
class UI(unittest.TestCase):
 def test_two_real_windows(self):
  for start,label,val in [(12_000_000,'step_up',551),(24_000_000,'step_down',1687)]:
   o=json.loads((ROOT/(label+'_window.json')).read_text())
   self.assertEqual(o['validated_events'],146739)
   self.assertIn(val,[p['plot_raw'] for p in o['series']['ram_457c_write']['points']])
   self.assertIn(val,[p['plot_raw'] for p in o['series']['ram_r8c_write']['points']])
   self.assertEqual(o['series']['adc0_sample']['raw_matching_count'],25)
   ref={p['seq']:p for ss in o['series'].values() for p in ss['points']}
   with gzip.open(G,'rt') as f:
    for l in f:
     r=json.loads(l)
     if r['seq'] in ref:
      p=ref.pop(r['seq'])
      for k in ('cycles','native_kind','pc_hex','address_hex','value_raw','source_member','source_line'):self.assertEqual(p[k],r[k])
   self.assertFalse(ref)
 def test_downsample(self):
  rows=[{'plot_raw':v,'seq':i,'cycles':i//2} for i,v in enumerate([12,99,1,40,2,5,9,15])]
  out=downsample(rows,4)
  self.assertEqual([r['seq'] for r in out],[0,1,2,7])
  self.assertEqual(out[0]['cycles'],out[1]['cycles'])
 def test_too_small_budget_and_large_window(self):
  with self.assertRaisesRegex(ValueError,'POINT_LIMIT'):window(G,S,0,100,max_points=3)
  with self.assertRaisesRegex(ValueError,'WINDOW_INVALID'):window(G,S,0,5_000_001)
 def test_unknown_series(self):
  with self.assertRaisesRegex(ValueError,'UNKNOWN'):window(G,S,0,100,['fake'])
 def test_empty_window(self):
  out=window(G,S,40_000_000,40_000_010,['adc0_sample'])
  self.assertEqual(out['series']['adc0_sample']['status'],'NO_OBSERVATION_IN_WINDOW')
  self.assertEqual(out['series']['adc0_sample']['points'],[])
 def test_corrupt_summary_and_gzip(self):
  with tempfile.TemporaryDirectory() as t:
   p=pathlib.Path(t)/'summary.json';p.write_bytes(S.read_bytes().replace(b'MVP-ADC-ABA-observer01',b'FOREIGN'))
   with self.assertRaisesRegex(ValueError,'SUMMARY_SHA'):window(G,p,0,100)
   q=pathlib.Path(t)/'bad.gz';q.write_bytes(G.read_bytes()[:-1])
   with self.assertRaisesRegex(ValueError,'GZIP_SHA'):window(q,S,0,100)
 def test_ambiguous_pair_not_plot_word(self):
  # Same full source, distinct disjoint window; never create a word for ambiguous bytes.
  out=window(G,S,0,5_000_000,['adjacent_only_observations','adc_register_read'],50)
  self.assertTrue(out['series']['adc_register_read']['points'])
  self.assertTrue(all(p['is_new_sample'] is False for p in out['series']['adc_register_read']['points']))
  self.assertTrue(all(p['plot_raw'] is None and p['pair_atomicity']=='UNKNOWN' for p in out['series']['adjacent_only_observations']['points']))
if __name__=='__main__':unittest.main(verbosity=2)
