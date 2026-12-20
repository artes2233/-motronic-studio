import csv,json,collections,struct
from pathlib import Path
d=Path(__file__).resolve().parent
root=d.parent
s=(d/'input_hold.csv').read_text().splitlines()
for mode,val in [('step',600),('invalid',1000)]:
 r=(d/f'input_{mode}.csv').read_text().splitlines();r.remove(f'4000000;ADC;2;{val}');assert r==s
out={}
for mode in ('step','hold','invalid'):
 for n in ('b20','b25','cfaf'):
  name=f'{mode}-{n}';p=d/'final'/name;ref=d/'ref'/name
  r=[{k:(int(v) if k not in ('pc','exec','next') else v) for k,v in x.items()}for x in csv.DictReader((p/'additive.csv').open(),delimiter=';')if x['pc']==x['exec']]
  at=lambda a:[x for x in r if x['pc']==a]
  q=(p/'summary.txt').read_text()
  assert all(x in q for x in('steps=1000000','software_resets=0','wd=0','HSI_lost=0','HSI_late=0','ROM_check=PASS'))
  coeff=0
  for b,c,a,e,f in zip(at('971d'),at('9720'),at('9725'),at('9728'),at('972d'),strict=True):
   assert b['r1a']==0x820a and c['r1a']==a['r1a']==0x820c and e['r1a']==f['r1a']==0x820e
   assert c['r48']>>8==a['4666']==f['4666'] and e['r48']>>8==f['4665']
   coeff+=1
  for b,c in zip(at('9637'),at('963c'),strict=True):
   assert b['r48']==c['44d6']==0
  vals=[]
  rom=(root/('temp_audit/7951.bin' if n=='cfaf' else f'stock25/{n}/7951.bin')).read_bytes()
  threshold=rom[0x6a76]
  pointer=struct.unpack_from('<H',rom,0x6a1a)[0]
  z=[x for x in at('e4bc') if x['455a']]
  for a,b,c,e in zip(at('c5ba'),at('c5cc'),at('c5d1'),z,strict=True):
   m=min(65535,2*a['4665']*a['4666']);dlt=a['4664']
   assert a['r1e']==m and dlt>threshold and a['r1c']&255==dlt
   expect=min(65535,a['455a']+dlt*(m>>8))
   assert expect==b['r1c']==c['455a']==e['455a'] and b['c5']&8
   assert a['cycle']<b['cycle']<c['cycle']<e['cycle']
   vals.append(dict(cycle=e['cycle'],contribution=expect,input_before=e['r42'],output=max(pointer,min(65535,e['r42']+expect))))
  e2=[x for x in at('e4da') if x['455a']]
  assert len(e2)==len(vals)
  for e,v in zip(e2,vals,strict=True):
   assert e['44d8']==v['output']
  for u,v,w in zip(at('e4da'),at('e4df'),at('e4e2'),strict=True):
   assert v['455a']==w['455a']==0 and w['c5']&8==0
  assert all(x['411a']==x['4116']==x['4118']==0 for x in r)
  assert not at('c609')
  assert len(vals)==(4 if mode=='step' else 2)
  c5d3=len(at('c5d3'))
  assert c5d3==(117 if mode=='invalid' else 0)
  eq=0
  for f in ref.iterdir():
   assert (p/f.name).read_bytes()==f.read_bytes(),(name,f.name)
   eq+=1
  assert eq==21
  out[name]=dict(initiated=len(vals),native_consumed=vals,invalid_ADC2_dispatch=c5d3,coefficient_pairs=coeff,zero_44d6_writes=len(at('9637')),zero_411a_normal_writes=len(at('ccee')),baseline_equal=eq)
print(json.dumps(out,indent=2));(d/'report.json').write_text(json.dumps(out,indent=2)+'\n')
