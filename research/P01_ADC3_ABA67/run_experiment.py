import sys, json, pathlib, hashlib, subprocess, resource
from pathlib import Path
ROOT=Path(__file__).resolve().parent
SRC=ROOT/'src'; sys.path.insert(0,str(SRC)); import run405
PINS={'rom':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822','mask':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8','runner':'d6569ae30fbcee48a554e03072b24498c88a0a41f5c2888953983a6a218c5c07'}
paths={'rom':ROOT/'inputs/7951.bin','mask':ROOT/'inputs/mask.bin','runner':SRC/'bench405'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert {k:sha(p) for k,p in paths.items()}==PINS
base=dict(schema='motronic405-bench-v1',rpm_nominal=2000,adc_raw10=[400,222,333,444,555,666,777,888],phase_enabled=True,duration_model_cycles=36000000,steps=[])
def limits():
 resource.setrlimit(resource.RLIMIT_CPU,(25,26));resource.setrlimit(resource.RLIMIT_AS,(512*1024**2,512*1024**2));resource.setrlimit(resource.RLIMIT_FSIZE,(32*1024**2,32*1024**2));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
for name,raw in [('base',None),('high',650),('low',250)]:
 c=dict(base);c['steps']=[] if raw is None else [dict(cycle=18000000,adc_channel=3,raw10=raw),dict(cycle=27000000,adc_channel=3,raw10=444)]
 cfg=ROOT/(name+'.json');cfg.write_text(json.dumps(c,indent=2)+'\n'); out=ROOT/name
 cmd=[sys.executable,'-I','-B',str(SRC/'run405.py'),'--config',str(cfg),'--runner',str(paths['runner']),'--rom',str(paths['rom']),'--mask',str(paths['mask']),'--out',str(out)]
 r=subprocess.run(cmd,cwd=ROOT,preexec_fn=limits,timeout=40,check=True,capture_output=True,text=True)
 print(name,r.stdout.strip(),flush=True)
 assert all(sha(p)==PINS[k] for k,p in paths.items())
