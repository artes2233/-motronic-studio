import hashlib
import json
import re
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional

SCHEMA_VERSION = "motronic_studio_log.v2"
EXPECTED_AUDIT_SHA256 = "757921bb944982d4ef573c5ea5ee14907fe2ea6c4714ae539ec42073d8713df4"
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

ALLOWED_NATIVE_KINDS = {"Z", "A", "S", "B", "C", "w", "r", "R"}
NATIVE_TO_STAGE = {
    "Z": "OBSERVER_MARKER",
    "A": "INPUT_SET",
    "S": "ADC_SAMPLE",
    "B": "ADC_BUSY",
    "C": "ADC_COMPLETE",
    "R": "ADC_REG_READ",
    "w": "RAM_PUBLISH",
    "r": "CONSUMER_READ",
}
CANONICAL_ADDR = {"457c": "457C", "8c": "R8C"}

EXPECTED_ROLE_SPEC = {
    "apply": ("A", "dae1", "0"),
    "sample": ("S", "da4e", "8"),
    "complete": ("C", "dab8", "2"),
    "result_read": ("R", "dabb", "3"),
    "lut_write": ("w", "e0ae", "457c"),
    "effective_write": ("w", "e0c1", "8c"),
    "lut_read": ("r", "c35e", "457c"),
    "effective_read": ("r", "e271", "8c"),
}

REQUIRED_ARCHIVES = (
    "Motronic_P02_MVP_ADC03_NativeObserver.zip",
    "Motronic_MVP_CPU02B_Native_Operand_Witness.zip",
    "Motronic_MVP_ALG02B_4490_Witness.zip",
)


class AdapterValidationError(ValueError):
    pass


def _validate_sha256_hex(val: Any, label: str) -> str:
    if not isinstance(val, str) or not SHA256_RE.match(val):
        raise AdapterValidationError(f"INVALID_SHA256:{label}")
    return val


def _infer_byte_width(addr: str, val: int) -> Dict[str, Any]:
    if addr in ("457C", "R8C"):
        return {
            "byte_width": 1 if val <= 255 else None,
            "word_proven": False,
            "width_note": "single_witness_only" if val <= 255 else "unproven_width_gt_255",
        }
    return {
        "byte_width": 1 if val <= 255 else None,
        "word_proven": False,
        "width_note": "unproven_excerpt_scalar",
    }


def _resolve_stream_pins(
    stream_name: str,
    per_stream_manifests: Optional[Dict[str, Dict[str, Any]]],
) -> Dict[str, Any]:
    if per_stream_manifests is None or stream_name not in per_stream_manifests:
        return {
            "rom_sha256": None,
            "scenario_sha256": None,
            "mask_sha256": None,
            "metadata_status": "INCOMPLETE_METADATA",
        }
    pin = per_stream_manifests[stream_name]
    if not isinstance(pin, dict) or pin.get("verified") is not True:
        raise AdapterValidationError(f"UNVERIFIED_STREAM_MANIFEST:{stream_name}")
    return {
        "rom_sha256": _validate_sha256_hex(pin.get("rom_sha256"), f"{stream_name}.rom_sha256"),
        "scenario_sha256": _validate_sha256_hex(pin.get("scenario_sha256"), f"{stream_name}.scenario_sha256"),
        "mask_sha256": _validate_sha256_hex(pin.get("mask_sha256"), f"{stream_name}.mask_sha256"),
        "metadata_status": "COMPLETE",
    }


