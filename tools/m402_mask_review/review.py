#!/usr/bin/env python3
"""Read-only provenance consistency review for a user-provided 402 ROM case.

Never runs, discovers, extracts, uploads, or changes ECU code. A consistent
receipt is still BLOCKED for engine/CPU execution pending human provenance
and board qualification. Known reference is an independent *input*, not
generated from the candidate by this tool.
"""
import argparse
import datetime as dt
import hashlib
import json
import pathlib
import re
import stat
import sys
import zlib

HW = "0261200402"
MASK_SIZE = 8192
FOREIGN_MASKS = {
    "5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8": "KNOWN_405",
    "7091b4dea15a6c35b52609a3ac5db0f4f8196629f0bd2cd388b112c7e2396e62": "KNOWN_M17",
}
ROOT = pathlib.Path(__file__).resolve().parents[2]
ARCHIVE_MANIFEST = ROOT / "studio/app/data/402_manifest.json"
PHOTOS = ("label.jpg", "board-top.jpg", "board-bottom.jpg", "cpu-mark.jpg")
REPORTS = ("read1.txt", "read2.txt", "reference-evidence.txt")
IDENTITY = ("hardware", "software", "board_id", "cpu_family", "cpu_model", "cpu_marking", "rom_code", "clock_hz", "region")
STATES = {
    "BLOCKED": 2,
    "CONSISTENCY_OK_REVIEW_REQUIRED": 3,
}

class Blocked(Exception):
    def __init__(self, code, detail=""):
        self.code = code
        self.detail = detail

def require(condition, code, detail=""):
    if not condition:
        raise Blocked(code, detail)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def hash_value(x):
    return isinstance(x, str) and re.fullmatch(r"[0-9a-f]{64}", x) is not None

def label_value(x):
    return isinstance(x, str) and 0 < len(x) <= 256 and x == x.strip() and all(ord(c) >= 32 for c in x)

def get_file(case, name, limit):
    # All names are literals in this program, not paths from JSON.
    p = case / name
    try:
        st = p.lstat()
        require(stat.S_ISREG(st.st_mode), "NOT_REGULAR_FILE", name)
        require(0 < st.st_size <= limit, "FILE_SIZE_LIMIT", name)
        with p.open("rb") as f:
            data = f.read(limit+1)
        require(len(data) == st.st_size and len(data) <= limit, "FILE_CHANGED_OR_TOO_LARGE", name)
    except OSError:
        raise Blocked("MISSING_OR_UNREADABLE_FILE", name) from None
    return data, (st.st_dev, st.st_ino)

def load_json(b, name):
    def unique(pairs):
        result = {}
        for k, v in pairs:
            require(k not in result, "DUPLICATE_JSON_FIELD", name)
            result[k] = v
        return result
    try:
        d = json.loads(b, object_pairs_hook=unique)
    except (ValueError, UnicodeError):
        raise Blocked("INVALID_JSON", name) from None
    require(isinstance(d, dict), "INVALID_JSON_TYPE", name)
    return d

def match_hash(value, data, name):
    require(hash_value(value), "INVALID_EXPECTED_SHA256", name)
    require(value == sha(data), "SHA256_MISMATCH", name)

