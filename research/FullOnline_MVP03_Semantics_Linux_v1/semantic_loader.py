"""Read-only semantic overlay for three exact Motronic 405 VM profiles.

The supplied trusted release hash is a trust boundary, not a signature. No device
or execution API. Original source ZIPs are optional for display and mandatory for
re-verifying the compact excerpt receipts.
"""
import csv
import gzip
import io
import json
import re
from collections.abc import Mapping
from hashlib import sha256
from zipfile import ZipFile


class EvidenceError(ValueError):
    pass


CATALOG_SHA = "15c46538f3a0f9ddac892ad341e17bf49ec5a4355d49c46788faaa8ea9e76e41"
MASK_SHA = "5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
ROM_PINS = {
    "b20": "e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44",
    "b25": "57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822",
    "cfaf": "7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35",
}
SCHEMA = "motronic405.semantic_delta.v1"
WITNESS_SCHEMA = "motronic405.semantic_witnesses.v1"
EFFECT_EXPRESSION = {
    "HIGH8_TO_DEST": "dest = floor(R48 / 256)",
    "Q8_8_TO_R54": "R54 = R48",
    "CD_BRANCH": "RCD <= floor(R48 / 256) -> PC 97A8; otherwise PC 979B (observed B6.2=1,B6.1=1)",
    "U8_TIMES_50": "WORD[44D2] = 50 * floor(R48 / 256)",
    "U16_PRODUCT": "R1E:R1C = uint16(R1E_input) * uint16(R48)",
    "RAW_TIMING_ACC": "R20 = (R20_input + 30 - floor(R48 / 256)) mod 65536",
}
LOOKUP_SPEC = {
    "id":"MASK_363D_Q8_8","mask_pc":"363D","axis_input":"RAW8","cell_storage":"UINT8",
    "q_format":"UNSIGNED_Q8_8","axis_nodes":"256 - suffix_sum(deltas)",
    "clamping":"EDGE_VALUE","cell_to_q8":"cell * 256",
    "interval_rule":"a + trunc_toward_zero((b - a) * (x - x0) / (x1 - x0))",
    "two_dimensional_order":"COLUMNS_THEN_ROWS","physical_units":"UNKNOWN",
}
EFFECT_SCOPE = {"ARCHIVED_NATIVE", "ARCHIVED_ISOLATED", "STATIC_AND_ISOLATED_SUMMARY", "STOCK_STATIC_ONLY"}


def need(ok, msg):
    if not ok:
        raise EvidenceError(msg)


def sha(b):
    return sha256(b).hexdigest()


def digest(v):
    return type(v) is str and re.fullmatch("[0-9a-f]{64}", v) is not None


def pc(v):
    return type(v) is str and re.fullmatch("[0-9A-F]{4}", v) is not None


def keys(o, names):
    need(type(o) is dict and set(o) == set(names.split()), "unexpected fields: " + names)


def word(rom, addr):
    i = int(addr, 16) - 0x8000
    need(0 <= i < len(rom)-1, "address outside external ROM")
    return int.from_bytes(rom[i:i+2], "little")


def decode(data):
    need(type(data) is bytes and len(data) <= 2_000_000, "invalid JSON byte input")
    def unique(pairs):
        d = {}
        for k, v in pairs:
            need(k not in d, "duplicate JSON key: " + k)
            d[k] = v
        return d
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=unique,
                          parse_constant=lambda _:need(False, "nonfinite JSON"))
    except (ValueError, UnicodeError, RecursionError) as e:
        raise EvidenceError(str(e)) from e


def encode(data):
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                       allow_nan=False) + "\n").encode("utf-8")


def check_catalog(data):
    need(type(data) is bytes and sha(data) == CATALOG_SHA, "wrong structural catalog SHA-256")
    c = decode(data)
    need(c["schema"] == "motronic405.structural_catalog.v1" and c["structural_only"] is True
         and c["editable"] is False, "wrong structural catalog")
    need(set(c["variants"]) == set(ROM_PINS), "catalog profile mismatch")
    return c


def _axis(points, actual):
    need(type(actual) is int and 0 <= actual <= 255, "axis input is not RAW8")
    if actual <= points[0]:
        return 0, 0, 1
    for i in range(len(points)-1):
        if actual < points[i+1]:
            return i, actual-points[i], points[i+1]-points[i]
    return len(points)-1, 0, 1


def _intdiv(n, d):
    return n // d if n >= 0 else -((-n) // d)


