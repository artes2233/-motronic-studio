"""Stacking admission for one distinct warm A/B/A profile. No live imports before pins."""
from pathlib import Path,PurePosixPath
import ast,errno,fcntl,hashlib,json,os,re
BASE=Path(__file__).resolve().parent
MOUNT="/m31_exact"
CASE=BASE/"stock/case-final"
PROFILE="B25_R3_WARM_FIXED_LOAD_TRANSIENT_ABA_15"
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
WORKER="2f889d0325915c2ea4fbf6604d969195119a40015cceb815c7d6dcf50bd3b403"
GUARD="32fe6322fa9334ad9fe117cab1f721e75191071da6f940bd2184fd3ff50b0db3"
MATRIX="b23f7b7919959330cc9d405a494cbde6deb833bc4cdbed1756d0b7a12882528a"
OLD_PRE="2f6f5e5facc8e1ba9cc142322dea609ca732afafaaca79891ed2b8ee84aa1cac"
CHECKED="2946601b01724bc3c83d6231e0194ab8e06e914ffb64267ad91a2f62dd4369f9"
FREEZER="1bd1ff521c127bb471b97fba1713d853d2c66b1d566551af6ca6c8d63b4e1990"
TRANSFORM="73104fd598dc9dd45191f71494690e92ea2b43a64850fbb02ddc60309ab10fe6"
ROLES={"aba_runtime_guard.py","ABA_VERIFIED_ENTRY.py","aba_bootstrap.py","aba_native_child.py","aba_studio.py",
 "aba_panel.html","aba_panel.js","aba_gate.py","aba_host_port.py","aba_build_case.py"}
def require(x,m):
 if not x:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def dec(b):
 def check(ps):
  d=dict(ps);require(len(d)==len(ps),"DUPLICATE_JSON");return d
 return json.loads(b,object_pairs_hook=check)
def j(q):return (json.dumps(q,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n").encode()
def pinned(p,h):
 require(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=4194304,"EXPECTED_BOUNDED_PINNED_ASSET:"+p.name)
 b=p.read_bytes();require(sha(b)==h and 0<len(b)<=4194304,"SOURCE_WRONG_DIGEST:"+p.name);return b
def verify(matrix,reg_path,seal):
 require(type(seal) is str and re.fullmatch(r"[a-f0-9]{64}",seal) and reg_path==BASE/"ABA_RUNTIME_REGISTRATION.json","WRONG_EXACT_ABA_REGISTRATION_PATH")
 m=dec(pinned(reg_path,seal));g=dec(pinned(BASE/"B25_Warm_ABA_Exact_Preflight.json",CHECKED))
 require(m["schema"]=="m31.stock_b25.warm_idle_aba.runtime.v1" and m["profile"]==PROFILE and m["fixed_model_input"]==
   {"pedal_B_permille":150,"pedal_return_permille":0,"load_permille":0,"ambient_deci_C":200,"native_mux0_RAW10":728,"starter":False} and
   m["stock"]=={"ROM":ROM,"mask":MASK,"worker":WORKER,"guard":GUARD} and m["matrix_sha256"]==MATRIX and
   m["preflight_sha256"]==CHECKED and m["isolated_one_claim"] is True and m["native_launch_permitted_by_document_alone"] is False and
   m["no_fallback"] is True and set(m["application"])==ROLES,"NO_OTHER_PROFILE_OR_INPUTS")
 rows={}
 def add(n,h,path=None,perm="0400"):
  require(n not in rows,"DUPLICATE_SNAPSHOT_MEMBER")
  rows[n]=(pinned(path or BASE/n,h),perm)
 for n,h in m["application"].items():add(n,h)
 for n in ("aba_gate.py","aba_host_port.py"):
  require(m["application"][n]==g["source_sha256"][n],"PREREGISTERED_GATE_OR_TYPED_PORT_CHANGED")
 add("B25_Warm_ABA_Exact_Preflight.json",CHECKED)
 add("ABA_RUNTIME_REGISTRATION.json",seal,reg_path)
 add("verified_matrix.zip",MATRIX,matrix)
 add("provider/verified_composed_freezer_source.py",FREEZER)
 add("provider/verified_stock_hook_transform.py",TRANSFORM)
 add("stock/case-final/PREFLIGHT.json",OLD_PRE)
 r=dec(rows["stock/case-final/PREFLIGHT.json"][0])
 require(r["worker_sha256"]==WORKER and r["guard_changed"] is False and r["worker_source_changed"] is False and
   r["stock_members"]["7951.bin"]==ROM and r["stock_members"]["mask.bin"]==MASK and r["stock_members"]["guard_offline.py"]==GUARD,
   "OLD_EXACT_STOCK_RUNTIME_PINS")
 for n,h in r["stock_members"].items():add("stock/case-final/"+n,h)
 for n in ("stock_r3_model_controls.py","stock_r3_stderr_join.py"):add("stock/"+n,r["candidate_members"][n])
 add("stock/case-final/stock_r3_worker",WORKER,perm="0500")
 add("stock/case-final/aba_idle_bridge.py",m["derived_distinct_idle_bridge"])
 cb=rows["provider/verified_stock_hook_transform.py"][0]
 fun,=[x for x in ast.parse(cb).body if isinstance(x,ast.FunctionDef) and x.name=="transform"]
 e={"require":require};exec(compile(ast.Module(body=[fun],type_ignores=[]),"<exact pure original stock hook>","exec"),e)
 old=e["transform"](rows["stock/case-final/engine_dme31_bridge.py"][0].decode())
 needle="    need(hook is not None and scen=='warm_start' and feedback and not fault and count==120,'CANDIDATE_EXACT_WARM_START')"
 new="    need(hook is not None and scen=='idle' and feedback and not fault and count==120,'REGISTERED_WARM_IDLE_ABA_ONLY')"
 require(old.count(needle)==1 and rows["stock/case-final/aba_idle_bridge.py"][0]==old.replace(needle,new).encode() and
          sha(old.encode())==r["derived_sha256"] and old.count("timer=threading.Timer(45,p.kill)")==1,
          "DISTINCT_IDLE_HOST_HOOK_PIN_FAILURE")
 return m,g,r,rows
def frozen_argv(rows):
 src=rows["provider/verified_composed_freezer_source.py"][0]
 require(sha(src)==FREEZER,"PRESERVED_IMMUTABLE_PROVIDER_CHANGED")
 chosen=[x for x in ast.parse(src).body if isinstance(x,ast.FunctionDef) and x.name in {"sealed_buffer","filesystem_argv"}]
 require({x.name for x in chosen}=={"sealed_buffer","filesystem_argv"},"UNEXPECTED_FREEZER_SELECTION")
 d={"errno":errno,"fcntl":fcntl,"os":os,"PurePosixPath":PurePosixPath,"MOUNT":MOUNT,"require":require}
 exec(compile(ast.Module(body=chosen,type_ignores=[]),"<verified previous immutable provider>", "exec"),d)
 return d["filesystem_argv"](rows)
def new_launch_spec(rows,out,seal):
 b=BASE
 require(out.is_dir() and not out.is_symlink() and sha(rows["stock/case-final/guard_offline.py"][0])==GUARD,"NO_EXACT_GUARD_OR_FRESH_OUTPUT_LOCUS")
 a,f=frozen_argv(rows)
 a+=["--dir","/evidence","--bind",str(out),"/evidence","--chdir",MOUNT,"--","/usr/bin/python3","-I","-B",
     MOUNT+"/stock/case-final/guard_offline.py","/usr/bin/python3","-I","-B",MOUNT+"/aba_bootstrap.py",seal]
 return a,f
