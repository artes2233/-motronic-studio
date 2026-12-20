from pathlib import Path
import csv,collections,hashlib,json,re,zipfile
p=Path(__file__).resolve().parent
sources={}
for n in ('original','kb'):
 rs=list(csv.DictReader((p/f'{n}.log').open(),delimiter=';'))
 assert len(rs)==14
 keys=['cases','errors','manual_vs_vm_v','zero_divisor','psw_errors','exact_negative_min']
 sources[n]={k:sum(int(r[k])for r in rs)for k in keys}
 assert sources[n]['cases']==554946 and sources[n]['errors']==0
 assert sources[n]['manual_vs_vm_v']==(467782 if n=='original' else 0)
a=list(csv.DictReader((p/'original.csv').open(),delimiter=';'))
b=list(csv.DictReader((p/'kb.csv').open(),delimiter=';'))
assert len(a)==len(b)
for x,y in zip(a,b):
 for k in x:
  if k in ('observed_psw','vm_v','jvt_pc','psw_after_jvt'):continue
  assert x[k]==y[k]
 diff=int(x['quotient'])==-(1<<(int(x['width'])-1)) and int(x['divisor'])!=0
 assert int(y['observed_psw'])==int(x['observed_psw'])|(0x3000 if diff else 0)
 assert int(y['psw_after_jvt'])==int(x['psw_after_jvt'])|(0x2000 if diff else 0)
 assert int(y['jvt_pc'],16)==int(x['jvt_pc'],16)+(2 if diff and not (int(x['initial_psw'])&0x1000) else 0)
 assert int(y['vm_v'])==int(y['manual_v'])
nv={}; total=fl=irq=0
for a in sorted((p/'native').glob('*_orig')):
 b=a.parent/(a.name[:-4]+'kb')
 files={}
 for f in sorted(a.iterdir()):
  assert f.read_bytes()==(b/f.name).read_bytes(),f
  files[f.name]=hashlib.sha256(f.read_bytes()).hexdigest()
 c=collections.Counter();skip=0
 for v in csv.DictReader((a/'signed_div.csv').open(),delimiter=';'):
  if v['executed']=='0':skip+=1;continue
  assert v['pc']=='ccb7' and int(v['divisor'])>0 and int(v['width'])==16
  assert all(not int(v[k])for k in ('dividend','actual_low','actual_high','mem4116','mem4118','mem411a'))
  assert int(v['actual_psw'])==int(v['initial_psw'])&~0x2000
  c[v['pc']]+=1
 fl+=len(files);total+=sum(c.values());irq+=skip
 assert 'status=limit steps=3200000' in (a/'summary.txt').read_text()
 nv[a.name[:-5]]=dict(executed=dict(c),irq_deferrals=skip,identical_files=files)
assert len(nv)==6 and fl==138 and total==3165 and irq==4
fuel={}
with zipfile.ZipFile(p.parent/'Motronic_405_Fuel_411A_DIV_Boundary_v1.zip') as z:
 for f in sorted((p/'fuel_compare').iterdir()):
  assert f.read_bytes()==z.read(f.name),f.name
  if f.suffix=='.log':fuel[f.name]=(f.read_text().splitlines()[0])
assert len(fuel)==6
out=dict(isolated=sources,native=nv,native_exec_per_build=total,native_identical_files=fl,native_irq_deferrals_per_build=irq,fuel_replay_identical_log_csv=12,fuel_replay_summaries=fuel)
(p/'report.json').write_text(json.dumps(out,indent=2)+'\n')
print('PASS',sources,'native_exec/build',total,'native_identical',fl,'firmware archive exact',12)
