#!/usr/bin/env python3
"""Execute the public offline CLI against the existing model and independent synthetic traces."""
import copy
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from compare_shaft_capture import CAPTURE, compare, TraceError

HERE = Path(__file__).resolve().parent
CLI = HERE / "compare_shaft_capture.py"


def make_capture(ref, rows, channels=("CKP", "CMP")):
    # Explicit synthetic/unverified fixture; never a native/physical capture.
    return {**{k: v for k, v in ref.items() if k not in ("edges", "logical_cam", "source", "channels")},
            "source": CAPTURE, "channels": list(channels), "edges": rows}


def analytic_constant(start, duration, rpm):
    # Independent closed-form timestamp fixture, not copied reference rows.
    last_angle = rpm*6*duration/1_000_000
    edges = []
    for tooth in range(math.floor(last_angle/6)+1):
        if tooth % 60 >= 58:
            continue
        for deg, high in ((6*tooth, True), (6*tooth+3, False)):
            if 0 < deg <= last_angle:
                edges.append([start+deg*1_000_000/(rpm*6), "CKP", high])
    for rev in range(math.floor(last_angle/720)+1):
        for deg, high in ((90+720*rev, True), (110+720*rev, False)):
            if 0 < deg <= last_angle:
                edges.append([start+deg*1_000_000/(rpm*6), "CMP", high])
    return sorted(edges, key=lambda e: (e[0], ("CKP", "CMP").index(e[1])))


class ShaftAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if len(sys.argv) != 2:
            raise RuntimeError("pass the compiled export_model_shaft_trace executable")
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def export(self, csv, run="MODEL-TEST", clock="CLOCK-MODEL", cam=("90", "20"), code=0):
        sample = self.dir/"rpm.csv"
        sample.write_text(csv, encoding="utf-8")
        proc = subprocess.run([str(Path(sys.argv[1]).resolve()), run, clock, *cam, str(sample)],
                              check=False, capture_output=True, text=True)
        self.assertEqual(proc.returncode, code, proc.stderr)
        if not code:
            return json.loads(proc.stdout)
        self.assertEqual(proc.stdout, "")
        self.assertIn("MODEL_REFERENCE_ERROR:", proc.stderr)

    def reference(self, start=1_000_000):
        return self.export("sequence,time_us,rpm\n"+ "\n".join(
            f"{i},{start+200000*i},200" for i in range(4))+"\n")

    def cli(self, ref, cap, code, tolerance=1e-6):
        a, b = self.dir/"reference.json", self.dir/"capture.json"
        a.write_text(json.dumps(ref), encoding="utf-8")
        b.write_text(json.dumps(cap), encoding="utf-8")
        return self.run_cli(a, b, code, tolerance)

    def run_cli(self, a, b, code, tolerance):
        before = (a.read_bytes(), b.read_bytes())
        p = subprocess.run([sys.executable, "-B", str(CLI), str(a), str(b),
                            "--tolerance-us", str(tolerance)], check=False, capture_output=True, text=True)
        self.assertEqual((a.read_bytes(), b.read_bytes()), before)
        self.assertEqual(p.returncode, code, p.stderr+"\n"+p.stdout)
        if code == 2:
            self.assertEqual(p.stdout, "")
            self.assertIn("TRACE_ERROR:", p.stderr)
            return
        output = json.loads(p.stdout)
        self.assertEqual(output["capture_source"], CAPTURE)
        self.assertEqual(output["engine"], "NOT_RUN")
        self.assertEqual(output["native_ecu"], "NOT_OBSERVED")
        self.assertEqual(output["physical_signal"], "UNVERIFIED")
        return output

    def test_constant_analytic(self):
        ref = self.reference()
        cap = make_capture(ref, analytic_constant(ref["from_us"], 600000, 200))
        result = self.cli(ref, cap, 0)
        self.assertEqual(result["status"], "MATCH_WITHIN_TOLERANCE")
        for c, n in (("CKP", 232), ("CMP", 2)):
            row = result["channels"][c]
            self.assertEqual((row["expected"], row["observed"], row["matched"], row["missing"], row["unexpected"]),
                             (n,n,n,0,0))
            self.assertLessEqual(row["timing_max_abs_us"], 1e-6)
        self.assertEqual(result["reference_identity"], "DECLARED_NOT_AUTHENTICATED")

    def test_ramp_against_analytic_and_large_clock(self):
        # Constant angular acceleration from zero: 360 degrees in 200 ms.
        for start in (1_000_000, 999_998_000_000):
            with self.subTest(start=start):
                ref = self.export(f"sequence,time_us,rpm\n10,{start},0\n11,{start+100000},300\n12,{start+200000},600\n")
                expected = []
                def append(deg, ch, high):
                    if 0 < deg <= 360:
                        expected.append([start+math.sqrt(deg/360)*200000, ch, high])
                for tooth in range(61):
                    if tooth % 60 < 58:
                        append(6*tooth, "CKP", True)
                        append(6*tooth+3, "CKP", False)
                append(90,"CMP",True)
                append(110,"CMP",False)
                expected.sort(key=lambda e: (e[0], ("CKP","CMP").index(e[1])))
                cap = make_capture(ref, expected)
                result = self.cli(ref, cap, 0, .00025)
                self.assertEqual(result["channels"]["CKP"]["matched"], 116)
                self.assertEqual(result["channels"]["CMP"]["matched"], 2)

    def test_timestamp_jitter_residual(self):
        ref = self.reference()
        cap = make_capture(ref, analytic_constant(ref["from_us"], 600000, 200))
        cap["edges"][0][0] += .5
        cap["edges"][1][0] += .5
        result = self.cli(ref, cap, 0, 1)
        row=result["channels"]["CKP"]
        self.assertAlmostEqual(row["timing_max_abs_us"],.5)
        self.assertAlmostEqual(row["timing_mean_abs_us"],1/232)
        self.assertAlmostEqual(row["timing_rms_us"],math.sqrt(.5/232))

    def test_dropout_and_extra_and_polarity(self):
        ref = self.reference()
        rows = analytic_constant(ref["from_us"], 600000, 200)
        # One missing falling edge, extra event outside reference windows,
        # then a wrong polarity. Misalignment must not cascade.
        lost = rows.pop(0)
        rows.append([lost[0]+500,"CKP",False])
        rows[0][2] = not rows[0][2]
        rows.sort(key=lambda e: e[0])
        result = self.cli(ref, make_capture(ref, rows), 1, 1)
        r=result["channels"]["CKP"]
        self.assertEqual((r["matched"],r["missing"],r["unexpected"],r["polarity_mismatch"]), (230,2,2,1))
        self.assertEqual(r["first_issue"]["kind"],"MISSING")
        self.assertEqual(result["channels"]["CMP"]["matched"],2)

    def test_competing_edges_no_guess(self):
        ref = self.reference()
        rows = analytic_constant(ref["from_us"], 600000, 200)
        rows.insert(1,[rows[0][0]+.25,"CKP",True])
        r=self.cli(ref, make_capture(ref,rows),1,1)["channels"]["CKP"]
        self.assertEqual((r["matched"],r["missing"],r["unexpected"],r["ambiguous_groups"]),(231,1,2,1))
        self.assertEqual(r["first_issue"]["kind"],"AMBIGUOUS")

    def test_absent_channel_distinguished_from_observed_zero(self):
        ref=self.reference()
        rows=[e for e in analytic_constant(ref["from_us"],600000,200) if e[1]=="CKP"]
        r=self.cli(ref,make_capture(ref, rows, ("CKP",)),3)
        self.assertEqual(r["channels"]["CMP"]["status"],"NOT_CAPTURED")
        self.assertIsNone(r["channels"]["CMP"]["observed"])
        self.assertIsNone(r["channels"]["CMP"]["missing"])
        r=self.cli(ref,make_capture(ref, rows),1)
        self.assertEqual(r["channels"]["CMP"]["observed"],0)
        self.assertEqual(r["channels"]["CMP"]["missing"],2)
        self.assertEqual(r["channels"]["CMP"]["status"],"DIFFERENCES")

    def test_stationary_no_evidence(self):
        ref=self.export("sequence,time_us,rpm\n0,0,0\n1,200000,0\n2,400000,0\n")
        r=self.cli(ref,make_capture(ref,[]),3)
        for c in ("CKP","CMP"):
            self.assertEqual(r["channels"][c]["status"],"NO_TRANSITIONS")
            self.assertEqual(r["channels"][c]["observed"],0)
            self.assertIsNone(r["channels"][c]["timing_mean_abs_us"])

    def test_bad_identity_and_shape(self):
        ref=self.reference()
        cap=make_capture(ref,copy.deepcopy(ref["edges"]))
        changes = (
            ("run","OTHER"), ("clock","WRONG_CLOCK"), ("from_us",999999),
            ("to_us",1600001), ("profile","M50"), ("source","NATIVE_ECU"),
            ("channels",["CKP","CKP"]), ("channels",["CKP"]),
            ("channels",["CKP",{}]), ("run","bad newline\n"),
        )
        for key,val in changes:
            with self.subTest(key=key,val=val):
                self.cli(ref,{**cap,key:val},2)
        for bad_row in (
            [True,"CKP",True], [1002500,"CKP",1], [1000000,"CKP",False],
            [1600001,"CKP",True], [1000001,{},True], [1002500,"CKP"], [float("nan"),"CKP",True],
        ):
            rows=copy.deepcopy(cap["edges"])
            rows[0]=bad_row
            with self.subTest(row=bad_row):
                self.cli(ref,{**cap,"edges":rows},2)
        self.cli(ref,{**cap,"edges":[cap["edges"][0],*cap["edges"]]},2)
        self.cli(ref,{**cap,"edges":list(reversed(cap["edges"]))},2)
        self.cli(ref,{**cap,"engine":"RUNNING"},2)
        self.cli(ref,cap,2,1250)  # adjoining CKP timing windows touch
        self.cli(ref,cap,2,float("nan"))
        # Repeated reference polarity is malformed. Repeated observation polarity
        # from a dropped edge is accounted for above, not discarded as malformed.
        broken=copy.deepcopy(ref)
        broken["edges"][1][2]=broken["edges"][0][2]
        self.cli(broken,cap,2)

    def test_duplicate_metadata(self):
        ref=self.reference()
        a,b=self.dir/"reference.json",self.dir/"capture.json"
        a.write_text(json.dumps(ref),encoding="utf8")
        original=json.dumps(make_capture(ref, copy.deepcopy(ref["edges"])))
        b.write_text(original.replace('"run": "MODEL-TEST"', '"run": "OTHER", "run": "MODEL-TEST"'),encoding="utf8")
        self.run_cli(a,b,2,1)

    def test_model_reference_rejects_missing_or_stale(self):
        prefix="sequence,time_us,rpm\n0,1000,200\n"
        for bad in ("2,2000,200\n","0,2000,200\n","1,1000,200\n","1,300001,200\n",
                    "1,2000,-1\n","1,2000,nan\n","1,2000,10001\n","1,2000,200,extra\n",""):
            with self.subTest(bad=bad):
                self.export(prefix+bad,code=2)
        self.export(prefix+"1,2000,200\n",run="foreign\nrun",code=2)
        self.export(prefix+"1,2000,200\n",cam=("710","20"),code=2)
        # Do not emit partial model output when a later invalid row arrives.
        self.export(prefix+"1,2000,200\n3,3000,200\n",code=2)

    def test_in_memory_validation_exception(self):
        ref=self.reference()
        cap=make_capture(ref,copy.deepcopy(ref["edges"]))
        with self.assertRaises(TraceError):
            compare(ref,{**cap,"clock":"NEW"},1)


if __name__ == "__main__":
    # unittest argv is separate from the executable path passed by CI.
    unittest.main(argv=[sys.argv[0]], verbosity=2)
