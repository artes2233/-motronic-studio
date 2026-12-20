#!/usr/bin/env python3
import csv,hashlib,io,json,sys,zipfile
from pathlib import Path
p=Path(sys.argv[1]); sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha(p.read_bytes())=='10b0eb1e6cde86ce61bca237fd8e26301cbdc90a3cec8e9836072940e065f3b2'
results=json.loads(Path('archive_receipts.json').read_text()); fields=['4472','CD','457C','R8C','44D8']
with zipfile.ZipFile(p) as z:
 assert z.testzip() is None
 for r in results:
  k=r['case']; base='WinScenario64/examples/';s=z.read(base+k+'.config.json'); t=z.read(base+k+'.scenario.csv'); raw=z.read(base+'ARCHIVE_'+k+'.m405.json'); j=json.loads(raw); c=json.loads(s);m=j['manifest']; tr=j['files']['trace.csv'].encode('ascii');rows=list(csv.DictReader(io.StringIO(tr.decode()),delimiter=';'));last=rows[-1]
  assert c==m['config'] and r['scenario_file_sha256']==sha(s) and r['scenario_tape_sha256']==sha(t)==m['scenario_sha256']
  assert r['scenario_canonical_sha256']==sha(json.dumps(c,sort_keys=True,separators=(',',':')).encode())
  assert r['capture_sha256']==sha(raw) and r['trace_sha256']==sha(tr)==m['files']['trace.csv']['sha256']
  assert r['observations']==len(rows)==2250 and r['inputs_sha256']==m['inputs_sha256']
  f=r['final_passive_observation'];assert f['model_tick']==int(last['cycles']) and f['observer_pc']==last['pc_hex'] and f['raw']=={k:int(last[k]) for k in fields}
  assert f['actual_access_pc'] is None and f['last_change_tick'] is None and r['execution_identity']=='UNKNOWN'
  print(k,'independent SHA / exact config / final row PASS',f['model_tick'],f['observer_pc'])
print('ALL PASS: three archived captures; no new VM')
