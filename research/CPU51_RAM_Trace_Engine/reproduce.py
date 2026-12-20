#!/usr/bin/env python3
import argparse, hashlib, subprocess, sys, zipfile
from pathlib import Path
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
a=argparse.ArgumentParser()
for x in ('archive','rom','mask','output'): a.add_argument(x,type=Path)
v=a.parse_args()
for path,want in [(v.archive,'d11b96cbc2e2659720b7ac1aee0a4ba4c6e2e5ec7e9fea2e169127f889096286'),(v.rom,'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'),(v.mask,'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8')]:
    if sha(path)!=want: raise ValueError(f'input SHA mismatch: {path}')
root=Path(__file__).resolve().parent
dest=v.output.resolve();dest.mkdir(exist_ok=False)
exe=dest/('bench.exe' if sys.platform=='win32' else 'bench')
subprocess.run(['g++','-O2','-fwrapv','-std=c++17',str(root/'bench.cpp'),'-o',str(exe)],check=True)
for run in ('base','adc'):
    scenario=root/(run+'_scenario.csv')
    expected={'base':'86f955220e8755488cc237c6e5392763c8af954d198df59e19954870ff4fa93a','adc':'df8212582a5979008d5b6d8ff0940a52f97adabdd11a8e430b6d44811db79531'}[run]
    if sha(scenario)!=expected: raise ValueError('scenario SHA mismatch')
    d=dest/run;d.mkdir()
    subprocess.run([str(exe),str(v.rom.resolve()),str(v.mask.resolve()),str(scenario),str(d),'36000000'],check=True,timeout=60)
    files=list(d.iterdir())
    if len(files)!=13: raise ValueError('unexpected file count')
    for f in files:
        if sha(f)!=sha(root/run/f.name): raise ValueError(f'mismatch: {f}')
    print(run,'13/13 exact')
    (dest/scenario.name).write_bytes(scenario.read_bytes())
subprocess.run([sys.executable,str(root/'verify_trace.py'),str(dest),'--archive',str(v.archive.resolve())],check=True)
