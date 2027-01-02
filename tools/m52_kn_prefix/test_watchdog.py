import hashlib
import json
import os
from pathlib import Path
import unittest

from prefix import INPUTS, report, candidate_prefix
from watchdog import DocumentedPart, Event, Watchdog
from watchdog_evidence import observe


def pair(device, second):
    assert device.write(0x0A, 0x1E).outcome == "WAIT_SECOND"
    return device.write(0x0A, second)


class DocumentedWatchdogTests(unittest.TestCase):
    def test_initial_state_is_explicit_not_inferred_from_kn(self):
        for part in DocumentedPart:
            with self.subTest(part=part):
                w = Watchdog(part, wde=False)
                self.assertEqual(w.advance(65_535), Event("COUNTING", 65_536, 1))
                self.assertEqual(w.advance(1), Event("MODEL_WATCHDOG_EXPIRY", 65_536, 0))
                w.reset(wde=True)
                self.assertEqual(w.advance(10**12), Event("INACTIVE", None, None))
                self.assertEqual(pair(w, 0xE1), Event("DOCUMENTED_MODEL_RELOAD", 65_536, 65_536))

    def test_classic_a1_rejected_without_resetting_the_deadline(self):
        w = Watchdog(DocumentedPart.KX_JX_CA, wde=False)
        w.advance(42)
        self.assertEqual(pair(w, 0xA1), Event("NO_VALID_PAIR", 65_536, 65_494))
        self.assertEqual(w.advance(65_494), Event("MODEL_WATCHDOG_EXPIRY", 65_536, 0))
        self.assertEqual(w.write(0x0A, 0x1E).outcome, "RESET_LATCHED")

    def test_mh_documented_periods_and_expiration(self):
        for second, duration in ((0xE1, 65_536), (0xA1, 131_072),
                                 (0x61, 262_144), (0x21, 524_288)):
            with self.subTest(second=second):
                w = Watchdog(DocumentedPart.MH, wde=False)
                w.advance(123)
                self.assertEqual(pair(w, second), Event("DOCUMENTED_MODEL_RELOAD", duration, duration))
                self.assertEqual(w.advance(duration-1), Event("COUNTING", duration, 1))
                self.assertEqual(w.advance(1), Event("MODEL_WATCHDOG_EXPIRY", duration, 0))
                self.assertEqual(w.advance(10).outcome, "RESET_LATCHED")

    def test_interrupted_or_invalid_pair_never_clears_watchdog(self):
        for part in DocumentedPart:
            w = Watchdog(part, wde=False)
            w.advance(100)
            w.write(0x0A, 0x1E)
            w.sequence_interrupted()
            self.assertEqual(w.write(0x0A, 0xE1), Event("NO_VALID_PAIR", 65_536, 65_436))
            self.assertEqual(pair(w, 0), Event("NO_VALID_PAIR", 65_536, 65_436))
            self.assertEqual(w.advance(65_436).outcome, "MODEL_WATCHDOG_EXPIRY")
            w.reset(wde=True)
            self.assertEqual(pair(w, 0), Event("NO_VALID_PAIR", None, None))
            self.assertEqual(w.advance(1).outcome, "INACTIVE")

    def test_reload_changes_mh_period_and_reset_clears_pair(self):
        w = Watchdog(DocumentedPart.MH, wde=False)
        pair(w, 0xA1)
        w.advance(1234)
        self.assertEqual(pair(w, 0x61), Event("DOCUMENTED_MODEL_RELOAD", 262_144, 262_144))
        w.write(0x0A, 0x1E)
        w.reset(wde=False)
        self.assertEqual(w.write(0x0A, 0xA1), Event("NO_VALID_PAIR", 65_536, 65_536))

    def test_fail_closed_no_kn_or_implicit_time_and_address(self):
        for part in ("KN", "87C196KN", None, "MH"):
            with self.assertRaises(ValueError):
                Watchdog(part, wde=False)
        for wde in (None, 0, 1, "0"):
            with self.assertRaises(ValueError):
                Watchdog(DocumentedPart.MH, wde=wde)
        w = Watchdog(DocumentedPart.MH, wde=False)
        before = (w.period, w.remaining, w.await_second, w.expired)
        for address, value in ((0x14, 0x1E), (0x0A, -1), (0x0A, 256), (0x0A, True), (10.0, 0x1E)):
            with self.assertRaises(ValueError):
                w.write(address, value)
            self.assertEqual((w.period, w.remaining, w.await_second, w.expired), before)
        for time in (None, -1, True, 1.5):
            with self.assertRaises(ValueError):
                w.advance(time)
            self.assertEqual((w.period, w.remaining, w.await_second, w.expired), before)

    def test_real_archives_exact_gate_static_evidence_and_unchanged_prefix(self):
        source = Path(os.environ["M44_SOURCE_DIR"])
        profiles = json.loads(Path(os.environ["M44_PROFILES"]).read_text())
        for filename, digest in INPUTS.items():
            with self.subTest(filename=filename):
                path = source / filename
                data = path.read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), digest)
                before = candidate_prefix(data)
                r = report(filename, data, profiles)
                self.assertEqual(r["candidate"], before)
                self.assertEqual(r["kn_status"], "BLOCKED_EXACT_KN_RESET_AND_BOARD_MAP")
                e = r["watchdog_evidence"]
                self.assertEqual(e["adjacent_ldb_immediate_pairs"],
                                 {"E1":0, "A1":45 if filename.startswith("1430342") else 30, "61":0, "21":0})
                self.assertEqual(e["nominal_window_non_ff"], 7896 if filename.startswith("1430342") else 0)
                self.assertFalse(e["internal_otp_verified"])
                self.assertEqual((e["kn_watchdog_semantics"], e["native_cpu"], e["engine"]),
                                 ("UNKNOWN", "NOT_RUN", "NOT_RUN"))
                self.assertEqual(e["reset_candidate_pair_present"], filename.startswith("1430342"))
                for scenario in e["conditional_comparators"].values():
                    self.assertEqual(scenario["source"], "DOCUMENTED_OTHER_PART_COMPARISON_NOT_KN")
                    self.assertEqual(scenario["expiry"]["outcome"], "MODEL_WATCHDOG_EXPIRY")
                # A modified image never reaches the additional observer through the existing gate.
                changed = bytearray(data)
                changed[0x4000] ^= 1
                with self.assertRaises(ValueError):
                    report(filename, bytes(changed), profiles)
                with self.assertRaises(ValueError):
                    observe(bytes(changed), r["profile_checks"][0]["profile"])
                self.assertEqual(path.read_bytes(), data)

    def test_unqualified_shape_refused(self):
        for data, profile in ((b"", "m52_23"), (bytes(131072), "m52_23"),
                              (bytes(131072), "m52_668"), (bytearray(131072), "m52_23")):
            with self.assertRaises(ValueError):
                observe(data, profile)


if __name__ == "__main__":
    unittest.main(verbosity=2)
