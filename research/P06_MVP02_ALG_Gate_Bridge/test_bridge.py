import copy,json,pathlib,sys,unittest,zipfile,csv,io
from bridge import Bridge,sha
ARGS=sys.argv[1:];sys.argv=sys.argv[:1]
class Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.b=Bridge(*ARGS);cls.r=next(cls.b.maprefs())[1];cls.index=cls.b.build()
 def test_all_refs(self):
  self.assertEqual(self.index['counts'],{'map_observations.csv':1461,'report.json':18,'frame_changes.json':20});self.assertEqual(self.index['reference_count'],1499)
 def test_independent_csv(self):
  with zipfile.ZipFile(ARGS[0]) as z:
   data={n:list(csv.reader(io.StringIO(z.read(n).decode()),delimiter=';')) for n in {v['member'] for v in self.index['source_rows'].values()}}
   for loc,r in self.b.refs():
    n=r['member'];line=r['line'];self.assertEqual(dict(zip(data[n][0],data[n][line-1])),r['raw']);v=self.index['source_rows'][self.index['references'][loc]];self.assertEqual(v['data_row'],line-1)
 def test_alias_not_interchangeable(self):
  with self.assertRaises(ValueError): self.b.g.witness('base',self.r['run_id'],self.r['member'],self.r['member_sha256'],self.r['line']-1,self.r['raw'])
 def test_off_by_one(self):
  x=copy.deepcopy(self.r);x['line']+=1
  with self.assertRaises(ValueError):self.b.translate(x)
 def test_negatives(self):
  for k,v in [('run_id','MVP-ROOT-ADC-ABA-01/aba'),('member','aba/maps.csv'),('archive_sha256','0'*64),('rom_sha256','0'*64),('member_sha256','0'*64),('tick',0),('line',1),('line',True),('line',999999)]:
   x=copy.deepcopy(self.r);x[k]=v
   with self.subTest(k=k,v=v),self.assertRaises(ValueError):self.b.translate(x)
  for mode in ['partial','changed','extra']:
   x=copy.deepcopy(self.r)
   if mode=='partial':del x['raw']['pc']
   elif mode=='changed':x['raw']['pc']='ffff'
   else:x['raw']['unverified']='0'
   with self.subTest(mode=mode),self.assertRaises(ValueError):self.b.translate(x)
 def test_replay(self):self.assertEqual(self.index,self.b.build())
 def test_distinct_runs(self):self.assertEqual(len(set(self.index['alias_to_run_id'].values())),2)
 def test_status(self):
  for v in self.index['source_rows'].values():self.assertEqual(v['firmware_access'],'UNKNOWN');self.assertIsNone(v['physical_units']);self.assertIsNone(v['last_change_tick'])
if __name__=='__main__':unittest.main(verbosity=2)
