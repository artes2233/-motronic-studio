#!/usr/bin/env python3
import hashlib,subprocess,sys,zipfile,tempfile,json
from pathlib import Path
from build_source import build
from verify_watch import verify
ROOT=Path(__file__).resolve().parent
PINS={'rom':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822','mask':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'}
WATCH='006A,006B,008C,008D,00D2,4472,4473,44D8,44D9,457C,457D'
def run(cmd,cwd=None):return subprocess.run([str(x) for x in cmd],cwd=cwd,check=True,timeout=90,capture_output=True,text=True).stdout
if len(sys.argv)!=7:raise SystemExit('SHARELOG.zip BOUNDED.zip CPU51.zip B25.bin mask.bin NEW_OUTPUT_DIR')
share,bound,cpu,rom,mask,out=[Path(x).resolve() for x in sys.argv[1:]]
for key,path in [('rom',rom),('mask',mask)]:
 if hashlib.sha256(path.read_bytes()).hexdigest()!=PINS[key]:raise ValueError('ROM/mask SHA mismatch')
out.mkdir(exist_ok=False);build([share,bound,cpu],out/'source')
with zipfile.ZipFile(cpu) as z:
 for name in ('base','adc'):(out/(name+'_scenario.csv')).write_bytes(z.read(name+'_scenario.csv'))
exe=out/('worker.exe' if sys.platform=='win32' else 'worker')
run(['g++','-O2','-fwrapv','-std=c++17',out/'source/bench_watch.cpp','-o',exe])
for name,scenario,extra in [('base','base',[17990000,18650000,WATCH]),('adc','adc',[17990000,18650000,WATCH]),('partial','adc',[17990000,18650000,'457D']),('off','base',[])]:
 d=out/name;d.mkdir();print(name,run([exe,rom,mask,out/(scenario+'_scenario.csv'),d,36000000,*extra]).strip())
print(json.dumps(verify(out,cpu),indent=2))
invalid=[(0,1,'0009'),(0,1,'457C,457C'),(0,1,'457C,'),(0,1,'457G'),(1,1,'457C'),(0,36000001,'457C'),(0,1,','.join(f'{i:04X}' for i in range(0x18,0x18+65)))]
for i,(lo,hi,watch) in enumerate(invalid):
 d=out/f'invalid{i}';d.mkdir();r=subprocess.run([str(x) for x in [exe,rom,mask,out/'base_scenario.csv',d,36000000,lo,hi,watch]],capture_output=True,text=True,timeout=30)
 if r.returncode!=2 or any(d.iterdir()):raise ValueError('bad validation')
 print('REJECTED',i,r.stderr.strip())
# The actual observer callback cap and unchanged coordinator aggregate-cap fixture.
(out/'test_watch_cap.cpp').write_bytes((ROOT/'test_watch_cap.cpp').read_bytes())
with zipfile.ZipFile(bound) as z:(out/'source/test_limits.cpp').write_bytes(z.read('test_limits.cpp'))
for name,src in [('watchcap',out/'test_watch_cap.cpp'),('limits',out/'source/test_limits.cpp')]:
 e=out/(name+('.exe' if sys.platform=='win32' else ''));run(['g++','-O2','-fwrapv','-std=c++17',src,'-o',e]);d=out/(name+'_test');d.mkdir();print(name,'PASS',run([e],d).strip())
