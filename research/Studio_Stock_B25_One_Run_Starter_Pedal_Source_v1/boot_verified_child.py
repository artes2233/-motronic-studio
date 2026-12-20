"""Trust boundary: only standard library before verification of the sealed app modules."""
import hashlib,json,os,re,sys
from pathlib import Path
ROOT=Path("/m31_exact")
def die(message):raise SystemExit(message)
def read(p):
 if p.is_symlink() or not p.is_file() or not 0<p.stat().st_size<=4194304:die("INVALID_IMMUTABLE_ASSET")
 return p.read_bytes()
def chk(p,d):
 b=read(p)
 if hashlib.sha256(b).hexdigest()!=d:die("IMMUTABLE_ASSET_WRONG_SHA:"+p.name)
 return b
if __name__=="__main__":
 if not sys.flags.isolated or not sys.flags.no_user_site or len(sys.argv)!=2 or not re.fullmatch(r"[a-f0-9]{64}",sys.argv[1]):
  die("ISOLATED_PINNED_BOOTSTRAP_REQUIRED")
 seal=sys.argv[1];manifest=ROOT/"COMPOSED_RUNTIME_REGISTRATION.json"
 m=json.loads(chk(manifest,seal))
 if m["schema"]!="m31.engine.composed.registration.v1":die("WRONG_COMPOSED_PROFILE_MANIFEST")
 if not os.statvfs(ROOT).f_flag&os.ST_RDONLY:die("PRIVATE_SNAPSHOT_FILESYSTEM_NOT_READ_ONLY")
 expected={"runtime_trust.py","immutable_runtime.py","boot_verified_child.py","SAFE_RUN_STUDIO_ENGINE.py","composed_child.py",
    "studio_engine_composition.py","engine_window_binding.js","engine_panel.html","combined_engine_panel.js","combined_engine_gate.py",
    "engine_integration.py","native_host_handoff.py","starter_evidence_gate.py"}
 if set(m["files"])!=expected:die("UNEXPECTED_LOCAL_IMPORT_SET")
 app={n:chk(ROOT/n,d) for n,d in m["files"].items()}
 case=ROOT/"exact_starter_base/stock/case-final"
 for name,key in (("7951.bin","ROM"),("mask.bin","mask"),("stock_r3_worker","worker"),("guard_offline.py","guard")):
  chk(case/name,m["stock"][key])
 pr=json.loads(chk(case/"PREFLIGHT.json","2f6f5e5facc8e1ba9cc142322dea609ca732afafaaca79891ed2b8ee84aa1cac"))
 for n in ("dme31.py","engine_physics.py","prg_named_scale.py"):chk(case/n,pr["stock_members"][n])
 sec=dict(x.split(":",1) for x in Path("/proc/self/status").read_text().splitlines() if ":" in x)
 if sec.get("NoNewPrivs","").strip()!="1" or sec.get("Seccomp","").strip()!="2":
  die("OFFLINE_GUARD_NOT_APPLIED_BEFORE_BOOT")
 if any(Path(x).exists() for x in ("/workspace","/home/agent","/dev/ttyUSB0","/dev/ttyACM0","/dev/serial")):
  die("ISOLATED_HOST_PATH_EXPOSED")
 sys.path.insert(0,str(ROOT)) # This root came from the bwrap read-only sealed-byte mount, not the staging directory.
 exe=ROOT/"composed_child.py"
 sys.argv=[str(exe),"--guarded-composed-child",str(ROOT/"verified_matrix.zip"),str(manifest),"/evidence",seal]
 env={"__file__":str(exe),"__name__":"__main__"};exec(compile(app[exe.name],str(exe),"exec"),env)
