#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,subprocess
from run405 import PINS,digest
p=argparse.ArgumentParser()
for k in ('worker','rom','mask','source','out'):p.add_argument('--'+k,type=Path,required=True)
a=p.parse_args()
assert digest(a.rom)==PINS['rom'] and digest(a.mask)==PINS['mask']
assert digest(a.source)=='1da2ba43cd64bbd807bdbe5424e86f5beefc560823141a15346ac2812875fd2c'
rows=[(int(t),k,i,v) for t,k,i,v in (r.split(';') for r in a.source.read_text().splitlines())]
alt=[(t+234286 if t and k=='P23' else t,k,i,v) for t,k,i,v in rows]
assert all(row[0]<48000000 for row in alt)
order={'BOARD':0,'P23':4,'ADC':1,'MUX':2,'HSI':3}
alt=sorted(alt,key=lambda x:(x[0],(-1 if x[0]==0 and x[1]=='BOARD' else 0 if x[0]==0 and x[1]=='P23' else order[x[1]]),x[2]))
assert [(t,k,i,v) for t,k,i,v in alt if k!='P23']==[(t,k,i,v) for t,k,i,v in rows if k!='P23']
rises=[t for t,k,i,v in alt if k=='P23' and t and v=='1'];falls=[t for t,k,i,v in alt if k=='P23' and t and v=='0']
assert len(falls)==len(rises)==35 and all(b-a==5000 for a,b in zip(falls,rises))
a.out.mkdir()
out=a.out/'scenario.csv';out.write_text(''.join(';'.join(map(str,r))+'\n' for r in alt))
cmd=[str(a.worker.resolve()),str(a.rom.resolve()),str(a.mask.resolve()),str(out.resolve()),str(a.out.resolve()),'48000000']
req='STATUS 1\nRUN 2 12000000\nRUN 3 48000000\nFINISH 4\n'
(a.out/'requests.log').write_text(req)
with (a.out/'receipts.jsonl').open('w') as f,(a.out/'worker.log').open('w') as e:
    r=subprocess.run(cmd,input=req,text=True,stdout=f,stderr=e,timeout=90)
summary=(a.out/'summary.txt').read_text() if (a.out/'summary.txt').exists() else None
(a.out/'phase_fixture.json').write_text(json.dumps(dict(mode='offline_stock_B25_P23_only_phase_shift',
   base_sha256=digest(a.source),scenario_sha256=digest(out),worker_sha256=digest(a.worker),
   p23_only_shift_model_cycles=234286,p23_pulse_width_model_cycles=5000,nominal_rpm=700,n_native_pulses=len(falls),
   native_exit_code=r.returncode,result=summary),indent=2)+'\n')
print(summary or 'incomplete')
raise SystemExit(r.returncode)

