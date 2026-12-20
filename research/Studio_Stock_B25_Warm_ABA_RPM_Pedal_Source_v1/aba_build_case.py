"""Build the distinct idle host hook from exact upstream source, no guest and no new opcode/job."""
from pathlib import Path
import ast,hashlib
S=lambda b:hashlib.sha256(b).hexdigest()
base=Path(__file__).resolve().parent
def read_exact(f,h):
 b=f.read_bytes();assert S(b)==h
 return b
old=read_exact(base/"provider/verified_stock_hook_transform.py","73104fd598dc9dd45191f71494690e92ea2b43a64850fbb02ddc60309ab10fe6")
up=read_exact(base/"stock/case-final/engine_dme31_bridge.py","018cd09359277cfc18ad6c99873430b4a075f8bc04c14eed090e2c4e916d9aa7")
def require(x,m):
 if not x:raise ValueError(m)
f,=[n for n in ast.parse(old).body if isinstance(n,ast.FunctionDef) and n.name=="transform"]
e={"require":require};exec(compile(ast.Module(body=[f],type_ignores=[]),"<checked pure hook transform>","exec"),e)
v=e["transform"](up.decode())
needle="    need(hook is not None and scen=='warm_start' and feedback and not fault and count==120,'CANDIDATE_EXACT_WARM_START')"
new="    need(hook is not None and scen=='idle' and feedback and not fault and count==120,'REGISTERED_WARM_IDLE_ABA_ONLY')"
assert v.count(needle)==1 and old.count(b"timer=threading.Timer(45,p.kill)")==1
final=v.replace(needle,new)
assert final.replace(new,needle)==v
assert final.count("timer=threading.Timer(45,p.kill)")==1
assert final.count("if __name__=='__main__':raise SystemExit('use admitted guarded candidate only')")==1
out=base/"stock/case-final/aba_idle_bridge.py"
with out.open("xb") as w:w.write(final.encode())
out.chmod(0o400)
print(S(final.encode()))
