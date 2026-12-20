"""Exact stock candidate provisioning; source/compile only. No guest can be launched here."""
from pathlib import Path
import ast, hashlib, json, os, stat, subprocess, sys, zipfile
FILES={
 "7951.bin":"57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822",
 "mask.bin":"5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8",
 "engine_dme31_bridge.py":"018cd09359277cfc18ad6c99873430b4a075f8bc04c14eed090e2c4e916d9aa7",
 "engine_physics.py":"4e99909f7adb90b305fbcc6de963439c8bc7df7b49d828e93d1b7d7c24299532",
 "normal_dme31.json":"fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60",
}
ROOT=Path(__file__).resolve().parent
BOOT_SHA="3e591827f5f14e0150ccb7c0b29a5163e334f24a8c056924bd3125bfd71038c6"
MATRIX="b23f7b7919959330cc9d405a494cbde6deb833bc4cdbed1756d0b7a12882528a"
ENV={'PATH':'/usr/bin:/bin','LC_ALL':'C','PYTHONDONTWRITEBYTECODE':'1'}
MEMBERS=(*FILES,"board.inc","core58.inc","dme31.py","guard_offline.py","DME31.prg","prg_named_scale.py","stock_405_model_host.cpp")
UI_PINS={
 "ui/index.html":"fbaaefb3f2b3dbc4fe2f9fdf2b2feedb41f81a74748c551303222c0bff12f575",
 "ui/controls.css":"63586f138cf0deffd9602fdbfab351cb7ff26a39d6a8362f3be44ea134d3ee5e",
 "ui/model-ui.js":"243ff54a3863059cbf9defee43c846876cbbf2b9bfe4f60f1cef494578d18b57",
 "ui/controls-panel.js":"bfd0065dfb1311e5e9efece78d8257b2acd70428fe2dbe1b7bb62daa9d943470",
}
def sha(b):return hashlib.sha256(b).hexdigest()
def require(v,msg):
 if not v:raise ValueError(msg)
def manifest(d):return {n:sha((d/n).read_bytes()) for n in MEMBERS}
def transform(s):
 def rep(a,b):
  nonlocal s
  require(s.count(a)==1,"EXACT_BRIDGE_HOOK: "+a[:72]);s=s.replace(a,b,1)
 rep("def capture(root,name,worker,scales,scen,feedback=True,fault=False,count=120):",
     "def capture(root,name,worker,scales,scen,feedback=True,fault=False,count=120,hook=None):\n    need(hook is not None and scen=='warm_start' and feedback and not fault and count==120,'CANDIDATE_EXACT_WARM_START')")
 rep("    plant=Plant(feedback,scen)","    plant=hook.new_plant(Plant)")
 rep("    with path.open('w') as stderr:\n        p=subprocess.Popen",
     "    with hook.private_stderr(path) as stderr:\n        hook.configure(path,stderr,tape_sha,S(worker.read_bytes()))\n        p=subprocess.Popen")
 rep("                    close_tick=int(b);break","                    close_tick=int(b);hook.native_end(close_tick);break")
 rep("                        rows.append(row);plant.consume(row)",
     "                        hook.receive(row,wire,val,client)\n                        rows.append(row);plant.consume(row)")
 rep("                        plantrow=plant.advance(len(rows),target)",
     "                        hook.before_boundary(len(rows),target)\n                        plantrow=plant.advance(len(rows),target)\n                        hook.plant_step()")
 rep("    actual,end,cpu=native_applied(path)","    hook.abort_or_close()\n    actual,end,cpu=native_applied(path)")
 # Preserve checked default main in original bytes only, never in derived module.
 require(s.count("if __name__=='__main__':main()") == 1,"DEFAULT_MAIN_FENCE")
 return s.replace("if __name__=='__main__':main()","if __name__=='__main__':raise SystemExit('use admitted guarded candidate only')")
def verify_static(bridge,native):
 expected=("CURRENT_TRANSACTION_NO_OVERLAP_WITH_NEXT_PLANT_STEP","ACTUAL_NATIVE_SENSOR_APPLY_PRECEDES_REQUEST",
           "ROM_UNCHANGED,MASK_UNCHANGED","FRESH_SAME_CAPTURE_ONLY","ALLOWED_JOB_REFUSED","timer=threading.Timer(45,p.kill)")
 require(all(x in bridge for x in expected),"STOCK_GATES_CHANGED")
 require(native.index("if(plant.pending&&plant.t<=dev.cycles)")<native.index("crank.advance(dev)")<native.index("irx.advance(dev)"),
         "NATIVE_EVENT_ORDER")
 require("plant.t=c.cycles+delay-320000;" in native and "irx.schedule(c.cycles+delay" in native,
         "NATIVE_DEADLINE_PAIR")
 require("if(d.cycles<at)return;" in native and "bit=320" in native and "pos==9" in native
         and "d.receive9(rx,rb);if(log)" in native and "IdealRx irx;" in native and "irx.log=" not in native,
         "NATIVE_RX_EVIDENCE_BOUNDARY")
 ast.parse(bridge)
