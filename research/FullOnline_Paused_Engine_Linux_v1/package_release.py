"""Deterministic archive of the exact qualified paused-UI Full Online."""
from pathlib import Path
import hashlib,stat,sys,zipfile

EXEC={"observer","f20a_material/map_qualified","f8ca_material/f8ca_vm_fixed","f13a_material/f13a_observer","paused_worker"}
PIN={"START_RU.html":"276b2b14f8a1c03bd321079755e00ba08cb9d1363b0a3b6f84ae726d32332328",
     "serve.py":"cdae0a7ba05a5d6523d9e547e5ae8a997a38c245742311794653282718fdbd10",
     "paused_worker":"db7896492b7f4e5bfc1406010757b331cf8a4181e8b28330407b36f51babed29",
     "proof/engine/capture.zip":"34114a6be4d58d807f56f49161d84adf892f55e7d70b16a21db0d0c186f45b30",
     "proof/paused_ui/capture.zip":"ddc2aef259c81752ecbb6dbca3162b3f010ea904dfd947113b8e3d5e34000167",
     "proof/paused_ui/launcher_receipt.json":"aaa35625e4edbebb32aa6c333324e742cb691edfd05dd5aed5d41161ea3ad1db",
     "proof/paused_ui/independent/pause_ui_actual_result.json":"7e17269cf2d05697b0fe0695c9f168e55dd296bfa9013a270ad60bc4c84d02b8",
     "proof/paused_ui/independent/pause_ui_actual_replay.json":"ead2488d67249f9abff2dd714621e2b562516368429f0c16d6d1950c06f0306b"}
def h(b):return hashlib.sha256(b).hexdigest()
def pack(root,dst):
    f={}
    for p in root.rglob("*"):
        assert not p.is_symlink()
        if p.is_file():
            n=p.relative_to(root).as_posix()
            assert not n.endswith((".bin",".pyc",".exe")) and p.stat().st_size<8*1024*1024
            if n!="SHA256SUMS.txt":f[n]=p.read_bytes()
    assert [n for n in f if n.endswith(".html")]==["START_RU.html"]
    assert all(h(f[n])==v for n,v in PIN.items())
    f["SHA256SUMS.txt"]="".join(f"{h(b)}  {n}\n" for n,b in sorted(f.items())).encode("ascii")
    (root/"SHA256SUMS.txt").write_bytes(f["SHA256SUMS.txt"])
    with zipfile.ZipFile(dst,"x") as z:
        for n,b in sorted(f.items()):
            i=zipfile.ZipInfo(n,(1980,1,1,0,0,0));i.create_system=3
            i.external_attr=(stat.S_IFREG|(0o755 if n in EXEC else 0o644))<<16
            z.writestr(i,b,compress_type=zipfile.ZIP_STORED if n.endswith(".zip") else zipfile.ZIP_DEFLATED,compresslevel=6)
    with zipfile.ZipFile(dst) as z:
        assert len(z.namelist())==len(set(z.namelist()))==len(f) and not z.testzip()
        assert all(z.read(n)==b for n,b in f.items())
    print(f"PASS {len(f)} CRC/{len(f)-1} SHA; {dst.stat().st_size} bytes; SHA-256 {h(dst.read_bytes())}")
if __name__=="__main__":pack(*map(Path,sys.argv[1:]))
