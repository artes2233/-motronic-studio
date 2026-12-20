"""Every test uses synthetic bytes. No observed or inferred ECU addresses."""

import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256

from calibration_workspace import CalibrationError, Workspace
from synthetic_demo import CATALOG, CATALOG_PIN, ROM, demo_workspace


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode()


def edit(raw, index=None, map_id="demo_matrix"):
    return {"map_id": map_id, "index": [0, 0] if index is None else index, "raw": raw}


def parse_modified_fixture(data):
    # Test-only re-pin to exercise validation below the hash check.
    return Workspace(ROM, data, trusted_catalog_sha256=sha256(data).hexdigest(),
                     allow_synthetic=True)


class CatalogTests(unittest.TestCase):
    def test_synthetic_requires_opt_in(self):
        for opt in (False, 1, "true"):
            with self.assertRaises(CalibrationError):
                Workspace(ROM, CATALOG, trusted_catalog_sha256=CATALOG_PIN, allow_synthetic=opt)

    def test_wrong_or_stale_rom(self):
        for base in (ROM[:-1], ROM[:-1] + b"x", b"", 32):
            with self.assertRaises(CalibrationError):
                Workspace(base, CATALOG, trusted_catalog_sha256=CATALOG_PIN, allow_synthetic=True)

    def test_catalog_pin_covers_exact_bytes(self):
        with self.assertRaisesRegex(CalibrationError, "untrusted"):
            Workspace(ROM, CATALOG + b" ", trusted_catalog_sha256=CATALOG_PIN,
                      allow_synthetic=True)

    def test_bad_or_ambiguous_json(self):
        for data in (b"\xff", b"{", b"null",
                     CATALOG.replace(b'"width": 1', b'"width":2,"width":1', 1)):
            with self.assertRaises(CalibrationError):
                parse_modified_fixture(data)

    def test_non_editable_evidence(self):
        for synthetic, level in ((False, "candidate"), (False, "synthetic"),
                                 (False, "unknown"), (True, "verified"), (True, None)):
            payload = json.loads(CATALOG)
            payload["synthetic"] = synthetic
            payload["maps"][0]["evidence"]["level"] = level
            with self.assertRaisesRegex(CalibrationError, "evidence level"):
                parse_modified_fixture(encode(payload))

    def test_read_only_is_default_and_blocks_stage_preview_restore(self):
        for explicit in (True, False):
            payload = json.loads(CATALOG)
            if explicit:
                payload["read_only"] = True
            else:
                del payload["read_only"]
            w = parse_modified_fixture(encode(payload))
            view = w.snapshot()
            self.assertTrue(view["read_only"])
            self.assertEqual(w.read("demo_matrix", [0, 1]), 5)
            for method in (w.stage, w.preview):
                with self.assertRaisesRegex(CalibrationError, "read-only"):
                    method([edit(11)], token=view["token"])
            with self.assertRaisesRegex(CalibrationError, "read-only"):
                w.restore(w.manifest(token=view["token"]), token=view["token"])
            self.assertEqual(w.snapshot(), view)
        payload["read_only"] = 0
        with self.assertRaisesRegex(CalibrationError, "boolean"):
            parse_modified_fixture(encode(payload))

    def test_overlap_and_ambiguous_ids(self):
        for update in ({"offset": 9}, {"offset": 5}, {"offset": 13},
                       {"id": "demo_matrix"}, {"id": "Demo_MATRIX"}):
            payload = json.loads(CATALOG)
            payload["maps"][1].update(update)
            with self.subTest(update=update), self.assertRaises(CalibrationError):
                parse_modified_fixture(encode(payload))

    def test_bad_map_and_axis_metadata(self):
        for update in ({"shape": [0, 3]}, {"shape": [2, -1]}, {"shape": [True, 3]},
                       {"shape": [2, 3, 2]}, {"shape": [2, 16]}, {"axes": []},
                       {"offset": -1}, {"offset": 27}, {"offset": True}, {"offset": 0.0},
                       {"width": 3}, {"width": True}, {"endian": "native"}, {"signed": 0},
                       {"layout": "auto"}, {"evidence": {"source": "  ", "level": "synthetic"}},
                       {"units": "guessed"}, {"id": ""}):
            payload = json.loads(CATALOG)
            payload["maps"][0].update(update)
            with self.subTest(update=update), self.assertRaises(CalibrationError):
                parse_modified_fixture(encode(payload))
        for update in ({"raw": [1]}, {"raw": [1, 1]}, {"raw": [1, False]}, {"id": "C"}):
            payload = json.loads(CATALOG)
            payload["maps"][0]["axes"][0].update(update)
            with self.subTest(update=update), self.assertRaises(CalibrationError):
                parse_modified_fixture(encode(payload))

    def test_missing_field_and_read_only_structural_catalog(self):
        for name in json.loads(CATALOG)["maps"][0]:
            payload = json.loads(CATALOG)
            del payload["maps"][0][name]
            with self.subTest(name=name), self.assertRaises(CalibrationError):
                parse_modified_fixture(encode(payload))
        with self.assertRaises(CalibrationError):
            parse_modified_fixture(encode({"schema": "motronic405.structural_catalog.v1",
                                           "editable": False, "structural_only": True}))


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.w = demo_workspace()
        self.t = self.w.snapshot()["token"]

    def test_immutable_copy_and_detached_snapshot(self):
        buf = bytearray(ROM)
        w = Workspace(buf, CATALOG, trusted_catalog_sha256=CATALOG_PIN, allow_synthetic=True)
        buf[4] = 92
        snapshot = w.snapshot()
        snapshot["maps"][0]["offset"] = 27
        snapshot["maps"][0]["axes"][0]["raw"].clear()
        self.assertEqual(w.read("demo_matrix", [0, 0]), 4)
        batch = [edit(255)]
        snap = w.stage(batch, token=snapshot["token"])
        batch[0]["index"][0] = 42
        snap["changes"][0]["index"][0] = 99
        self.assertEqual(w.snapshot()["changes"][0]["index"], [0, 0])
        self.assertEqual(w.read("demo_matrix", [0, 0], original=True), 4)
        self.assertEqual(buf[4], 92)

    def test_read_layout_endian_boundaries(self):
        self.assertEqual(self.w.read("demo_matrix", [1, 2]), 9)
        self.assertEqual(self.w.read("demo_curve", [1]), 0x0c0d)
        self.assertEqual(self.w.read("demo_scalar", []), 0x11100f0e)
        self.assertEqual(self.w.read("demo_tail", []), 31)
        preview = self.w.preview([edit(-32768, [1], "demo_curve"),
                                  edit(0x01234567, [], "demo_scalar"),
                                  edit(-128, [], "demo_tail")], token=self.t)
        self.assertEqual([c["new_hex"] for c in preview], ["8000", "67452301", "80"])

    def test_raw_boundaries(self):
        for name, index, lo, hi in (("demo_matrix", [1, 0], 0, 255),
                                    ("demo_curve", [0], -32768, 32767),
                                    ("demo_scalar", [], 0, 4294967295),
                                    ("demo_tail", [], -128, 127)):
            for raw in (lo, hi):
                self.w.preview([edit(raw, index, name)], token=self.t)
            for raw in (lo - 1, hi + 1, True, 1.0, "1", None):
                with self.subTest(name=name, raw=raw), self.assertRaises(CalibrationError):
                    self.w.stage([edit(raw, index, name)], token=self.t)
        self.assertEqual(self.w.snapshot()["changes"], [])

    def test_wrong_indices_and_unknown_maps(self):
        for index in ([-1, 0], [0, 3], [2, 0], [0], [], [True, 0], [1, 0.0], "00"):
            with self.subTest(index=index), self.assertRaises(CalibrationError):
                self.w.preview([edit(7, index)], token=self.t)
        for name in ("demo_MATRIX", "unknown", 1, None, {}):
            with self.assertRaises(CalibrationError):
                self.w.read(name, [0, 0])

    def test_intersection_or_invalid_batch_is_atomic(self):
        original = self.w.snapshot()
        for batch in ([edit(23), edit(24)], [edit(1), edit(1)], [edit(4), edit(1)],
                      [edit(17), edit(256, [0, 1])], [edit(12), {}],
                      [dict(edit(2), offset=4)], [], None):
            with self.assertRaises(CalibrationError):
                self.w.stage(batch, token=self.t)
            self.assertEqual(self.w.snapshot(), original)

    def test_preview_rollback_and_redo(self):
        batch = [edit(22), edit(-300, [0], "demo_curve")]
        diff = self.w.preview(batch, token=self.t)
        self.assertEqual(self.w.read("demo_matrix", [0, 0]), 4)
        first = self.w.stage(batch, token=self.t)
        self.assertEqual(diff, first["changes"])
        self.assertEqual(self.w.read("demo_matrix", [0, 0]), 22)
        second = self.w.stage([edit(4)], token=first["token"])
        self.assertEqual(second["changes"], diff[1:])
        prev = self.w.rollback(token=second["token"])
        self.assertEqual(prev["changes"], diff)
        clean = self.w.rollback(token=prev["token"])
        self.assertEqual(clean["changes"], [])
        with self.assertRaises(CalibrationError):
            self.w.rollback(token=clean["token"])
        again = self.w.redo(token=clean["token"])
        self.assertEqual(again["changes"], diff)
        branch = self.w.stage([edit(5)], token=again["token"])
        self.assertFalse(branch["can_redo"])
        with self.assertRaises(CalibrationError):
            self.w.redo(token=branch["token"])

    def test_no_op_is_not_a_transaction(self):
        before = self.w.snapshot()
        self.assertEqual(self.w.stage([edit(4)], token=self.t), before)
        first = self.w.stage([edit(16)], token=self.t)
        self.assertEqual(self.w.stage([edit(16)], token=first["token"]), first)

    def test_stale_token_even_after_rollback_or_reopen(self):
        start = self.w.stage([edit(8)], token=self.t)
        self.w.rollback(token=start["token"])
        for invalid in (self.t, demo_workspace().snapshot()["token"], None):
            with self.assertRaisesRegex(CalibrationError, "stale"):
                self.w.stage([edit(22)], token=invalid)
            with self.assertRaisesRegex(CalibrationError, "stale"):
                self.w.manifest(token=invalid)

    def test_concurrent_batch_single_winner(self):
        def submit(value):
            try:
                self.w.stage([edit(value)], token=self.t)
                return "accepted"
            except CalibrationError:
                return "rejected"
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(submit, [44, 55]), ["accepted", "rejected"])

    def test_manifest_stable_order_and_replay(self):
        batch = [edit(-2, [0], "demo_curve"), edit(18)]
        final = self.w.stage(batch, token=self.t)
        data = self.w.manifest(token=final["token"])
        self.assertEqual(data, self.w.manifest(token=final["token"]))
        other = demo_workspace()
        token = other.snapshot()["token"]
        for entry in reversed(batch):
            token = other.stage([entry], token=token)["token"]
        self.assertEqual(data, other.manifest(token=token))
        report = json.loads(data)
        self.assertEqual(report["base_sha256"], sha256(ROM).hexdigest())
        self.assertEqual(report["catalog_sha256"], CATALOG_PIN)
        self.assertTrue(report["synthetic"])
        self.assertEqual(report["target"], "host-only")
        self.assertEqual([c["offset"] for c in report["changes"]], [4, 10])
        self.assertEqual(report["changes"][1]["new_hex"], "fffe")
        fresh = demo_workspace()
        restored = fresh.restore(data, token=fresh.snapshot()["token"])
        self.assertEqual(restored["changes"], final["changes"])
        with self.assertRaisesRegex(CalibrationError, "clean"):
            fresh.restore(data, token=restored["token"])
        self.assertEqual(fresh.rollback(token=restored["token"])["changes"], [])

    def test_manifest_rejects_stale_base_or_bad_details(self):
        token = self.w.stage([edit(33)], token=self.t)["token"]
        data = self.w.manifest(token=token)
        self.t = self.w.rollback(token=token)["token"]
        for key, value in (("base_sha256", "0" * 64), ("catalog_sha256", "f" * 64),
                           ("target", "other"), ("synthetic", False), ("schema", "old"),
                           ("changes", None)):
            obj = json.loads(data)
            obj[key] = value
            with self.subTest(key=key), self.assertRaises(CalibrationError):
                self.w.restore(encode(obj), token=self.t)
        for key, value in (("offset", 5), ("old_raw", 7), ("old_hex", "00"),
                           ("new_raw", 258), ("new_hex", "ff"), ("index", [-1, 0])):
            obj = json.loads(data)
            obj["changes"][0][key] = value
            with self.subTest(key=key), self.assertRaises(CalibrationError):
                self.w.restore(encode(obj), token=self.t)
        self.assertEqual(self.w.snapshot()["changes"], [])


if __name__ == "__main__":
    unittest.main()
