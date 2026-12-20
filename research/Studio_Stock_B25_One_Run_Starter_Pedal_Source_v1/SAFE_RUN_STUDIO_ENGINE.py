"""Verify source buffers without first importing any module from current directory."""
import hashlib,importlib.abc,importlib.util,json,re,sys
from pathlib import Path
P=Path(__file__).resolve().parent
if not sys.flags.isolated:raise SystemExit("Run with Python isolated mode")
def read(p,h):
 if p.is_symlink() or not p.is_file() or not 0<p.stat().st_size<=4194304:raise SystemExit("Expected bounded pinned source")
 b=p.read_bytes()
 if hashlib.sha256(b).hexdigest()!=h:raise SystemExit("Source SHA mismatch: "+p.name)
 return b
if __name__=="__main__":
 if sys.argv.count("--seal")!=1:raise SystemExit("Single selected registration seal required")
 i=sys.argv.index("--seal");seal=sys.argv[i+1]
 if not re.fullmatch(r"[a-f0-9]{64}",seal):raise SystemExit("Invalid exact SHA")
 mf=json.loads(read(P/"COMPOSED_RUNTIME_REGISTRATION.json",seal))
 expected={"runtime_trust.py","immutable_runtime.py","boot_verified_child.py","SAFE_RUN_STUDIO_ENGINE.py","composed_child.py",
    "studio_engine_composition.py","engine_window_binding.js","engine_panel.html","combined_engine_panel.js","combined_engine_gate.py",
    "engine_integration.py","native_host_handoff.py","starter_evidence_gate.py"}
 if set(mf["files"])!=expected or mf["schema"]!="m31.engine.composed.registration.v1":raise SystemExit("Unexpected application material")
 verified={n:read(P/n,h) for n,h in mf["files"].items()}
 local={"runtime_trust","immutable_runtime","starter_evidence_gate","combined_engine_gate","engine_integration","native_host_handoff"}
 class OnlyVerified(importlib.abc.MetaPathFinder,importlib.abc.Loader):
  def find_spec(self,fullname,path=None,target=None):
   if fullname not in local:return None
   return importlib.util.spec_from_file_location(fullname,str(P/(fullname+".py")),loader=self)
  def create_module(self,spec):return None
  def exec_module(self,module):
   n=module.__spec__.name+".py";p=P/n
   exec(compile(verified[n],str(p),"exec"),module.__dict__)
 sys.meta_path.insert(0,OnlyVerified())
 n="studio_engine_composition.py";exec(compile(verified[n],str(P/n),"exec"),{"__file__":str(P/n),"__name__":"__main__"})
