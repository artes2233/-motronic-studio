"""Assemble the sole M16+archive M19 Linux release. No worker or network."""
import argparse
import hashlib
import io
import json
from pathlib import Path,PurePosixPath
import stat
import zipfile

PINS={
"M16":"e69c68a9fd8a49504935f66c9fe4ca6ec902c41b19e2c3a3a8b00508c5c7065a",
"M17":"bd7e0bd23d7110a55ba4224cd8a6824000d0467b4db3ad25dc1c6d6789f003ec",
"M19":"2d1ae8f86a7ea3202b416811a7a59d1c2ec83e90284f3a2a72fbdcb503a07f44",
"HTML0":"f7b1d5185488adb7464ebe896e2d58a0b9eea68fd9cf4ee11e5a6b7f85716299",
"HTML1":"55666f078ebce048ef2c8cd8379e493d358b707d64e664e9d23af4163cfbc0a8",
"HOST0":"f30294c2eebbda622894b2a9f55596459aa9260edda9d121cdfd64034b9e3fa2",
"HOST1":"0e63aa44c2787ea0def3cd5bc77df95ee52a82bb4895ebd7487c64c9f8ee4d5e",
"M17_VIEW":"8c7f4fbf72bb7c878b953547fd4ac333307f358d1f6779ac7347b9777e4419b6",
"M17_AUDIT":"88774091ddc29a1d8f1d2c1a0c3dfd7aa1976ad4b35e8a13456ee38263020602",
}
N="proof/archive_adc6/"
def sh(b):return hashlib.sha256(b).hexdigest()
def require(v,msg):
    if not v:raise ValueError(msg)
def grab(path,pin=None):
    b=path.read_bytes()
    require(len(b)<=8*1024*1024 and (pin is None or sh(b)==pin),"SOURCE_PIN:"+path.name)
    return b
