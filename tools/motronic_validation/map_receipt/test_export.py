#!/usr/bin/env python3
"""CLI contract tests; every journal is structurally synthetic, no guest is run."""
import csv
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RUN = "01" * 16
ROM = bytes(32768)
HASH = hashlib.sha256(ROM).hexdigest()


def make(mode):
    out = []
    def rec(op, *args, rid=RUN, pid=111):
        out.append("\t".join(map(str, (len(out), rid, pid, len(out) * 33, op, *args))))
    rec("OPEN", "VM" if mode == "wrong_fixture_marker" else "SYNTHETIC",
        "Win32NT", "isolated", HASH, "1"*64, "2"*64)
    for slot in range(28):
        start, end = slot*320000, (slot+1)*320000
        if slot == 25:
            rec("INPUT", 1, 23, start+1 if mode == "bad_request_tick" else start)
        if slot == 27:
            rec("INPUT", 2, 0, start)
        rr = 0 if slot < 25 else 1 if slot < 27 else 2
        pct = 0 if rr != 1 else 23
        hits = []
        if slot == 25:
            hits = [f"H 1 5 {start+380} 34861 61197 0",
                    f"H 2 4 {start if mode != 'before_applied' else start-1} 34861 61217 0"]
            if mode == "wrong_cell":
                hits[1] = hits[1].replace("61217", "61197")
            if mode == "wrong_raw":
                hits[1] = hits[1][:-1] + "5"
            if mode == "late_replay":
                rec("VIEW", 24, start-320000, 2, 61217, 0, 0, 1, 1, 0, 1)
        if slot == 26 and mode == "later_read":
            hits = [f"H 1 5 {start+1} 34861 61197 0"]
        inp = f"1 800000 254 {pct*5} 752 360 822 196"
        ack = f"S {slot} {start} {end} {(slot+1)*22000} 800000 {len(hits)} 20 47 28 98 10 1 11 1"
        if mode == "extra_frame_channel" and slot == 25:
            ack += " 7"
        if mode == "foreign_revision" and slot == 25:
            rr += 1
        rec("SLOT", rr, pct, inp, ack, "HITS", *hits,
            rid=("ab"*16 if mode == "foreign" and slot == 25 else RUN),
            pid=(222 if mode == "foreign_pid" and slot == 25 else 111))
    if mode != "off_missing":
        rec("OFF", f"OFF 28 {28*320000}")
    rec("VIEW", "-", "-", "-", "-", "-", 2, 0, 0, 1, 1)
    return "\n".join(out) + "\n"


class Cli(unittest.TestCase):
    def test_cli(self):
        with tempfile.TemporaryDirectory() as work:
            p = Path(work)
            (p / "fixture.bin").write_bytes(ROM)
            for mode, expected in {
                "good": 0, "late_replay": 0, "later_read": 0,
                "foreign": 2, "foreign_pid": 2, "foreign_revision": 2,
                "before_applied": 2, "bad_request_tick": 2, "wrong_cell": 2, "wrong_raw": 2,
                "extra_frame_channel": 2, "off_missing": 2, "no_such_channel": 2,
                "known_but_unavailable": 2, "wrong_fixture_marker": 2, "forged_native": 2,
                "supported_channel": 0, "preexisting": 2,
            }.items():
                with self.subTest(mode=mode):
                    src = p / f"{mode}.tsv"
                    src.write_text(make(mode), encoding="utf-8")
                    target = p / mode
                    cc, jj = p / f"{mode}.csv", p / f"{mode}.json"
                    cmd = [sys.executable, str(ROOT/"export_map_receipt.py"),
                           str(src), "--rom", str(p/"fixture.bin"), "--out", str(target)]
                    if mode == "preexisting":
                        jj.write_text("KEEP", encoding="utf-8")
                    if mode != "forged_native":
                        cmd += ["--fixture"]
                    if mode == "no_such_channel":
                        cmd += ["--require-channel", "guest_ignition_voltage"]
                    if mode == "known_but_unavailable":
                        cmd += ["--require-channel", "guest_ignition_deg"]
                    if mode == "supported_channel":
                        cmd += ["--require-channel", "host_tps_adc2_raw10"]
                    got = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
                    self.assertEqual(got.returncode, expected, got.stdout+got.stderr)
                    print(f"{mode}: {(got.stdout or got.stderr).strip()}", flush=True)
                    if expected == 2:
                        self.assertFalse(cc.exists())
                        self.assertEqual(jj.exists(), mode == "preexisting")
                        if mode == "preexisting":
                            self.assertEqual(jj.read_text(), "KEEP")
                        continue
                    robj = json.loads(jj.read_text())
                    rows, meta = robj["events"], robj["metadata"]
                    self.assertEqual(meta["origin"], "SYNTHETIC")
                    self.assertEqual(meta["journal_sha256"], hashlib.sha256(src.read_bytes()).hexdigest())
                    self.assertEqual(meta["run_id"], RUN)
                    self.assertEqual(meta["slots"], 28)
                    self.assertFalse(meta["native_run_proven_by_export"])
                    self.assertTrue(all(r["run_id"] == RUN for r in rows))
                    self.assertEqual([x["model_tick"] for x in rows], sorted(x["model_tick"] for x in rows))
                    sels = [r for r in rows if r["slot"] == 25]
                    self.assertEqual([x["event"] for x in sels], ["INPUT_APPLIED", "MAP_READ", "MAP_READ", "SLOT_SNAPSHOT"])
                    self.assertEqual([r["map_header_cpu_hex"] for r in sels[1:3]], ["0xEF1C", "0xEEFC"])
                    self.assertEqual([r["cell_linear_zero_based"] for r in sels[1:3]], [0, 0])
                    self.assertEqual(sels[0]["host_tps_adc2_raw10"], 115)
                    self.assertEqual(sels[0]["host_iat_mux0_raw10"], 822)
                    self.assertEqual(sels[0]["host_ect_mux1_raw10"], 196)
                    self.assertEqual(sels[0]["host_ubatt_adc3_raw10"], 752)
                    self.assertIsNone(sels[0]["host_load_percent"])
                    self.assertIsNone(sels[0]["guest_ram_D2"])
                    self.assertEqual(sels[3]["guest_ram_D2"], 47)
                    self.assertIsNone(sels[3]["host_tps_adc2_raw10"])
                    self.assertEqual(sels[1]["applied_tick"], sels[1]["model_tick"])
                    self.assertIsNone(sels[1]["guest_ignition_deg"])
                    self.assertEqual(sels[1]["calculated_effect"], "UNKNOWN")
                    self.assertEqual(sum(r["slot"] == 27 and r["event"] == "MAP_READ" for r in rows), 0)
                    with cc.open() as f:
                        crows = list(csv.DictReader(f))
                    self.assertEqual(len(crows), len(rows))
                    self.assertEqual(next(r for r in crows if r["event"] == "MAP_READ")["guest_ignition_deg"], "UNKNOWN")
                    self.assertEqual([r["model_tick"] for r in crows], [str(r["model_tick"]) for r in rows])
if __name__ == "__main__":
    unittest.main()
