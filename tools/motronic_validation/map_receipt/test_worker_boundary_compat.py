"""Backwards-compatibility checks for the existing receipt CLIs. All data synthetic."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from test_receipt import mk, ROOT

ABORT = ["ABORT", "BOUNDARY_V1", "STDOUT_EOF_CAUSE_UNKNOWN", "StdoutEof",
         "77", "Unknown", "-", "258", "None", "0", "0", "0", "1503", "480960000", "4000"]

def abnormal(place):
    rows=[x.split("\t") for x in mk("good").splitlines()]
    off=next(i for i,x in enumerate(rows) if x[4]=="OFF")
    row=rows[off][:4]+ABORT
    if place=="instead":
        rows[off]=row
    elif place=="before":
        rows.insert(off,row)
    elif place=="after":
        rows.append(rows[-1][:4]+ABORT)
    else:
        raise AssertionError(place)
    for i,line in enumerate(rows):
        line[0]=str(i)
    return "\n".join("\t".join(x) for x in rows)+"\n"

class BoundaryCompatibility(unittest.TestCase):
    def run_clis(self, text):
        with tempfile.TemporaryDirectory() as root:
            d=Path(root)
            receipt=d/"job.tsv"; receipt.write_text(text,encoding="ascii")
            rom=d/"synthetic.rom"; rom.write_bytes(bytes(32768))
            base=[str(receipt),"--rom",str(rom),"--fixture"]
            verify=subprocess.run([sys.executable,"-B",str(ROOT/"verify_map_receipt.py"),*base],capture_output=True,text=True)
            export=subprocess.run([sys.executable,"-B",str(ROOT/"export_map_receipt.py"),*base,"--out",str(d/"export")],capture_output=True,text=True)
            csv=d/"export.csv"; data=d/"export.json"
            return verify,export,csv.exists(),json.loads(data.read_text()) if data.exists() else None
    def test_completed_old_receipt_remains_accepted_by_both_clis_only_as_fixture(self):
        verify,export,csv,data=self.run_clis(mk("good"))
        self.assertEqual(verify.returncode,0,verify.stderr)
        self.assertEqual(export.returncode,0,export.stderr)
        self.assertEqual(json.loads(verify.stdout)["status"],"FIXTURE_ONLY")
        self.assertTrue(csv); self.assertIsNotNone(data)
        self.assertEqual(sum(e["event"]=="OFF_ACK" for e in data["events"]),1)
    def test_abort_cannot_replace_accompany_or_follow_acknowledged_off(self):
        for place in ("instead","before","after"):
            with self.subTest(place=place):
                verify,export,csv,data=self.run_clis(abnormal(place))
                self.assertEqual(verify.returncode,2,verify.stdout+verify.stderr)
                self.assertEqual(export.returncode,2,export.stdout+export.stderr)
                self.assertIn("ABORT",verify.stderr)
                self.assertIn("ABORT",export.stderr)
                self.assertFalse(csv);self.assertIsNone(data)

if __name__=="__main__":unittest.main(verbosity=2)
