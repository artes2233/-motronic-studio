"""Exact archive admission for strictly bounded EML boot probes."""
import argparse
import hashlib
import json
import pathlib
import subprocess
from dataclasses import asdict
from eml_contract import native_inventory

SHA="b83c1ac95daab21272f8cfdf8b0133c75ec2471c72b9c47c90eff5a5ac1120d0"
ID=b"020500002325373553861403274M06"
def verify(path):
    d=pathlib.Path(path).read_bytes()
    if len(d)!=32768 or hashlib.sha256(d).hexdigest()!=SHA:
        raise ValueError("EML archive mismatch")
    if d[0x4b7a:0x4b7a+len(ID)]!=ID:
        raise ValueError("identification mismatch")
    return d
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--probe",required=True)
    p.add_argument("--rom",required=True)
    a=p.parse_args()
    before=verify(a.rom)
    run=subprocess.run([a.probe,a.rom],text=True,capture_output=True,check=True,timeout=15)
    expected=[
        "STRICT stop=FIRST_EXTERNAL_WRITE_UNMAPPED pc=46f7 instructions=5 generic_cycles=9 attempted_writes=1 device_effects=0 native_eml=NOT_RUN",
        "WRITE_INTENT pc=46f7 address=fd00 value=0 delivery=NONE",
        "TRACE_ONLY stop=UNINITIALIZED_INTERNAL_STATUS pc=65a5 instructions=17 generic_cycles=29 attempted_writes=4 device_effects=0 native_eml=NOT_RUN",
        "WRITE_INTENT pc=46f7 address=fd00 value=0 delivery=NONE",
        "WRITE_INTENT pc=46fb address=fb00 value=0 delivery=NONE",
        "WRITE_INTENT pc=4704 address=ef00 value=f5 delivery=NONE",
        "WRITE_INTENT pc=65a4 address=f700 value=b4 delivery=NONE",
        "PASS original EML archive generic CPU startup prefix; board mapping UNVERIFIED; no native throttle output",
    ]
    if run.stdout.splitlines()!=expected:
        raise RuntimeError("unexpected EML prefix outcome")
    if verify(a.rom)!=before:
        raise RuntimeError("input modified")
    print(run.stdout,end="")
    print(json.dumps({
        "file_identity":"EXACT_ARCHIVE_EML_1403274",
        "sha256":SHA,"architecture":"MCS51_8052_COMPATIBLE_ISA_EVIDENCE",
        "code_layout":"FLAT_0000_7FFF_CANDIDATE",
        "physical_mcu":"UNVERIFIED","clock":"UNVERIFIED","board_map":"UNVERIFIED",
        "strict_executed_instructions":5,"trace_only_instructions":17,
        "device_effects":0,"unknown_reads_supplied":0,
        "native_eml":"NOT_RUN","native_engine":"NOT_RUN",
        "connector":[asdict(r) for r in native_inventory()],
    },sort_keys=True))
if __name__=="__main__":main()
