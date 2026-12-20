"""After stock seccomp guard: stdlib only until immutable program and stock case are verified."""
from pathlib import Path
import hashlib,json,os,re,sys
ROOT=Path("/m31_exact")
ROLES={"aba_runtime_guard.py","ABA_VERIFIED_ENTRY.py","aba_bootstrap.py","aba_native_child.py","aba_studio.py",
 "aba_panel.html","aba_panel.js","aba_gate.py","aba_host_port.py","aba_build_case.py"}
def chk(p,h):
 if p.is_symlink() or not p.is_file() or not 0<p.stat().st_size<=4194304:raise SystemExit("BAD_IMMUTABLE_MEMBER")
 v=p.read_bytes()
 if hashlib.sha256(v).hexdigest()!=h:raise SystemExit("IMMUTABLE_HASH_MISMATCH:"+p.name)
 return v
if __name__=="__main__":
 if not sys.flags.isolated or not sys.flags.no_user_site or len(sys.argv)!=2 or not re.fullmatch(r"[a-f0-9]{64}",sys.argv[1]):
  raise SystemExit("WRONG_PRIVATE_BOOTSTRAP")
 seal=sys.argv[1];reg=ROOT/"ABA_RUNTIME_REGISTRATION.json";m=json.loads(chk(reg,seal))
 if set(m["application"])!=ROLES or m["profile"]!="B25_R3_WARM_FIXED_LOAD_TRANSIENT_ABA_15":raise SystemExit("OTHER_WARM_CASE")
 if not(os.statvfs(ROOT).f_flag&os.ST_RDONLY):raise SystemExit("EXPECTED_AT_USE_READ_ONLY_TREE")
 q={n:chk(ROOT/n,h) for n,h in m["application"].items()}
 s=ROOT/"stock/case-final"
 for n,k in (("7951.bin","ROM"),("mask.bin","mask"),("stock_r3_worker","worker"),("guard_offline.py","guard")):chk(s/n,m["stock"][k])
 old=json.loads(chk(s/"PREFLIGHT.json","2f6f5e5facc8e1ba9cc142322dea609ca732afafaaca79891ed2b8ee84aa1cac"))
 chk(s/"aba_idle_bridge.py",m["derived_distinct_idle_bridge"])
 for n in ("dme31.py","engine_physics.py","prg_named_scale.py"):chk(s/n,old["stock_members"][n])
 for n in ("stock_r3_model_controls.py","stock_r3_stderr_join.py"):chk(ROOT/"stock"/n,old["candidate_members"][n])
 sec=dict(l.split(":",1) for l in Path("/proc/self/status").read_text().splitlines() if ":" in l)
 if sec.get("NoNewPrivs","").strip()!="1" or sec.get("Seccomp","").strip()!="2":raise SystemExit("STOCK_GUARD_NOT_ACTIVE")
 if any(Path(x).exists() for x in ("/workspace","/home/agent","/dev/ttyUSB0","/dev/ttyACM0","/dev/serial")):raise SystemExit("UNEXPECTED_HOST_PATH")
 sys.path.insert(0,str(ROOT)); f=ROOT/"aba_native_child.py"
 sys.argv=[str(f),"--guarded-exact-aba",str(ROOT/"verified_matrix.zip"),str(reg),"/evidence",seal]
 exec(compile(q[f.name],str(f),"exec"),{"__name__":"__main__","__file__":str(f)})
