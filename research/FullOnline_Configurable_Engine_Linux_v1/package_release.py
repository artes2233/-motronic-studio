"""Deterministic one-app archive from the exact qualified engine release."""
from pathlib import Path
import hashlib,stat,sys,zipfile

EXEC={"observer","f20a_material/map_qualified","f8ca_material/f8ca_vm_fixed","f13a_material/f13a_observer"}
PIN={"START_RU.html":"467e226de83f4ae07c9347dd0a59bea53fce3d25db6ab2feeb7d0e2549db8830",
     "serve.py":"7aa85b15bd0a2a6f4e27326d63786e0ce4c644784c02b9e7db20fa7c9ada33c1",
     "proof/engine/capture.zip":"34114a6be4d58d807f56f49161d84adf892f55e7d70b16a21db0d0c186f45b30",
     "proof/engine/launcher_receipt.json":"0d3dbad4bd9c2e417b7634db716ef6defc4825969c8836c17f68778ded288999"}
def h(b):return hashlib.sha256(b).hexdigest()
def pack(root,dst):
    f={}
    for x in root.rglob("*"):
        assert not x.is_symlink()
        if x.is_file():
            n=x.relative_to(root).as_posix()
            assert x.suffix not in (".bin",".pyc") and "mask.bin" not in n and x.stat().st_size<8*1024*1024
            if n!="SHA256SUMS.txt":f[n]=x.read_bytes()
    assert [n for n in f if n.endswith(".html")]==["START_RU.html"]
    assert all(h(f[n])==want for n,want in PIN.items())
    f["SHA256SUMS.txt"]="".join(f"{h(b)}  {n}\n" for n,b in sorted(f.items())).encode("ascii")
    (root/"SHA256SUMS.txt").write_bytes(f["SHA256SUMS.txt"])
    with zipfile.ZipFile(dst,"x") as z:
        for n,b in sorted(f.items()):
            i=zipfile.ZipInfo(n,(1980,1,1,0,0,0));i.create_system=3
            i.external_attr=(stat.S_IFREG|(0o755 if n in EXEC else 0o644))<<16
            z.writestr(i,b,compress_type=zipfile.ZIP_STORED if n.endswith(".zip") else zipfile.ZIP_DEFLATED,compresslevel=6)
    with zipfile.ZipFile(dst) as z:
        assert len(z.namelist())==len(set(z.namelist()))==len(f)
        assert z.testzip() is None and all(z.read(n)==b for n,b in f.items())
    print(f"PASS {len(f)} ZIP members CRC; {len(f)-1} member hashes; {dst.stat().st_size} bytes; SHA256 {h(dst.read_bytes())}")

if __name__=="__main__":pack(*map(Path,sys.argv[1:]))
