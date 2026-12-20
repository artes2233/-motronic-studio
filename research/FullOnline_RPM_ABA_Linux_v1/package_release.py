"""Reproducible local packaging for the tested scheduled RPM A/B/A Motronic bundle."""
from pathlib import Path
import hashlib,sys,zipfile,stat

def sha(b):return hashlib.sha256(b).hexdigest()

def pack(root,dst):
    assert root.is_dir() and not dst.exists()
    found={p.relative_to(root).as_posix():p for p in root.rglob("*") if p.is_file()}
    assert not any(p.is_symlink() or p.suffix in (".bin",".pyc") or "mask.bin" in p.name for p in found.values())
    assert {"serve.py","START_RU.html","proof/capture.zip","proof/launcher_receipt.json","proof/witness.json"}<=set(found)
    assert [n for n in found if n.endswith(".html")]==["START_RU.html"]
    payload={n:p.read_bytes() for n,p in found.items() if n!="SHA256SUMS.txt"}
    manifest="".join(f"{sha(v)}  {n}\n" for n,v in sorted(payload.items())).encode("ascii")
    (root/"SHA256SUMS.txt").write_bytes(manifest)
    payload["SHA256SUMS.txt"]=manifest
    with zipfile.ZipFile(dst,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name,data in sorted(payload.items()):
            zi=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));zi.create_system=3
            mode=0o755 if name in ("observer","f20a_material/map_qualified","f8ca_material/f8ca_vm_fixed") else 0o644
            zi.external_attr=(stat.S_IFREG | mode)<<16
            z.writestr(zi,data,compress_type=zipfile.ZIP_STORED if name.endswith(".zip") else zipfile.ZIP_DEFLATED,compresslevel=6)
    with zipfile.ZipFile(dst) as z:
        assert len(z.namelist())==len(set(z.namelist()))==len(payload)
        assert z.testzip() is None
        assert all(z.read(n)==b for n,b in payload.items())
        assert sha(z.read("proof/capture.zip"))=="8de88c81ce7d034dc76b1473cb1d0889405f6f703bb9abfb0e0399cf03166137"
        assert sha(z.read("START_RU.html"))=="b14e4f63d589f479bf856335b7d82d1d6e9f65473d4ec6be8c6b5e555d122079"
    print(f"PASS {len(payload)} members CRC/SHA; {dst.stat().st_size} bytes; SHA256 {sha(dst.read_bytes())}")

if __name__=="__main__":pack(Path(sys.argv[1]),Path(sys.argv[2]))
