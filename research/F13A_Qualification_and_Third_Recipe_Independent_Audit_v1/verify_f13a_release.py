#!/usr/bin/env python3
"""Independent frozen qualification and exact known artifacts integrity checks."""
import argparse, io, json, re, stat, zipfile
from pathlib import Path
from f13a_oracle import H, need, REQUIRED
from verify_f13a_qualification import pin
QUAL="4b8014dda96c0eb2d73d4628848545f4c275f8f8653de566dfb2132776c01501"
WITNESS="77c384ed08c3093a63d5c01ba1d7660d20a0a28c7843266d89aaefbc14d94319"

def checksummed_zip(blob,entries,limit):
    z=zipfile.ZipFile(io.BytesIO(blob))
    nn=z.namelist()
    need(len(nn)==len(set(nn))==entries and all(not x.startswith("/") and ".." not in x.split("/") and
        not x.endswith("/") and not x.lower().endswith(".bin") and "\\" not in x for x in nn),"exact regular safe names, no ROM .bin")
    need(sum(i.file_size for i in z.infolist())<=limit and
         not any(stat.S_ISLNK(i.external_attr>>16) for i in z.infolist()) and z.testzip() is None,"bounded archive and all CRCs")
    [m]=[n for n in nn if n in ("SHA256SUMS","SHA256SUMS.txt")]
    sums={}
    for line in z.read(m).decode("ascii").splitlines():
        h,n=re.split(r"\s+",line,1);n=n.removeprefix("./").removeprefix("*")
        need(n not in sums and re.fullmatch(r"[a-f0-9]{64}",h),"well-formed exact SHA manifest")
        sums[n]=h
    need(set(nn)-{m}==set(sums) and all(H(z.read(n))==h for n,h in sums.items()),"all manifest bytes independently checked")
    return z,sums

def verify(a):
    raw=pin(a.release,QUAL)
    with checksummed_zip(raw,38,4*1024*1024)[0] as z:
        files=["capture/receipt.json","capture/A.stdout","capture/B.stdout"] + [
          "capture/"+k+"/"+n for k in ("A","B") for n in sorted(REQUIRED)]
        roles=["f13a_observer","f13a_recipe.inc","input_tape.csv","launch.py","prepare.py","f13a_native.py","verify.py","witness.json"]
        need(all(z.read(n)==(a.source/n).read_bytes() for n in files) and
             all(z.read(n)==(a.source/"package"/n).read_bytes() for n in roles) and H(z.read("witness.json"))==WITNESS,
             "pinned released receipt, native rows, stdout, worker and matching sources")
    return {"release_zip_sha256":QUAL,"qualification_witness_sha256":WITNESS,"crc_members":38,"sha_members":37,
           "exact_audited_capture_roles":len(files),"exact_code_and_witness_roles":len(roles),"has_rom_bin":False,"additional_vm_run":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--release",type=Path,required=True)
    p.add_argument("--source",type=Path,required=True)
    print(json.dumps(verify(p.parse_args()),indent=2,sort_keys=True))
if __name__=="__main__":main()
