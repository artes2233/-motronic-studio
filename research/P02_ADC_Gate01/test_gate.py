import csv,io,json,sys,zipfile,collections
from pathlib import Path
from adc_gate import audit,sha
zpath=Path(sys.argv[1]);expected='d11b96cbc2e2659720b7ac1aee0a4ba4c6e2e5ec7e9fea2e169127f889096286'
assert sha(zpath.read_bytes())==expected
with zipfile.ZipFile(zpath) as z:
 assert z.testzip() is None
 for line in z.read('SHA256SUMS').decode().splitlines():
  h,name=line.split(maxsplit=1);assert sha(z.read(name.removeprefix('./')))==h
 for run in ('base','adc','rpm'):
  t=z.read(run+'/scenario.csv');a=z.read(run+'/adc_conversions.csv');m=json.loads(z.read(run+'/run.json'));assert m['scenario_sha256']==sha(t) and m['mux_enabled'] is False
  r=audit(t,a,run);assert r['status']=='CONSISTENT' and r['boundary_unattributed_rows']==0
  # Independent slow direct interval comparison; select channel by modulo, not by bitwise or selector.
  changes=[(int(x[0]),int(x[2]),int(x[3])) for l in t.decode().splitlines() if (x:=l.split(';'))[1]=='ADC']
  rows=list(csv.DictReader(io.StringIO(a.decode()),delimiter=';'));hist=collections.Counter();different=0
  for x in rows:
   tick=int(x['cycle']);ch=int(x['command'])%8;v=int(x['raw10']);sel=int(x['selector']);assert v==[raw for at,c,raw in changes if c==ch and at<=tick][-1];hist[ch]+=1;different+=sel>=0 and sel!=ch
  assert r['counts_by_command_low3']==[hist[i] for i in range(8)] and r['selector_differs_from_channel']==different
  r['input_archive_sha256']=expected;r['inputs_sha256_reported']=m['inputs_sha256'];r['source_member']=run+'/adc_conversions.csv';r['native_run_manifest_sha256']=sha(z.read(run+'/run.json'))
  Path(__file__).with_name(run+'.json').write_text(json.dumps(r,indent=2)+'\n')
  print(run,len(rows),dict(sorted(hist.items())),different,'PASS')
  if run=='adc':treatment=t;observed=a;print('ADC0 receipt',[(i['tick'],i['first_sample_delay']) for i in r['receipts'] if i['channel']==0])
  if run=='base':base=a
 assert audit(treatment,base,'wrong_run')['status']=='FAIL';print('wrong run rejected')
 assert audit(treatment,observed.replace(b';777\n',b';778\n',1),'corrupt')['status']=='FAIL';print('corrupted RAW rejected')

def reject(t,a):
 try:audit(t,a,'bad')
 except ValueError:return
 raise AssertionError('not rejected')
head=b'cycle;pc;command;selector;raw10\n'
t=b''.join(f'0;ADC;{i};{i}\n'.encode() for i in range(8))+b'100;ADC;0;777\n'
assert audit(t,head+b'100;dabe;8;6;0\n','tie')['boundary_unattributed_rows']==1
assert audit(t,head+b'100;dabe;8;6;777\n','tie')['boundary_unattributed_rows']==1
assert audit(t,head+b'100;dabe;8;6;333\n','tie')['status']=='FAIL'
assert audit(t,head+b'102;dabe;8;6;777\n','selector')['status']=='CONSISTENT'
assert audit(t,head+b'102;dabe;8;6;777\n','selector')['receipts'][2]['status']=='UNOBSERVED'
for a in [head,head+b'102;dabe;8;6;1024\n',head+b'102;dabe;8;6;777\n101;dabe;8;6;777\n',head+b'102;dabe;8;6;777;extra\n',head.replace(b'command',b'channel')]:reject(t,a)
reject(t+b'101;MUX;0;10\n',head+b'102;dabe;8;6;777\n')
print('synthetic boundary/unknown/schema tests PASS')
