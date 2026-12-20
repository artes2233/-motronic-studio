"""Rebuild the passive worker using only the pinned archived core sources."""
from pathlib import Path
import argparse,shutil,subprocess,tempfile
from launch import PINS,sha,write,need
from prepare import source
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dot49",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="m405-f0fc-rebuild-") as td:
        root=Path(td);rel=Path("m10_f0fc_r1/build_good")
        (root/rel.parent).mkdir()
        source(a.dot49.resolve(),root/rel)
        compiler=shutil.which("g++")
        need(compiler,"g++ unavailable")
        subprocess.run([compiler,"-O2","-fwrapv","-std=c++17",str(rel/"f0fc_readonly.cpp"),
                        "-o","f0fc_observer"],cwd=root,check=True)
        b=(root/"f0fc_observer").read_bytes()
        need(sha(b)==PINS["worker"],"worker build does not match Debian g++ 14.2.0-19 pin")
        write(a.out,b);a.out.chmod(0o500);print("EXACT_WORKER_BUILD",sha(b))