def verify_sources(case,matrix,receipt):
 require(sha(matrix.read_bytes())==MATRIX,"MATRIX_SHA")
 with zipfile.ZipFile(matrix) as z:
  require(z.testzip() is None,"MATRIX_CRC")
  require(sha(z.read("evidence/r1/warm_start/fixed_boot_input.csv"))==BOOT_SHA,"EXACT_WARM_BOOT_REFERENCE")
  for n in MEMBERS:
   b=z.read("tools/r3/"+n); require(sha(b)==receipt["stock_members"][n] and (case/n).read_bytes()==b,"MEMBER_"+n)
   if n in FILES:require(sha(b)==FILES[n],"PIN_"+n)
 bridge=(case/"engine_dme31_bridge.py").read_text()
 derived=transform(bridge)
 verify_static(derived,(case/"stock_405_model_host.cpp").read_text())
 require((case/"derived_bridge.py").read_text()==derived,"DERIVED_PIN")
 require(sha((case/"stock_r3_worker").read_bytes())==receipt["worker_sha256"],"WORKER_PIN")
 for n,h in receipt["candidate_members"].items():require(sha((ROOT/n).read_bytes())==h,"CANDIDATE_"+n)
def main():
 require(len(sys.argv)==3,"preflight.py MATRIX_ZIP NEW_CASE_DIR")
 matrix=Path(sys.argv[1]).resolve(); case=Path(sys.argv[2]).resolve()
 require(sha(matrix.read_bytes())==MATRIX,"MATRIX_SHA")
 case.mkdir(mode=0o700)
 with zipfile.ZipFile(matrix) as z:
  require(z.testzip() is None,"MATRIX_CRC")
  require(sha(z.read("evidence/r1/warm_start/fixed_boot_input.csv"))==BOOT_SHA,"EXACT_WARM_BOOT_REFERENCE")
  for n in MEMBERS:
   b=z.read("tools/r3/"+n)
   if n in FILES:require(sha(b)==FILES[n],"PIN_"+n)
   (case/n).write_bytes(b);(case/n).chmod(0o400)
 derived=transform((case/"engine_dme31_bridge.py").read_text()); (case/"derived_bridge.py").write_text(derived)
 (case/"derived_bridge.py").chmod(0o400)
 verify_static(derived,(case/"stock_405_model_host.cpp").read_text())
 for n,h in UI_PINS.items():require(sha((ROOT/n).read_bytes())==h,"UI_ORIGINAL_"+n)
 for n in ("worker_host.py","local_ui.py","preflight.py","stock_r3_model_controls.py","stock_r3_stderr_join.py","test_preflight.py"):ast.parse((ROOT/n).read_text())
 build=[]
 for target in ("stock_r3_worker","compile_held_out"):
  cmd=["/usr/bin/python3","-I","-B",str(case/"guard_offline.py"),"/usr/bin/g++","-O2","-std=c++17","-fwrapv","stock_405_model_host.cpp","-o",target]
  # Compiler only, guarded; produced ELF is NOT executed here.
  subprocess.run(cmd,cwd=case,env=ENV,check=True,timeout=40)
  build.append(sha((case/target).read_bytes()))
 require(build[0]==build[1],"REPRODUCIBLE_WORKER");(case/"compile_held_out").unlink();(case/"stock_r3_worker").chmod(0o500)
 plus=("preflight.py","worker_host.py","local_ui.py","stock_r3_model_controls.py","stock_r3_stderr_join.py","ui/adapter.js","test_preflight.py")
 receipt={"schema":"m31.stock-r3.live-input-preflight.v1","stock_members":manifest(case),"worker_sha256":build[0],
          "derived_sha256":sha(derived.encode()),"matrix_sha256":MATRIX,
          "candidate_members":{n:sha((ROOT/n).read_bytes()) for n in (*UI_PINS,*plus)},
          "guest_started":False,"guard_changed":False,"worker_source_changed":False,"builds_matched":2,
          "warm_boot_sha256":BOOT_SHA,"apply_bound_model_ticks":255,"scheduled_request_lead":320000,"exact_receiver_tick_available":False}
 verify_sources(case,matrix,receipt)
 subprocess.run(["/usr/bin/python3","-B",str(ROOT/"test_preflight.py"),str(case)],env=ENV,check=True,timeout=8)
 target=case/"PREFLIGHT.json";target.write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n");target.chmod(0o400)
 print(json.dumps({"receipt_sha256":sha(target.read_bytes()),"worker_sha256":build[0],"guest_started":False}))
if __name__=="__main__":main()
