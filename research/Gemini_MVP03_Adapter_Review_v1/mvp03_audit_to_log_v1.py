import json
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional

SCHEMA_VERSION = "motronic_studio_log.v1"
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


class AdapterValidationError(ValueError):
    pass


def _infer_byte_width(native_kind: str, addr: str, val: int) -> Dict[str, Any]:
    # R8C и 457C считаются 16-битными word только при наличии двух байтовых свидетелей
    # или отдельного доказательства; одиночный receipt в диапазоне <= 255 остаётся width=1.
    if addr in ("457C", "R8C"):
        if val > 255:
            return {
                "byte_width": 2,
                "word_proven": False,
                "width_note": "gt_255_single_event_unproven_pair",
            }
        return {"byte_width": 1, "word_proven": False, "width_note": "single_witness_only"}
    if native_kind in ("A", "S", "C", "R") and val > 255:
        return {"byte_width": 2, "word_proven": True, "width_note": "register_value_gt_255"}
    return {
        "byte_width": 1 if val <= 255 else 2,
        "word_proven": False,
        "width_note": "raw_magnitude_bound",
    }


def adapt_mvp03_audit(
    audit_data: Dict[str, Any],
    manifest: Optional[Dict[str, str]] = None,
    claim_full_stream: bool = False,
) -> Dict[str, Any]:
    manifest = manifest or {}
    archives = audit_data.get("archives", {})
    adc_block = audit_data.get("adc", {})
    cw_block = audit_data.get("cross_witness", {})

    declared_total = adc_block.get("event_count")
    receipts = adc_block.get("receipts", [])
    flat_receipt_events = []
    for grp_idx, grp in enumerate(receipts):
        for role, ev in grp.items():
            flat_receipt_events.append((grp_idx, role, ev))

    if claim_full_stream and len(flat_receipt_events) != declared_total:
        raise AdapterValidationError(
            f"REJECT_EXCERPT_AS_FULL_STREAM: got {len(flat_receipt_events)} excerpt events, declared {declared_total}"
        )

    def _meta(run_label: str) -> Dict[str, Any]:
        rom_sha = manifest.get("rom_sha256")
        scen_sha = manifest.get("scenario_sha256")
        mask_sha = manifest.get("mask_sha256")
        complete = all(isinstance(x, str) and x.strip() for x in (rom_sha, scen_sha, mask_sha))
        return {
            "rom_sha256": rom_sha if rom_sha else None,
            "scenario_sha256": scen_sha if scen_sha else None,
            "mask_sha256": mask_sha if mask_sha else None,
            "metadata_status": "COMPLETE" if complete else "INCOMPLETE_METADATA",
            "run_label": run_label,
        }

    # 1. Срез ADC03 (отдельный наблюдатель и отдельный replay)
    adc_archive = "Motronic_P02_MVP_ADC03_NativeObserver.zip"
    adc_archive_sha = archives.get(adc_archive, {}).get("sha256")
    adc_meta = _meta("adc03_excerpt")

    sorted_receipts = sorted(flat_receipt_events, key=lambda x: int(x[2]["seq"]))
    adc_records: List[Dict[str, Any]] = []
    prev_seq: Optional[int] = None
    prev_cycle: int = -1

    for jseq, (grp_idx, role, ev) in enumerate(sorted_receipts, start=1):
        nkind = ev.get("kind")
        if nkind not in ALLOWED_NATIVE_KINDS:
            raise AdapterValidationError(f"INVALID_NATIVE_KIND:{nkind}")
        sseq = int(ev["seq"])
        cyc = int(ev["cycle"])
        val = int(ev["value"])
        if prev_seq is not None and sseq <= prev_seq:
            raise AdapterValidationError(f"NON_MONOTONIC_SOURCE_SEQ:{sseq}")
        if cyc < prev_cycle:
            raise AdapterValidationError(f"NON_MONOTONIC_CYCLE:{cyc}")

        raw_addr = str(ev["address_hex"])
        canon_addr = CANONICAL_ADDR.get(raw_addr.lower(), raw_addr.upper())
        width_info = _infer_byte_width(nkind, canon_addr, val)

        adc_records.append(
            {
                "schema_version": SCHEMA_VERSION,
                "stream_type": "ADC03_EXCERPT",
                "is_full_stream": False,
                "declared_full_event_count": declared_total,
                "observer_id": "ADC03",
                "source_archive": adc_archive,
                "source_archive_sha256": adc_archive_sha,
                **adc_meta,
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

    # 2. Свидетельства cross_witness (разделены строго по run: base и aba)
    cw_streams: Dict[str, List[Dict[str, Any]]] = {"base": [], "aba": []}
    cw_archives = [
        "Motronic_MVP_CPU02B_Native_Operand_Witness.zip",
        "Motronic_MVP_ALG02B_4490_Witness.zip",
    ]
    cw_archive_shas = {name: archives.get(name, {}).get("sha256") for name in cw_archives}

    prev_tick_by_run: Dict[str, int] = {}
    for idx, row in enumerate(cw_block.get("rows", []), start=1):
        run_name = row.get("run")
        if run_name not in cw_streams:
            raise AdapterValidationError(f"UNKNOWN_CROSS_WITNESS_RUN:{run_name}")
        read_tick = int(row["read_tick"])
        if run_name in prev_tick_by_run and read_tick < prev_tick_by_run[run_name]:
            raise AdapterValidationError(f"NON_MONOTONIC_CROSS_WITNESS_TICK:{run_name}")
        prev_tick_by_run[run_name] = read_tick

        cw_streams[run_name].append(
            {
                "schema_version": SCHEMA_VERSION,
                "stream_type": "CROSS_WITNESS_EVIDENCE",
                "observer_id": "CPU02B+ALG02B",
                "source_archives": cw_archives,
                "source_archive_sha256s": cw_archive_shas,
                **_meta(f"cross_witness_{run_name}"),
                "run": run_name,
                "journal_seq": len(cw_streams[run_name]) + 1,
                "source_seq": idx,
                "read_tick": read_tick,
                "mult_tick": int(row["mult_tick"]),
                "store_tick": int(row["store_tick"]),
                "ack_tick": int(row["ack_tick"]),
                "read_pc": str(row["read_pc"]).upper(),
                "branch_pc": str(row["branch_pc"]).upper(),
                "branch_next": str(row["branch_next"]).upper(),
                "store_pc": str(row["store_pc"]).upper(),
                "state_4490": int(row["state_4490"]),
                "r42_before": int(row["r42_before"]),
                "r42_after": int(row["r42_after"]),
                "coefficient_44e2": int(row["coefficient_44e2"]),
                "word_44d8": int(row["word_44d8"]),
                "word_44d8_byte_width": 2,
                "frame_hex": str(row["frame_hex"]),
                "causal_basis": "OBSERVED_WITNESS_AGGREGATE",
            }
        )

    for stream in cw_streams.values():
        if len({r["run"] for r in stream}) > 1:
            raise AdapterValidationError("REJECT_MIXED_RUN_IN_CROSS_WITNESS")

    return {
        "adc03_excerpt": adc_records,
        "cross_witness_base": cw_streams["base"],
        "cross_witness_aba": cw_streams["aba"],
        "summary": {
            "adc03_excerpt_count": len(adc_records),
            "adc03_declared_full_count": declared_total,
            "cross_witness_base_count": len(cw_streams["base"]),
            "cross_witness_aba_count": len(cw_streams["aba"]),
            "metadata_status": adc_meta["metadata_status"],
        },
    }


def validate_no_mixed_runs_in_stream(records: List[Dict[str, Any]]) -> None:
    if not records:
        return
    runs = {r.get("run_label") for r in records}
    observers = {r.get("observer_id") for r in records}
    if len(runs) > 1 or len(observers) > 1:
        raise AdapterValidationError("REJECT_MIXED_RUN_OR_OBSERVER")


if __name__ == "__main__":
    audit_path = Path("MVP03_Independent_Archive_Audit.json")
    audit_json = json.loads(audit_path.read_text(encoding="utf-8"))
    adapted = adapt_mvp03_audit(audit_json, manifest=None, claim_full_stream=False)
    print("SUMMARY:", json.dumps(adapted["summary"], ensure_ascii=False))

    class TestMvp03Adapter(unittest.TestCase):
        def test_real_audit_counts_and_incomplete_metadata(self):
            res = adapt_mvp03_audit(audit_json)
            self.assertEqual(res["summary"]["adc03_excerpt_count"], 16)
            self.assertEqual(res["summary"]["adc03_declared_full_count"], 146739)
            self.assertEqual(res["summary"]["cross_witness_base_count"], 13)
            self.assertEqual(res["summary"]["cross_witness_aba_count"], 13)
            self.assertEqual(res["summary"]["metadata_status"], "INCOMPLETE_METADATA")
            self.assertIsNone(res["adc03_excerpt"][0]["scenario_sha256"])
            self.assertEqual(res["adc03_excerpt"][0]["causal_basis"], "UNKNOWN")

        def test_neg_claim_16_receipts_as_full_stream(self):
            with self.assertRaisesRegex(AdapterValidationError, "REJECT_EXCERPT_AS_FULL_STREAM"):
                adapt_mvp03_audit(audit_json, claim_full_stream=True)

        def test_neg_mix_base_and_aba_in_one_stream(self):
            res = adapt_mvp03_audit(audit_json)
            mixed = [res["cross_witness_base"][0], res["cross_witness_aba"][0]]
            with self.assertRaisesRegex(AdapterValidationError, "REJECT_MIXED_RUN_OR_OBSERVER"):
                validate_no_mixed_runs_in_stream(mixed)

        def test_neg_tamper_native_kind_or_non_monotonic_seq(self):
            bad_kind = json.loads(json.dumps(audit_json))
            bad_kind["adc"]["receipts"][0]["apply"]["kind"] = "X"
            with self.assertRaisesRegex(AdapterValidationError, "INVALID_NATIVE_KIND"):
                adapt_mvp03_audit(bad_kind)

            bad_seq = json.loads(json.dumps(audit_json))
            bad_seq["adc"]["receipts"][0]["sample"]["seq"] = bad_seq["adc"]["receipts"][0]["apply"]["seq"]
            with self.assertRaisesRegex(AdapterValidationError, "NON_MONOTONIC_SOURCE_SEQ"):
                adapt_mvp03_audit(bad_seq)

    unittest.main(verbosity=2)
