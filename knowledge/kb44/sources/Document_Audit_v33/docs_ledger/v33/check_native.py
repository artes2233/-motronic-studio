from pathlib import Path
from collections import Counter
import json
d=Path(__file__).resolve().parent
result={}
fields='r38 r39 r3a r3c r3e r40 r49 r62 r80 r94 r96 m4456 m445a m4472 m4646 w4402 w4404 r4402 r4404'.split()
for n in ['b20','b25','cfaf']:
 count=Counter(); skipped=Counter(); stores={}; linked=Counter()
 for line in (d/(n+'.native.csv')).read_text().splitlines():
  row=line.split(',')
  assert row[0]=='DW' and len(row)==5+2*len(fields),(row[:5],len(row))
  L=len(fields);step=int(row[1]);pc=row[3];nxt=row[4+L]
  pre=dict(zip(fields,map(lambda q:int(q,16),row[4:4+L])));post=dict(zip(fields,map(lambda q:int(q,16),row[5+L:])))
  def p(k):return pre[k]
  def a(k):return post[k]
  targets={'a3c4':'a3c9','a3b3':'a3b8','a390':'a395','e74f':'e755','e800':'e803','e803':'e808','e808':'e80d','dcbb':'dcc0','dcf4':'dcf9','dd09':'dd0c'}
  if pc not in targets:continue
  if nxt!=targets[pc]:
   skipped[pc]+=1; continue
  count[pc]+=1
  if pc=='a390': # track last native table candidate, kept across ISR calls
   last=(p('r49'),p('m4472')>>8)
  if pc=='a3c4':
   assert a('m445a')==max(*[last[0],p('m4646')]),(n,step,pre,last)
   assert p('m4646')==(p('m4472')>>11)+1
  if pc=='e74f':assert a('r3a')==((p('r3e')-p('m445a'))&65535)
  if pc=='e800':assert a('r3e')==((p('r3e')+p('r80'))&65535)
  if pc in ('e803','e808'):
   variant='4402' if pc=='e803' else '4404';key=(variant,p('r38'))
   assert a('w'+variant)==p('r3e' if pc=='e803' else 'r40')
   stores[key]=a('w'+variant)
  if pc in ('dcbb','dcf4'):
   variant='4402' if pc=='dcbb' else '4404';key=(variant,p('r62'))
   assert a('r94' if pc=='dcbb' else 'r96')==p('r'+variant)
   if stores.get(key)==p('r'+variant):
    linked[pc]+=1
 result[n]={'confirmed':dict(count),'interrupt_or_nonmatching_transition':dict(skipped),'ram_store_to_read_linked':dict(linked)}
print(json.dumps(result,indent=2))
(d/'native_report.json').write_text(json.dumps(result,indent=2)+'\n')
