from pathlib import Path
from collections import Counter
import csv, json, shutil, hashlib
p=Path(__file__).resolve().parent
o=p/'evidence';o.mkdir(exist_ok=True)
def ix(x):return int(x,16)
def s(x):return x-65536 if x>=32768 else x
selected=['trial','adc3-b20','adc3-b25','adc3-cfaf','b20-low','b20-high','b20-maf200','b25-maf200','cfaf-maf200','passive-b20','passive-b25','passive-cfaf']
report={}
for key in selected:
 d=p/key
 if not (d/'summary.txt').exists() or not (d/'summary.txt').stat().st_size:continue
 coverage={r['pc_hex']:int(r['executions']) for r in csv.DictReader((d/'coverage.csv').open(),delimiter=';')}
 f=(d/'watch.csv').open()
 rows=csv.DictReader(f,delimiter=';')
 first={}
 count=Counter()
 lim={k:[1<<30,-(1<<30)] for k in ('w410e','w4114','w4116','w4118','w411a')}
 extract=[]
 prev={k:0 for k in lim}
 transitions=Counter()
 for r in rows:
  if any(r[k] is None for k in lim):continue
  t=int(r['cycle']); pc=r['pc']
  if t<100000:continue
  for k in lim:
   val=int(r[k]); v=val if k=='w411a' else s(val)
   lim[k][0]=min(lim[k][0],v);lim[k][1]=max(lim[k][1],v)
   if prev[k]!=val:
    transitions[k]+=1
    tag=k+'_first'
    if tag not in first:first[tag]=r
    if len(extract)<2000:extract.append(r)
   prev[k]=val
  for tag,cond in (
   ('ce0a',pc=='ce0a'),('bc0_set',pc=='932d'),('cc3d_gate',pc=='cc3d' and r['next']!='cca3'),
   ('zone1_natural',pc=='cbaa' and int(r['c2'])&255==1),
   ('zone4_natural',pc=='cbaa' and int(r['c2'])&255==4),
   ('cc33',pc=='cc33'),('cd1c',pc=='cd1c')):
   if cond:
    count[tag]+=1
    first.setdefault(tag,r)
 if extract:
  with (o/(key+'.transitions.csv')).open('w') as h:
   wr=csv.DictWriter(h,fieldnames=rows.fieldnames,delimiter=';');wr.writeheader();wr.writerows(extract)
 def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
 shutil.copyfile(d/'summary.txt',o/(key+'.summary.txt'))
 reg=(d/'memory.bin').read_bytes()
 report[key]={'summary':(d/'summary.txt').read_text().splitlines()[0],'r68_end':f'{reg[0x68]+256*reg[0x69]:04x}','observed':dict(count),'first_evidence':first,'transition_count':dict(transitions),'ranges':lim,'coverage':{x:coverage.get(x,0) for x in ('a6a7','a6ac','932d','c8b5','c8ba','c96d','c972','cc15','cc33','cc3d','cc45','cc4e','cc50','cc59','cc6d','cc79','cc7e','cc8d','cc9e','ccb7','cce4','ccee','cd1c','cd3d','cd46','cd68','cd6d','ce0a','e49f','e4a6','e4b3','e4d5')},'full_watch_sha256':sha(d/'watch.csv'),'coverage_sha256':sha(d/'coverage.csv')}
(o/'report.json').write_text(json.dumps(report,indent=2)+'\n')
