import csv,hashlib,json,zipfile,io,sys
from decimal import Decimal
from pathlib import Path
H=lambda b:hashlib.sha256(b).hexdigest()
P=Path(sys.argv[1]); E=P/'Motronic_M50_Engine_Model_01.zip'; V=P/'Motronic_M19_Existing_ShareLog_Archive_Roundtrip_Audit.zip'
assert H(E.read_bytes())=='e96ea8834f0694ac589aae6520de8e8775b65673b1d32638f4fac72f3e6de59c'
assert H(V.read_bytes())=='4ad9fc3e2f56c8ac7372a2e60674df25548fee56f515d03f78aa4789d7df1235'
streams=[]
with zipfile.ZipFile(E) as z:
 for n in ['scenario.csv','feedback.csv']:
  b=z.read(n); rows=list(csv.DictReader(io.StringIO(b.decode()))); t=[Decimal(r['time_s']) for r in rows]; errors=[abs(x-Decimal(i+1)/100) for i,x in enumerate(t)]; assert all(a<b for a,b in zip(t,t[1:])); assert max(errors)<Decimal('1e-9')
  streams.append(dict(member=n,source_sha256=H(b),archive_sha256=H(E.read_bytes()),clock='synthetic_plant_seconds',rows=len(rows),first=str(t[0]),last=str(t[-1]),max_grid_error_s=str(max(errors)),run_id=None,seq=None,identity=H(b),physical=False))
with zipfile.ZipFile(V) as z:
 for n in ['fixtures/ARCHIVE_base.m405.json','fixtures/ARCHIVE_adc.m405.json']:
  b=z.read(n); j=json.loads(b); trace=j['files']['trace.csv'].encode(); assert H(trace)==j['manifest']['files']['trace.csv']['sha256']; rows=list(csv.DictReader(io.StringIO(trace.decode()),delimiter=';')); t=[int(r['cycles']) for r in rows]; d=[b-a for a,b in zip(t,t[1:])]; assert min(d)>0
  streams.append(dict(member=n,source_sha256=H(trace),container_sha256=H(b),archive_sha256=H(V.read_bytes()),clock='vm_model_cycles',rows=len(rows),first=t[0],last=t[-1],min_interval=min(d),max_interval=max(d),run_id=None,seq=None,identity=H(b),observer_pc_example=rows[0]['pc_hex'],access_pc=None,producer_pc=None,physical=False,scenario_sha256=j['manifest']['scenario_sha256']))
# No clock bridge is established in these sources. The gate permits only same-source time comparisons.
def compare(a,b):
 if a['identity']!=b['identity'] or a['clock']!=b['clock']: raise ValueError('UNPROVEN_COMMON_TIMEBASE')
 return True
checks=[]
for i,a in enumerate(streams):
 assert compare(a,a); checks.append({'pair':[i,i],'expected':'allow same source','pass':True})
 for k,b in enumerate(streams):
  if k<=i:continue
  try: compare(a,b)
  except ValueError: checks.append({'pair':[i,k],'expected':'reject unproven common timebase','pass':True})
  else: raise AssertionError('cross-source merge')
print(json.dumps({'task_id':'CPU-0BD-CLOCK-01','passport':'0BD 15:40','status':'READY','evidence':'VERIFIED_HOST','streams':streams,'checks':checks,'scope':'static archive audit; proposed conservative comparison gate, not production UI test; row index is not event seq; no cross-clock mapping or live freshness established'},indent=2))
