import csv,gzip,collections,json
from pathlib import Path
p=Path(__file__).resolve().parent
out={}
for name in ('b20','b25','cfaf'):
 counts=collections.Counter();keys=set();steps=0;sweeps=collections.defaultdict(set)
 with gzip.open(p/(name+'.csv.gz'),'rt') as f:
  for r in csv.DictReader(f):
   fast,s,first,pert,last,convs,mcount,ma,cmd,l,t,hi,lo,n=[int(x) for x in r.values()]
   k=fast,s,first,pert
   assert k not in keys and fast in (0,1) and 0<=s<=255 and 0<=first<=1023
   keys.add(k);steps+=n
   assert l==5 and t==251
   value=hi*256+lo
   if s<=14:
    if pert: assert first in (0,3,4,255,256,511,512,1023) and pert in (1,2); counts[f'retry{pert}']+=1
    else: sweeps[(fast,s)].add(value);counts['full']+=1
    ref=(first^1023) if pert else first
    assert value==ref==last and hi==ref>>8 and lo==ref&255 and convs==1+bool(pert)
    assert cmd==(8+min(s,7))
    assert (mcount,ma)==((convs,0x6080+256*(s-7)) if s>=7 else (0,0))
   else:
    assert pert==0 and first==1023 and (value,last,convs,mcount,ma,cmd)==(0,0,0,0,0,0)
    counts['invalid']+=1
 assert all(v==set(range(1024)) for v in sweeps.values()) and len(sweeps)==30
 assert counts=={'full':30720,'invalid':482,'retry1':240,'retry2':240} and len(keys)==31682
 out[name]=dict(cases=len(keys),instructions=steps,by_kind=counts)
 assert out[name]==out['b20']
total={k:sum(r[k] for r in out.values()) for k in ('cases','instructions')}
(p/'report.json').write_text(json.dumps({'total':total,'roms':out},indent=2)+'\n')
print(total)
