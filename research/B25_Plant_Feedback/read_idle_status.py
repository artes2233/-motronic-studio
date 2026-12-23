"""Isolated normal-input witness of B6.1 / map read, never a target-label proof."""
from pathlib import Path
from hashlib import sha256
from collections import Counter
from prospective_iac import assert_pins
import subprocess,json,sys
here=Path(__file__).resolve().parent
assets=Path(sys.argv[1]).resolve()
plain=Path(sys.argv[2]).resolve()
observer=Path(sys.argv[3]).resolve()
assert_pins(assets)
def h(b):return sha256(b).hexdigest()
def run(exe,data):
 r=subprocess.run([str(exe),'stand_zero.boot.csv'],input=data,cwd=assets,capture_output=True,timeout=55)
 assert not r.stderr and r.returncode==0,(r.returncode,r.stderr)
 return r.stdout
results=[]
for rpm,tps,maf in [(840,100,126),(840,80,126),(840,140,126),(700,80,190)]:
 tape=[]
 for speed,n in [(0,48),(160,30),(270,60),(840,150),(rpm,100)]:
  adc=100 if len(tape)<288 else tps
  flow=126 if len(tape)<288 else maf
  tape += [f'1 {speed*1000} {flow} {adc} 811 360 728 240\n']*n
 tape=(''.join(tape)+'0 0 0 0 0 0 0 0\n').encode()
 q=run(plain,tape);a=run(observer,tape)
 lines=a.splitlines(keepends=True)
 assert b''.join(z for z in lines if not z.startswith(b'X '))==q
 out=[list(map(int,s.split()[1:])) for s in lines if s.startswith(b'X ')]
 assert len(out)==388 and all(i==row[0] for i,row in enumerate(out))
 tail=out[-50:];slot=0;cov=Counter()
 for s in lines:
  if s.startswith(b'S '):slot+=1
  elif s.startswith(b'H ') and slot>=338:cov[int(s.split()[1])]+=1
 results.append(dict(rpm_input=rpm,tps_raw10=tps,maf_raw10=maf,stable_window=50,
   b6_counts=dict(Counter(r[2] for r in tail)),b6_1_set=sum(bool(r[2]&2) for r in tail),
   cb_counts=dict(Counter(r[3] for r in tail)),map25_count=cov[25],map87_count=cov[87],
   off=lines[-1].decode().strip(),sha_unobserved=h(q),sha_observed=h(a),same_without_observer=True))
assert_pins(assets)
print(json.dumps(dict(scope='B6.1 and candidate map activity only; no closed-loop target claim',data=results),indent=2))
