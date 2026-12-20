from pathlib import Path
from zipfile import ZipFile
import csv,io,json,hashlib,sys
r=Path(__file__).parent
sha=lambda b:hashlib.sha256(b).hexdigest()
with ZipFile(sys.argv[1]) as z:
 assert z.testzip() is None
 for name in ['base','adc','rpm']:
  read=lambda p:z.read('WinScenario64/examples/'+p)
  s=read(name+'.config.json'); l=read('ARCHIVE_'+name+'.m405.json'); tape=read(name+'.scenario.csv'); m=json.loads(l); receipt=json.loads((r/('receipt_'+name+'.json')).read_text())
  manifest=m['manifest']; raw=m['files']['trace.csv'].encode(); rows=list(csv.DictReader(io.StringIO(raw.decode()),delimiter=';')); last=rows[-1]; final=receipt['final_passive_observation']
  assert json.loads(s)==manifest['config']
  assert receipt['scenario_file_sha256']==sha(s)
  assert receipt['scenario_canonical_sha256']==sha(json.dumps(json.loads(s),sort_keys=True,separators=(',',':')).encode())
  assert receipt['scenario_tape_sha256']==sha(tape)==manifest['scenario_sha256']
  assert receipt['capture_sha256']==sha(l)
  assert receipt['trace_sha256']==sha(raw)==manifest['files']['trace.csv']['sha256']
  assert receipt['inputs_sha256']==manifest['inputs_sha256']
  assert len(rows)==receipt['observations']==2250
  assert final['model_tick']==int(last['cycles']) and final['observer_pc']==last['pc_hex']
  assert final['raw']=={k:int(last[k]) for k in ['4472','CD','457C','R8C','44D8']}
  assert final['actual_access_pc'] is None and final['last_change_tick'] is None and receipt['execution_identity']=='UNKNOWN' and receipt['physical_measurement'] is False
  print('PASS independent exported receipt',name,len(rows),final)
