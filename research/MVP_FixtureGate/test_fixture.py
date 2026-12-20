import pathlib,sys,zipfile,json,unittest
from verify_fixture import audit,sha
archive=pathlib.Path(sys.argv.pop(1)); expected='10b0eb1e6cde86ce61bca237fd8e26301cbdc90a3cec8e9836072940e065f3b2'
assert sha(archive.read_bytes())==expected
with zipfile.ZipFile(archive) as z:
 assert z.testzip() is None
 o=json.loads(z.read('WinScenario64/examples/ARCHIVE_adc.m405.json')); s=z.read('WinScenario64/examples/adc.scenario.csv')
t=o['files']['trace.csv'].encode(); m=o['manifest']['summary'].encode()
class Test(unittest.TestCase):
 def test_exact(self): self.assertEqual(audit(t,m,s)['status'],'PASS_PINNED_CONTENT')
 def test_missing_scenario(self): self.assertIsNone(audit(t,m)['scenario_sha256'])
 def test_origin_not_claimed(self): self.assertEqual(audit(t,m,s)['execution_origin'],'UNPROVEN_BY_CONTENT')
 def test_changed_trace(self):
  with self.assertRaises(ValueError): audit(t+b'\n',m,s)
 def test_wrong_summary(self):
  with self.assertRaises(ValueError): audit(t,m.replace(b'resets=0',b'resets=1'),s)
 def test_duplicate_summary(self):
  with self.assertRaises(ValueError): audit(t,m+b' resets=0',s)
 def test_changed_scenario(self):
  with self.assertRaises(ValueError): audit(t,m,s+b'\n')
if __name__=='__main__': unittest.main(verbosity=2)
