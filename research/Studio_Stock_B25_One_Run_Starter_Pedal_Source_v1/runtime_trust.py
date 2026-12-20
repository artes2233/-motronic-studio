from pathlib import Path
import hashlib,json,re,sys,types
from starter_evidence_gate import PROFILE as STARTER, ROM, MASK, WORKER, GUARD, require
from combined_engine_gate import PROFILE
BASE=Path(__file__).resolve().parent
OLD=BASE/"exact_starter_base"
CASE=OLD/"stock/case-final"
CHECKED="25a82a8ab60538344667f33a5e15b0d3a33f42059753a7c38acb0a65587e9e70"
STARTER_SEAL="cdaab38b82889d1fe782ce5026bdee486a8900eaafeab7b75112f84eae4a5877"
OLD_CHOOSE="5b317595279f4d31ca576a75a0a8229a388748954a60734eb7af666f8bce5cc8"
SOURCES={"runtime_trust.py","composed_child.py","studio_engine_composition.py","engine_window_binding.js",
 "engine_panel.html","combined_engine_panel.js","combined_engine_gate.py","engine_integration.py",
 "native_host_handoff.py","starter_evidence_gate.py","immutable_runtime.py","boot_verified_child.py","SAFE_RUN_STUDIO_ENGINE.py"}
def sha(b):return hashlib.sha256(b).hexdigest()
def dec(b):
 def obj(pairs):
  d=dict(pairs); require(len(d)==len(pairs),"DUPLICATE_JSON_KEYS");return d
 return json.loads(b,object_pairs_hook=obj)
def j(o):return (json.dumps(o,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n").encode()
def pin(p,h,n=4194304):
 require(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=n,"REQUIRED_PRIVATE_SOURCE:"+p.name)
 b=p.read_bytes();require(sha(b)==h,"SOURCE_SHA_MISMATCH:"+p.name);return b
def from_pinned(name,p,h):
 b=pin(p,h);m=types.ModuleType(name);m.__file__=str(p);sys.modules[name]=m;exec(compile(b,str(p),"exec"),m.__dict__);return m
def validate(matrix,manifest,seal):
 require(re.fullmatch(r"[a-f0-9]{64}",seal) and manifest==BASE/"COMPOSED_RUNTIME_REGISTRATION.json","EXPECTED_SPECIFIC_REGISTRATION_FILE")
 p=dec(pin(BASE/"Engine_One_Run_Preflight.json",CHECKED))
 m=dec(pin(manifest,seal));require(m["schema"]=="m31.engine.composed.registration.v1" and m["profile"]==PROFILE and
      m["authorizes_production_or_physical"] is False and m["shared_one_claim"] is True and m["preflight_sha256"]==CHECKED and
      m["stock"]=={"ROM":ROM,"mask":MASK,"worker":WORKER,"guard":GUARD} and set(m["files"])==SOURCES,"EXACT_COMPOSED_REGISTRATION_REQUIRED")
 for n,h in m["files"].items():pin(BASE/n,h)
 for n,h in p["application_source_sha256"].items():pin(BASE/n,h)
 for n,h in p["diagnostic_chooser"]["original_files"].items():pin(BASE/"original_chooser"/n,h)
 require(m["files"]["starter_evidence_gate.py"]==p["source_gate_sha256"],"ORIGINAL_STARTER_GATE_CHANGED")
 oldseal=dec(pin(OLD/"Starter_Local_Runtime_Seal.json",STARTER_SEAL))
 t=from_pinned("original_exact_starter_verifier",OLD/"starter_worker.py",oldseal["application_sources"]["starter_worker.py"])
 proof,orig=t.trusted_inputs(matrix,CASE,OLD/"Starter_Local_Runtime_Seal.json",STARTER_SEAL)
 require(proof["worker_sha256"]==WORKER and proof["guard_changed"] is False and orig==oldseal,"EXACT_OLD_STOCK_REVALIDATION")
 return m,p,proof
