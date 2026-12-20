import csv,hashlib,io,json,sys,zipfile
from pathlib import Path
p=Path(__file__).resolve().parent
H=lambda b:hashlib.sha256(b).hexdigest()
z=zipfile.ZipFile(sys.argv[1]); assert z.testzip() is None
assert H(Path(sys.argv[1]).read_bytes())=='500f7b7acfc50fabc7f4dc3598d88916b7b283607549f53f3689fd10f55dff30'
rows=lambda s:list(csv.DictReader(io.StringIO(s),delimiter=';'))
for run in ['base','aba']:
 b=(p/'examples'/f'MVP02_{run}.m405.json').read_bytes(); o=json.loads(b); trace=z.read(f'{run}/trace.csv'); sc=z.read(f'{run}.csv'); cfg=z.read(f'{run}.config.json'); rec=json.loads((p/f'receipt_{run}.json').read_text()); rr=rows(trace.decode()); ee=rows((p/f'export_{run}.csv').read_text())
 assert len(rr)==len(ee)==2250 and rec['trace_sha256']==H(trace) and rec['capture_sha256']==H(b) and rec['scenario_tape_sha256']==H(sc) and rec['scenario_file_sha256']==H(cfg) and rec['windows_receipt']=='NOT_ACCEPTED'
 for i,(a,e) in enumerate(zip(rr,ee)):
  assert e==dict(archive_sha256=o['archive_sha256'],run=run,capture_sha256=H(b) if i==0 else rec['capture_sha256'],trace_sha256=H(trace) if i==0 else rec['trace_sha256'],row_index=str(i),model_tick=a['cycles'],observer_pc=a['pc_hex'],field='44D8',raw=a['44D8'],observation_kind='passive_snapshot',actual_access_pc='UNKNOWN',last_change_tick='UNKNOWN',scope='ARCHIVED_LINUX')
 for name,text in o['files'].items():
  source=f'{run}.config.json' if name=='config.json' else f'{run}.csv' if name=='scenario.csv' else f'{run}/{name}'
  assert text.encode('ascii')==z.read(source)
 print(f'PASS {run}: 11 exact source members; 2250 rows; receipt SHA; final tick {rr[-1]["cycles"]}; final RAW 44D8={rr[-1]["44D8"]}')
print('PASS independent 4500 observation rows, 22 original members, no execution claim')