def _lerp(a, b, geom):
    _, f, d = geom
    return a + _intdiv((b-a)*f, d)


def q8_8(m, inputs):
    """Independently re-evaluate only the named RAW witness; never an ECU write."""
    axes = m["axes"]
    rows, cols = m["shape"]
    need(len(axes) == len(inputs) in (1, 2), "axis rank")
    y = _axis(axes[0]["breakpoints_raw"], inputs[0])
    body = m["cells_raw"]
    i = y[0]
    if len(inputs) == 1:
        need(cols == 1, "expected stored vector")
        return _lerp(body[i]*256, body[min(i+1,rows-1)]*256, y)
    x = _axis(axes[1]["breakpoints_raw"], inputs[1])
    j = x[0]
    def row(k):
        return _lerp(body[k*cols+j]*256, body[k*cols+min(j+1,cols-1)]*256, x)
    return _lerp(row(i), row(min(i+1,rows-1)), y)


def row_fields(f, raw):
    if f["separator"] is None:
        return None
    try:
        cols, vals = list(csv.reader([f["header"],raw], delimiter=f["separator"], strict=True))
    except (csv.Error, ValueError) as e:
        raise EvidenceError("bad CSV excerpt") from e
    need(len(cols)==len(vals) and len(cols)==len(set(cols)), "bad CSV excerpt fields")
    return dict(zip(cols, vals))


def _bundle(data):
    b = decode(data)
    keys(b, "schema archives files rows")
    need(b["schema"] == WITNESS_SCHEMA and type(b["archives"]) is dict
         and type(b["files"]) is dict and type(b["rows"]) is dict, "witness schema")
    for a in b["archives"].values():
        keys(a, "filename sha256")
        need(type(a["filename"]) is str and re.fullmatch("[A-Za-z0-9_.-]+\\.zip", a["filename"])
             and digest(a["sha256"]), "archive identity")
    for f in b["files"].values():
        keys(f, "archive_id member member_sha256 encoding text_sha256 separator header profile_id rom_sha256 mask_sha256")
        need(f["archive_id"] in b["archives"] and f["profile_id"] in ROM_PINS
             and ROM_PINS[f["profile_id"]]==f["rom_sha256"] and f["mask_sha256"]==MASK_SHA,
             "witness profile mismatch")
        need(type(f["member"]) is str and re.fullmatch("[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*", f["member"])
             and all(p not in (".","..") for p in f["member"].split("/")), "witness member identity")
        need(digest(f["member_sha256"]) and digest(f["text_sha256"])
             and f["encoding"] in ("UTF8","GZIP_UTF8"), "witness source hash or encoding")
        need(f["separator"] in (None,",",";") and
             ((f["separator"] is None and f["header"] is None) or type(f["header"]) is str), "witness header")
    seen = set()
    for r in b["rows"].values():
        keys(r, "file_id line raw_line line_sha256 use_ids")
        need(r["file_id"] in b["files"] and type(r["line"]) is int and r["line"] >= 1
             and type(r["raw_line"]) is str and "\n" not in r["raw_line"] and "\r" not in r["raw_line"]
             and len(r["raw_line"])<=4096 and sha(r["raw_line"].encode())==r["line_sha256"],
             "stale or mismatched evidence row")
        loc = (r["file_id"],r["line"])
        need(loc not in seen, "duplicate evidence location")
        seen.add(loc)
        f = b["files"][r["file_id"]]
        need(f["separator"] is None or r["line"] >= 2, "CSV header not an observation")
        if f["separator"] is not None:
            row_fields(f,r["raw_line"])
        needs = r["use_ids"]
        need(type(needs) is list and needs and all(type(k) is str for k in needs)
             and len(needs)==len(set(needs)), "ambiguous row binding")
    return b


def _opcode_matches(op, rom, rom_sha):
    keys(op, "pc source_sha256 bytes_hex")
    need(pc(op["pc"]) and op["source_sha256"]==rom_sha and type(op["bytes_hex"]) is str
         and re.fullmatch("(?:[a-f0-9]{2}){1,32}",op["bytes_hex"]), "opcode reference")
    if rom is not None:
        b = bytes.fromhex(op["bytes_hex"])
        i = int(op["pc"],16)-0x8000
        need(0 <= i <= len(rom)-len(b) and b==rom[i:i+len(b)], "stale opcode evidence")


