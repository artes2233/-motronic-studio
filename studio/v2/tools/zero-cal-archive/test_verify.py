"""Negative and positive fixture tests: artificial bytes, no firmware or transport."""
import copy
import unittest
from verify import JOBS, PERIOD, verify_rows, pinned_archive


def two_fixture_rows():
    opened = 1000
    rows, wire = [], []
    for i, job in enumerate(JOBS):
        due = opened + (i + 1) * PERIOD
        wire += [(2*i, due+21, 10), (2*i+1, due+22, 20)]
        rows.append({
            "index": i, "sequence": 2 + 2*i, "job": job, "phase": "FRESH", "epoch": 1,
            "slot_due_model_tick": due, "slot_native_tick": due+1, "rx_end_tick": due+22,
            "wire_indices": [2*i, 2*i+1], "native_frame_hex": "0a14",
        })
    return rows, opened, opened+3*PERIOD, 2, wire


class ArchiveContract(unittest.TestCase):
    def test_complete_synthetic_fixture(self):
        self.assertEqual(verify_rows(*two_fixture_rows()), [1, 1])

    def test_missing_partial_stale_wrong_slot_or_repeat(self):
        variants = (
            ("epoch", 2), ("phase", "ARCHIVE"), ("sequence", 2),
            ("rx_end_tick", 99), ("slot_native_tick", 123),
            ("wire_indices", [0, 1]), ("wire_indices", [2, 4]),
            ("native_frame_hex", "0a"), ("job", "NOT_NAMED_PROFILE"),
        )
        fixture = two_fixture_rows()
        for key, val in variants:
            with self.subTest(key=key, val=val):
                rows, *args = copy.deepcopy(fixture)
                rows[1][key] = val
                with self.assertRaises(ValueError):
                    verify_rows(rows, *args)
        with self.assertRaisesRegex(ValueError, "COMPLETE_NAMED_REPLY_COUNT"):
            verify_rows(fixture[0][:1], *fixture[1:])

    def test_response_after_off_cannot_count(self):
        rows, opened, _, count, wire = two_fixture_rows()
        with self.assertRaisesRegex(ValueError, "FRESH_RESPONSE_INSIDE_SLOT_AND_CLOSE"):
            verify_rows(rows, opened, rows[-1]["rx_end_tick"], count, wire)

    def test_unknown_or_modified_source_does_not_open(self):
        for data in (b"", b"PK", b"not an exact archive", b" " * (2**20+1)):
            with self.assertRaisesRegex(ValueError, "ZERO_CAL_EXACT_ARCHIVE_HASH"):
                pinned_archive(data)


if __name__ == "__main__":
    unittest.main()
