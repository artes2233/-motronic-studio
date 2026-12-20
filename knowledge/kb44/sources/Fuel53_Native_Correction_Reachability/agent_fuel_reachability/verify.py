from pathlib import Path
import csv,re,json,collections
p=Path(__file__).resolve().parent
root=p.parent
raw=(p/'scenario.csv').read_text().splitlines()
raw.remove('5200000;ADC;0;300')
assert raw==(p/'control.csv').read_text().splitlines()
out={}
for mode in ('scenario','control'):
 for rom,clear in [('b20',16),('b25',60),('cfaf',60)]:
  k=f'{mode}-{rom}'
  d=p/'final'/k
  ref=p/'references'/k
  r=[]
  s=(d/'summary.txt').read_text()
  for x in ['steps=2500000','wd=0','software_resets=0','HSI_lost=0','HSI_late=0','ROM_check=PASS']: assert x in s,(k,x)
  for q in csv.DictReader((d/'fuel_gate.csv').open(),delimiter=';'):
   if q['pc']==q['exec_pc']:
    r.append({a:b if a in ('pc','exec_pc','next') else int(b) for a,b in q.items()})
  z=lambda address:[q for q in r if q['pc']==address]
  req=[q for q in z('9dad') if not(q['c5']&2)]
  assert len(req)==1 and req[0]['b7']&8 and req[0]['d8']==0
  arm=[q for q in z('c45e') if q['cycle']<req[0]['cycle']]
  assert len(arm)==1 and arm[0]['d8']==arm[0]['initd8']==(50 if rom=='cfaf' else 25)
  dec=[q['d8'] for q in z('c46b') if arm[0]['cycle']<q['cycle']<req[0]['cycle']]
  assert dec==list(range(arm[0]['d8'],0,-1))
  assert req[0]['cycle']<5_200_000
  times=dict(armed=arm[0]['cycle'],requested=req[0]['cycle'])
  row=dict(armed_d8=arm[0]['d8'],times=times,requests_at_9dad=len(z('9dad')),
   wait_at_c491=sum(1 for w in z('c491') if w['c5']&2 and w['cd']>w['rearmcd']))
  if mode=='control':
   assert not z('c50e') and not z('e459') and not z('e499') and not [q for q in r if q['b8']&2]
  else:
   activation=z('c50e');done=z('e499')
   assert len(activation)==len(done)==len(z('c511'))==len(z('c514'))==len(z('c51f'))==1
   start=activation[0];end=done[0]
   rearm=[q for q in z('c49a') if req[0]['cycle']<q['cycle']<start['cycle']][-1]
   enter=[q for q in z('c4aa') if rearm['cycle']<q['cycle']<start['cycle']][-1]
   b=(root/('temp_audit/7951.bin' if rom=='cfaf' else f'stock25/{rom}/7951.bin')).read_bytes()
   bound=min(255,rearm['limd2']+b[0x6a7f])
   assert rearm['d2']>bound and not(rearm['b6']&2) and not(rearm['bb']&64)
   assert enter['c5']&2 and enter['next']=='c504' and not(start['b8']&2) and not(start['c5']&2)
   assert z('c514')[0]['d6']==255 and z('c514')[0]['b8']&2
   assert z('c51f')[0]['b5']==(z('c514')[0]['r8e']+1)%6
   assert end['d6']==clear and end['b8']&2
   follow=next(q for q in z('e42a') if q['cycle']>end['cycle'])
   assert not(follow['b8']&2)
   ticks=[q['d6'] for q in z('e1fa') if q['b8']&2]
   assert ticks==[255]+list(range(clear))
   visited=[q['d6'] for q in z('e42a') if q['b8']&2]
   assert visited==[j for j in range(clear) for _ in range(6)]+[clear]
   cov=collections.Counter()
   prod=[]
   for starts,calc,finish,outcome in zip(z('e459'),z('e45d'),z('e46b'),[q for q in z('e46e') if q['b8']&2 and q['d6']<=15],strict=True):
    a=starts; i=a['d6']
    assert a['cycle']<calc['cycle']<finish['cycle']<outcome['cycle']
    assert a['b8']&2 and i<=15
    raw=b[(0xee7c if a['b8']&1 else 0xee6c)+i-0x8000]
    assert a['r3c']==256*raw
    product=a['r42']*a['r3c']
    assert product==calc['r38']+65536*calc['r3a']
    expected=65535 if product>>24>=192 else ((product<<2)&0xffffffff)>>16
    assert expected==finish['r3a']==outcome['r42']
    prod.append(product);cov[i]+=1
   assert dict(cov)==dict.fromkeys(range(16),6)
   times.update(load_gate=rearm['cycle'],enabled=start['cycle'],cleared=end['cycle'])
   row.update(load_threshold=bound,load_gate_d2=rearm['d2'],ring_steps_active=len(visited),native_multiply=len(prod),max_product=max(prod),saturations=len(z('e462')),wraps=sum(0x40000000<=x<0xc0000000 for x in prod),b8_clear_d6=end['d6'])
  eq=0
  for f in ref.iterdir():
   assert (d/f.name).read_bytes()==f.read_bytes(),(k,f.name)
   eq+=1
  assert eq==21
  row['baseline_equal']=eq
  out[k]=row
(p/'summary.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out,indent=2))
