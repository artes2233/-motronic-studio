"""Read-only Windows Studio 1.3.6 map monitor preflight. Python 3.8+. No execution/extraction."""
import argparse, hashlib, json, re, stat, sys, zipfile
from pathlib import Path, PurePosixPath

BUILD = "70f23055d0b7d2329079bcda3956cd8ccc26c70f"
OVERLAY = "7fc4ad1832f3a91875dab3176cf5a879b91395bcb070f3ad8da17beb0ac72cd4"
B25 = "57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
WORKER = "2313cc1c81b1b1b8b6183b9bbf1a54ef797d29a03855edb4677572ce602fa4f4"
PIN = "src/MonitorPin.cs"
ROM = "runtime-win/"
APP = "MotronicStudio.exe"
MW = ROM+"MotronicMapWorker.exe"
FIXED = {
 APP: ("f31fe8a1fbfb109fa5ca1db9419ea6a2e3cb1dc38941522af816fc1476f2e6e3", 8000000, "CI run 50637318631 job 156249399596"),
 MW: (WORKER, 8000000, "CI job 156249399596 + BuildMonitor.cmd"),
 "data/7951-stock.bin": (B25, 32768, "Program.cs: default launch; MonitorWindow.cs: VerifyB25"),
 "data/catalog.json": ("15c46538f3a0f9ddac892ad341e17bf49ec5a4355d49c46788faaa8ea9e76e41",250000,"Layout.cs, Domain.cs, Release.cs"),
 "data/historic_b25_labels.json": ("3c13b0154919e10afc264cf868fda97f14ef39d31a8bf02e97335247c6e15a2f",128000,"Domain.cs/Catalog.LoadHistorical"),
 "data/tracker/body-index.csv": ("3d8a00616bd202a1b2e58a2dd391fd4af7468f7692c60862712d479833c82736",64000,"TrackerPanel.cs + MapTrackerEvidence.cs/MapBodyIndex.Open"),
 ROM+"scenarios.json": ("5bb1f2e7e2321a0a8281befa2ed1a063286a20247b7b048233c60a0c8f69e6b9",65536,"Codec.cs/R3Inputs.PlanSha"),
 ROM+"7951.bin": (B25,32768,"Domain.cs/Data.B25; Codec.cs/R3Inputs.Open"),
 ROM+"mask.bin": ("5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8",8192,"Domain.cs/Data.Mask"),
 ROM+"MotronicStockR3Worker.exe": ("40be46236a2a4cf5c3d922dd5f7f771f46bb0661df875afaf80652590f725ab4",8000000,"NativeWorkerPin.cs (not PacedSha)"),
 ROM+"DME31.prg": ("e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b",160000,"Domain.cs/Data.Prg"),
 ROM+"normal_dme31.json": ("fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60",30000,"Codec.cs/R3Inputs.MetaSha"),
 ROM+"stand_zero.boot.csv": ("416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83",4096,"MapMonitor.cs/Run"),
 ROM+"demo.boot.csv": ("d5e428b100008d42ef50c5678189dd82809e69e4f0ba3fe6ffe2398e32424009",4096,"pinned scenarios.json: cases.demo.boot_sha256"),
}
OPTIONAL=("data/stock-scalars.json","19b5805252ebe3491e7d6e89827d3aba4b2b7dc68b78307f3c177fb913a2749c",250000,"Release.LoadScalars: optional; if present must match")
OVER_FILES={APP:APP,MW:"MotronicMapWorker.exe",PIN:PIN}
def sha(data): return hashlib.sha256(data).hexdigest()
def islink(s):
    return stat.S_ISLNK(s.st_mode) or (getattr(s,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",1024))
def clean(name):
    if name and (name.startswith("/") or "\\" in name or ":" in name or any(p in ("",".","..") for p in name.split("/"))):
        raise ValueError("invalid relative path")
    return name
class Input:
    def __init__(self,path,prefix=""):
        self.z=None; self.path=Path(path).absolute() if path else None
        self.prefix=clean(prefix.strip("/")) if prefix and not prefix.startswith("/") else clean(prefix)
        if self.path is None: return
        for parent in (*reversed(self.path.parents),self.path):
            if islink(parent.lstat()): raise ValueError("linked input path")
        if self.path.is_dir(): return
        if not self.path.is_file() or self.path.stat().st_size>128*1024**2: raise ValueError("not a release ZIP under 128 MiB")
        self.z=zipfile.ZipFile(self.path)
        members=self.z.infolist()
        if len(members)>12000: raise ValueError("too many ZIP members")
        names=set()
        for i in members:
            name=clean(i.filename.rstrip("/")); key=name.casefold()
            if key in names: raise ValueError("ambiguous ZIP member: "+name)
            names.add(key)
        self.members={i.filename:i for i in members}
    def close(self):
        if self.z:self.z.close()
    def data(self,key,cap):
        name=clean("/".join(filter(None,(self.prefix,key))))
        if self.path is None: raise FileNotFoundError(name)
        if self.z:
            m=self.members.get(name)
            if m is None: raise FileNotFoundError(name)
            if m.is_dir() or (m.flag_bits&1) or stat.S_ISLNK(m.external_attr>>16) or not (0<m.file_size<=cap):
                raise ValueError("unsupported or oversized member")
            with self.z.open(m) as stream: b=stream.read(cap+1)
            if len(b)!=m.file_size: raise ValueError("size mismatch")
            return b
        p=self.path
        for part in PurePosixPath(name).parts:
            p=p/part
            if islink(p.lstat()): raise ValueError("linked member")
        if not p.is_file() or not (0<p.stat().st_size<=cap): raise ValueError("not a bounded regular file")
        with p.open("rb") as stream: b=stream.read(cap+1)
        if not b or len(b)>cap: raise ValueError("size mismatch")
        return b
def audit(base,overlay=None):
    rows=[]; evidence={}
    def get(key,cap):
        if overlay and key in OVER_FILES: return overlay.data(OVER_FILES[key],cap)
        return base.data(key,cap)
    def check(key,h,cap,source,optional=False):
        row={"file":key,"source":source,"expected_sha256":h}
        try:
            b=get(key,cap); row["size"]=len(b); actual=row["actual_sha256"]=sha(b)
            row["status"]="MATCH" if actual==h else "MISMATCH"
            if actual==h and key in (ROM+"scenarios.json",MW):evidence[key]=b
        except FileNotFoundError:row["status"]="OPTIONAL_ABSENT" if optional else "MISSING"
        except (ValueError,OSError,zipfile.BadZipFile,RuntimeError) as e:row.update(status="INVALID",detail=str(e))
        rows.append(row)
    for k,v in FIXED.items():check(k,*v)
    check(*OPTIONAL,optional=True)
    pinrow={"file":PIN,"source":"generated build receipt (optional at runtime); compiled build and worker are independently pinned","expected_worker_sha256":WORKER}
    try:
        b=get(PIN,4096)
        pat=r'\s*namespace\s+MotronicNative\s*\{\s*internal\s+static\s+class\s+MonitorPin\s*\{\s*internal\s+const\s+string\s+Sha\s*=\s*"([0-9a-f]{64})"\s*;\s*\}\s*\}\s*'
        hit=re.fullmatch(pat,b.decode("utf-8-sig"))
        pinrow["status"]="MATCH" if hit and hit[1]==WORKER and MW in evidence else "PIN_INCONSISTENT"
    except FileNotFoundError:pinrow["status"]="MISSING" if overlay else "OPTIONAL_ABSENT"
    except (ValueError,OSError,zipfile.BadZipFile,RuntimeError) as e:pinrow.update(status="INVALID",detail=str(e))
    rows.append(pinrow)
    if overlay:
        digest=sha(overlay.path.read_bytes()) if overlay.z else None
        rows.append(dict(file="[CI overlay ZIP]",expected_sha256=OVERLAY,actual_sha256=digest,status="MATCH" if digest==OVERLAY else "MISMATCH",source="GitHub Actions artifact 17370537799"))
    b=evidence.get(ROM+"scenarios.json")
    if b:
        try:
            d=json.loads(b.decode("utf-8-sig"))["cases"]["demo"]
            ok=d["boot_member"]=="demo.boot.csv" and d["boot_sha256"]==FIXED[ROM+"demo.boot.csv"][0]
        except (KeyError,ValueError,TypeError):ok=False
        rows.append(dict(file="[demo entry]",status="MATCH" if ok else "INVALID",source="demo boot digest from exact pinned scenario"))
    failed=[r["file"] for r in rows if r["status"] not in ("MATCH","OPTIONAL_ABSENT")]
    result="BLOCKED" if failed else ("EXACT_INPUTS_PRESENT_SEPARATELY" if overlay else "EXACT_INPUTS_PRESENT")
    return dict(commit=BUILD,verdict=result,failed=failed,checks=rows,runtime="NOT_RUN",scope="Default GUI launch: pinned B25 and map monitor inputs only. No VM execution, isolation, live reads or time measured.")
def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("base",nargs="?",help="release directory or ZIP (no extraction)"); p.add_argument("--prefix",default="",help="exact top-level path inside base ZIP");p.add_argument("--overlay",help="original CI ZIP, never copied over base")
    a=p.parse_args(argv)
    if not a.base and not a.overlay:p.error("supply a base directory/ZIP or --overlay")
    b=o=None
    try:
        b=Input(a.base,a.prefix);o=Input(a.overlay) if a.overlay else None
        r=audit(b,o); print(json.dumps(r,indent=2,ensure_ascii=True)); return int(bool(r["failed"]))
    except (OSError,ValueError,zipfile.BadZipFile,RuntimeError) as e:
        print(json.dumps(dict(verdict="INVALID_INPUT",detail=str(e),runtime="NOT_RUN")));return 2
    finally:
        if b:b.close()
        if o:o.close()
if __name__=="__main__":sys.exit(main())
