import unittest
from fractions import Fraction
from pathlib import Path
import os

from pit import Clock, Expirations, PICR, PITR, Pit
from observe import HASHES, inspect

BASE = 0xFFFA00


class PitTests(unittest.TestCase):
    def test_reset_modes_and_explicit_window(self):
        pll = Pit(Clock(True, 4_000_000), BASE)
        direct = Pit(Clock(False, 16_000_000), 0x7FFA00)
        self.assertEqual(pll.read(BASE + PICR), 0xF)
        self.assertEqual(pll.read(BASE + PITR), 0)
        self.assertEqual(direct.read(direct.base + PICR), 0xF)
        self.assertEqual(direct.read(direct.base + PITR), 0x100)
        self.assertEqual(pll.advance(10**12, cpu_mask=0).count, 0)
        self.assertEqual(direct.advance(999, cpu_mask=0).count, 0)
        with self.assertRaises(ValueError):
            direct.read(BASE + PICR)

    def test_manual_formula_independent_integer_examples(self):
        # §5.4.6: PLL clock /128 or direct clock, selectable /512, then /4.
        pll = Clock(True, 4_000_000)
        direct = Clock(False, 16_000_000)
        self.assertEqual(pll.period_edges(8), 4096)
        self.assertEqual(pll.period_seconds(8), Fraction(16, 15625))
        self.assertEqual(direct.period_edges(8), 32)
        self.assertEqual(direct.period_seconds(8), Fraction(1, 500000))
        self.assertEqual(direct.period_edges(0x108), 16384)
        self.assertEqual(direct.period_seconds(0x108), Fraction(16, 15625))
        self.assertEqual(pll.period_edges(0x108), 2_097_152)
        self.assertEqual(pll.period_seconds(0x108), Fraction(8192, 15625))
        self.assertIsNone(pll.period_seconds(0))
        self.assertIsNone(direct.period_seconds(0x100))

    def test_exact_first_and_repeated_expirations(self):
        p = Pit(Clock(True, 4_000_000), BASE)
        p.write(BASE+PICR, 0x340)
        p.write(BASE+PITR, 8)
        self.assertEqual(p.advance(4095, cpu_mask=0).count, 0)
        self.assertEqual(p.advance(1, cpu_mask=0), Expirations(1, 4096, 4096, 3, 64, True))
        self.assertEqual(p.advance(8191, cpu_mask=0), Expirations(1, 8192, 8192, 3, 64, True))
        self.assertEqual(p.advance(1, cpu_mask=0), Expirations(1, 12288, 12288, 3, 64, True))
        self.assertEqual(p.remaining, 4096)

    def test_deferred_reload_and_chunk_invariance(self):
        # First modulus 8, changed to 3 mid-count: old count completes at 32.
        p = Pit(Clock(False, 16_000_000), BASE)
        p.write(BASE + PICR, 0x340)
        p.write(BASE + PITR, 8)
        p.advance(7, cpu_mask=2)
        p.write(BASE + PITR, 3)
        self.assertEqual(p.read(BASE+PITR), 3)
        self.assertEqual(p.remaining, 25)
        out = p.advance(61, cpu_mask=2)
        self.assertEqual(out, Expirations(4, 32, 68, 3, 64, True))
        self.assertEqual(p.remaining, 12)
        q = Pit(p.clock, p.base)
        q.write(BASE+PICR, 0x340)
        q.write(BASE+PITR, 8)
        q.advance(7, cpu_mask=2)
        q.write(BASE+PITR, 3)
        hits = [q.advance(1, cpu_mask=2) for _ in range(61)]
        self.assertEqual([e.first_edge for e in hits if e.count], [32, 44, 56, 68])
        self.assertEqual(q.remaining, p.remaining)
        self.assertEqual(q.edge, p.edge)

    def test_disabled_interrupt_runs_counter(self):
        p = Pit(Clock(False, 16_000_000), BASE)
        p.write(BASE+PITR, 1)
        self.assertEqual(p.advance(8, cpu_mask=0), Expirations(2, 4, 8, None, None, None))
        p.write(BASE+PICR, 0x340)
        self.assertEqual(p.advance(4, cpu_mask=3), Expirations(1, 12, 12, 3, 64, False))
        self.assertEqual(p.advance(4, cpu_mask=2), Expirations(1, 16, 16, 3, 64, True))
        p.write(BASE+PICR, 0x740)
        self.assertEqual(p.advance(4, cpu_mask=7), Expirations(1, 20, 20, 7, 64, None))

    def test_prescaled_and_huge_advance(self):
        p = Pit(Clock(False, 16_000_000), BASE)
        p.write(BASE+PICR, 0x340)
        p.write(BASE+PITR, 0x101)
        # Exact source-edge arithmetic, no host floating-point drift.
        n = 10**12
        self.assertEqual(p.advance(n*2048 + 3, cpu_mask=0),
                         Expirations(n, 2048, n*2048, 3, 64, True))
        self.assertEqual(p.remaining, 2045)

    def test_reset_after_config(self):
        p = Pit(Clock(False, 16_000_000), BASE)
        p.write(BASE+PICR, 0x340)
        p.write(BASE+PITR, 8)
        p.advance(100, cpu_mask=0)
        p.reset()
        self.assertEqual(p.picr, 0xF)
        self.assertEqual(p.pitr, 0x100)
        self.assertEqual((p.edge, p.remaining), (0, 0))

    def test_fail_closed_unsupported_state_atomic(self):
        p = Pit(Clock(True, 4_000_000), BASE)
        p.write(BASE+PICR, 0x340)
        p.write(BASE+PITR, 8)
        p.advance(7, cpu_mask=0)
        before = (p.pitr, p.picr, p.edge, p.remaining)
        for target, val, args in (
            (BASE+PITR, 0x108, {}), (BASE+PITR, 0, {}),
            (BASE+PITR, 0x200, {}), (BASE+PICR, 0x800, {}),
            (BASE+PITR, 8, {"width": 1}), (BASE+PICR, 0, {"supervisor_data": False}),
            (BASE+0x04, 0x7F00, {}), (0x7FFA24, 8, {}),
            (BASE+PICR, -1, {}), (BASE+PITR, True, {}),
        ):
            with self.assertRaises(ValueError):
                p.write(target, val, **args)
            self.assertEqual((p.pitr, p.picr, p.edge, p.remaining), before)
        for edges, mask in ((-1, 0), (0, -1), (0, 8), (True, 0), (0, True), (1.5, 0)):
            with self.assertRaises(ValueError):
                p.advance(edges, cpu_mask=mask)
            self.assertEqual((p.pitr, p.picr, p.edge, p.remaining), before)
        for clock_args in ((None, 4_000_000), (True, None), (True, 0), ("PLL", 4_000_000), (True, True)):
            with self.assertRaises(ValueError):
                Clock(*clock_args)
        with self.assertRaises(ValueError):
            Pit(None, BASE)
        with self.assertRaises(ValueError):
            Pit(p.clock, 0x00FA00)

    def test_unqualified_image_not_accepted(self):
        with self.assertRaises(ValueError):
            inspect(bytes(262144), "Q28G")
        with self.assertRaises(ValueError):
            inspect(bytes(262144), "UNKNOWN")

    def test_exact_archive(self):
        root = Path(os.environ["BMS_PIT_STOCK_DIR"])
        for ident in HASHES:
            with self.subTest(ident=ident):
                path = root/f"01119700F000{ident}.bin"
                original = path.read_bytes()
                r = inspect(original, ident)
                self.assertEqual(len(r["static_literals"]), 4)
                self.assertFalse(r["board_clock_verified"])
                self.assertEqual((r["modclk"], r["pll_lock"]), ("UNKNOWN", "UNKNOWN"))
                self.assertEqual((r["cpu"], r["engine"]), ("NOT_RUN", "NOT_RUN"))
                self.assertEqual(r["scenarios"]["PLL_4MHz_REFERENCE"]["period_us"], "1024")
                self.assertEqual(r["scenarios"]["DIRECT_16MHz_REFERENCE"]["period_us"], "2")
                with self.assertRaises(ValueError):
                    inspect(original[:0x341E]+b"\0"+original[0x341F:], ident)
                self.assertEqual(path.read_bytes(), original)


if __name__ == "__main__":
    unittest.main(verbosity=2)
