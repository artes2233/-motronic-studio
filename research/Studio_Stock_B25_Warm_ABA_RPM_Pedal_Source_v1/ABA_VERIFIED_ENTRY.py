"""First app entry: verify local program bytes before allowing local imports."""
import hashlib,importlib.abc,importlib.util,json,re,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
EXPECTED={"aba_runtime_guard.py","ABA_VERIFIED_ENTRY.py","aba_bootstrap.py","aba_native_child.py","aba_studio.py",
 "aba_panel.html","aba_panel.js","aba_gate.py","aba_host_port.py","aba_build_case.py"}
if not sys.flags.isolated:raise SystemExit("ISOLATED_PYTHON_REQUIRED")
def read(p,h):
 if p.is_symlink() or not p.is_file() or not 0<p.stat().st_size<=4194304:raise SystemExit("EXPECTED_PINNED_FILE")
 b=p.read_bytes()
 if hashlib.sha256(b).hexdigest()!=h:raise SystemExit("SOURCE_MISMATCH:"+p.name)
 return b
if __name__=="__main__":
 if sys.argv.count("--seal")!=1:raise SystemExit("ONE_EXACT_ABA_SEAL_REQUIRED")
 i=sys.argv.index("--seal"); s=sys.argv[i+1]
 if not re.fullmatch(r"[a-f0-9]{64}",s):raise SystemExit("BAD_RELEASE_SEAL")
 m=json.loads(read(HERE/"ABA_RUNTIME_REGISTRATION.json",s))
 if set(m["application"])!=EXPECTED or m["schema"]!="m31.stock_b25.warm_idle_aba.runtime.v1":raise SystemExit("WRONG_LOCAL_MODULE_SET")
 b={n:read(HERE/n,h) for n,h in m["application"].items()}
 local={"aba_runtime_guard","aba_gate","aba_host_port"}
 class Verified(importlib.abc.MetaPathFinder,importlib.abc.Loader):
  def find_spec(self,fullname,path=None,target=None):
   return importlib.util.spec_from_file_location(fullname,str(HERE/(fullname+".py")),loader=self) if fullname in local else None
  def create_module(self,spec):return None
  def exec_module(self,mod):
   p=mod.__spec__.name+".py";exec(compile(b[p],str(HERE/p),"exec"),mod.__dict__)
 sys.meta_path.insert(0,Verified())
 n="aba_studio.py";exec(compile(b[n],str(HERE/n),"exec"),{"__name__":"__main__","__file__":str(HERE/n)})
