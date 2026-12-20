from pathlib import Path
import csv,json,collections,re
p=Path(__file__).resolve().parent
out={}
for name in ['b20','b25','cfaf']:
 d=p/name;rows=list(csv.DictReader((d/'extra_maps.csv').open(),delimiter=';'));iso=list(csv.DictReader((p/f'{name}.extra.csv').open()));assert len(iso)==512 and all(x['errors']=='0' for x in iso);lut={(r['table'],int(r['axis_raw'])):int(r['oracle_q8']) for r in iso}
 counts=collections.Counter();pending={};last_exit={}
 for r in rows:
  pc=r['pc'];key='f8b8' if pc in ('a4c1','a4cd') else 'f8c4'
  if pc in ('a4c1','9357','9350'):
   if key in pending:assert all(r[k]==pending[key][k] for k in r if k!='cycle');counts['entry_deferrals']+=1
   pending[key]=r;continue
  if key not in pending:
   assert key in last_exit and all(r[k]==last_exit[key][k] for k in r if k!='cycle'),(key,r,last_exit.get(key));counts['exit_deferrals']+=1;continue
  last_exit[key]=r;e=pending.pop(key);x=int(e['d4' if key=='f8b8' else 'c9'])
  if e['pc']=='9350':counts['bypass']+=1;continue
  exp=lut[(key,x)];assert int(r['r48'])==exp,(name,e,r,exp)
  assert int(r['w4622' if key=='f8b8' else 'r54'])==(exp>>8 if key=='f8b8' else exp)
  counts[key]+=1
 for f in d.iterdir():
  if f.name=='extra_maps.csv':continue
  assert f.read_bytes()==(p.parent/'coord51/final'/name/f.name).read_bytes(),str(f)
  counts['baseline_equal']+=1
 counts['pending']=len(pending);counts['steps']=int(re.search(r'steps=(\d+)',(d/'summary.txt').read_text())[1]);out[name]=dict(counts)
print(json.dumps(out,indent=2));(p/'report.json').write_text(json.dumps(out,indent=2))
