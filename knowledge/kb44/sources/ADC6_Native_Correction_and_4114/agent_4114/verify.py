from pathlib import Path
from collections import Counter
import csv,json,re
p=Path(__file__).resolve().parent
res={}
for a in (111,450,650):
 for n in ('b20','b25','cfaf'):
  key=f'{a}-{n}';d=p/'final'/key
  s=(d/'summary.txt').read_text()
  for marker in ['steps=1500000','ROM_check=PASS','wd=0','software_resets=0','HSI_lost=0','collisions=0','overruns=0']:assert marker in s,(key,marker)
  rows=([ {k:(int(v)if k not in ('pc','exec','next') else v) for k,v in j.items()}
           for j in csv.DictReader((d/'corr.csv').open(),delimiter=';') if j['pc']==j['exec'] ])
  at=lambda x:[r for r in rows if r['pc']==x]
  src=at('c69d'); snap=at('c6c9')
  qs=[];ctrl=[]
  for x,y in zip(src,snap,strict=True):
   s1=max(-32768,min(32767,x['word44ea']-32768+((x['word4114']+32768)%65536)-32768))
   q=max(0,min(65535,x['word44de']+s1))
   assert y['r20']==q and y['cycle']>x['cycle'] and x['word4114']==0,(key,x,y)
   qs.append(q)
  ni=0;inc=[]
  for j,x in enumerate(rows):
   if x['pc']=='c64c':
    y=next(v for v in rows[j+1:] if v['pc']=='c689')
    assert x['b7']&64 and x['c1']&7==7 and not(x['c1']&128)
    assert x['c1']&32 # activated EA/993D latch in accepted positive sessions
    assert x['norm'] in (26,162)
    assert y['cycle']>x['cycle']
    inc.append(y['r26']-x['r26'])
  assert not at('cc33')
  if a==450:
   assert not inc and set(qs)=={32768}
  elif a==111: assert set(inc)=={26 if n=='b20' else 28}
  else: assert set(inc)=={-26 if n=='b20' else -28} and min(qs)<32768
  ref=p/'references'/key
  eq=0
  for f in ref.iterdir():
   assert (d/f.name).read_bytes()==f.read_bytes(),(key,f.name)
   eq+=1
  assert eq==21
  res[key]=dict(baseline_equal=eq,calls=len(src),control_calls=len(at('c64c')),q_min=min(qs),q_max=max(qs),q_nonneutral=sum(x!=32768 for x in qs),updates=Counter(inc),word44ea_min=min(x['word44ea'] for x in src),word44ea_max=max(x['word44ea'] for x in src), ced9_writes=len(at('ced9')), cf7b_writes=len(at('cf7b')),writes_4114=len(at('cc33')))
print(json.dumps(res,indent=2));(p/'summary.json').write_text(json.dumps(res,indent=2)+'\n')
