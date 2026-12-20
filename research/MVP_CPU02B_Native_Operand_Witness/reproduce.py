#!/usr/bin/env python3
"""Linux offline reproduction. Exact immutable input pins; new work directory only."""
import argparse,hashlib,json,resource,shutil,subprocess,sys,zipfile
from pathlib import Path
from verify import ROOT_SHA,ROM_SHA,MASK_SHA,need,sha
HERE=Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('archive',type=Path);p.add_argument('rom',type=Path);p.add_argument('mask',type=Path);p.add_argument('work',type=Path);a=p.parse_args();arc=a.archive.resolve();rom=a.rom.resolve();mask=a.mask.resolve();work=a.work.resolve()
for f,h in ((arc,ROOT_SHA),(rom,ROM_SHA),(mask,MASK_SHA)):need(sha(f.read_bytes())==h,'input SHA mismatch: '+str(f))
work.mkdir(parents=True,exist_ok=False);src=work/'src';src.mkdir();outs=work/'out';outs.mkdir()
with zipfile.ZipFile(arc) as z:
    need(z.testzip() is None,'archive CRC');
    for name in ('bench_bounded.cpp','core58.inc','bounded.inc','board.inc','base.csv','aba.csv'):
        target={'bench_bounded.cpp':'bench_bounded.original.cpp','core58.inc':'core58.original.inc'}.get(name,name);(src/target).write_bytes(z.read(name))
shutil.copyfile(HERE/'operand_witness.inc',src/'operand_witness.inc')
subprocess.run([sys.executable,str(HERE/'patch.py'),str(src)],check=True,timeout=10)
exe=work/'witness405';subprocess.run(['g++','-O2','-std=c++17',str(src/'bench_bounded.cpp'),'-o',str(exe)],check=True,timeout=60)
def limits():
    for kind,v in ((resource.RLIMIT_CPU,12),(resource.RLIMIT_AS,768*1024**2),(resource.RLIMIT_FSIZE,4*1024**2)):resource.setrlimit(kind,(v,v))
receipt={'runner_sha256':sha(exe.read_bytes()),'source_sha256':{f.name:sha(f.read_bytes()) for f in src.iterdir()},'outputs':{}}
for run in ('base','aba'):
    d=outs/run;d.mkdir();r=subprocess.run([str(exe),str(rom),str(mask),str(src/(run+'.csv')),str(d),'36000000'],capture_output=True,text=True,check=True,timeout=16,preexec_fn=limits);print(r.stdout.strip());receipt['outputs'][run]={f.name:sha(f.read_bytes()) for f in d.iterdir()}
subprocess.run([sys.executable,str(HERE/'verify.py'),str(arc),str(rom),str(outs),str(work/'results')],check=True,timeout=30)
subprocess.run([sys.executable,str(HERE/'first_transition.py'),str(outs),str(work/'results'/'first_transition.json')],check=True,timeout=10)
(work/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
