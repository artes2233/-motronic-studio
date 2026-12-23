"""Offline same-tape baseline/phase trace; emit aggregates only."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from compare_phase import tags,analyze,check
from verify_voltage_only import PINS,run
STAGES=((0,48,100,126),(160,30,100,126),(270,60,100,126),(840,260,100,126),
        (650,120,100,126),(840,220,100,126),(1800,220,315,520),(840,220,100,126))
def main():
 p=argparse.ArgumentParser(description=__doc__)
 for k in ('baseline','observer','assets'):p.add_argument(k,type=Path)
 a=p.parse_args()
 def pins():
  for name,want in PINS.items():check(sha256((a.assets/name).read_bytes()).hexdigest()==want,name)
 pins()
 ntc=json.loads((a.assets/'normal_dme31.json').read_bytes())['ntc']
 nt=lambda t:min(range(1024),key=lambda i:abs(ntc[i]-t))
 tape=''.join(f'1 {rpm*1000} {maf} {tp} 811 360 {nt(20)} {nt(82)}\n'*n for rpm,n,tp,maf in STAGES)+'0 0 0 0 0 0 0 0\n'
 def exe(path):return run(path.resolve(),a.assets,tape).decode('ascii').splitlines(keepends=True)
 with ThreadPoolExecutor(max_workers=2) as e:baseline,phase=e.map(exe,(a.baseline,a.observer))
 m,edges,s=tags(phase,baseline)
 check(len(s)==1178 and len(m)==86639,'unexpected profile result')
 results={}
 for rpm,low,high in ((840,297,396),(1800,857,956)):
  check(all(s[ix][0]==rpm*1000 for ix in range(low,high+1)),'different stationary input')
  results[rpm]=dict(low_slot=low,high_slot=high,**analyze(m,[v for v in edges if low<=v[4]<=high],s)[rpm])
 pins()
 print(json.dumps(dict(scope='IDEAL_VIRTUAL_CRANK_COORDINATE_NOT_TDC_OR_SPARK',baseline_exact=True,windows=len(s),markers=len(m),
                      result=analyze(m,edges,s),stationary_slices=results),indent=2))
if __name__=='__main__':main()
