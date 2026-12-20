import csv,collections,json,hashlib
from pathlib import Path
p=Path(__file__).resolve().parent
summary={}
for n in ['long400-b20','long400-b25','long400-cfaf','longalt-b20']:
 d=p/n;c=collections.Counter(); samples=[];sel=collections.Counter()
 trace=d/'corr.csv'
 for x in csv.DictReader(trace.open(),delimiter=';'):
  pc=x['pc']
  if pc!=x['exec']:continue
  c[pc]+=1
  if pc in ('ce0a','cc33','cd09','cf7b','ced9','cbaa','c69d'):
   if sel[pc]<3:samples.append(x);sel[pc]+=1
  if pc=='ce0a':c['ce0a_bd_inhibit']+=int(x['bd'])&1
  if pc=='cbaa':c['cbaa_rc2_7_clear']+=not (int(x['c2'])&128)
 assert c['cc33']==0 and c['cbaa_rc2_7_clear']==0
 (p/f'{n}.excerpt.json').write_text(json.dumps(samples,indent=2)+'\n')
 summary[n]={'count':dict(c),'trace_sha256':hashlib.sha256(trace.read_bytes()).hexdigest(),'summary':(d/'summary.txt').read_text()}
(p/'long_summary.json').write_text(json.dumps(summary,indent=2)+'\n')
