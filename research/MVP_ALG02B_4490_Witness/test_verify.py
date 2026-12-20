import hashlib, json, pathlib, shutil, sys, tempfile, unittest
from verify import analyze, HERE
SOURCE=pathlib.Path(sys.argv.pop(1))
class Test(unittest.TestCase):
 def test_reproducible(self):
  r=analyze(SOURCE);self.assertEqual(r,json.loads((HERE/'report.json').read_text()));self.assertEqual([len(v['witnesses']) for v in r['runs'].values()],[13,13]);self.assertEqual(r['delta_raw'],330)
 def test_wrong_input(self):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)/'bad.zip';p.write_bytes(SOURCE.read_bytes()+b'x');self.assertRaises(ValueError,analyze,p)
 def test_corrupt_actual_read(self):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)/'e';shutil.copytree(HERE,p);f=p/'aba'/'accesses.csv';s=f.read_text();assert '35971240;e2ed;4490;8;0' in s;f.write_text(s.replace('35971240;e2ed;4490;8;0','35971240;e2ed;4490;7;0'));self.assertRaises(ValueError,analyze,SOURCE,p)
 def test_branch_flip(self):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)/'e';shutil.copytree(HERE,p);f=p/'aba'/'operands.csv';s=f.read_text();assert ';e349;35971314;e34b;' in s;f.write_text(s.replace(';e349;35971314;e34b;',';e349;35971314;e398;'));self.assertRaises(ValueError,analyze,SOURCE,p)
if __name__=='__main__':unittest.main(verbosity=2)
