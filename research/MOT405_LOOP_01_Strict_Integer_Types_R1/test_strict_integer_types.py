"""Defensive type-level checks and one exact valid-container compatibility gate."""
import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import adapter

FIELDS = ("seq", "t_start_ns", "t_end_ns", "step_ns")
INTS = (1, 0, adapter.STEP_NS, adapter.STEP_NS)
CONTAINER = Path(__file__).with_name("M50_SYNTHETIC.m405plant.json")
CONTAINER_SHA = "e8f34744790ec4a76bbc57c48d118f7bed721e49b64c02204aeb045667347818"


class StrictIntegerTypes(unittest.TestCase):
    def test_exact_integer_values(self):
        for key, value in zip(FIELDS, INTS):
            with self.subTest(field=key):
                adapter._require_exact_int({key: value}, key)

    def test_boolean_and_integral_float_are_not_integers(self):
        for key, value in zip(FIELDS, INTS):
            for case, other in (("boolean", bool(value)), ("integral-float", float(value))):
                with self.subTest(field=key, case=case):
                    with self.assertRaisesRegex(ValueError, "^INTEGER_TYPE:" + key + "$"):
                        adapter._require_exact_int({key: other}, key)

    def test_text_null_and_absent_values_are_not_integers(self):
        for key, value in zip(FIELDS, INTS):
            for case, scalar in (("string", {key: str(value)}), ("null", {key: None}), ("absent", {})):
                with self.subTest(field=key, case=case):
                    with self.assertRaisesRegex(ValueError, "^INTEGER_TYPE:" + key + "$"):
                        adapter._require_exact_int(scalar, key)

    def test_reader_requires_record_shape(self):
        with self.assertRaisesRegex(ValueError, "^PROJECTION$"):
            adapter._require_record_ints([], 1)
        with self.assertRaisesRegex(ValueError, "^PROJECTION$"):
            adapter._require_record_ints([None], 1)

    def test_public_validator_checks_manifest_and_all_projected_records(self):
        raw = CONTAINER.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), CONTAINER_SHA)
        document = json.loads(raw)
        with patch.object(adapter, "_require_record_ints", wraps=adapter._require_record_ints) as records:
            with patch.object(adapter, "_require_exact_int", wraps=adapter._require_exact_int) as ints:
                self.assertIs(adapter.validate(document), True)
        self.assertEqual([c.args[1] for c in records.call_args_list], [2000, 1500])
        self.assertEqual(ints.call_args_list[0].args[1], "step_ns")
        self.assertEqual(ints.call_count, 1 + 3 * 3500)
        emitted = json.dumps(document, ensure_ascii=False, separators=(",", ":")) + "\n"
        self.assertEqual(emitted.encode("utf-8"), raw)


if __name__ == "__main__":
    unittest.main(verbosity=2)