def canon(x):return (json.dumps(x,sort_keys=True,ensure_ascii=True,indent=2,allow_nan=False)+"\n").encode("ascii")
def sum_file(f):return "".join(f"{sh(b)}  {n}\n" for n,b in sorted(f.items()) if n!="SHA256SUMS.txt").encode("ascii")
def build(args):
    work=Path(__file__).resolve().parent
    addition=work/"tests"
    base=grab(args.m16,PINS["M16"])
    m17=grab(args.m17,PINS["M17"])
    m19=grab(args.m19,PINS["M19"])
    cross=grab(args.crossmode,args.cross_sha)
    with zipfile.ZipFile(io.BytesIO(base)) as z:
        require(z.testzip() is None and len(z.namelist())==len(set(z.namelist()))==239,"M16_ROLES_OR_CRC")
        original={n:z.read(n) for n in z.namelist()}; modes={n:z.getinfo(n).external_attr>>16 for n in original}
    require(original["SHA256SUMS.txt"]==sum_file(original),"M16_MANIFEST")
    f=dict(original)
    require(sh(f["START_RU.html"])==PINS["HTML0"] and sh(f["serve.py"])==PINS["HOST0"],"M16_RUNTIME")
    html=grab(work/"START_RU.html",PINS["HTML1"]);host=grab(work/"serve.py",PINS["HOST1"])
    old_tag=('HTML_SHA="'+PINS["HTML0"]+'"').encode("ascii")
    new_tag=('HTML_SHA="'+PINS["HTML1"]+'"').encode("ascii")
    require(f["serve.py"].count(old_tag)==1 and host==f["serve.py"].replace(old_tag,new_tag,1),"HOST_CHANGED_OUTSIDE_HTML_SHA")
    require(html.count(b"<script")==f["START_RU.html"].count(b"<script")==9 and b'/api/mvp03/live-rpm/' not in html+host,"NEW_SCRIPT_OR_UNQUALIFIED_M18")
    require(html.count(b'id="m19ArchiveFile"')==1 and b'ARCHIVED_STOCK_VM_ONLY' in html,"NOT_EXACT_ARCHIVE_CARD")
    f.update({"START_RU.html":html,"serve.py":host,"README_ARCHIVE_ADC6_RU.md":grab(work/"README_ARCHIVE_ADC6_RU.md"),
         N+args.m17.name:m17,N+args.m19.name:m19,N+"independent_cross_mode.json":cross,
         N+"independent_m17_source.json":grab(args.m17_audit,PINS["M17_AUDIT"]),
         N+"package_m19_release.py":grab(work/"package_m19_release.py")})
    for p in sorted(addition.glob("*.json")):
        f[N+p.name]=grab(p,PINS["M17_VIEW"] if p.name=="verified_projection.json" else None)
    ui=json.loads(f[N+"accepted_ui_evidence.json"])
    require(ui["status"]=="PASS" and ui["actual_get"]==200 and ui["host_subprocess_guard_enabled"] and
         ui["new_VM_runs"]==ui["physical_sessions"]==ui["new_UI_fetches"]==ui["ownership_events_from_M19"]==0 and
         len(ui["verified_existing_archival_cases"])==3,"BAD_M19_SERVED_REGRESSION")
    require("m15_paused_ui_replay.json" in {p.name for p in addition.iterdir()} and
            "m16_f482_ui_replay.json" in {p.name for p in addition.iterdir()},"MISSING_OLD_MODE_REGRESSIONS")
    f[N+"release_provenance.json"]=canon({"schema":"motronic405-one-app-m16-m19-release.v1","base_sha256":PINS["M16"],
        "archive_m17_source_sha256":PINS["M17"],"archive_m19_addon_sha256":PINS["M19"],"archive_m19_view_sha256":PINS["M17_VIEW"],
        "runtime_html_sha256":PINS["HTML1"],"runtime_host_sha256":PINS["HOST1"],"independent_cross_mode_sha256":args.cross_sha,
        "M16_old_payload_count":239,"M16_roles_unchanged":236,
        "M16_roles_changed":["SHA256SUMS.txt","START_RU.html","serve.py"],"new_native_runs":0,"new_routes":0,
        "fresh_adc6":False,"live_rpm_candidate_packaged":False,"physical":False,"write_enabled":False,"transport_enabled":False})
    f["SHA256SUMS.txt"]=sum_file(f)
    changed={n for n,b in original.items() if f[n]!=b}
    require(changed=={"SHA256SUMS.txt","START_RU.html","serve.py"},"PRESERVE_M16_PAYLOADS")
    require([n for n in f if n.endswith(".html")]==["START_RU.html"] and not any("paused_rpm_worker" in n or "live_rpm_" in n for n in f),
            "M19_ONE_PAGE_M18_EXCLUDED")
    with zipfile.ZipFile(args.out,"x") as z:
        for n,b in sorted(f.items()):
            p=PurePosixPath(n)
            require(not p.is_absolute() and ".." not in p.parts,"ZIP_ROLE_PATH")
            x=zipfile.ZipInfo(n,(1980,1,1,0,0,0));x.create_system=3;x.external_attr=modes.get(n,stat.S_IFREG|0o644)<<16
            z.writestr(x,b,compress_type=zipfile.ZIP_STORED if n.endswith(".zip") else zipfile.ZIP_DEFLATED,compresslevel=6)
    raw=args.out.read_bytes()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(z.testzip() is None and len(set(z.namelist()))==len(z.namelist())==len(f),"ZIP_FINAL_SHAPE")
        require(all(z.read(n)==b for n,b in f.items()) and all(z.getinfo(n).external_attr>>16==modes[n] for n in modes),"ZIP_FINAL_BYTES_OR_EXECUTABLES")
    print(json.dumps({"status":"PASS","file":args.out.name,"size":len(raw),"sha256":sh(raw),"crc":len(f),
         "sha_members":len(f)-1,"M16_unchanged":len(original)-len(changed),"M16_changed":sorted(changed)},sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("m16","m17","m19","m17-audit","crossmode","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--cross-sha",required=True)
    build(p.parse_args())
