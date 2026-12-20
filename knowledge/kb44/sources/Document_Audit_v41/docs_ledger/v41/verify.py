import csv,json,re,collections
from pathlib import Path
p=Path(__file__).resolve().parent;root=p.parent.parent
roms={'b20':'stock25/b20/7951.bin','b25':'stock25/b25/7951.bin','cfaf':'temp_audit/7951.bin'}
report={}
for name,path in roms.items():
 b=(root/path).read_bytes();w=lambda a:int.from_bytes(b[a-0x8000:a-0x7ffe],'little')
 assert w(0x82b2)==0xaa and w(0xf978)==0xf7dc
 tbl=b[0x77dc:0x77f2];assert tbl[:2]==bytes((0xcb,10))
 knots=[256-sum(tbl[2+i:12]) for i in range(10)]; vals=list(tbl[12:22]);coef=b[0x6a8d]
 assert knots==[1,2,4,7,10,13,15,17,21,26]
 def q(cb):
  if cb<=knots[0]: return vals[0]*256
  if cb>=knots[-1]: return vals[-1]*256
  i=next(i for i in range(9) if knots[i]<=cb<knots[i+1])
  return 256*vals[i]+256*(vals[i+1]-vals[i])*(cb-knots[i])//(knots[i+1]-knots[i])
 counts=collections.Counter();k=0
 for cb in range(256):
  raw=q(cb)
  for tick in (0,1,2,7,31,64,128,255):
   s=8*coef*tick
   old={0,1,raw,raw+1,32768,65535,raw+s,raw+s+1}
   if raw:old.add(raw-1)
   if raw+s:old.add(raw+s-1)
   for prev in old:counts['equal' if prev==raw else 'immediate_rise' if prev<raw else 'direct_fall' if prev-raw<=s else 'downward_limited']+=4
  counts['bypass_4006.0']+=8
 with (p/(name+'.csv')).open() as f:
  for row in csv.DictReader(f):
   cb,tick,old,g,b7,d8,d3,lo,s,target,o,c04,c51=map(int,list(row.values())[:-2]);k+=1
   need=0 if g else q(cb)
   lim=int(not g and old-need>8*coef*tick)
   pcs=set(row['path'].split())
   assert lo==(65536 if g else need) and target==need and s==8*coef*tick
   assert o==(old-s if lim else need) and c04==lim and c51==bool(not lim and b7 and not d8)
   assert ('9d6d' in pcs)==(not g) and ('9d9a' in pcs)==lim and '9db0' in pcs
 s=(p/(name+'.log')).read_text()
 match=re.search(r'cases=(\d+) instructions=(\d+) EA8D=(\d+)\n',s);n,ins,c=map(int,match.groups())
 recorded={a:int(v) for a,v in (line.split('=') for line in s.splitlines()[1:])}
 assert n==sum(counts.values()) and recorded==counts and c==coef
 report[name]=dict(cases=n,instructions=ins,sample_trace_rows=k,axis_raw=knots,table_raw=vals,limit_coefficient=coef,branches=recorded)
total={k:sum(v[k] for v in report.values()) for k in ('cases','instructions','sample_trace_rows')}
(p/'report.json').write_text(json.dumps({'roms':report,'total':total},indent=2)+'\n')
print(total)
