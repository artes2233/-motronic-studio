from pathlib import Path
from collections import Counter
import csv,hashlib,json
p=Path(__file__).resolve().parent;t={}
for n in ('b20','b25','cfaf'):
 f=p/(n+'.csv')
 with f.open() as inp: rows=list(csv.DictReader(inp))
 seen=set(); c=Counter(); hits=Counter(); steps=0
 for r in rows:
  k=r['kind'];a,stop,cd,f1,f2,hit,s=map(int,list(r.values())[1:]);case=(k,a,stop,cd,f1,f2)
  assert case not in seen
  seen.add(case); c[k]+=1; steps+=s
  if k=='framing': assert 0<=a<256 and stop in (0,1) and cd==0 and f1==f2==-1; want=(a,stop)==(16,1)
  elif k=='gate': assert (a,stop,f1,f2)==(16,1,-1,-1) and 0<=cd<256; want=cd<50
  elif k=='single': assert (a,stop,cd,f2)==(16,1,0,-1) and 100<=f1<120; want=True
  else: assert k=='pair' and (a,stop,cd)==(16,1,0) and 100<=f1<f2<120;want=not (f1 in (108,109,110) and f2 in (108,109,110))
  assert hit==(199 if want else -1)
  hits[k]+=int(want)
 assert c==dict(framing=512,gate=256,single=20,pair=190)
 t[n]=dict(cases=len(rows),steps=steps,accepts=hits,sha256=hashlib.sha256(f.read_bytes()).hexdigest())
 assert t[n]==t['b20']
j=dict(results=t,total_cases=sum(a['cases'] for a in t.values()),total_instructions=sum(a['steps'] for a in t.values()))
(p/'report.json').write_text(json.dumps(j,indent=2)+'\n');print(json.dumps(j,indent=2))
