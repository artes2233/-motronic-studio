#!/usr/bin/env python3
"""Validate saved B25 receipts; export only an anonymized coverage projection.
No VM, command transmitter, or execution of anything in a ZIP.
"""
import argparse
import collections
import csv
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
ROM = "57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK = "5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
ADAPTIVE = "5cd2a6d15e7dee1c303543b724d898fba2bf9acab646f5e8ebefec71da6598ad"
F20A = "5a3f738d37ab9d953641f4295d06017ea9319f7fbd9047393cac9995157c7de7"
F425 = "58130cc5bc7ec06f77a8fcd77de7b71574947a370052137cf0b74211095b7c21"
EA16 = "77706a35db3b79715e901b78a55c4eabf6dd77882915be3d4db9d2b659db493d"
F0FC_SHA = "2452a1a2c4f696e15588535f8157ff4e6266645c32782c8fea72afc2f03d9535"
BODY_SHA = "3d8a00616bd202a1b2e58a2dd391fd4af7468f7692c60862712d479833c82736"
FIELDS_SHA = "19b5805252ebe3491e7d6e89827d3aba4b2b7dc68b78307f3c177fb913a2749c"
STUDIO_SHA = "f7d342f69dec35527d223c63e99580549dbd970298e5ea053ed3021972fb73a6"
F0FC_COMMIT = "cf3ff498029e8e5c77d8a135f3bd8d2797e64523"
ARCHIVE_WORKER = "fa3211e26ceb8606b3c8c7bffc0846c33a5d8272"
CANDIDATE = "c9e75be30fe929a69ff605b75ce7c3dcf74e8f59"
MISSING = {7: "EF58", 12: "EFAA", 23: "F0A7", 24: "F0B1", 31: "F1F6", 32: "F200", 56: "F3A1", 77: "F742", 88: "F806", 91: "F824"}
UNKNOWN_CODES = {7: "BRANCH_UNKNOWN", 12: "STATE_GATE_UNKNOWN", 23: "START_HINT_ONLY", 24: "START_HINT_ONLY",
                 31: "START_HINT_ONLY", 32: "START_HINT_ONLY", 56: "RECEIVER_UNATTESTED",
                 77: "BRANCH_UNKNOWN", 88: "BRANCH_UNKNOWN", 91: "BRANCH_UNKNOWN"}

def need(ok, message):
    if not ok:
        raise ValueError(message)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def pinned(path, expected, limit):
    with path.open("rb") as f:
        b = f.read(limit + 1)
    need(0 < len(b) <= limit and sha(b) == expected, "SHA/size: " + path.name)
    return b

def rows(b):
    return list(csv.DictReader(io.StringIO(b.decode("utf-8-sig"))))

def zmember(z, name, limit=4_000_000):
    info = z.getinfo(name)
    need(info.file_size <= limit, "Oversized ZIP member " + name)
    return z.read(info)

def readj(z, name):
    return json.loads(zmember(z, name))

def checksum_members(z):
    for line in zmember(z, "SHA256SUMS", 10000).decode("utf-8").splitlines():
        if line.strip():
            digest, name = line.split(maxsplit=1)
            need(sha(zmember(z, name.lstrip("* "))) == digest, "Member SHA " + name)

def phase_class(phase):
    if phase.startswith("CRANK"):
        return "CRANK"
    if phase == "AFTER_START":
        return "AFTER_START"
    if phase.startswith("STABLE"):
        return "STEADY"
    if phase.startswith("BLIP"):
        return "THROTTLE_TRANSITION"
    return "ARCHIVED_STIMULUS"

