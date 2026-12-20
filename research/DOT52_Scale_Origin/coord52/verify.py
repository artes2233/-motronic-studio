from pathlib import Path
import csv,json,collections,re
p=Path(__file__).resolve().parent
out={}
for name in ['b20','b25','cfaf']:
 d=p/name;rows=list(csv.DictReader((d/'scale_native.csv').open(),delimiter=';'))
 counts=collections.Counter();same=0;entry=None
 for row in rows:
  if row['kind']=='entry':
   if entry is not None:
    assert {k:v for k,v in row.items() if k!="cycle"}=={k:v for k,v in entry.items() if k!="cycle"}
    counts["irq_entry_deferrals"]+=1
   entry=row;continue
  assert entry is not None
  e={k:int(v) for k,v in entry.items() if k not in ('pc','kind')};a={k:int(v) for k,v in row.items() if k not in ('pc','kind')}
  bypass=entry['pc']=='c5e2'
  if bypass:word,shift=e['d4'],e['sh']
  else:
   val=e['i'] if e['i']<32768 else e['i']-65536
   s=max(-32768,min(32767,e['ea']-32768+val))
   q=max(0,min(65535,e['de']+s))
   product=q*e['d4'];n=32-product.bit_length() if product else 31
   word=((product<<n)&0xffffffff)>>16;shift=(e['sh']-n+1)&255
   counts['nonneutral']+=(q!=32768)
  assert a['act']==word and a['exp']==shift,(name,e,a,word,shift)
  assert bool(a['c5']&128)==bool(e['b6']&4)
  counts['bypass']+=bypass;counts['cases']+=1
  counts['startup']+=bool(e['b6']&4)
  entry=None
 for f in d.iterdir():
  if f.name=='scale_native.csv':continue
  assert f.read_bytes()==(p.parent/'coord51/final'/name/f.name).read_bytes(),str(f)
  same+=1
 counts['unchanged_files']=same;counts['pending_at_stop']=bool(entry)
 counts['steps']=int(re.search(r'steps=(\d+)',(d/'summary.txt').read_text())[1])
 out[name]=dict(counts)
print(json.dumps(out,indent=2));(p/'verified.json').write_text(json.dumps(out,indent=2))
