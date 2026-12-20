"""Build and byte-verify the exact M16 model-only one-app archive."""
from pathlib import Path
import hashlib
import stat
import sys
import zipfile

EXEC = {
    "observer", "f20a_material/map_qualified", "f8ca_material/f8ca_vm_fixed",
    "f13a_material/f13a_observer", "f482_material/f482_fixed_observer", "paused_worker",
}
PROOF = "proof/f482_ui/"
PIN = {
    "START_RU.html": "f7b1d5185488adb7464ebe896e2d58a0b9eea68fd9cf4ee11e5a6b7f85716299",
    "serve.py": "f30294c2eebbda622894b2a9f55596459aa9260edda9d121cdfd64034b9e3fa2",
    "f482_lesson.py": "2baebabad96e9917afe1e8ce99da69c2d43ab02968951050eb46874aa2bfb4f7",
    "f482_material/f482_fixed_observer": "503b20ebf51950c12f95d2f62798cca2184774986e141c73601fba49a6514bf4",
    "f482_ui_pins.json": "531b6c43f455cf9210ac9d7c7a3cbdd4d087ae8e53a5a93ae8112ad9cc1168e2",
    "paused_worker": "db7896492b7f4e5bfc1406010757b331cf8a4181e8b28330407b36f51babed29",
    "proof/engine/capture.zip": "34114a6be4d58d807f56f49161d84adf892f55e7d70b16a21db0d0c186f45b30",
    "proof/paused_ui/capture.zip": "ddc2aef259c81752ecbb6dbca3162b3f010ea904dfd947113b8e3d5e34000167",
    "proof/paused_ui/launcher_receipt.json": "aaa35625e4edbebb32aa6c333324e742cb691edfd05dd5aed5d41161ea3ad1db",
    PROOF + "capture.zip": "8016806d023aea7cde3f2122605ef860a34cadd7ea7006e3e4dbd0a8cb3bcb1e",
    PROOF + "launcher_receipt.json": "18f684b9d934ee58b4824c5ad36ba3f96fd2bb97916d1186a459c31623347060",
    PROOF + "graph.json": "48b3aa48468e71222cb2db2ccbba140118004d1e9b8847b73b4a85b2f2228233",
    PROOF + "independent/f482_preflight_result.json": "b0855e30cbcee7f2f6f9dfb632e8b2c7173558ed9718cfb5717ca22ee3690ae7",
    PROOF + "independent/f482_integrated_guard_result.json": "63937447ba39c621db4c31e46b9797fe646f111c6b6942e73f365339290297e7",
    PROOF + "independent/f482_actual_http_process_result.json": "5d152148bb5c7d084a510be994b3e7c9be1bde7e271bc202a4e1728220976e0a",
    PROOF + "independent/f482_native_actual_result.json": "330f222fdccb10a15ee4938da42b4435b6a4c916828f508bb19ccd52872e4a1e",
    PROOF + "independent/f482_ui_actual_result.json": "6e3ea0f65ec681bfbad3bc323e167c9201c7d0e77dacf72c50207e67db17c24b",
}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def require(test, reason):
    if not test:
        raise ValueError(reason)

def pack(root, dst):
    root, dst = root.resolve(), dst.resolve()
    require(not dst.is_relative_to(root) and not dst.exists(), "need new ZIP outside the root")
    files = {}
    for path in root.rglob("*"):
        require(not path.is_symlink(), f"symlink: {path}")
        if path.is_file():
            name = path.relative_to(root).as_posix()
            require(not name.lower().endswith((".bin", ".pyc", ".exe")) and "MOCK" not in name and path.stat().st_size < 8*1024*1024, f"unexpected member: {name}")
            if name != "SHA256SUMS.txt":
                files[name] = path.read_bytes()
    require([n for n in files if n.endswith(".html")] == ["START_RU.html"], "not a one-page application")
    require(EXEC <= set(files), "missing executor")
    for name, digest in PIN.items():
        require(name in files and sha(files[name]) == digest, f"integrity pin failed: {name}")
    files["SHA256SUMS.txt"] = "".join(f"{sha(b)}  {n}\n" for n,b in sorted(files.items())).encode("ascii")
    (root/"SHA256SUMS.txt").write_bytes(files["SHA256SUMS.txt"])
    with zipfile.ZipFile(dst, "x") as zip_out:
        for name, data in sorted(files.items()):
            item = zipfile.ZipInfo(name, (1980,1,1,0,0,0))
            item.create_system = 3
            item.external_attr = (stat.S_IFREG | (0o755 if name in EXEC else 0o644)) << 16
            zip_out.writestr(item, data, compress_type=(zipfile.ZIP_STORED if name.endswith(".zip") else zipfile.ZIP_DEFLATED), compresslevel=6)
    with zipfile.ZipFile(dst) as zip_out:
        require(zip_out.testzip() is None and len(zip_out.namelist()) == len(set(zip_out.namelist())) == len(files), "ZIP CRC/roles")
        require(all(zip_out.read(n) == b for n,b in files.items()), "ZIP bytes not identical to input")
        require(set(n for n in zip_out.namelist() if zip_out.getinfo(n).external_attr >> 16 & 0o111) == EXEC, "ZIP executable set")
    print(f"PASS {len(files)} CRC/{len(files)-1} SHA; {dst.stat().st_size} bytes; SHA-256 {sha(dst.read_bytes())}")

if __name__ == "__main__":
    pack(*map(Path,sys.argv[1:]))