def _use(u, g, p, rom, witnesses, used, seen):
    keys(u,"id caller_pc lookup_pc descriptor_cpu descriptor_word sink_pc sink effect formula evidence_level condition axes opcodes witnesses lookup_algorithm")
    base = (u["caller_pc"],u["descriptor_cpu"])
    need(all(pc(u[k]) for k in ("caller_pc","lookup_pc","descriptor_cpu","descriptor_word","sink_pc")),
         "invalid use-site")
    need(base not in seen, "duplicate or ambiguous use-site")
    seen.add(base)
    need(u["id"]==g["header_cpu"]+"@"+u["caller_pc"]+"/"+u["descriptor_cpu"], "noncanonical use ID")
    d = int(u["descriptor_word"],16)
    need(0xf8ce+(d&0x1ffe)==int(g["slot_cpu"],16), "descriptor/slot mismatch")
    if rom is not None:
        need(word(rom,u["descriptor_cpu"])==d and word(rom,g["slot_cpu"])==int(g["header_cpu"],16),
             "stale descriptor or ptr slot")
    need(u["lookup_algorithm"]==LOOKUP_SPEC["id"],"unknown lookup algorithm")
    need(u["effect"] in EFFECT_EXPRESSION and u["evidence_level"] in EFFECT_SCOPE
         and u["formula"]==EFFECT_EXPRESSION[u["effect"]], "unrecognized RAW operation")
    need(all(type(u[k]) is str and 0 < len(u[k]) < 700 for k in ("sink","condition")), "missing use semantics")
    need(u["axes"]==[{"reg":x["source_reg"],"encoding":"RAW8","physical_units":"UNKNOWN"} for x in g["axes"]],
         "use axes disagree with exact geometry")
    need(type(u["opcodes"]) is list and len(u["opcodes"])>=1, "missing stock opcode references")
    for o in u["opcodes"]:
        _opcode_matches(o,rom,ROM_PINS[p])
    sites=[o["pc"] for o in u["opcodes"]]
    need(len(set(sites))==len(sites) and set((u["caller_pc"],u["lookup_pc"],u["sink_pc"]))<=set(sites),
         "missing or duplicate tracked opcode PC")
    lookup = next(o for o in u["opcodes"] if o["pc"]==u["lookup_pc"])
    lb = bytes.fromhex(lookup["bytes_hex"])
    need(len(lb)==3 and lb[0]==0xef
         and (int(u["lookup_pc"],16)+3+int.from_bytes(lb[1:],"little",signed=True))&65535==0x363d,
         "lookup PC does not call native mask 363D")
    refs=u["witnesses"]
    need(type(refs) is list and all(type(k) is str for k in refs) and len(set(refs))==len(refs),
         "duplicate sample references")
    mode=u["evidence_level"]
    need(mode=="STOCK_STATIC_ONLY" or len(refs)>0, "no evidence for dynamic/aggregate use")
    for k in refs:
        need(k in witnesses["rows"], "missing witness")
        v=witnesses["rows"][k]
        f=witnesses["files"][v["file_id"]]
        need(f["profile_id"]==p and f"{p}:{u['id']}" in v["use_ids"], "foreign or mismatched witness")
        used.add((k,f"{p}:{u['id']}"))
    if mode in ("ARCHIVED_NATIVE","ARCHIVED_ISOLATED"):
        need(any(witnesses["files"][witnesses["rows"][k]["file_id"]]["separator"] is not None
                 for k in refs),"no primary native row")


