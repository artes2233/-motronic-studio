"""Check deterministic stock virtual BD9E on one ADC3 differential tape."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from verify_voltage_only import PINS, need

def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('worker',type=Path);ap.add_argument('assets',type=Path);a=ap.parse_args()
 def pins():
  for k,h in PINS.items():need(sha256((a.assets/k).read_bytes()).hexdigest()==h,k)
 pins()
 ntc=json.loads((a.assets/'normal_dme31.json').read_bytes())['ntc']
 nt=lambda t:min(range(1024),key=lambda i:abs(ntc[i]-t))
 def run(b):
  stages=[(0,48,100,126,811),(160,30,100,126,811),(270,60,100,126,811),(1800,340,315,520,811),(1800,340,315,520,b),(1800,340,315,520,811)]
  tape=''.join(f'1 {rpm*1000} {maf} {tps} {u} 360 {nt(20)} {nt(82)}\n'*n for rpm,n,tps,maf,u in stages)+'0 0 0 0 0 0 0 0\n'
  o=subprocess.run([str(a.worker.resolve()),'stand_zero.boot.csv'],cwd=a.assets,input=tape.encode(),capture_output=True,timeout=120)
  windows=[s for s in o.stdout.splitlines() if s.startswith(b'S ')]
  if b==620:
   need(o.returncode==3 and b'pc=0xbd9e reset=1 watchdog=0 drops=0 overruns=0 collisions=0' in o.stderr
        and len(windows)==559 and not o.stdout.splitlines()[-1].startswith(b'OFF '),'fault fingerprint changed')
  else:
   need(o.returncode==0 and not o.stderr and len(windows)==1158 and o.stdout.splitlines()[-1]==b'OFF 1158 555840006','control not clean')
  return dict(adc3_b=b,worker='EXACT_B25_COMPAT_12MHZ',exit_code=o.returncode,complete_windows=len(windows),
              diagnostic=o.stderr.decode().strip(),last_standard_output=o.stdout.splitlines()[-1].decode())
 with ThreadPoolExecutor(max_workers=2) as pool:
  result=list(pool.map(run,[620,811,620,811]))
 need(result[:2]==result[2:],'repetitions differed')
 pins()
 print(json.dumps(result,indent=2))
if __name__=='__main__':main()
