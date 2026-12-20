import hashlib, io, json, os, pathlib, subprocess, sys, tempfile, unittest, zipfile
from evidence_gate import Gate,PINS,verify_manifest,members
A,B=sys.argv[1:3];sys.argv=sys.argv[:1]
class TestGate(unittest.TestCase):
 @classmethod
 def setUpClass(cls): cls.g=Gate(A,B)
 def witness(self,run,filename,index,expected=None,**changes):
  n=run+'/'+filename; data=self.g.data[n][index-1]; kwargs=dict(run=run,run_id=self.g.runs[run]['run_id'],member=n,source_sha256=hashlib.sha256(self.g.m[n]).hexdigest(),row=index,expected=data if expected is None else expected);kwargs.update(changes);return self.g.witness(**kwargs)
 def test_manifest(self):
  m=self.g.manifest();self.assertEqual(m['manifest_checks'],{'mvp02':30,'sharelog':32,'sharelog_nested':19}); self.assertEqual(m['audit_hash_checks'],29);self.assertEqual(len(m['sources']),22);self.assertEqual(len(m['content_groups']),22);self.assertEqual(m['new_vm_claims'],0)
 def test_independent_original_rows(self):
  count=0
  with zipfile.ZipFile(A) as z:
   for n in sorted(self.g.data):
    lines=z.read(n).decode('utf-8').splitlines(); header=lines[0].split(';'); self.assertEqual(len(lines)-1,len(self.g.data[n]));run,member=n.split('/')
    for i in sorted({1,len(lines)//2,len(lines)-1}):
     exp=dict(zip(header,lines[i].split(';')));r=self.witness(run,member,i,exp);self.assertEqual(r['observed'],exp);self.assertEqual(r['firmware_access'],'UNKNOWN');self.assertIsNone(r['last_change_tick']);count+=1
  print('Independent first/middle/last row witnesses:',count)
  self.assertEqual(count,48)
 def test_baseline_exact(self):
  with zipfile.ZipFile(B) as z, zipfile.ZipFile(io.BytesIO(z.read('Portativnyy_Obzor_Arkhivov_Windows.zip'))) as old, zipfile.ZipFile(A) as now:
   self.assertEqual(now.read('base.csv'),old.read('samples/base/scenario.csv'));self.assertEqual(now.read('base/trace.csv'),old.read('samples/base/trace.csv'));self.assertNotEqual(now.read('aba/trace.csv'),old.read('samples/base/trace.csv'))
  self.assertNotEqual(self.g.runs['base']['run_id'],self.g.runs['aba']['run_id'])
 def test_negative_witness(self):
  for kw in [{'run_id':self.g.runs['base']['run_id']},{'member':'base/trace.csv'},{'source_sha256':'0'*64},{'row':0},{'row':2251},{'row':True},{'expected':{}},{'expected':{'44D8':'-1'}},{'expected':{'no_column':'0'}},{'expected':{'44D8':5619}}]:
   with self.subTest(kw=kw),self.assertRaises(ValueError):
    self.witness('aba','trace.csv',2250,**kw)
 def test_final(self):
  b=self.witness('base','trace.csv',2250)['observed'];a=self.witness('aba','trace.csv',2250)['observed']; self.assertEqual([b[k] for k in ['4472','457C','R8C','44D0','44CE','44D8']],['8000','409','409','4445','4445','5289']);self.assertEqual([a[k] for k in ['4472','457C','R8C','44D0','44CE','44D8']],['8000','409','409','4445','4445','5619'])
 def test_pin_and_manifest_mutation(self):
  with tempfile.TemporaryDirectory() as td:
   p=pathlib.Path(td)/'bad.zip'; b=bytearray(pathlib.Path(A).read_bytes());b[100]^=1;p.write_bytes(b)
   with self.assertRaisesRegex(ValueError,'archive SHA'):Gate(p,B)
   with self.assertRaisesRegex(ValueError,'archive SHA'):Gate(B,A)
  m=dict(self.g.m);m['base/trace.csv']+=b'\n'
  with self.assertRaisesRegex(ValueError,'member SHA'):verify_manifest(m)
  m=dict(self.g.m);m['new']=b'x'
  with self.assertRaisesRegex(ValueError,'coverage'):verify_manifest(m)
 def test_duplicate_member(self):
  import warnings
  b=io.BytesIO()
  with warnings.catch_warnings():
   warnings.simplefilter('ignore')
   with zipfile.ZipFile(b,'w') as z:z.writestr('a',b'a');z.writestr('a',b'b')
  with self.assertRaisesRegex(ValueError,'duplicate member'):members(b.getvalue())
 def test_cli_determinism_and_no_overwrite(self):
  with tempfile.TemporaryDirectory() as td:
   p=pathlib.Path(td)/'a.json';q=pathlib.Path(td)/'b.json';cmd=[sys.executable,'evidence_gate.py',A,B];subprocess.run(cmd+[str(p)],check=True);subprocess.run(cmd+[str(q)],check=True);self.assertEqual(p.read_bytes(),q.read_bytes());self.assertEqual(p.read_bytes(),pathlib.Path('release_manifest.json').read_bytes());self.assertNotEqual(subprocess.run(cmd+[str(p)],capture_output=True).returncode,0)
if __name__=='__main__':unittest.main(verbosity=2)
