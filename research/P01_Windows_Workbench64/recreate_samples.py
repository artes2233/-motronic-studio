"""Repackage accepted archived trace bytes, not execute firmware."""
import zipfile, pathlib, hashlib, json, io, sys
p=pathlib.Path(__file__).resolve().parent
s=pathlib.Path(sys.argv[1]);assert hashlib.sha256(s.read_bytes()).hexdigest()=='662a2bf73b80e5afe821ee211a8d9b92fd03738a3056d0a48afb1ffda3e93b57'
with zipfile.ZipFile(s) as outer:
 assert outer.testzip() is None
 nested=outer.read('Portativnyy_Obzor_Arkhivov_Windows.zip')
with zipfile.ZipFile(io.BytesIO(nested)) as z:
 assert z.testzip() is None
 for line in z.read('SHA256SUMS').decode().splitlines():
  h,n=line.split(maxsplit=1); assert hashlib.sha256(z.read(n)).hexdigest()==h
 assert (p/'engine.js').read_bytes()==z.read('engine.js')
 for name in ['base','adc','rpm']:
  data={k:z.read(f'samples/{name}/{k}') for k in ['config.json','run.json','trace.csv','scenario.csv']}; old=json.loads(data['run.json']); assert hashlib.sha256(data['scenario.csv']).hexdigest()==old['scenario_sha256']; trace=data['trace.csv']; m={'schema':'motronic405-share/v1','source_mode':'stock_vm_batch','physical_measurement':False,'units':'raw model observations; oscillator-equivalent model ticks, not measured seconds','scenario_sha256':old['scenario_sha256'],'inputs_sha256':old['inputs_sha256'],'config':old['config'],'summary':old['summary'],'manual_commands':[],'files':{'trace.csv':{'bytes':len(trace),'sha256':hashlib.sha256(trace).hexdigest()}}}; out=p/'samples'/f'{name}.archive.m405.json'; b=(json.dumps({'manifest':m,'files':{'trace.csv':trace.decode('ascii')}},indent=2)+'\n').encode();assert out.read_bytes()==b, 'unexpected sample bytes';print(name,hashlib.sha256(b).hexdigest())
