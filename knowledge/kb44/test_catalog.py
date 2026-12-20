import unittest
from pathlib import Path

if __package__:
    from . import lookup
else:
    import lookup


class CatalogTests(unittest.TestCase):
    def test_kinds(self):
        rows = lookup.CALIBRATIONS
        self.assertEqual(len({r.map_id for r in rows}), 150)
        self.assertEqual(sum(r.record_kind == "structural_descriptor" for r in rows), 99)
        self.assertEqual(sum(r.record_kind == "scalar_not_in_structural_directory" for r in rows), 51)
        self.assertEqual(len(lookup.RAM), 19)

    def test_addresses(self):
        for pc, number in [(0xEF60, 8), (0xF0FC, 27), (0xF20A, 33)]:
            result = lookup.find_calibration(pc)
            self.assertEqual([m.map_id for m in result], [number])
            self.assertIn(result[0], lookup.find_calibration(result[0].body_cpu))
            self.assertIn("UNVERIFIED", result[0].semantic_status)
        self.assertEqual(lookup.find_calibration(0), [])

    def test_search(self):
        self.assertTrue(any(r.get("map_id") == 27 for r in lookup.search_kb44("f0fc")))
        self.assertTrue(any(r["table"] == "RamObservation" for r in lookup.search_kb44("00d2")))
        self.assertTrue(any(r["table"] == "evidence" for r in lookup.search_kb44("ADC")))
        self.assertEqual(list(lookup.search_kb44("xyz_no_such_item_123")), [])

    def test_wrong_database(self):
        with self.assertRaises(ValueError):
            lookup.trace_at_pc(Path(__file__), 0x1000)


if __name__ == "__main__":
    unittest.main()
