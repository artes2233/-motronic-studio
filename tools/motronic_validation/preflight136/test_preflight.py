import contextlib, json, os, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
import preflight as p
HERE=Path(__file__).resolve().parent
def cli(*args):
    proc=subprocess.run([sys.executable,"-B",str(HERE/"preflight.py"),*map(str,args)],capture_output=True,text=True)
    return proc.returncode,json.loads(proc.stdout)
class Unit(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);self.base=Path(td.name)
    def test_empty_cli_missing(self):
        code,r=cli(self.base)
        self.assertEqual(code,1);self.assertEqual(r["runtime"],"NOT_RUN")
        self.assertIn(p.MW,r["failed"]); self.assertIn(p.ROM+"demo.boot.csv",r["failed"])
    def test_wrong_content_fails_cli(self):
        (self.base/p.APP).write_bytes(b"unrelated build")
        c,r=cli(self.base); self.assertEqual(c,1)
        self.assertEqual(next(x for x in r["checks"] if x["file"]==p.APP)["status"],"MISMATCH")
    def test_symlink_ancestor(self):
        real=self.base/"real";real.mkdir();(self.base/"runtime-win").symlink_to(real,target_is_directory=True)
        c,r=cli(self.base);self.assertEqual(c,1);self.assertEqual(next(x for x in r["checks"] if x["file"]==p.MW)["status"],"INVALID")
    def test_ambiguous_zip(self):
        z=self.base/"bad.zip"
        with zipfile.ZipFile(z,"w") as f:f.writestr("MotronicStudio.exe",b"a");f.writestr("motronicstudio.exe",b"b")
        c,r=cli(z);self.assertEqual(c,2);self.assertEqual(r["verdict"],"INVALID_INPUT")
    def test_zip_traversal_rejected(self):
        z=self.base/"bad.zip"
        with zipfile.ZipFile(z,"w") as f:f.writestr("../bad",b"x")
        self.assertEqual(cli(z)[0],2)
    def test_generated_source_with_placeholder_fails(self):
        (self.base/"src").mkdir();(self.base/p.PIN).write_text('namespace MotronicNative { internal static class MonitorPin { internal const string Sha="BUILD_PIN"; } }')
        c,r=cli(self.base);self.assertEqual(c,1);self.assertIn(p.PIN,r["failed"])
    def test_unknown_overlay_digest_rejected(self):
        z=self.base/"other.zip"
        with zipfile.ZipFile(z,"w") as f:f.writestr(p.APP,b"demo")
        c,r=cli("--overlay",z);self.assertEqual(c,1);self.assertIn("[CI overlay ZIP]",r["failed"])
    def test_wrong_location_not_searched(self):
        (self.base/"fixtures").mkdir();(self.base/"fixtures"/p.APP).write_bytes(b"demo")
        c,r=cli(self.base); self.assertEqual(next(x for x in r["checks"] if x["file"]==p.APP)["status"],"MISSING")

@unittest.skipUnless(os.environ.get("STUDIO_135_BASE") and os.environ.get("STUDIO_136_OVERLAY"),"Supply original Windows 1.3.5 ZIP and 1.3.6 CI overlay for real integration checks")
class Originals(unittest.TestCase):
    def setUp(self):
        self.base=Path(os.environ["STUDIO_135_BASE"]);self.ov=Path(os.environ["STUDIO_136_OVERLAY"])
    def test_combined_no_execution(self):
        c,r=cli(self.base,"--prefix","Motronic_Studio_1.3.5","--overlay",self.ov)
        self.assertEqual(c,0);self.assertEqual(r["verdict"],"EXACT_INPUTS_PRESENT_SEPARATELY");self.assertEqual(r["failed"],[])
    def test_overlay_without_base(self):
        c,r=cli("--overlay",self.ov);self.assertEqual(c,1);self.assertIn(p.ROM+"stand_zero.boot.csv",r["failed"]);self.assertNotIn(p.MW,r["failed"])
    def test_base_alone_not_v136(self):
        c,r=cli(self.base,"--prefix","Motronic_Studio_1.3.5");self.assertEqual(c,1);self.assertIn(p.APP,r["failed"]);self.assertIn(p.MW,r["failed"])
    def test_assembled_then_altered_pin_worker_and_exe(self):
        # This transient test copy is never executed or delivered. Check the actual CLI.
        with tempfile.TemporaryDirectory() as td, zipfile.ZipFile(self.base) as b,zipfile.ZipFile(self.ov) as o:
            root=Path(td)
            for k in [*p.FIXED,p.PIN,p.OPTIONAL[0]]:
                target=root/k;target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(o.read(p.OVER_FILES[k]) if k in p.OVER_FILES else b.read("Motronic_Studio_1.3.5/"+k))
            c,r=cli(root);self.assertEqual(c,0);self.assertEqual(r["verdict"],"EXACT_INPUTS_PRESENT")
            # Change generated pin independently, then change both files to a self-consistent wrong pair.
            (root/p.PIN).write_bytes((root/p.PIN).read_bytes().replace(p.WORKER.encode(),b"0"*64))
            self.assertIn(p.PIN,cli(root)[1]["failed"])
            altered=b"test file, not executable";(root/p.MW).write_bytes(altered)
            (root/p.PIN).write_bytes((root/p.PIN).read_bytes().replace(b"0"*64,p.sha(altered).encode()))
            self.assertEqual(set(cli(root)[1]["failed"]),{p.PIN,p.MW})
            (root/p.APP).write_bytes(b.read("Motronic_Studio_1.3.5/"+p.APP))
            self.assertIn(p.APP,cli(root)[1]["failed"])
if __name__=="__main__":unittest.main(verbosity=2)
