"""Rebuild only the pinned Linux read-view observer, never load or alter an image."""
from pathlib import Path
import argparse,shutil,subprocess,tempfile
from launch import PINS,sha,save,expect
from prepare import build
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("m10","dot49","out"):p.add_argument("--"+k,required=True,type=Path)
    a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="f13a-qualified-rebuild-") as td:
        r=Path(td);rel=Path("m11_f13a_r1/build");(r/rel.parent).mkdir()
        build(a.m10,a.dot49,r/rel)
        c=shutil.which("g++");expect(c,"exact compiler required")
        subprocess.run([c,"-O2","-fwrapv","-std=c++17",str(rel/"f0fc_readonly.cpp"),"-o","rebuilt"],
                       cwd=r,check=True)
        b=(r/"rebuilt").read_bytes()
        expect(sha(b)==PINS["worker"],"exact Debian 14.2.0-19 build SHA mismatch")
        save(a.out,b);a.out.chmod(0o500)
        print("EXACT_OBSERVER_BUILD_SHA",sha(b))