def read_adaptive(zip_path, geometry, rom):
    with ZipFile(io.BytesIO(pinned(zip_path, ADAPTIVE, 2_000_000))) as z:
        checksum_members(z)
        cfg = readj(z, "conditions.json")
        origin = cfg["provenance"]
        need(origin["input_hashes"]["7951.bin"] == ROM and origin["input_hashes"]["mask.bin"] == MASK,
             "Wrong exact original B25")
        need(origin["clock_model_hz"] == 8_000_000 and origin["frame_ticks"] == 320000, "Wrong archived clock")
        runs = {row["name"]: row for row in cfg["runs"]}
        need(len(runs) == len(cfg["runs"]) == 91, "Wrong archive run registry")
        clean = {n for n, r in runs.items() if r["completed_off"] is True and r["returncode"] == 0 and
                 r["slot_count"] == r["expected_slots"] and len(r["off"]) == 2 and r["off"][0] == r["slot_count"]}
        need(len(clean) == 87 and all(runs[n]["completed_off"] is False for n in set(runs)-clean), "OFF qualification")
        rowset = rows(zmember(z, "coverage-99-witness.csv"))
        need(len(rowset) == 99, "Incomplete per-map witness table")
        observed = {}
        all_ids = set()
        for r in rowset:
            mid = int(r["map_id"])
            need(mid in geometry and mid not in all_ids and r["header"] == geometry[mid][0], "Map/catalog mismatch")
            all_ids.add(mid)
            if r["status"] == "NOT_OBSERVED_IN_TESTED_MATRIX":
                need(mid in MISSING and not any(r[k] for k in ("run", "pc", "address", "slot", "raw")), "Ghost read")
                continue
            need(r["status"] == "OBSERVED_CLEAN_OFF" and r["run"] in clean, "Nonclean witness")
            cpu, pc, raw = int(r["address"], 16), int(r["pc"], 16), int(r["raw"])
            slot, hit = int(r["slot"]), int(r["hit_tick"])
            start, end = int(r["slot_first_tick"]), int(r["slot_last_tick"])
            _, body_start, body_end = geometry[mid]
            need(body_start <= cpu < body_end and 0 <= pc <= 0xffff and 0 <= raw <= 255 and
                 rom[cpu - 0x8000] == raw and start <= hit < end and int(r["count_this_slot"]) > 0,
                 "Bad PC/body/raw/timing witness")
            run = runs[r["run"]]
            need(0 <= slot < run["slot_count"] and mid in run["seen"], "Unbound witness")
            index = slot
            phase = None
            for phase_name, length, vector in run["phases"]:
                if index < length:
                    phase = phase_name
                    need([int(r[k]) for k in cfg["columns"]] == vector, "Input vector does not match saved phase")
                    break
                index -= length
            need(phase == r["phase"], "Witness phase mismatch")
            observed[mid] = phase_class(phase)  # Never keep raw data, PC, original run ID or ticks.
        need(set(geometry)-set(observed) == set(MISSING) and cfg["observed"] == 89 and
             cfg["absent"] == [f"{i}:{tag}" for i, tag in MISSING.items()], "Wrong positive/negative scope")
        by_run = rows(zmember(z, "coverage-by-run.csv"))
        need({int(r["map_id"]) for r in by_run if r["run"] in clean and r["complete_off"] == "True" and
              int(r["observed_slots"])} == set(observed), "Matrix aggregate disagrees with direct witnesses")
        need({int(r["map_id"]) for r in rows(zmember(z, "pre-gate-map-hits.csv"))} <= set(observed),
             "Separate pre-gate evidence would expand scope")
        return observed

def shipped_modes(path, geometry):
    groups = {}
    chosen = {}
    for r in rows(pinned(path, STUDIO_SHA, 100_000)):
        mid = int(r["map_id"])
        need(r["map_header_cpu"] == geometry[mid][0], "Studio matrix header mismatch")
        family = (r["run_id"], r["applied_pedal_percent"], r["applied_model_load_percent"],
                  r["applied_model_IAT_deg_C"], r["all_mode_windows"], r["eligible_mode_windows"])
        g = groups.setdefault(family, ("A01.S" + str(len(groups)+1).zfill(2), set()))
        need(mid not in g[1], "Duplicate map in Studio mode")
        g[1].add(mid)
        n = int(r["observed_windows"])
        eligible = int(r["eligible_mode_windows"])
        pedal, load, iat = (int(x) for x in family[1:4])
        need(0 <= pedal <= 100 and 0 <= load <= 60 and 0 <= iat <= 50 and 0 <= n <= eligible,
             "Unsupported ordinary Studio input or count")
        if r["status"] == "OBSERVED":
            need(n > 0, "Missing positive count")
            v = {"mode": g[0], "pedal": pedal, "load": load, "iat": iat, "windows": n, "eligible": eligible}
            if mid not in chosen or chosen[mid]["windows"] < n:
                chosen[mid] = v
        else:
            need(r["status"] == "NOT_OBSERVED" and n == 0, "Unknown Studio matrix row")
    need(len(groups) == 8 and len({g[0] for g in groups}) == 1 and len(chosen) == 61 and
         all(values == set(geometry) for _, values in groups.values()), "Incomplete Studio matrix")
    return chosen

