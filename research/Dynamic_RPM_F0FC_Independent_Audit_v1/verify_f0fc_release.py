#!/usr/bin/env python3
"""Match the frozen release to the actual audited F0FC observer process."""
import argparse, hashlib, io, json, re, zipfile
from pathlib import Path
from verify_f0fc_native import RUN_RECEIPT, WORKER, HARNESS, CUT_TAPE, SOURCE_FILES
H=lambda data:hashlib.sha256(data).hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--release",type=Path,required=True)
    p.add_argument("--sha",required=True)
    p.add_argument("--source",type=Path,required=True)
    a=p.parse_args()
    b=a.release.read_bytes()
    assert H(b)==a.sha and 0<len(b)<4*1024*1024
    sizes=0
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        names=z.namelist()
        assert len(set(names))==len(names)
        sizes=sum(x.file_size for x in z.infolist())
        assert sizes<4*1024*1024 and z.testzip() is None and not any(n.lower().endswith(".bin") for n in names)
        sums=[n for n in names if n.rsplit("/",1)[-1] in ("SHA256SUMS","SHA256SUMS.txt")]
        assert len(sums)==1, sums
        s=sums[0]
        root=s.removesuffix(s.rsplit("/",1)[-1])
        pins={}
        for line in z.read(s).decode("ascii").splitlines():
            h,n=re.split(r"\s+",line,1)
            n=root+n.removeprefix("./")
            assert n not in pins
            pins[n]=h
        assert set(pins)==set(names)-{s} and all(H(z.read(n))==d for n,d in pins.items())
        good={}
        def member(name,value):
            [k]=[n for n in names if (n==name or n.endswith("/"+name)) and pins.get(n)==value]
            good[name]=k
            return z.read(k)
        source=member("receipt.json",RUN_RECEIPT)
        r=json.loads(source)
        assert source==(a.source/"run/receipt.json").read_bytes()
        for n in sorted(SOURCE_FILES):
            assert member(n,r["member_inventory"][n]["sha256"])==(a.source/"run/native"/n).read_bytes()
        assert member("worker.stdout",r["worker_stdout"]["sha256"])==(a.source/"run/worker.stdout").read_bytes()
        member("f0fc_observer",WORKER)
        member("f0fc_readonly.cpp",HARNESS)
        member("input_tape.csv",CUT_TAPE)
    print(json.dumps({"release_sha256":a.sha,"name":a.release.name,"file_bytes":len(b),
     "crc_verified_entries":len(names),"checksummed_entries_verified":len(pins),
     "direct_audited_proof_roles":good,"no_exported_bin":True},indent=2,sort_keys=True))
if __name__=="__main__":main()
