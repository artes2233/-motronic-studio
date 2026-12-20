#!/usr/bin/env python3
"""Rebuild the exact host-only witness worker. Does not read either firmware file."""
from pathlib import Path
import argparse, hashlib, shutil, subprocess, tempfile
import prepare
from launch import PINS

BASE=Path(__file__).resolve().parent
def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--out",required=True,type=Path)
    a=a.parse_args()
    with tempfile.TemporaryDirectory(prefix="motronic-f8ca-rebuild-") as td:
        root=Path(td).resolve()
        rel=Path("m8_f8cb_r1/qualified_src")
        (root/rel.parent).mkdir()
        prepare.build(BASE/"upstream",root/rel,BASE/"f8ca_proof.inc",BASE/"anchor.inc")
        compiler=shutil.which("g++")
        if not compiler:raise SystemExit("g++ not found (exact SHA built with Debian 14.2.0-19)")
        cmd=[compiler,"-O2","-fwrapv","-std=c++17",str(rel/"bench_bounded.cpp"),"-o","f8ca_vm_fixed"]
        subprocess.run(cmd,cwd=root,check=True)
        b=(root/"f8ca_vm_fixed").read_bytes()
        digest=hashlib.sha256(b).hexdigest()
        if digest!=PINS["worker"]:raise SystemExit("rebuild SHA differs; expected Debian 14.2.0-19: "+digest)
        with a.out.open("xb") as f:f.write(b)
        a.out.chmod(0o500)
        print("EXACT_WORKER_SHA",digest)
if __name__=="__main__":main()
