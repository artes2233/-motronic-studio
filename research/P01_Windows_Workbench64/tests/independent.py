import csv, hashlib, io, json, pathlib, zipfile
P=pathlib.Path(__file__).resolve().parents[1]
source=pathlib.Path('/mnt/data/files/Motronic_405_Offline_Bench_ShareLog_RU.zip')
# Optional explicit source path for reproduction after moving archive.
import sys
if len(sys.argv)>1: source=pathlib.Path(sys.argv[1])
assert hashlib.sha256(source.read_bytes()).hexdigest()=='662a2bf73b80e5afe821ee211a8d9b92fd03738a3056d0a48afb1ffda3e93b57'
with zipfile.ZipFile(source) as z:
 assert z.testzip() is None
 for line in z.read('SHA256SUMS').decode().splitlines():
  h,n=line.split(maxsplit=1);assert hashlib.sha256(z.read(n)).hexdigest()==h
 nested=z.read('Portativnyy_Obzor_Arkhivov_Windows.zip')
with zipfile.ZipFile(io.BytesIO(nested)) as z:
 assert z.testzip() is None
 assert (P/'engine.js').read_bytes()==z.read('engine.js')
 for n in ['base','adc','rpm']:
  trace=z.read(f'samples/{n}/trace.csv'); raw=(P/'samples'/f'{n}.archive.m405.json').read_bytes(); o=json.loads(raw)
  assert o['files']['trace.csv'].encode()==trace
  assert o['manifest']['config']==json.loads(z.read(f'samples/{n}/config.json'))
  assert o['manifest']['scenario_sha256']==hashlib.sha256(z.read(f'samples/{n}/scenario.csv')).hexdigest()
  rows=list(csv.DictReader(io.StringIO(trace.decode()),delimiter=';'))
  for field in ['457C','R8C','44D8']:
   e=json.loads((P/'tests'/'outputs'/f'{n}_{field}.json').read_text()); a,b=e['range_inclusive'];expected=[{'source_row':str(i+2),'model_tick':r['cycles'],'step':r['step'],'pc_hex':r['pc_hex'].upper(),'raw':r[field]} for i,r in enumerate(rows) if a<=int(r['cycles'])<=b]; actual=list(csv.DictReader(io.StringIO(e['csv']),delimiter=';'));assert actual==expected
   assert e['source_share_sha256']==hashlib.sha256(raw).hexdigest() and e['source_trace_sha256']==hashlib.sha256(trace).hexdigest() and e['csv_sha256']==hashlib.sha256(e['csv'].encode()).hexdigest() and e['row_count']==len(expected)
   print(n,field,len(expected),'exact independent rows, SHA PASS')
print('PASS independent source and nine filtered exports')
