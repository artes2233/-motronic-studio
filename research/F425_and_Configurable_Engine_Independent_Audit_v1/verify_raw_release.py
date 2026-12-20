#!/usr/bin/env python3
import argparse,io,json,stat,zipfile
from pathlib import Path
from native_adc_same_run import H,need
from verify_f425_native import OLD,pin
RAW="6b1b1c52b4f4ff4923dece89e518f2ff6631002d2f062b4f8d9e61a211a1f093"
REC="ae38674509fc4cb9c7be452c30581d184afb1bea04d4e8958d95a62be112b34b"
def checked(b,count,cap=30*1024*1024):
    z=zipfile.ZipFile(io.BytesIO(b))
    nn=z.namelist()
    need(len(nn)==len(set(nn))==count and
         all(not n.startswith("/") and ".." not in n.split("/") and not n.endswith("/") and not n.lower().endswith(".bin") and "\\" not in n for n in nn)
         and not any(stat.S_ISLNK(x.external_attr>>16) for x in z.infolist()) and sum(x.file_size for x in z.infolist())<=cap
         and z.testzip() is None,"bounded exact ZIP names, no binary firmware blobs, CRC")
    [m]=[n for n in nn if n in ("SHA256SUMS","SHA256SUMS.txt")]
    s={}
    for x in z.read(m).decode("ascii").splitlines():
        h,n=x.split(maxsplit=1);n=n.removeprefix("./").removeprefix("*")
        need(n not in s,"unique manifest name");s[n]=h
    need(set(nn)-{m}==set(s) and all(H(z.read(n))==h for n,h in s.items()),"full external ZIP member inventory")
    return z,s
def run(x):
    raw=pin(x.release,RAW)
    z,s=checked(raw,16)
    with z:
        d={**{f"native/{n}":f"run/native/{n}" for n in OLD},
           "receipt.json":"run/receipt.json","worker.stdout":"run/worker.stdout",
           **{n:"package/"+n for n in ("f425_observer","f425_readonly.cpp","input_tape.csv","prepare.py","launch.py")}}
        need(H(z.read("receipt.json"))==REC and all(z.read(k)==(x.source/v).read_bytes() for k,v in d.items()),
             "same recovered process receipt, observer logs and pinned source as independent detailed audit")
        r=json.loads(z.read("recovery_provenance.json"))
        print(json.dumps({"archive_sha256":H(raw),"archive_bytes":len(raw),"exact_capture_worker_and_recipe_roles":len(d),
             "CRC_entries":16,"SHA_entries":len(s),"current_receipt":REC,
             "contains_original_firmware":False,"source_compacted_recovery_provenance_fields":sorted(r),
             "no_vm_launch":True},indent=2,sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser(description="Reopen exact raw capture ZIP independently")
    p.add_argument("--release",type=Path,required=True)
    p.add_argument("--source",type=Path,required=True)
    run(p.parse_args())
