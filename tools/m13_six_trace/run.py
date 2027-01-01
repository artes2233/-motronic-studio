"""Reproduce paired read-only traces on the nine archived samples."""
import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "studio/app/data"
MASK = ROOT / "firmware/m17/mask.bin"
MASK_SHA = "7091b4dea15a6c35b52609a3ac5db0f4f8196629f0bd2cd388b112c7e2396e62"
STAGES = "key crank idle settle settle2 settle3 part switch part2 load part3 cool part4 speed part5".split()
FIELDS = "rpm ram3b ram40 ram38 ram28 ram50 p1_2 p1_3 p1_5 fallback pc median38".split()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def verify(path, size, sha):
    raw = path.read_bytes()
    require(len(raw) == size and hashlib.sha256(raw).hexdigest() == sha, f"wrong input: {path}")


def lookup(profile):
    result = {}
    for m in profile["maps"]:
        start = m["addr"]
        for byte in range(start, start + m["rows"] * m["cols"]):
            require(byte not in result and 0 <= byte < 32768, f"invalid range at {byte}")
            result[byte] = start
    return result


def trace(exe, image, mode, index):
    output = subprocess.check_output([exe, image, MASK, mode], text=True, timeout=60)
    stages = {}
    for line in output.splitlines():
        kind, *args = line.split()
        if kind == "S":
            name, *values = args
            require(len(values) == len(FIELDS) and name not in stages, line)
            row = dict(zip(FIELDS, map(int, values)))
            maps, unknown = Counter(), {}
            stages[name] = (row, maps, unknown)
        elif kind == "U":
            addr, n = map(int, args)
            unknown[addr] = n
        elif kind == "R":
            pc, addr, n = map(int, args)
            # Exclude startup scans and reads outside the mask lookup routine.
            if pc in (0x498, 0x49e, 0x4a1) and (addr & 0x7fff) in index:
                maps[index[addr & 0x7fff]] += n
        else:
            raise ValueError(line)
    require(list(stages) == STAGES, "incomplete run")
    for name, (row, maps, unknown) in stages.items():
        require(sum(unknown.values()) == row["fallback"], name)
        if name in STAGES[6:]:
            require(maps and row["ram3b"] * 40 == row["rpm"], f"{image} {name} {row}")
    return stages


def compare(exe, image, index, ident, windows, changes):
    trial, control = (trace(exe, image, mode, index) for mode in ("aba", "control"))
    for name in STAGES[:7]:
        require(trial[name] == control[name], f"baseline mismatch: {image} {name}")
    for mode, run in (("aba", trial), ("control", control)):
        for name, (row, maps, unknown) in run.items():
            fallback = " ".join(f"{a:04X}={n}" for a, n in sorted(unknown.items()))
            windows.append([*ident, mode, name, *row.values(), fallback, len(maps)])
    for i in (7, 9, 11, 13):
        names = STAGES[i-1:i+2]
        effect = names[1]
        six = [run[name] for run in (trial, control) for name in names]
        if effect in ("load", "cool", "speed"):
            field = {"load": "ram40", "cool": "median38", "speed": "ram3b"}[effect]
            a, b, c, d, e, f = (s[0][field] for s in six)
            require(a == c == d == e == f and b != a, f"{image} {effect}: {a,b,c,d,e,f}")
        for start in sorted(set().union(*(s[1] for s in six))):
            counts = [s[1][start] for s in six]
            present = list(map(bool, counts))
            if present in ([False, True, False, False, False, False],
                           [True, False, True, True, True, True]):
                changes.append([*ident, effect, f"{start:04X}", *counts])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    records = json.loads((DATA / "m13_6c_manifest.json").read_text(encoding="utf8"))
    profiles = json.loads((DATA / "m13_6c_profiles.json").read_text(encoding="utf8"))
    indices = {p["id"]: lookup(p) for p in profiles}
    require(len(records) == len({r["sha"] for r in records}) == 9 and len(indices) == 7, "catalog")
    verify(MASK, 8192, MASK_SHA)
    for r in records:
        verify(args.archive / r["path"], 32768, r["sha"])
    windows, changes = [], []
    with tempfile.TemporaryDirectory() as scratch:
        exe = Path(scratch) / "trace"
        subprocess.run(["g++", "-O2", "-std=c++17", HERE / "trace.cpp", "-o", exe], check=True)
        for r in records:
            hw, sw = r["hw"][-3:], r["sw"][-4:]
            ident = [hw, sw, r["sha"][:12]]
            compare(exe, args.archive / r["path"], indices[f"m13_6c_{hw}_{sw}"], ident, windows, changes)
            print(*ident, "OK")
    args.output.mkdir(parents=True, exist_ok=True)
    for name, fields, rows in [
        ("windows", ["mode", "stage", *FIELDS, "fallback_hex", "tables"], windows),
        ("changes", "stage table_hex A1 B A2 control1 control2 control3".split(), changes),
    ]:
        with (args.output / (name + ".csv")).open("w", newline="", encoding="utf8") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(["hw", "sw", "sha12", *fields])
            writer.writerows(rows)
    print(len(windows), "windows,", len(changes), "table presence changes")


if __name__ == "__main__":
    main()
