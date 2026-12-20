import csv, hashlib, json, pathlib, zipfile, sys
from io import StringIO
p=pathlib.Path(__file__).parent
sha=lambda x:hashlib.sha256(x).hexdigest()
root=pathlib.Path(sys.argv[1]); pins=json.loads((p/'sources.json').read_text())
for k,v in pins.items():
 b=(root/k).read_bytes(); assert sha(b)==v
 with zipfile.ZipFile(root/k) as z: assert z.testzip() is None
with zipfile.ZipFile(root/'Motronic_405_P01_WinScenario64_Offline.zip') as z:
 x=json.loads(z.read('WinScenario64/examples/ARCHIVE_adc.m405.json'))
 t=z.read('WinScenario64/examples/adc.scenario.csv'); trace=x['files']['trace.csv'].encode()
assert t==(p/'examples/validation_adc_scenario.csv').read_bytes()
assert trace==(p/'examples/trace.csv').read_bytes()
summary=dict(kv.split('=') for kv in x['manifest']['summary'].split()); r=json.loads((p/'example_report.json').read_text())
assert r['summary']==summary
for k,name in [('scenario','validation_adc_scenario.csv'),('trace','trace.csv'),('summary','summary.txt')]:
 b=(p/'examples'/name).read_bytes(); assert r['inputs'][k]=={'sha256':sha(b),'bytes':len(b)}
rows=list(csv.DictReader(StringIO(trace.decode()),delimiter=';')); assert len(rows)==2250==r['observations']; assert len(t.splitlines())==17504
assert rows[-1]['4472']=='8000' and rows[-1]['CD']=='50' and rows[-1]['44D8']=='8409' and rows[-1]['457C']=='1665'
assert rows[-1]['cycles']=='36000014' and rows[-1]['step']=='2681093'
assert not r['execution_proven'] and not r['windows_runner_accepted'] and not r['physical_measurement']
print('PASS independent Python: exact source bytes, 17504 scenario events, 2250 archived rows, report hashes and final RAW')
