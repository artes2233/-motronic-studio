"""Targeted compatibility and fail-closed regressions for Online56 delta."""
import contextlib,io,json,shutil,tempfile,unittest
from hashlib import sha256
from pathlib import Path
from capture_integrity import capture_manifest
from replay_logger import main,replay

CAP=Path(__file__).with_name('captures')
class Cases(unittest.TestCase):
 def cli(self,*args):
  out,err=io.StringIO(),io.StringIO()
  with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
   rc=main(list(map(str,args)))
  return rc,out.getvalue(),json.loads(err.getvalue())
 def test_release_compat_and_every_record_has_provenance(self):
  expected={
   'high':'9464998a3744ee9b600de7063555c2ca011c65e7e877c26bc6080dfceacaffd9',
   'low':'4738b64966d7737d1a751909b29b347e607132ce168170e7d564d580a3e7aba9'}
  for case,sha in expected.items():
   d=CAP/case;rc,raw,s=self.cli('--capture',d)
   self.assertEqual((rc,s['per_epoch'],s['capture_sha256'],s['tester_tx_verified']),(0,[127,6],sha,1610))
   records=[json.loads(line) for line in raw.splitlines()]
   self.assertEqual(len(records),137)
   self.assertEqual({r['capture_sha256'] for r in records},{sha})
   self.assertEqual({r['capture_pin_origin'] for r in records},{'bundled_release'})
   man=Path(__file__).with_name(f'capture_{case}.manifest.tsv').read_bytes()
   self.assertEqual(sha256(man).hexdigest(),sha)
   self.assertEqual(capture_manifest(d)[2],man)
 def test_shifted_native_close_refused_without_external_trust(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=Path(tmp)/'capture';shutil.copytree(CAP/'high',d)
   p=d/'lifecycle.csv';s=p.read_text()
   self.assertIn('180120546;1;native_closed;26b0;',s)
   p.write_text(s.replace('180120546;1;native_closed;26b0;','180120547;1;native_closed;26b0;'))
   rc,raw,summary=self.cli('--capture',d)
   self.assertEqual((rc,raw),(1,''))
   self.assertIn('not a release pin',summary['reason'])
   pin=capture_manifest(d)[0]
   rc,raw,summary=self.cli('--capture',d,'--capture-sha256','0'*64)
   self.assertEqual((rc,raw),(1,''))
   self.assertIn('does not match',summary['reason'])
   rc,raw,summary=self.cli('--capture',d,'--capture-sha256',pin.upper())
   self.assertEqual((rc,summary['capture_pin_origin']),(0,'caller_supplied'))
   self.assertIsNone(summary['capture_id'])
   self.assertIn('"ticks":180120547',raw)
 def test_structural_failure_after_complete_replay_releases_no_stdout(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=Path(tmp)/'capture';shutil.copytree(CAP/'high',d)
   p=d/'client.csv';s=p.read_bytes();self.assertIn(b';7e;',s)
   p.write_bytes(s.replace(b';7e;',b';7f;',1))
   pin=capture_manifest(d)[0]
   rc,raw,summary=self.cli('--capture',d,'--capture-sha256',pin)
   self.assertEqual((rc,raw),(1,''))
   self.assertIn('tester TX bytes differ',summary['reason'])
 def test_file_mutation_after_first_record_does_not_swap_verified_bytes(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=Path(tmp)/'capture';shutil.copytree(CAP/'low',d);seen=[]
   def sink(r):
    if not seen:(d/'wire.csv').write_bytes(b'0')
    seen.append(r)
   summary=replay(d,sink)
   self.assertEqual((len(seen),summary['capture_pin_origin']),(137,'bundled_release'))
if __name__=='__main__':unittest.main(verbosity=2)
