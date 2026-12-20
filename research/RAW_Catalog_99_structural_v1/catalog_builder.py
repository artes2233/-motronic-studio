#!/usr/bin/env python3
"""Motronic 405: deterministic read-only catalogue builder and verifier.
Python 3.9+, standard library. No ROM/transport writer. Cannot authorize edits.
Run without flags to re-verify the projection shipped in the same directory.
"""
from __future__ import annotations
import argparse
import csv
import io
import json
import hashlib
import struct
import sys
from pathlib import Path
from bisect import bisect_right

HERE = Path(__file__).resolve().parent
SCHEMA = "motronic405.structural_catalog.v1"
KEYS = ("b25", "b20", "cfaf")
# Hashes are input pins, not an authenticity mechanism.
ROM = dict(zip(KEYS, [
    "57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822",
    "e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44",
    "7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35",
]))
SPAN = dict(zip(KEYS, [
    "ba40ac7d17965ef8c65d21cdde7ed7f00613d6e02fd57f5a2969c2db766a2d11",
    "d5e553fd10e47f9e33a156578b78db2544908b6bf1bfbaaea958cd9ec3441789",
    "1cc2c389295ea1f8ce9a65af8aeffb59981c1fc65c434915f2b1e4f89dcd08e0",
]))
AXES = dict(zip(KEYS, [
    "8a66a9b5984ef0f79a7b38a7d8bd9180b3dfa950b55112ac276c201b238d35dd",
    "c053676df5c82a8d084a5dec119deadf9a15771b066439bd8436e756348f6d6c",
    "ab57205d6f4dac716a2dc6f1c28bd3bf0fe91cdb34cf1d52378fa4bcefada668",
]))
EXTRA = dict(zip(KEYS, [
    "faca025d98b2c8de3552dcee655e9eefee7e3ee6f0e15688202da1bb8b4004a3",
    "5dc7e3b5435dd65f10b7d3c7960bec7c0d08b556736a0a49493115cfae214037",
    "faca025d98b2c8de3552dcee655e9eefee7e3ee6f0e15688202da1bb8b4004a3",
]))
F20A_CSV = dict(zip(KEYS, [
    "2efd74c316b0b79c73945a768ae0799a8e633dc6af927ab06714d7c5e77b1238",
    "9eb27f2339e2a9b1fed3effc4aa6946d78b57a3a107dcac2a7a162327e35c00d",
    "2efd74c316b0b79c73945a768ae0799a8e633dc6af927ab06714d7c5e77b1238",
]))
# SHA of all ordered archive (CD, CB, VM R48 LE, 4663) witnesses.
F20A_NORM = dict(zip(KEYS, [
    "52430160474d70dea2919e463bd9d3346309f73769af9009a2ea1d8d675d6077",
    "33077efd50f28ff907b180c55a17f526b8afc790e283e6a9546e93bd58691aed",
    "52430160474d70dea2919e463bd9d3346309f73769af9009a2ea1d8d675d6077",
]))
DIMS = "bde84fb643a724409712502f8a9479322c6d3ce822798e6c3e2bd18f503acfbc"
SLOTS = "243d7b747b7dac6cd230012121334194974a7d44b27c89db365e3820b2ee21de"
BASE, FIRST, TABLE, STOP = 0x8000, 0xEEFC, 0xF8CE, 0xF996
LAST = {0xF8B8: (5, 1), 0xF8C4: (4, 1)}
HEX = lambda a: f"{a:04X}"
sha = lambda b: hashlib.sha256(b).hexdigest()
dump = lambda x: (json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()

def require(ok, message):
    if not ok:
        raise ValueError(message)

def pinned(path, digest, limit=3_000_000):
    require(path.stat().st_size <= limit, f"file too large: {path.name}")
    data = path.read_bytes()
    require(sha(data) == digest, f"SHA256: {path.name}")
    return data

def rows(data):
    return csv.DictReader(io.StringIO(data.decode("ascii"), newline=""))

def dimensions():
    originals = pinned(HERE / "witness" / "axis_inputs.txt", DIMS)
    data = {int(t, 16): (int(n), int(m)) for t, n, m in
            (l.split() for l in originals.decode("ascii").splitlines())}
    require(len(data) == 97 and not data.keys() & LAST.keys(), "bad v28 size set")
    data.update(LAST)
    return data

def from_rom(name, path):
    data = pinned(path, ROM[name], 32768)
    require(len(data) == 32768, "ROM size")
    ref, *ptrs, marker = struct.unpack_from("<101H", data, TABLE - BASE)
    require(ref == TABLE and marker == 0xFE0F, f"{name} table sentinels")
    return data[FIRST-BASE:TABLE-BASE], ptrs

def from_projection(name, variant):
    # Only in-memory hashing of the read-only map segment; never emits an image.
    buf, ptrs = bytearray(), []
    require(len(variant["maps"]) == 99, "incomplete map list")
    for m in variant["maps"]:
        ptrs.append(int(m["header_cpu"], 16))
        for a in m["axes"]:
            ds = a["deltas_raw"]
            buf.extend([int(a["source_reg"], 16), len(ds), *ds])
        buf.extend(m["cells_raw"])
    return bytes(buf), ptrs

def interpolate(points, values, raw):
    # Integer truncation toward zero, including descending intervals.
    i = bisect_right(points, raw) - 1
    if i < 0:
        return values[0]
    if i >= len(points) - 1:
        return values[-1]
    delta = values[i + 1] - values[i]
    step = abs(delta) * (raw - points[i]) // (points[i + 1] - points[i])
    return values[i] + (step if delta >= 0 else -step)

def verify_extra(name, maps):
    archive = pinned(HERE / "witness" / (name + ".extra.csv"), EXTRA[name])
    count = 0
    for i, r in enumerate(rows(archive)):
        j, val = divmod(i, 256)
        require(j < 2, "bad DOT54 count")
        m = maps[97 + j]
        q = interpolate(m["axes"][0]["breakpoints_raw"],
                        [256 * v for v in m["cells_raw"]], val)
        require((r["table"].upper(), r["descriptor"].upper(), int(r["axis_raw"])) ==
                (m["header_cpu"], ("8268","82CA")[j], val), "bad DOT54 identity")
        require(int(r["errors"]) == 0 and int(r["oracle_q8"]) == int(r["actual_q8"]) == q
                and int(r["output_register"]) == (q if j else q >> 8), "DOT54 mismatch")
        count += 1
    require(count == 512, "incomplete DOT54")
    return count

def verify_f20a(name, maps, trace=None):
    m = maps[32]
    require(m["header_cpu"] == "F20A" and m["body_cpu"] == "F21B"
            and m["shape"] == [6, 7] and [a["source_reg"] for a in m["axes"]] == ["CD","CB"],
            "F20A view")
    y, x = [a["breakpoints_raw"] for a in m["axes"]]
    body = [v * 256 for v in m["cells_raw"]]
    cols = [[interpolate(x, body[p:p+7], cb) for p in range(0, 42, 7)] for cb in range(256)]
    h = hashlib.sha256()
    r = iter(rows(pinned(trace, F20A_CSV[name]))) if trace else None
    for cd in range(256):
        for cb in range(256):
            q = interpolate(y, cols[cb], cd)
            h.update(struct.pack("<BBHB", cd, cb, q, q >> 8))
            if r is not None:
                rec = next(r, None)
                require(rec is not None and tuple(int(rec[k]) for k in
                        ("cd","cb","vm_q8","oracle_q8","ram4663")) == (cd, cb, q, q, q >> 8),
                        f"{name} F20A archive row mismatch at {cd},{cb}")
    require(r is None or next(r, None) is None, "extra F20A rows")
    require(h.hexdigest() == F20A_NORM[name], "unexpected F20A normalized hash")
    return h.hexdigest()

def project(name, span, ptrs, dims):
    require(len(span) == TABLE - FIRST and sha(span) == SPAN[name], f"{name} span")
    require(ptrs == sorted(dims) and len(ptrs) == 99 and
            sha(struct.pack("<99H", *ptrs)) == SLOTS, f"{name} slots")
    records = list(rows(pinned(HERE / "witness" / (name + ".axes.csv"), AXES[name])))
    witnesses = {(int(r["table_cpu"],16), int(r["ordinal"])): r for r in records}
    require(len(records) == len(witnesses) == 123, f"{name} v28 axis count")
    maps = []
    for index, start in enumerate(ptrs, 1):
        cursor = start - FIRST
        n, m = dims[start]
        axes = []
        for axis_i, count in enumerate([n] if m == 1 else [n, m]):
            reg, length = span[cursor:cursor+2]
            require(count == length, f"{name} axis length")
            ds = list(span[cursor+2:cursor+2+length])
            points = [256 - sum(ds[i:]) for i in range(length)]
            require(len(ds) == length and 0 <= points[0] <= points[-1] <= 255 and
                    all(a < b for a,b in zip(points,points[1:])), "axis knots")
            if index <= 97:
                w = witnesses.pop((start, axis_i))
                require((int(w["axis_cpu"],16), int(w["var"],16), int(w["points"]),
                         int(w["origin_native"]), list(map(int, w["breakpoints"].split())), w["pass"])
                        == (cursor + FIRST, reg, count, points[0], points, "1"),
                        f"{name} v28 axis {index}/{axis_i}")
            else:
                require(reg == {98:0xD4,99:0xC9}[index], "DOT54 axis register")
            axes.append(dict(header_cpu=HEX(cursor+FIRST), source_reg=f"{reg:02X}",
                             deltas_raw=ds, breakpoints_raw=points))
            cursor += 2 + length
        end = cursor + n * m
        require((ptrs+[TABLE])[index] == FIRST + end, "overlap or gap")
        payload = span[cursor:end]
        require(len(payload) == n*m, "body length")
        views = [dict(shape=[n,m], role="STORAGE_LAYOUT")]
        if start == 0xF838:
            views.append(dict(shape=[8,1], role="ALTERNATE_USE_REPORTED_V28_V47",
                              body_cpu=None, verified_for_edit=False))
        maps.append(dict(id=f"{ROM[name]}:{index}", index=index, slot_cpu=HEX(TABLE + 2*index),
                         header_cpu=HEX(start), body_cpu=HEX(FIRST+cursor),
                         end_cpu_exclusive=HEX(FIRST+end), offset=FIRST+cursor-BASE,
                         shape=[n,m], layout="row-major", width=1, raw_type="uint8",
                         axes=axes, cells_raw=list(payload), body_sha256=sha(payload),
                         views=views, label=None, unit=None, editable=False,
                         axis_evidence="v28" if index<=97 else "DOT54"))
    require(not witnesses, "unused v28 axis")
    counts = dict(maps=len(maps), one_dimensional=sum(m["shape"][1]==1 for m in maps),
                  two_dimensional=sum(m["shape"][1]>1 for m in maps),
                  body_cells=sum(len(m["cells_raw"]) for m in maps),
                  axes=sum(len(m["axes"]) for m in maps), span_bytes=len(span))
    require(list(counts.values()) == [99,73,26,1565,125,2514], "unexpected counts")
    return dict(rom_sha256=ROM[name], span_sha256=SPAN[name], counts=counts, maps=maps,
                provenance="UNKNOWN" if name == "cfaf" else "7951_AT")

def example(variants):
    b25 = variants["b25"]
    m = b25["maps"][32]
    require(m["body_sha256"] == "856f5b696702be208252d302891d5eb43ad54d609d421f6b45871dd6b556fe9f",
            "B25 F20A SHA")
    src = (f"docs_ledger/v28/b25.csv SHA256 {F20A_CSV['b25']}; "
           f"B25 F21B body SHA256 {m['body_sha256']}; 65536/65536 raw interpolation only")
    exmap = dict(id=m["header_cpu"], offset=m["offset"], layout=m["layout"], shape=m["shape"],
                 axes=[dict(id=ax["source_reg"],raw=ax["breakpoints_raw"]) for ax in m["axes"]],
                 width=1, endian="big", signed=False, evidence=dict(level="verified",source=src))
    return dict(schema="motronic.catalog.v1", read_only=True, synthetic=False,
                rom_sha256=b25["rom_sha256"], maps=[exmap])

def comparison(lhs, rhs):
    out = []
    for a,b in zip(lhs["maps"],rhs["maps"]):
        require(a["index"]==b["index"] and a["shape"]==b["shape"] and
                a["header_cpu"]==b["header_cpu"], "incompatible shapes")
        axes = a["axes"] != b["axes"]
        diff = sum(i!=j for i,j in zip(a["cells_raw"],b["cells_raw"]))
        if axes or diff:
            out.append(dict(index=a["index"],header_cpu=a["header_cpu"],
                            axes_changed=axes,body_changed=bool(diff),
                            changed_storage_positions=diff,aligned_raw_knots=not axes))
    return dict(total_maps=99,changed_maps=len(out),maps_with_axis_changes=sum(r["axes_changed"] for r in out),
                maps_with_body_changes=sum(r["body_changed"] for r in out),
                changed_storage_positions=sum(r["changed_storage_positions"] for r in out),
                changes=out)

def build(roms=None, trace_dir=None, projection=None):
    dims = dimensions()
    variants, verified = {}, {}
    for name in KEYS:
        if roms:
            span, entries = from_rom(name,roms[name])
        else:
            span, entries = from_projection(name,projection["variants"][name])
        variants[name] = v = project(name, span, entries, dims)
        verified[name] = dict(rom_sha256=ROM[name], span_sha256=sha(span), counts=v["counts"],
            v28_axis_matches=123, DOT54_raw_matches=verify_extra(name,v["maps"]),
            F20A_raw_matches_by_normalized_digest=65536, F20A_csv_sha256=F20A_CSV[name],
            F20A_normalized_sha256=verify_f20a(name,v["maps"],
                trace_dir/(name+".csv") if trace_dir is not None else None))
    catalog = dict(schema=SCHEMA, structural_only=True, editable=False,
                   ecu_family="Bosch Motronic 3.1 / 405", scope="PINNED_ROM_RAW_ONLY",
                   geometry="STORAGE_NOT_ENGINEERING_UNITS", address_base_cpu=HEX(BASE),
                   span_cpu=[HEX(FIRST),HEX(TABLE)], slot_span_cpu=[HEX(TABLE+2),HEX(STOP)],
                   slot_span_sha256=SLOTS, variants=variants)
    diffs = {f"b25_vs_{k}":comparison(variants["b25"],variants[k]) for k in ("b20","cfaf")}
    for key, expectation in [("b25_vs_b20",(84,78,83,1184)), ("b25_vs_cfaf",(5,1,5,10))]:
        require(tuple(diffs[key][p] for p in ("changed_maps","maps_with_axis_changes",
                "maps_with_body_changes","changed_storage_positions")) == expectation,
                f"comparison drift {key}")
    report = dict(status="PASS",evidence="STATIC_STRUCTURAL_ONLY",new_vm_runs=0,
                  physical_measurements=0,editable_maps=0,variants=verified,
                  projection_sha256=sha(dump(catalog)),slot_span_sha256=SLOTS,
                  compare={k:{a:b for a,b in r.items() if a!="changes"} for k,r in diffs.items()})
    return {"catalog.json":dump(catalog), "comparison.json":dump(diffs),
            "b25_readonly_example.json":dump(example(variants)), "report.json":dump(report)}

def check(original, outputs):
    for file,content in outputs.items():
        require(content==original[file], f"{file} mismatch")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for k in KEYS:
        parser.add_argument("--"+k,type=Path,help="Original 32 KiB ROM only; provide all three variants.")
    parser.add_argument("--v28",type=Path,help="Optional originals: directory containing b25.csv, b20.csv, cfaf.csv")
    parser.add_argument("--out",type=Path,help="Fresh directory only. Requires all three ROMs.")
    args = parser.parse_args()
    roms = {k:getattr(args,k) for k in KEYS}
    if not any(roms.values()):
        roms = None
    else:
        require(all(roms.values()), "supply all three original ROMs")
    if args.out:
        require(roms, "--out requires all three original ROMs")
    projection = None if roms else json.loads((HERE/"catalog.json").read_bytes())
    outputs = build(roms,args.v28,projection)
    if args.out:
        args.out.mkdir(parents=False, exist_ok=False)
        for file, data in outputs.items():
            with (args.out/file).open("xb") as f:
                f.write(data)
    else:
        check({file:(HERE/file).read_bytes() for file in outputs}, outputs)
    print("PASS: 3 variants, 99 records / 125 axes / 1565 RAW cells each")
    print("Mode:", "3 SHA-pinned original ROMs" if roms else "bundled projection only; no original ROM read")
    print("F20A:", "archive row-by-row and digest" if args.v28 else "archive digest only")
    print("No new VM run, no edits, no physical validation.")
    for name,data in outputs.items():
        print(sha(data),name)

if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,KeyError,TypeError,IndexError,struct.error) as exc:
        print("FAIL:",exc,file=sys.stderr)
        sys.exit(1)