def adapt_mvp03_audit(
    audit_data: Dict[str, Any],
    per_stream_manifests: Optional[Dict[str, Dict[str, Any]]] = None,
    claim_full_stream: bool = False,
    input_audit_sha256: Optional[str] = None,
) -> Dict[str, Any]:
    if claim_full_stream:
        raise AdapterValidationError("REJECT_EXCERPT_AS_FULL_STREAM:audit_receipts_are_always_excerpt")

    if input_audit_sha256 is not None:
        _validate_sha256_hex(input_audit_sha256, "input_audit_sha256")
        if input_audit_sha256 != EXPECTED_AUDIT_SHA256:
            raise AdapterValidationError("AUDIT_SHA256_MISMATCH")

    archives = audit_data.get("archives")
    if not isinstance(archives, dict) or not archives:
        raise AdapterValidationError("MISSING_ARCHIVES_MANIFEST")
    for req_name in REQUIRED_ARCHIVES:
        entry = archives.get(req_name)
        if not isinstance(entry, dict):
            raise AdapterValidationError(f"MISSING_REQUIRED_ARCHIVE:{req_name}")
        _validate_sha256_hex(entry.get("sha256"), f"archives.{req_name}.sha256")
        if entry.get("crc") != "PASS":
            raise AdapterValidationError(f"ARCHIVE_CRC_NOT_PASS:{req_name}")

    adc_block = audit_data.get("adc", {})
    cw_block = audit_data.get("cross_witness", {})
    declared_total = adc_block.get("event_count")
    receipts = adc_block.get("receipts", [])
    if not isinstance(receipts, list) or not receipts:
        raise AdapterValidationError("MISSING_ADC_RECEIPTS")

    flat_receipt_events = []
    for grp_idx, grp in enumerate(receipts):
        if not isinstance(grp, dict) or set(grp.keys()) != set(EXPECTED_ROLE_SPEC.keys()):
            raise AdapterValidationError(f"INVALID_RECEIPT_ROLES:group_{grp_idx}")
        for role, ev in grp.items():
            exp_kind, exp_pc, exp_addr = EXPECTED_ROLE_SPEC[role]
            nkind = ev.get("kind")
            pc = str(ev.get("pc", "")).lower()
            addr = str(ev.get("address_hex", "")).lower()
            if nkind not in ALLOWED_NATIVE_KINDS or nkind != exp_kind:
                raise AdapterValidationError(f"ROLE_KIND_MISMATCH:{role}:{nkind}!={exp_kind}")
            if pc != exp_pc:
                raise AdapterValidationError(f"ROLE_PC_MISMATCH:{role}:{pc}!={exp_pc}")
            if addr != exp_addr:
                raise AdapterValidationError(f"ROLE_ADDR_MISMATCH:{role}:{addr}!={exp_addr}")
            flat_receipt_events.append((grp_idx, role, ev))

    adc_archive = "Motronic_P02_MVP_ADC03_NativeObserver.zip"
    adc_archive_sha = archives[adc_archive]["sha256"]
    adc_pins = _resolve_stream_pins("adc03_excerpt", per_stream_manifests)

    sorted_receipts = sorted(flat_receipt_events, key=lambda x: int(x[2]["seq"]))
    adc_records: List[Dict[str, Any]] = []
    prev_seq: Optional[int] = None
    prev_cycle: int = -1

    for jseq, (grp_idx, role, ev) in enumerate(sorted_receipts, start=1):
        nkind = ev["kind"]
        sseq = int(ev["seq"])
        cyc = int(ev["cycle"])
        val = int(ev["value"])
        if prev_seq is not None and sseq <= prev_seq:
            raise AdapterValidationError(f"NON_MONOTONIC_SOURCE_SEQ:{sseq}")
        if cyc < prev_cycle:
            raise AdapterValidationError(f"NON_MONOTONIC_CYCLE:{cyc}")

        raw_addr = str(ev["address_hex"])
        canon_addr = CANONICAL_ADDR.get(raw_addr.lower(), raw_addr.upper())
        width_info = _infer_byte_width(canon_addr, val)

        adc_records.append(
            {
                "schema_version": SCHEMA_VERSION,
                "stream_type": "ADC03_EXCERPT",
                "is_full_stream": False,
                "declared_full_event_count": declared_total,
                "input_audit_sha256": input_audit_sha256,
                "observer_id": "ADC03",
                "source_archive": adc_archive,
                "source_archive_sha256": adc_archive_sha,
                "run_label": "adc03_excerpt",
                **adc_pins,
                "journal_seq": jseq,
                "source_seq": sseq,
                "cycles": cyc,
                "kind": NATIVE_TO_STAGE[nkind],
                "native_kind": nkind,
                "receipt_group": grp_idx,
                "receipt_role": role,
                "pc_hex": str(ev["pc"]).upper(),
                "raw_address_hex": raw_addr,
                "addr_hex": canon_addr,
                "value_raw": val,
                "aux_raw": str(ev.get("aux", "")),
                **width_info,
                "parent_seq": None,
                "causal_basis": "UNKNOWN",
            }
        )
        prev_seq = sseq
        prev_cycle = cyc

    cw_streams: Dict[str, List[Dict[str, Any]]] = {"base": [], "aba": []}
    cw_archives = [
        "Motronic_MVP_CPU02B_Native_Operand_Witness.zip",
        "Motronic_MVP_ALG02B_4490_Witness.zip",
    ]
    cw_archive_shas = {name: archives[name]["sha256"] for name in cw_archives}
    prev_tick_by_run: Dict[str, int] = {}

    for idx, row in enumerate(cw_block.get("rows", []), start=1):
        run_name = row.get("run")
        if run_name not in cw_streams:
            raise AdapterValidationError(f"UNKNOWN_CROSS_WITNESS_RUN:{run_name}")
        read_tick = int(row["read_tick"])
        mult_tick = int(row["mult_tick"])
        store_tick = int(row["store_tick"])
        ack_tick = int(row["ack_tick"])
        if not (read_tick <= mult_tick <= store_tick <= ack_tick):
            raise AdapterValidationError(f"INVALID_TICK_ORDER:row_{idx}")
        if run_name in prev_tick_by_run and read_tick < prev_tick_by_run[run_name]:
            raise AdapterValidationError(f"NON_MONOTONIC_CROSS_WITNESS_TICK:{run_name}")
        prev_tick_by_run[run_name] = read_tick

        r42_after = int(row["r42_after"])
        coeff = int(row["coefficient_44e2"])
        w44d8 = int(row["word_44d8"])
        expected_44d8 = (r42_after * coeff) >> 15
        if w44d8 != expected_44d8:
            raise AdapterValidationError(f"CROSS_WITNESS_ARITHMETIC_MISMATCH:{w44d8}!={expected_44d8}")

        frame_hex = str(row["frame_hex"]).lower()
        expected_le_tail = w44d8.to_bytes(2, "little").hex()
        if not frame_hex.endswith(expected_le_tail):
            raise AdapterValidationError(f"FRAME_HEX_MISMATCH:{frame_hex}!~{expected_le_tail}")

        stream_key = f"cross_witness_{run_name}"
        pins = _resolve_stream_pins(stream_key, per_stream_manifests)

        cw_streams[run_name].append(
            {
                "schema_version": SCHEMA_VERSION,
                "stream_type": "CROSS_WITNESS_EVIDENCE",
                "input_audit_sha256": input_audit_sha256,
                "observer_id": "CPU02B+ALG02B",
                "source_archives": cw_archives,
                "source_archive_sha256s": cw_archive_shas,
                "run_label": stream_key,
                **pins,
                "run": run_name,
                "journal_seq": len(cw_streams[run_name]) + 1,
                "source_seq": idx,
                "read_tick": read_tick,
                "mult_tick": mult_tick,
                "store_tick": store_tick,
                "ack_tick": ack_tick,
                "read_pc": str(row["read_pc"]).upper(),
                "branch_pc": str(row["branch_pc"]).upper(),
                "branch_next": str(row["branch_next"]).upper(),
                "store_pc": str(row["store_pc"]).upper(),
                "state_4490": int(row["state_4490"]),
                "r42_before": int(row["r42_before"]),
                "r42_after": r42_after,
                "coefficient_44e2": coeff,
                "word_44d8": w44d8,
                "word_44d8_byte_width": 2,
                "frame_hex": frame_hex,
                "causal_basis": "OBSERVED_WITNESS_AGGREGATE",
            }
        )

    return {
        "adc03_excerpt": adc_records,
        "cross_witness_base": cw_streams["base"],
        "cross_witness_aba": cw_streams["aba"],
        "summary": {
            "input_audit_sha256": input_audit_sha256,
            "adc03_excerpt_count": len(adc_records),
            "adc03_declared_full_count": declared_total,
            "cross_witness_base_count": len(cw_streams["base"]),
            "cross_witness_aba_count": len(cw_streams["aba"]),
            "metadata_status_by_stream": {
                "adc03_excerpt": adc_pins["metadata_status"],
                "cross_witness_base": cw_streams["base"][0]["metadata_status"] if cw_streams["base"] else "EMPTY",
                "cross_witness_aba": cw_streams["aba"][0]["metadata_status"] if cw_streams["aba"] else "EMPTY",
            },
        },
    }


