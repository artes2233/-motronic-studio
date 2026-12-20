import csv, pathlib, hashlib, json
from collections import Counter, defaultdict
from itertools import zip_longest
rows=[]; sites=defaultdict(Counter)
for rom in ('b20','b25','cfaf'):
 stats=Counter()
 with open(f'{rom}_base.csv') as fa,open(f'{rom}_n_only.csv') as fb:
  for a,b in zip_longest(csv.DictReader(fa),csv.DictReader(fb)):
   assert a is not None and b is not None
   differences={k for k in a if a[k]!=b[k]}
   assert differences <= {'nlive'}, (a,b,differences)
   assert int(a['nlive'])==0
   assert int(b['nlive']) == (int(b['live']) if int(b['input']) else 0)
   c=Counter(pairs=1,steps_both=2*int(a['steps']),irq_pre=int(a['pre']),irq_live=int(a['live']),irq_post=int(a['post']),restores=int(a['restored']),immediate_after_norml=int(a['adjacent']),n_set_restores=int(b['nlive']),deferred_after_popf=int(a['delay']))
   stats.update(c);sites[(rom,f"{int(a['pc']):04X}")].update(c)
 rows.append({'rom':rom,**stats})
rows.append({'rom':'TOTAL',**sum((Counter({k:v for k,v in row.items() if k!='rom'}) for row in rows),Counter())})
for name,rs in [('summary.csv',rows),('site_summary.csv',[{'rom':rom,'pc':pc,**counts} for (rom,pc),counts in sites.items()])]:
 with open(name,'w') as f:
  w=csv.DictWriter(f,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)
print(json.dumps(rows,indent=2))
