"""Run with python tools/calibration_audit/test_audit.py."""
import json
import unittest

import audit


def blank():
    return [[0.] * len(audit.METRICS) for _ in range(10)]


class AuditTest(unittest.TestCase):
    def setUp(self):
        self.maps = json.loads(audit.MAPS.read_text(encoding="utf-8"))
        self.entries = audit.catalogue(self.maps)

    def test_stock_and_locks(self):
        audit.fingerprint()
        self.assertEqual(len(self.entries), 383)
        self.assertEqual(sum(m["step"] == 0 for m in self.entries.values()), 26)  # 6AD4 and 6AD5 are known since the RAM table: the limits of the tank vapour correction
        for i in (2, 300, 407, 435, 500, 501, 502):
            self.assertEqual(self.entries[i]["step"], 0)
        self.assertEqual(self.entries[100]["size"], 512)
        self.assertEqual(self.entries[27]["step"], 2)
        self.assertEqual(len(audit.plan(self.entries).splitlines()), 383)

    def test_overlap(self):
        self.maps[1]["addr"] = self.maps[0]["addr"]
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            audit.catalogue(self.maps)

    def test_stale_fuel(self):
        a, b = blank(), blank()
        b[4][1] = 500
        self.assertEqual(audit.compare(a, b, 1), ("NO_CHANGE", {}))
        a[4][0] = b[4][0] = 1
        status, peaks = audit.compare(a, b, 1)
        self.assertEqual(status, "EFFECT_ECU")
        self.assertEqual(peaks["fuel_raw"]["delta"], 500)

    def test_read_must_precede_effect(self):
        a, b = blank(), blank()
        b[4][3] = 1.5
        for slot in (0, 6, 11):
            self.assertEqual(audit.compare(a, b, slot)[0], "INVALID")

    def test_model_is_separate(self):
        a, b = blank(), blank()
        b[3][8], b[4][8] = 5., -10.
        result, peaks = audit.compare(a, b, 3)
        self.assertEqual(result, "MODEL_ONLY")
        self.assertEqual(peaks["rpm"]["delta"], -10.)
        self.assertEqual(peaks["rpm"]["slot"], 5)

    def test_truncated_trace(self):
        row = "A" + " 0" * len(audit.METRICS) + "\n"
        with self.assertRaisesRegex(ValueError, "Missing A2"):
            audit.parse("W key 0 0 0\n" + row * 10, "smoke", self.entries)

    def test_missing_b(self):
        row = "A" + " 0" * len(audit.METRICS) + "\n"
        trace = "W key 0 0 0\n" + row*10 + "OK\nW start 10 0 0\n" + row*10
        with self.assertRaisesRegex(ValueError, "missing B"):
            audit.parse(trace + "H 1 1 2 1234 61197 0 0 0\n", "smoke", self.entries)

    def test_no_read_does_not_mean_no_effect(self):
        self.assertEqual(audit.summarize(self.entries)["statuses"], {"NO_READ": 383})


if __name__ == "__main__":
    unittest.main()