def read_effects(inputs):
    f0fc = json.loads(pinned(inputs / "native_f0fc_fixed_plateau.json", F0FC_SHA, 100_000))
    need(f0fc["pins"]["7951.bin"] == ROM and f0fc["pins"]["mask.bin"] == MASK and
         f0fc["native_hz"] == 12_000_000 and f0fc["mode"] == "3000-fixed300" and
         f0fc["physical_run"] is False and f0fc["control_equals_unmodified_worker"] is True,
         "Wrong public F0FC archive")
    b, a2 = [f0fc["phases"][k] for k in ("B", "A2")]
    need((b["matched"], b["differing_raw"], b["differing_word"], a2["matched"], a2["differing_word"]) ==
         (77, 77, 77, 77, 0) and a2["differing_raw"] == 0, "F0FC proof mismatch")
    with ZipFile(io.BytesIO(pinned(inputs / "Motronic_405_F20A_Independent_AB_Restore_Audit_v1.zip", F20A, 100_000))) as z:
        x = readj(z, "result_actual_AB_Restock.json")
        need(x["original_rom_sha256"] == ROM and x["original_mask_sha256"] == MASK and
             x["scope"] == "EXISTING_ACTUAL_NATIVE_B25_A_B_RESTOCK_READ_ONLY_AUDIT" and
             x["private_vm_single_byte_diff_receipts_confirmed"] is True and
             x["restored_same_live_context_call35"]["validated"] is True and x["A_restored_exact_files"] == 16,
             "Wrong F20A exact restore receipt")
    with ZipFile(io.BytesIO(pinned(inputs / "Motronic_405_F425_F482_Private_View_Qualification_v1.zip", F425, 100_000))) as z:
        x, check = readj(z, "witness.json"), readj(z, "independent_audit.json")
        need(ROM in zmember(z, "verify_f482.py").decode("utf-8") and MASK in zmember(z, "verify_f482.py").decode("utf-8") and
             x["status"] == "PASS" and x["scope"]["physical_ecu"] is False and x["whole_state_rollback"] is False and
             x["qualified_scope"] == "ONE_FIXED_MODEL_OPERAND_WITH_DOWNSTREAM_AD_AND_E597_INPUT_EFFECT" and
             check["later_identical_context_step_rows"] == 648 and check["later_identical_context_access_rows"] == 1876,
             "Wrong M14 F425 scope")
    with ZipFile(io.BytesIO(pinned(inputs / "Motronic_Stock_B25_E271_F0FC_Operand_Witness_v1.zip", EA16, 3_000_000))) as z:
        x = readj(z, "proof/same_run_proof.json")
        need(x["profile"] == {"rom_sha256": ROM, "mask_sha256": MASK} and
             x["status"] == "PASS_SAME_RUN_WORKING_RAW_TO_EXACT_F0FC_D2_OPERAND" and
             x["physical_measurements"] == 0 and x["past_archives_joined_as_same_run"] is False,
             "Wrong EA16 B25 scope")
    return {"F0FC": "FRAME_WORD_CONTROL_RETURN", "F20A": "LOOKUP_AND_4663_RETURN", "F425": "LOCAL_READ_AND_LOOKUP_RETURN"}

