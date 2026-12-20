from lookup import Evidence
from pathlib import Path
import sys,tempfile,shutil
p=Path(sys.argv[1]);e=Evidence(p)
for run in ('base','aba'):
 d=e.m['runs'][run];ks=[k for k in e.chains if k[0]==run];assert len(ks)==446
 for k in ks:
  r=e.lookup(run,d['trace_sha256'],d['scenario_sha256'],k[1]);assert r['status']=='EXACT_MODEL_STORE' and r['store']==e.chains[k] and r['frame']==e.frames.get(k)
 assert e.lookup(run,d['trace_sha256'],d['scenario_sha256'],0)['status']=='UNKNOWN'
 try:e.lookup(run,e.m['runs']['aba' if run=='base' else 'base']['trace_sha256'],d['scenario_sha256'],ks[-1][1])
 except ValueError:pass
 else:raise AssertionError('cross-run accepted')
with tempfile.TemporaryDirectory() as t:
 q=Path(t);[shutil.copy(p/f,q/f) for f in ['adapter_manifest.json',*e.m['members']]]
 with (q/'chains.csv').open('ab') as f:f.write(b'\n')
 try:Evidence(q)
 except ValueError:pass
 else:raise AssertionError('corruption accepted')
print('892 exact queries, 2 unknown, 2 cross-run negative, 1 changed member: PASS')