def load(catalog_json, delta_json, witnesses_json, rom, mask, *, trusted_delta_sha256, expected_profile=None):
    """Return one read-only DTO. The caller must obtain the approved hash independently."""
    need(type(rom) is bytes and len(rom)==32768, "expected exact 32 KiB original ROM")
    need(type(mask) is bytes and len(mask)==8192 and sha(mask)==MASK_SHA, "wrong original mask")
    match=[k for k,v in ROM_PINS.items() if v==sha(rom)]
    need(len(match)==1 and (expected_profile is None or expected_profile==match[0]), "wrong original ROM/profile")
    p,=match
    need(type(delta_json) is bytes and digest(trusted_delta_sha256) and sha(delta_json)==trusted_delta_sha256,
         "untrusted or stale delta SHA-256")
    d=decode(delta_json)
    keys(d,"schema structural_sha256 witnesses_sha256 editable variants context lookup_algorithm")
    need(type(witnesses_json) is bytes and sha(witnesses_json)==d["witnesses_sha256"],"stale witness bundle SHA-256")
    structural=check_catalog(catalog_json)
    need(d["lookup_algorithm"]==LOOKUP_SPEC,"unknown or altered RAW lookup contract")
    need(d["schema"]==SCHEMA and d["structural_sha256"]==CATALOG_SHA and d["editable"] is False
         and set(d["variants"])==set(ROM_PINS),"wrong delta base/schema")
    w=_bundle(witnesses_json)
    used=set()
    for v, profiles in d["variants"].items():
        keys(profiles,"profile_id rom_sha256 mask_sha256 mode maps")
        need(profiles["profile_id"]==v and profiles["rom_sha256"]==ROM_PINS[v] and
             profiles["mask_sha256"]==MASK_SHA and profiles["mode"]=="ORIGINAL_7951_STOCK_VM_MODEL_ONLY",
             "stale or foreign profile")
        vmaps=structural["variants"][v]["maps"]
        maps=profiles["maps"]
        need(type(maps) is list and len(maps)==len(vmaps)==99,"incomplete map coverage")
        seen=set()
        for g, entry in zip(vmaps,maps):
            keys(entry,"map_id index header_cpu slot_cpu body_cpu geometry_status meaning_status raw_label_ru physical_label units editable uses notes")
            need(all(entry[k]==g["id" if k=="map_id" else k] for k in
                     ("map_id","index","header_cpu","slot_cpu","body_cpu")), "geometry identity mismatch")
            need(entry["geometry_status"]=="PINNED_STRUCTURAL_CATALOG" and entry["editable"] is False
                 and entry["physical_label"] is None and
                 entry["units"]=={"storage":"UINT8_RAW","physical":"UNKNOWN","physical_formula":None},
                 "unsupported label, units, or edit permission")
            u=entry["uses"]
            need(type(u) is list and entry["meaning_status"]==("CONTEXTUAL_RAW_USE" if u else "UNKNOWN"),
                 "semantic status conflicts with evidence")
            label=entry["raw_label_ru"]
            need((type(label) is str and 0 < len(label) < 200) if u else label is None,
                 "unknown map has a label or contextual map has none")
            need(type(entry["notes"]) is list and all(type(t) is str for t in entry["notes"]),"invalid notes")
            for a in u:
                _use(a,g,v,rom if v==p else None,w,used,seen)
    need(used=={(k,i) for k,r in w["rows"].items() for i in r["use_ids"]},"missing or orphaned use evidence")
    return {"schema":SCHEMA,"structural_sha256":CATALOG_SHA,"delta_sha256":trusted_delta_sha256,
            "editable":False,"lookup_algorithm":d["lookup_algorithm"],**d["variants"][p]}


def _member(archive, member, gz):
    with ZipFile(io.BytesIO(archive)) as z:
        names=z.namelist()
        need(names.count(member)==1,"missing/duplicate original archive member")
        info=z.getinfo(member)
        need(info.file_size<=12_000_000 and not info.flag_bits&1,"invalid original member size/type")
        raw=z.read(info)
    if gz:
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
            text=f.read(12_000_001)
        need(len(text)<=12_000_000,"decompressed archive member exceeds bound")
    else:
        text=raw
    return raw,text


def verify_originals(witnesses_json, archives):
    """Check each retained excerpt against an exact prior ZIP, without re-running a VM."""
    b=_bundle(witnesses_json)
    need(isinstance(archives,Mapping) and set(archives)==set(b["archives"]),"missing/extra source archives")
    for k,a in b["archives"].items():
        raw=archives[k]
        need(type(raw) is bytes and len(raw)<=12_000_000 and sha(raw)==a["sha256"],"stale original archive "+k)
    locs={}
    for k,r in b["rows"].items():
        locs.setdefault(r["file_id"],[]).append((k,r))
    for k,f in b["files"].items():
        raw,text=_member(archives[f["archive_id"]],f["member"],f["encoding"]=="GZIP_UTF8")
        need(sha(raw)==f["member_sha256"] and sha(text)==f["text_sha256"],"stale member SHA "+k)
        lines=text.decode("utf-8").splitlines()
        if f["header"] is not None:
            need(lines and lines[0]==f["header"],"stale original CSV header")
        for row_id,r in locs.get(k,()):
            line=r["line"]
            need(1<=line<=len(lines) and lines[line-1]==r["raw_line"],"stale original row "+row_id)
    return {"source_archives":len(archives),"members":len(b["files"]),"exact_excerpt_lines":len(b["rows"])}
