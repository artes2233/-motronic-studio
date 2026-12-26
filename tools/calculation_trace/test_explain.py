"""Unit tests and optional end-to-end replay from an exported directory."""
import json
from pathlib import Path
import sys
import unittest

from explain import Decoder, Event, angle, verify

OUTPUT = Path(sys.argv.pop()) if len(sys.argv) == 2 and not sys.argv[1].startswith("-") else None


class TraceTests(unittest.TestCase):
    def test_stock(self):
        verify()
        self.assertEqual(angle(90), "10,5°")

    def test_header_not_neighbour(self):
        d = Decoder()
        name, note, gap = d.table(Event(1, 0, [0xf0fc, 0xf1da, 0xf1e2]), 0)
        self.assertIn("№27", name)
        self.assertIn("за границей тела F1E2", note)
        self.assertFalse(gap)
        self.assertTrue(d.table(Event(1, 0, [0xf0fc, 0xf1e2]), 0)[2])

    def test_bad_target(self):
        d = Decoder()
        d.target_step("ZERO", Event(1, 0xa283, [104, 0xea48]))
        with self.assertRaisesRegex(ValueError, "Target mismatch"):
            d.target_step("TARGET", Event(2, 0xa386, [95]))

    def test_bad_frame(self):
        d = Decoder()
        d.ev["FUEL"] = Event(1, 0xe4d5, [4717])
        with self.assertRaisesRegex(ValueError, "Frame differs"):
            d.fuel_end(Event(2, 0xe627, [113, 10, 2, 110, 18, 4717, 1]))

    def test_truncated(self):
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            Decoder().decode("1 123 SLOT 1 0 0 0 820 0 0", "warm")

    def test_reorder(self):
        with self.assertRaisesRegex(ValueError, "Time reversal"):
            Decoder().decode("5 1 AF 90\n2 1 AF 91\nDONE", "warm")

    @unittest.skipUnless(OUTPUT, "pass the exported directory for replay")
    def test_replay(self):
        doc = json.loads((OUTPUT/"trace.json").read_text(encoding="utf-8"))
        for mode in ("warm","cold"):
            raw = (OUTPUT/f"{mode}.trace").read_text(encoding="ascii")
            slots = Decoder().decode(raw, mode)
            self.assertEqual(slots, doc["sessions"][mode])
            self.assertFalse(slots[0]["spark"] or slots[0]["fuel"])
            frames = [e for s in slots for e in s["fuel"]]
            self.assertTrue(any(e["cut"] and e["raw"] and not e["delivered"] for e in frames))
            for f in frames:
                self.assertEqual(f["delivered"], 0 if f["cut"] else f["raw"]*(4 if f["start"] else 1))
            self.assertTrue(any("№487" in r[0] for s in slots for e in s["spark"] for r in e["rows"]))


if __name__ == "__main__":
    unittest.main()
