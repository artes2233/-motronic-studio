#!/usr/bin/env python3
"""Qualify only the ordinary RAW-ADC component on exact archived M1.3/M1.1 images."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]

def sha(data):
    return hashlib.sha256(data).hexdigest()

def main():
    p = argparse.ArgumentParser()
    p.add_argument("probe", type=Path)
    p.add_argument("archive", type=Path)
    ns = p.parse_args()
    probe = ns.probe.resolve()
    archive = ns.archive.resolve()
    total_cases = total_conversions = m13 = m11 = 0
    first = None
    hashes = set()
    for kind, family, expected_count in (("m13_6c", "M1.3", 9), ("m11_6c", "M1.1", 10)):
        records = json.loads((ROOT / "studio/app/data" / f"{kind}_manifest.json").read_text(encoding="utf8"))
        assert len(records) == expected_count
        for rec in records:
            f = archive / rec["path"]
            data = f.read_bytes()
            digest = sha(data)
            assert len(data) == 32768 and digest == rec["sha"] and digest not in hashes
            hashes.add(digest)
            if first is None:
                first = data
            run = subprocess.run([str(probe), str(f)], capture_output=True, text=True, check=True)
            fields = dict(v.split("=", 1) for v in run.stdout.strip().split())
            assert fields["sha"] == digest and fields["family"] == family
            assert fields["ENGINE"] == "NOT_RUN" and fields["MASK"] == "NOT_USED"
            if family == "M1.3":
                assert fields["status"] == "RAW_ADC_COMPONENT_PASS"
                assert fields["cases"] == "1286" and fields["conversions"] == "6430"
                assert fields["sample_in"] == "00014080ff" and fields["sample_out"] == "00003f7ffe"
                assert fields["steps_min"] == "122" and fields["steps_max"] == "124"
                assert fields["cycles_min"] == "195" and fields["cycles_max"] == "197"
                m13 += 1
                total_cases += int(fields["cases"])
                total_conversions += int(fields["conversions"])
            else:
                assert fields["status"] == "BLOCKED_EXTERNAL_ADC" and fields["address"] == "be01"
                assert fields["steps"] == "7" and fields["cycles"] == "11" and fields["conversions"] == "0"
                m11 += 1
            assert f.read_bytes() == data
            print(rec["hw"], rec["sw"], run.stdout.strip())
    assert m13 == 9 and m11 == 10
    # Negative controls are temporary, never replace or touch the archive source.
    with tempfile.TemporaryDirectory(prefix="m13-adc-negative-") as t:
        mutant = Path(t) / "changed-input.bin"
        changed = bytearray(first)
        changed[-1] ^= 1
        mutant.write_bytes(changed)
        bad = subprocess.run([str(probe), str(mutant)], capture_output=True, text=True)
        assert bad.returncode == 2 and "unqualified_image" in bad.stderr and not bad.stdout
        mutant.write_bytes(first[:16384])
        bad = subprocess.run([str(probe), str(mutant)], capture_output=True, text=True)
        assert bad.returncode == 2 and "image_size" in bad.stderr and not bad.stdout
    print(f"PASS M1.3={m13} images, {total_cases} CPU component runs, {total_conversions} ADC conversions; M1.1={m11} blocked before MOVX; two negative controls; all source files unchanged; no mask or engine")

if __name__ == "__main__":
    main()