def adapt_mvp03_audit_file(
    audit_path: Path,
    per_stream_manifests: Optional[Dict[str, Dict[str, Any]]] = None,
    claim_full_stream: bool = False,
) -> Dict[str, Any]:
    raw = audit_path.read_bytes()
    actual_sha = hashlib.sha256(raw).hexdigest()
    return adapt_mvp03_audit(
        json.loads(raw.decode("utf-8")),
        per_stream_manifests=per_stream_manifests,
        claim_full_stream=claim_full_stream,
        input_audit_sha256=actual_sha,
    )


def validate_no_mixed_runs_in_stream(records: List[Dict[str, Any]]) -> None:
    if not records:
        return
    if len({r.get("run_label") for r in records}) > 1 or len({r.get("observer_id") for r in records}) > 1:
        raise AdapterValidationError("REJECT_MIXED_RUN_OR_OBSERVER")


if __name__ == "__main__":
    audit_path = Path("MVP03_Independent_Archive_Audit.json")
    audit_bytes = audit_path.read_bytes()
    audit_sha = hashlib.sha256(audit_bytes).hexdigest()
    audit_json = json.loads(audit_bytes.decode("utf-8"))
    res = adapt_mvp03_audit(audit_json, input_audit_sha256=audit_sha)
    print("SUMMARY:", json.dumps(res["summary"], ensure_ascii=False))

    class TestMvp03AdapterV2(unittest.TestCase):
        def test_real_audit_passes_and_word_proven_never_from_gt255(self):
            out = adapt_mvp03_audit_file(audit_path)
            self.assertEqual(out["summary"]["input_audit_sha256"], EXPECTED_AUDIT_SHA256)
            self.assertEqual(out["summary"]["adc03_excerpt_count"], 16)
            self.assertEqual(out["summary"]["cross_witness_base_count"], 13)
            self.assertEqual(out["summary"]["cross_witness_aba_count"], 13)
            self.assertTrue(all(r["word_proven"] is False for r in out["adc03_excerpt"]))

        def test_mut1_apply_kind_A_to_r_rejected(self):
            mut = json.loads(json.dumps(audit_json))
            mut["adc"]["receipts"][0]["apply"]["kind"] = "r"
            with self.assertRaisesRegex(AdapterValidationError, "ROLE_KIND_MISMATCH"):
                adapt_mvp03_audit(mut)

        def test_mut2_event_count_16_with_claim_full_stream_rejected(self):
            mut = json.loads(json.dumps(audit_json))
            mut["adc"]["event_count"] = 16
            with self.assertRaisesRegex(AdapterValidationError, "REJECT_EXCERPT_AS_FULL_STREAM"):
                adapt_mvp03_audit(mut, claim_full_stream=True)

        def test_mut3_word_44d8_plus_1_rejected(self):
            mut = json.loads(json.dumps(audit_json))
            mut["cross_witness"]["rows"][0]["word_44d8"] += 1
            with self.assertRaisesRegex(AdapterValidationError, "CROSS_WITNESS_ARITHMETIC_MISMATCH"):
                adapt_mvp03_audit(mut)

        def test_mut3b_tick_order_violation_rejected(self):
            mut = json.loads(json.dumps(audit_json))
            mut["cross_witness"]["rows"][0]["mult_tick"] = mut["cross_witness"]["rows"][0]["read_tick"] - 1
            with self.assertRaisesRegex(AdapterValidationError, "INVALID_TICK_ORDER"):
                adapt_mvp03_audit(mut)

        def test_mut4_empty_archives_rejected(self):
            mut = json.loads(json.dumps(audit_json))
            mut["archives"] = {}
            with self.assertRaisesRegex(AdapterValidationError, "MISSING_ARCHIVES_MANIFEST"):
                adapt_mvp03_audit(mut)

        def test_mut5_fake_manifest_rejected_and_per_stream_isolation(self):
            fake_manifest = {
                "adc03_excerpt": {"verified": True, "rom_sha256": "fake", "scenario_sha256": "one", "mask_sha256": "fake"}
            }
            with self.assertRaisesRegex(AdapterValidationError, "INVALID_SHA256"):
                adapt_mvp03_audit(audit_json, per_stream_manifests=fake_manifest)

            one_stream_pin = {
                "adc03_excerpt": {
                    "verified": True,
                    "rom_sha256": "57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822",
                    "scenario_sha256": "500f7b7acfc50fabc7f4dc3598d88916b7b283607549f53f3689fd10f55dff30",
                    "mask_sha256": "5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8",
                }
            }
            out = adapt_mvp03_audit(audit_json, per_stream_manifests=one_stream_pin)
            self.assertEqual(out["summary"]["metadata_status_by_stream"]["adc03_excerpt"], "COMPLETE")
            self.assertEqual(out["summary"]["metadata_status_by_stream"]["cross_witness_base"], "INCOMPLETE_METADATA")
            self.assertIsNone(out["cross_witness_base"][0]["rom_sha256"])

        def test_mix_base_and_aba_rejected(self):
            out = adapt_mvp03_audit(audit_json)
            with self.assertRaisesRegex(AdapterValidationError, "REJECT_MIXED_RUN_OR_OBSERVER"):
                validate_no_mixed_runs_in_stream([out["cross_witness_base"][0], out["cross_witness_aba"][0]])

    unittest.main(verbosity=2)
