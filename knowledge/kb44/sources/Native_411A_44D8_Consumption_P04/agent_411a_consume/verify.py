from collections import Counter
from pathlib import Path
from hashlib import sha256
import csv,json
p=Path(__file__).resolve().parent
names=('b25','cfaf','control')
def h(path):return sha256(path.read_bytes()).hexdigest()
def sat(x):return min(65535,max(0,x))
def signed(x):return -(x&32767) if x&32768 else x
def process(n):
 d=p/n
 m=Counter()
 p0=None
 histogram=Counter()
 evidence=[]
 lo=0x10000;hi=0
 ecols=['cycle','load_cycle','arith_cycle','publish_cycle','r42_in','w4116','w4118','w411a','signed_magnitude','observed_after_signed','w455a','floor','expected','actual','counterfactual_without_411a','effect']
 f=d/'consumption.csv'
 for line in csv.DictReader(f.open(),delimiter=';'):
  r={k:(v if k in ('pc','next') else int(v)) for k,v in line.items()}
  pc=r['pc'];m[pc]+=1
  if pc in ('cce4','ccee'):continue
  if pc=='e49c':
   assert p0 is None
   p0={'start':r}
   continue
  assert p0 is not None,(n,r)
  assert pc not in p0,(n,r)
  p0[pc]=r
  if pc!='e4d5':continue
  a=p0['start']; b=p0.get('e49f')
  bypass=bool(a['b6']&4)
  base=a['r42_before']; floor=r['floor']
  assert floor==500 and r['w4118']==0
  if bypass:assert b is None
  elif b:assert b['r38_after']==b['w411a']
  assert bypass==(b is None)
  raw=b['w411a'] if b else 0
  signedmag=signed(raw)
  y=sat(base+signedmag)
  rr=p0.get('e4b5') if raw&32768 else p0.get('e4a7')
  if rr:
   assert rr['r42_before']==base and rr['r38_before']==(raw&32767)
   assert rr['r42_after']==((base+signedmag)&65535)
  else:assert bypass
  additive=p0.get('e4bc')
  av=additive['w455a'] if additive else 0
  if additive:
   assert additive['r42_before']==y and additive['r42_after']==((y+av)&65535)
  else:assert bypass or base+signedmag>65535
  actual=r['w44d8_after']
  expected=max(floor,sat(y+av))
  cf=max(floor,sat(base+av))
  assert actual==expected==r['r42_before']==r['r42_after']
  m['iterations']+=1;m['bypass']+=bypass;m['floor']+=('e4d0' in p0);m['nonzero_additive']+=bool(av)
  if raw: m['nonzero_encoded']+=1;histogram[f'{raw:04X}']+=1
  if signedmag:
   m['magnitude']+=1
   if expected!=cf: m['effective']+=1
   else: m['masked']+=1
   m['nonzero_in_4116']+=bool(b['w4116'])
   lo=min(lo,actual);hi=max(hi,actual)
  if raw:
   evidence.append([a['cycle'],b['cycle'],rr['cycle'],r['cycle'],base,b['w4116'],b['w4118'],f'{raw:04X}',signedmag,rr['r42_after'],av,floor,expected,actual,cf,actual-cf])
  p0=None
 m['unfinished_at_limit']=bool(p0)
 assert m['nonzero_encoded']==len(evidence)
 if n=='control':assert m['nonzero_encoded']==m['magnitude']==0
 else:assert m['magnitude']>0 and m['effective']>0
 s=(d/'summary.txt').read_text()
 assert all(x in s for x in ('steps=117000000','ROM_check=PASS','software_resets=0','HSI_lost=0','collisions=0','wd=0'))
 same={}
 if n!='control':
  ref=json.loads((p/'accepted_passive_hashes.json').read_text())[n]
  new={x.name:x for x in d.iterdir() if x.name!='consumption.csv'}
  new['@stdout']=p/f'{n}.stdout'
  assert set(ref)==set(new)
  for k,x in new.items():
   assert h(x)==ref[k],k
   same[k]=h(x)
 out=p/'evidence';out.mkdir(exist_ok=True)
 with (out/f'{n}.applications.csv').open('w') as w:
  cw=csv.writer(w);cw.writerow(ecols);cw.writerows(evidence)
 (out/f'{n}.summary.txt').write_text(s)
 return dict(counts=dict(m),encoded_histogram=dict(histogram),actual_magnitude_range=(lo,hi) if m['magnitude'] else None,observationally_identical=same,raw_trace_sha=h(f))
out={n:process(n) for n in names}
(p/'evidence/report.json').write_text(json.dumps(out,indent=2)+'\n')
for n,r in out.items():print(n,r['counts'],r['encoded_histogram'])
