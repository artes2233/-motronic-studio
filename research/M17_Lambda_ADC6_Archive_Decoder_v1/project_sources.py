"""Build the compact exact projection of the existing DOT47 and primary bytes. Never executes a VM or a PRG."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

ROM_SHA = "57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK_SHA = "5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
PRG_SHA = "e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b"
RATIO_PRG_SHA = "08b6250ef200081d8f3d75f04516f09d4939d10e5610ab055b06d372f8ff386c"
DOT47_SHA = "88adde566b8d8a495d6427390215585cb8776fa06abbc866818d1d6a90c23168"
CASES = ("a6_400_b25", "a0_400_b25", "a6_800_b25")
ROLES = ("adc_conversions.csv", "adc_native.csv", "client.csv", "coverage.csv",
         "scanner_publish.csv", "serial.csv", "snapshot_read.csv", "summary.txt", "wire.csv")
BYTE_RANGES = (
    ("prg", "table_descriptor", 0x13061, 80),
    ("prg", "matrix_header", 0x9F28, 45),
    ("prg", "matrix_row_L_Sonde", 0xA063, 34),
    ("prg", "job_table_entry", 0x9B6C, 68),
    ("prg", "job_entry", 0x62D5, 15),
    ("prg", "adc_source_branch", 0x637B, 15),
    ("prg", "adc_request_and_reply_kind", 0x63FA, 85),
    ("prg", "ord_HL_word", 0x6496, 26),
    ("prg", "type1_affine_check", 0x64BA, 41),
    ("prg", "affine_conversion", 0x64E3, 50),
    ("prg", "result_value", 0x6583, 25),
    ("prg", "result_unit", 0x65AC, 25),
    ("mask", "serial_tx", 0x23E8, 3),
    ("mask", "adc_entry", 0x2B51, 28),
    ("mask", "direct_mux_split", 0x2B6D, 22),
    ("mask", "adc_and_reply", 0x2B83, 62),
    ("rom", "ordinary_scanner_first_slot", 0x8196, 4),
    ("rom", "ordinary_scanner_prior_result", 0xDAB8, 6),
    ("rom", "ordinary_scanner_word_pointer_and_store", 0xDAD7, 16),
)

def canon(x):
    return (json.dumps(x, sort_keys=True, ensure_ascii=True, indent=2) + "\n").encode("ascii")

def sha(data):
    return sha256(data).hexdigest()

def pin(path, expected, max_size):
    with path.open("rb") as fp:
        data = fp.read(max_size + 1)
    if len(data) > max_size or sha(data) != expected:
        raise ValueError(f"wrong source: {path.name}")
    return data

def zipped(files):
    fp = io.BytesIO()
    with zipfile.ZipFile(fp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in sorted(files.items()):
            rec = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            rec.compress_type = zipfile.ZIP_DEFLATED
            rec.external_attr = 0o100644 << 16
            z.writestr(rec, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return fp.getvalue()

def source_projection(dot47, prg, mask, rom):
    inputs = {
        "prg": (pin(prg, PRG_SHA, 118169), 0, PRG_SHA),
        "mask": (pin(mask, MASK_SHA, 8192), 0x2000, MASK_SHA),
        "rom": (pin(rom, ROM_SHA, 32768), 0x8000, ROM_SHA),
    }
    # Read-only static byte interpretation; do not run an EDIABAS job.
    reads, origin = {}, {}
    rows = {"schema": "motronic405-m17-raw-byte-slices.v1", "sources": {
        k: {"length": len(v[0]), "sha256": v[2]} for k, v in inputs.items()}, "slices": {}}
    for kind, name, address, length in BYTE_RANGES:
        binary, base, _ = inputs[kind]
        raw = binary[address - base:address - base + length]
        view = bytes(x ^ 0xF7 for x in raw) if kind == "prg" else raw
        rows["slices"][name] = {
            "source": kind, "address_hex": f"{address:04x}", "file_offset": address - base,
            "length": length, "raw_hex": raw.hex(), "decoded_hex": view.hex(),
        }
    # Verify the complete source's SHA before extracting only named members.
    parent = pin(dot47, DOT47_SHA, 5_206_595)
    with zipfile.ZipFile(io.BytesIO(parent)) as z:
        take = ["coord47/inputs.sha256"]
        take += [f"coord47/{case}/{role}" for case in CASES for role in ROLES]
        for path in take:
            data = z.read(path)
            reads[path] = data
            origin[path] = {"parent_member": path, "sha256": sha(data), "length": len(data)}
        extra = {}
        for case in CASES:
            variant = case.removesuffix("_b25")
            scenario = f"coord47/{variant}.scenario.csv"
            data = z.read(scenario)
            anchors = [{"line": i, "row": line.decode("ascii")} for i, line in enumerate(data.splitlines(), 1)
                       if line.startswith((b"0;ADC;0;", b"0;ADC;6;"))]
            if len(anchors) != 2:
                raise ValueError("missing original stimulus bytes")
            extra[case] = {"member": scenario, "length": len(data), "sha256": sha(data), "initial_relevant_rows": anchors}
    slices = canon(rows)
    reads["native_byte_slices.json"] = slices
    origin["native_byte_slices.json"] = {"direct_binary_sources": {k: v[2] for k, v in inputs.items()},
                                         "sha256": sha(slices), "length": len(slices)}
    reads["SOURCE_PROJECTION.json"] = canon({
        "schema": "motronic405-m17-archive-projection.v1",
        "kind": "ARCHIVED_STOCK_VM_TRACE_PROJECTION",
        "parent_archive_sha256": DOT47_SHA, "cases": CASES,
        "original_stimulus_refs": extra, "members": origin,
        "fresh_vm_runs": 0, "physical_sessions": 0,
    })
    return zipped(reads), reads

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dot47", required=True, type=Path)
    ap.add_argument("--prg", required=True, type=Path)
    ap.add_argument("--mask", required=True, type=Path)
    ap.add_argument("--rom", required=True, type=Path)
    ap.add_argument("--output", required=True, type=Path)
    a = ap.parse_args()
    data, roles = source_projection(a.dot47, a.prg, a.mask, a.rom)
    with a.output.open("xb") as f:
        f.write(data)
    print(f"{sha(data)} {len(data)} bytes, {len(roles)} exact/typed roles, 0 new VM, {a.output.name}")

if __name__ == "__main__":
    main()