def build(inputs, rom_path):
    rom = pinned(rom_path, ROM, 32768)
    need(len(rom) == 32768, "Wrong B25 ROM size")
    fixture = ROOT / "../windows/v1.3.6/tests/fixtures/data"
    geom = {}
    for line in pinned(fixture / "tracker/body-index.csv", BODY_SHA, 50_000).decode("utf-8").splitlines()[1:]:
        idx, header, _, start, end, rn, cn = line.split(",")[:7]
        lo, hi = int(start, 16), int(end, 16)
        need(hi-lo == int(rn)*int(cn), "Broken structural map fixture")
        geom[int(idx)] = (header, lo, hi)
    need(len(geom) == 99, "Wrong map descriptor count")
    observed = read_adaptive(inputs / "B25_Adaptive_99_Map_Coverage_QA.zip", geom, rom)
    matrix = ROOT / "data/coverage.csv"
    modes = shipped_modes(matrix, geom)
    need(set(modes) <= set(observed), "Stock matrix not a subset of admitted archive")
    changed = read_effects(inputs)
    maps = [dict(tag=tag, index=i, first=f"{lo:04X}", last=f"{hi-1:04X}", readPhase=observed.get(i),
                 matrix=modes.get(i), impact=changed.get(tag),
                 next="REPEAT_STOCK_READ" if i in modes else "LAB_REPLAY_NOT_EXPOSED" if i in observed else UNKNOWN_CODES[i])
            for i, (tag, lo, hi) in geom.items()]
    source = fixture / "stock-scalars.json"
    values = json.loads(pinned(source, FIELDS_SHA, 200_000))
    fields = []
    for e in values["entries"]:
        addr, width, v = e["cpu_address"], e["width_bytes"], e["variants"]["b25"]
        need(v["rom_sha256"] == ROM and v["raw_verified"] is True and
             rom[addr-0x8000:addr-0x8000+width].hex() == v["rom_bytes_hex"], "Wrong static scalar profile bytes")
        fields.append(dict(tag=e["cpu_address_hex"], width=width, xrefs=len(e["static_reader_refs"]),
                           role=e["confidence"] if e["role_verified_b25"] else None,
                           observation="ADDRESS_AND_ARITHMETIC_ONLY" if addr == 0xea16 else None,
                           impact=None, next="NO_ORDINARY_SCALAR_RECEIPT"))
    need(len(fields) == 51 and sum(e["xrefs"] for e in fields) == 65 and
         collections.Counter(e["role"] for e in fields) == {"NATIVE_STOCK_ARCHIVE": 10, "ORIGINAL_CODE_ISOLATED_ARCHIVE": 3,
             "STATIC_DIRECT_AND_ARCHIVE_CONTEXT": 7, None: 31}, "Scalar scope changed")
    return dict(schema="studio-b25-calibration-gap/v1", romSha=ROM, maskSha=MASK,
      source=dict(candidate=CANDIDATE, worker=ARCHIVE_WORKER, clockHz=8000000, clean=87, excluded=4,
         adaptiveSha=ADAPTIVE, scalarCatalogSha=FIELDS_SHA, shippedMatrixSha=STUDIO_SHA,
         effects={"F0FC":{"commit":F0FC_COMMIT,"sha":F0FC_SHA},"F20A":{"archiveSha":F20A},
                  "F425":{"archiveSha":F425},"EA16":{"archiveSha":EA16}}),
      maps=maps, fields=fields)

def main():
    a = argparse.ArgumentParser()
    a.add_argument("--inputs", type=Path, required=True)
    a.add_argument("--rom", type=Path, required=True)
    a.add_argument("--write", type=Path)
    a.add_argument("--check", type=Path)
    p = a.parse_args()
    projection = build(p.inputs, p.rom)
    s = "import type {CoverageEvidence} from './calibrationGapModel'\n"
    s += "// Safe projection only: no RAW bytes, run IDs, diagnostic traces, or archive command data.\n"
    s += "export const exactB25Coverage:CoverageEvidence = {\n"
    for k, v in projection.items():
        if isinstance(v, list):
            s += " "+k+":[\n"+''.join("  "+json.dumps(x,ensure_ascii=False,separators=(',',':'))+",\n" for x in v)+" ],\n"
        else:
            s += " "+k+":"+json.dumps(v,ensure_ascii=False,separators=(',',':'))+",\n"
    s += "}\n"
    if p.write:
        p.write.write_text(s, encoding="utf-8")
    if p.check:
        need(p.check.read_text("utf-8") == s, "Checked-in projection differs from exact source data")
    print("PASS exact B25: 99 descriptors; 89 direct archived reads / 87 clean OFF; 61 ordinary matrix subset; "
          "3 scoped effects/returns; 51 static fields / 65 reader references; no device or VM execution.")

if __name__ == "__main__":
    main()
