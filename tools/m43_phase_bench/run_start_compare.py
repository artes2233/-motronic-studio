"""Reproduce bounded, passive CPU startup comparison. No serial traffic or engine start."""
import argparse
import hashlib
import pathlib
import re
import subprocess
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
p = argparse.ArgumentParser()
p.add_argument("mask", type=pathlib.Path)
p.add_argument("roms", type=pathlib.Path, nargs=5, help="276, late 277, 660, 661, 661 KAT, in order")
args = p.parse_args()
expected = [
    "7091b4dea15a6c35b52609a3ac5db0f4f8196629f0bd2cd388b112c7e2396e62",
    "c02ae83ed77a1f896307edce297d445ae7ae023e96bc4a4da0a0036840e02193",
    "31b3e1ecc69f2d3bf84f34e9c116440b125f85a58c51a738f91896edb1c408d6",
    "92307b09c3573b0b95fc925ecdabf13f4f28b5baa5565bf2eaed80a31c417daf",
    "50e30e78bf4af8ec78658d3a1c46cc979d68e56ee9a05e4c622abf59d5f0f530",
    "119440ac26873b94d871f5131676266c38193dd12895bccf5498c859e8df7a8c",
]
for f, digest in zip([args.mask, *args.roms], expected):
    if hashlib.sha256(f.read_bytes()).hexdigest() != digest:
        raise SystemExit(f"Input differs: {f.name}")
# The test copy of the CPU stops before any serial data access, rather than
# supplying a missing device or changing a firmware instruction.
src = (HERE.parent / "worker12/core51.inc").read_text()
guards = [
    ("u8 rd(u8 a) const { return a == SBUF ? (onSerialRead ? onSerialRead() : serialIn) :", 'u8 rd(u8 a) const { if(a == SBUF) throw Stop{"serial_boundary"}; return'),
    ("void wr(u8 a, u8 v) {", 'void wr(u8 a, u8 v) { if(a == SBUF) throw Stop{"serial_boundary"};'),
]
for original, guarded in guards:
    if src.count(original) != 1: 
        raise SystemExit("CPU source changed: review guard before running")
    src = src.replace(original, guarded)
with tempfile.TemporaryDirectory() as root:
    root = pathlib.Path(root)
    (root / "core51_guard.inc").write_text(src)
    exe = root / "start_compare"
    subprocess.run(["g++", "-std=c++17", "-O2", "-fsanitize=undefined", "-fno-sanitize-recover=all", "-I", str(root), str(HERE / "start_compare.cpp"), "-o", str(exe)], check=True)
    for mode in ("strict", "legacy_idle", "legacy_low"):
        for i, f in enumerate(args.roms):
            out = subprocess.check_output([str(exe), str(f), str(args.mask), mode], text=True).strip()
            print(out)
            fields = dict(re.findall(r"(\w+)=([^ ]+)", out))
            wanted = (76, 126, "unmodeled_external_input") if mode == "strict" else [
                (134661, 200000, "instruction_budget"), (5847, 8879, "unmodeled_external_input"),
                (6888, 10522, "unmodeled_external_input"), (6888, 10522, "unmodeled_external_input"), (6888, 10522, "unmodeled_external_input"),
            ][i]
            actual = (int(fields["completed"]), int(fields["cycles"]), fields["stop"])
            if actual != wanted or fields["unchanged"] != "1" or fields["engine_start"] != "NOT_RUN" or fields["dme_permission"] != "UNAVAILABLE" or fields["oem_chain"] != "UNKNOWN" or fields["source"] != "UNKNOWN":
                raise SystemExit(f"Unexpected result for {f.name}: {actual}")
print("PASS: 15 bounded CPU runs; engine start NOT_RUN; no OEM source, permission UNAVAILABLE")