def event_time(s):
    require(isinstance(s, str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ",s) is not None,
            "INVALID_READ_TIME")
    try:
        return dt.datetime.fromisoformat(s.replace("Z","+00:00"))
    except ValueError:
        raise Blocked("INVALID_READ_TIME") from None

def inspect(case):
    """Return a compact receipt. No image/report contents or ROM bytes emitted."""
    case = pathlib.Path(case)
    if not case.is_dir() or case.is_symlink():
        raise Blocked("INVALID_CASE_DIRECTORY")
    ext, _ = get_file(case, "external.bin", 65536)
    require(len(ext) in (32768,65536), "EXTERNAL_EPROM_SIZE")
    original_hash = sha(ext)
    if len(ext) == 65536:
        require(ext[:32768] == ext[32768:], "EXTERNAL_64K_NOT_EXACT_MIRROR")
    image = ext[:32768]
    try:
        hw = image[0x7e16:0x7e20][::-1].decode("ascii")
        sw = image[0x7e20:0x7e2a][::-1].decode("ascii")
    except UnicodeError:
        raise Blocked("EXTERNAL_ID_UNKNOWN") from None
    require(hw == HW, "EXTERNAL_NOT_402")
    known = json.loads(ARCHIVE_MANIFEST.read_text(encoding="utf-8"))
    recs = [rec for rec in known if rec["sha"] == original_hash and rec["sw"] == sw
            and rec.get("containerBytes",32768) == len(ext)]
    require(len(recs) == 1, "EXTERNAL_NOT_EXACT_CATALOG_INPUT")
    rec = recs[0]
    require(rec.get("imageSha",rec["sha"]) == sha(image), "EXTERNAL_NORMALIZATION_MISMATCH")
    early = sw in ("1267357027","1267357098")
    end = (0x7a46 if early else 0x7a5e)+2*(101 if early else 103)+6
    require(sum(image[0x6b00:end]) & 65535 == int.from_bytes(image[end:end+2],"big"), "EXTERNAL_CHECKSUM_MISMATCH")

    # Full-size external container or known other-family ROM never accepted.
    reads = [get_file(case,name,65536) for name in ("mask-read1.bin","mask-read2.bin")]
    for i,(data,_) in enumerate(reads,1):
        require(len(data) not in (32768,65536), "NOT_INTERNAL_EXTERNAL_SIZE", f"mask-read{i}.bin")
        require(len(data) == MASK_SIZE, "INTERNAL_EXPECTED_8192", f"mask-read{i}.bin")
        require(sha(data) not in FOREIGN_MASKS, "FOREIGN_MASK", FOREIGN_MASKS.get(sha(data),""))
        require(data not in image, "INTERNAL_IS_EXTERNAL_SLICE", f"mask-read{i}.bin")
        require(len(set(data))>1, "BLANK_OR_UNIFORM_INTERNAL", f"mask-read{i}.bin")
    require(reads[0][1] != reads[1][1], "READ_FILES_NOT_DISTINCT")
    mask = reads[0][0]
    require(mask == reads[1][0], "INDEPENDENT_READS_DIFFER")

    case_j = load_json(get_file(case,"identity.json",32768)[0],"identity.json")
    ref = load_json(get_file(case,"reference.json",32768)[0],"reference.json")
    require(case_j.get("schema") == "m402-mask-case-v1" and ref.get("schema") == "m402-mask-reference-v1", "SCHEMA_MISMATCH")
    require(case_j.get("authorized") is True and ref.get("independent_known_reference") is True, "MISSING_PROVENANCE_ATTESTATION")
    for field in IDENTITY:
        require(field in case_j and field in ref, "MISSING_IDENTITY_FIELD", field)
        require(case_j[field] == ref[field], "REFERENCE_IDENTITY_MISMATCH", field)
        if field != "clock_hz":
            require(label_value(case_j[field]), "INVALID_IDENTITY_FIELD", field)
    require(case_j["hardware"] == HW and case_j["software"] == sw, "IDENTITY_EXTERNAL_MISMATCH")
    require(case_j["cpu_family"] == "MCS-96" and case_j["cpu_model"] == "83C196KB" and case_j["region"] == "internal_mask_rom",
            "EXPECTED_MASK_CPU_CONTRACT_UNCONFIRMED")
    # Generic Intel datasheet permits multiple oscillator grades; no 402
    # board frequency is inferred. Reference must agree with reported value.
    require(type(case_j["clock_hz"]) is int and 0 < case_j["clock_hz"] <= 16_000_000, "CLOCK_CLAIM_INVALID")
    match_hash(case_j.get("external_sha256"),ext,"external.bin")
    match_hash(ref.get("external_sha256"),ext,"reference external SHA")
    match_hash(ref.get("mask_sha256"),mask,"independent reference mask SHA")
    # Reject invented algorithm use. Historic diagnostic 6521 has no
    # confirmed algorithm and is not assumed equal to either summary.
    sums = {"sum16_unsigned_bytes": f"{sum(mask)&65535:04x}", "crc32_ieee": f"{zlib.crc32(mask)&0xffffffff:08x}"}
    expected = ref.get("checksum")
    require(isinstance(expected,dict) and isinstance(expected.get("method"),str)
            and expected["method"] in sums, "INDEPENDENT_CHECKSUM_METHOD_REQUIRED")
    require(expected.get("hex") == sums[expected["method"]], "REFERENCE_CHECKSUM_MISMATCH")
    evidence = case_j.get("evidence_sha256")
    require(isinstance(evidence,dict) and set(evidence) == set(PHOTOS+REPORTS[:2]), "CASE_EVIDENCE_SET_INCOMPLETE")
    photo_hashes = []
    for name in PHOTOS:
        b,_ = get_file(case,name,20*1024*1024)
        # Container signature only; never equate this with authenticity.
        require(b.startswith(b"\xff\xd8") and b.endswith(b"\xff\xd9"), "PHOTO_JPEG_CONTAINER_INVALID", name)
        match_hash(evidence[name],b,name)
        photo_hashes.append(sha(b))
    require(len(set(photo_hashes))==len(PHOTOS), "PHOTO_RECORDS_NOT_DISTINCT")
    reports = []
    for name in REPORTS:
        b,_ = get_file(case,name,1024*1024)
        try:
            require(bool(b.decode("utf-8").strip()), "EMPTY_EVIDENCE_REPORT", name)
        except UnicodeError:
            raise Blocked("EVIDENCE_REPORT_NOT_UTF8",name) from None
        if name == REPORTS[-1]:
            match_hash(ref.get("reference_evidence_sha256"),b,name)
        else:
            match_hash(evidence[name],b,name)
        reports.append(sha(b))
    require(len(set(reports))==len(REPORTS), "EVIDENCE_REPORTS_NOT_DISTINCT")
    events = case_j.get("read_events")
    require(isinstance(events,list) and len(events)==2 and all(isinstance(e,dict) for e in events), "TWO_READ_EVENTS_REQUIRED")
    for i,event in enumerate(events):
        require(label_value(event.get("id")) and label_value(event.get("instrument")), "READ_EVENT_METADATA_MISSING")
        require(event.get("report")==REPORTS[i], "READ_REPORT_NOT_BOUND")
        match_hash(event.get("sha256"),reads[i][0],f"event {i+1} mask")
    t1,t2 = [event_time(event.get("utc")) for event in events]
    require(t1 < t2, "READ_EVENTS_NOT_INDEPENDENT_ORDER")
    ids = [event["id"] for event in events]
    require(label_value(ref.get("reference_id")) and len(set(ids+[ref["reference_id"]]))==3, "REFERENCE_OR_READ_ID_NOT_DISTINCT")

    return {
        "hardware": hw, "software": sw,
        "external_bytes": len(ext), "external_sha256": original_hash,
        "external_normalized_sha256": sha(image),
        "mask_bytes": len(mask), "mask_sha256": sha(mask),
        "reported_cpu_model": case_j["cpu_model"], "reported_clock_hz": case_j["clock_hz"],
        "whole_file_checksums": sums, "independent_checksum_method": expected["method"],
        "evidence_hashes_match": True, "two_read_bytes_match": True,
        # File identity consistency doesn't prove the supplied photos,
        # manufacturer/board pairing or report statements.
        "provenance_verified": False, "cpu_executed": False,
        "engine":"NOT_RUN", "worker_admission":False,
        "next":"Independent human review of actual board/CPU markings, read logs and known-reference origin, then separate compatibility work."
    }

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case",type=pathlib.Path,help="local directory with case and independent reference; no writes")
    args=parser.parse_args(argv)
    try:
        data=inspect(args.case)
    except Blocked as e:
        status="BLOCKED"
        data={"reason":e.code,"detail":e.detail,"provenance_verified":False,"cpu_executed":False,"engine":"NOT_RUN","worker_admission":False}
    else:
        status="CONSISTENCY_OK_REVIEW_REQUIRED"
    print(json.dumps({"status":status,**data},ensure_ascii=False,indent=2))
    return STATES[status]

if __name__=="__main__":
    sys.exit(main())
