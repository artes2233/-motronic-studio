"""Reproducible local packaging for the tested three-experiment Motronic bundle."""
from pathlib import Path
import hashlib,sys,zipfile,stat

def sha(b):return hashlib.sha256(b).hexdigest()

def pack(root,dst):
    assert root.is_dir() and not dst.exists()
    found={p.relative_to(root).as_posix():p for p in root.rglob("*") if p.is_file()}
    assert not any(p.is_symlink() or p.suffix in (".bin",".pyc") or "mask.bin" in p.name for p in found.values())
    assert {"serve.py","START_RU.html","proof/capture.zip","proof/launcher_receipt.json","proof/reopened_witness.json"}<=set(found)
    assert [n for n in found if n.endswith(".html")]==["START_RU.html"]
    payload={n:p.read_bytes() for n,p in found.items() if n!="SHA256SUMS.txt"}
    manifest="".join(f"{sha(v)}  {n}\n" for n,v in sorted(payload.items())).encode("ascii")
    (root/"SHA256SUMS.txt").write_bytes(manifest)
    payload["SHA256SUMS.txt"]=manifest
    with zipfile.ZipFile(dst,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name,data in sorted(payload.items()):
            zi=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));zi.create_system=3
            mode=0o755 if name in ("observer","f20a_material/map_qualified","f8ca_material/f8ca_vm_fixed","f13a_material/f13a_observer") else 0o644
            zi.external_attr=(stat.S_IFREG | mode)<<16
            z.writestr(zi,data,compress_type=zipfile.ZIP_STORED if name.endswith(".zip") else zipfile.ZIP_DEFLATED,compresslevel=6)
    with zipfile.ZipFile(dst) as z:
        assert len(z.namelist())==len(set(z.namelist()))==len(payload)
        assert z.testzip() is None
        assert all(z.read(n)==b for n,b in payload.items())
        assert sha(z.read("proof/capture.zip"))=="524208d73811b722601f794c8eb238cee37b9177052d0815b7d8dfb81ef06764"
        assert sha(z.read("START_RU.html"))=="d4c3643dfab7f8b8cb6fba4d8f46d050d12c2f2e0f67587b18d5d9c82e4928c4"
    print(f"PASS {len(payload)} members CRC/SHA; {dst.stat().st_size} bytes; SHA256 {sha(dst.read_bytes())}")

if __name__=="__main__":pack(Path(sys.argv[1]),Path(sys.argv[2]))
