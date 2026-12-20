"""Reproducible compact local addon, no firmware and no new HTML/Application."""
from pathlib import Path
import hashlib,stat,sys,zipfile

def h(b):return hashlib.sha256(b).hexdigest()
def pack(root,dst):
    bins={"paused_worker":"db7896492b7f4e5bfc1406010757b331cf8a4181e8b28330407b36f51babed29",
          "proof/capture.zip":"59463be8ef3fbeb0cbb24caa4983c27a92e48a45ca56ede7e4c8764eae1c10e8",
          "proof/launcher_receipt.json":"4717c1228eb4ac094b62723bad984cf428c525e1d24f333cd19ab8e71805619c",
          "source/paused_worker.cpp":"d6413869b223cd6c1aaba902dce1e024567167603755270294f1ab37ef5bbbf5",
          "proof/independent/pause_actual_result.json":"bf5c56204007fded6c7070a7d9172a01beccc119e615a5b87564aea6bb221cef"}
    f={}
    for p in root.rglob("*"):
        assert not p.is_symlink()
        if p.is_file():
            n=p.relative_to(root).as_posix()
            assert not n.endswith((".bin",".pyc",".html",".exe")) and p.stat().st_size<4*1024*1024
            if n!="SHA256SUMS.txt":f[n]=p.read_bytes()
    assert all(h(f[n])==pin for n,pin in bins.items())
    f["SHA256SUMS.txt"]="".join(f"{h(b)}  {n}\n" for n,b in sorted(f.items())).encode()
    (root/"SHA256SUMS.txt").write_bytes(f["SHA256SUMS.txt"])
    with zipfile.ZipFile(dst,"x") as z:
        for n,b in sorted(f.items()):
            i=zipfile.ZipInfo(n,(1980,1,1,0,0,0));i.create_system=3
            i.external_attr=(stat.S_IFREG|(0o755 if n=="paused_worker" else 0o644))<<16
            z.writestr(i,b,compress_type=zipfile.ZIP_STORED if n.endswith(".zip") else zipfile.ZIP_DEFLATED,compresslevel=6)
    with zipfile.ZipFile(dst) as z:assert len(z.namelist())==len(set(z.namelist()))==len(f) and z.testzip() is None and all(z.read(n)==b for n,b in f.items())
    print(f"PASS {len(f)} CRC/{len(f)-1} SHA; {dst.stat().st_size} bytes; SHA-256 {h(dst.read_bytes())}")
if __name__=="__main__":pack(*map(Path,sys.argv[1:]))
