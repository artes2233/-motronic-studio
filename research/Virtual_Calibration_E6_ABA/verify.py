#!/usr/bin/env python3
import csv,sys,collections,pathlib,hashlib
p=pathlib.Path(sys.argv[1])
trace=p/'witness.csv'
rows=list(csv.DictReader(trace.open(),delimiter=';'))
for r in rows:
 for k in r:
  if k in ('base','pc','next'):r[k]=int(r[k],16)
  elif k not in ('kind','mode'):r[k]=int(r[k])
seq={t:[r for r in rows if r['mode']==t] for t in 'AB'}
assert [[r['slot'] for r in seq[t] if r['kind']=='switch'] for t in 'AB']==[[50,50],[51,50]]
assert all(r['base']==0xeafe and r['slot']==(51 if r['mode']=='B' and r['phase']==1 else 50)
           for r in rows if r['kind']=='call')
def word(r):return (r['r52']<<16)|r['r50']
def stored(r):return (r['w452c']<<16)|r['w452a']
def independent(r,slot):
 w=word(r)
 for i in range(r['r57']):
  d=(256*slot+128)-(w>>16)
  if d==0:return (w&0xffff0000)+32768
  w=(w+d*r['r56'])&0xffffffff
 return w
evidence={}
for mode in 'AB':
 done=[]; pending=None;counts=collections.Counter()
 for r in seq[mode]:
  if r['pc']==0x9394 and r['kind']=='exec':assert r['r54']>>8==r['slot']
  if r['pc']==0x9399 and r['kind']=='exec':assert r['r56']==9
  if r['kind']=='call':
   assert not pending and r['next']==0xbcf7
   assert word(r)==stored(r) and r['r56']==9 and r['r54']>>8==r['slot']
   pending=r
  if r['kind']=='exec' and r['pc']==0x93b0:
   assert pending is not None
   assert r['w452a']==r['r50']
  if r['kind']=='exec' and r['pc']==0x93b5:
   assert pending is not None
   expect=independent(pending,pending['slot'])
   assert stored(r)==word(r)==expect,(mode,pending,r,expect)
   done.append((pending,r));counts[(pending['phase'],pending['r57'])]+=1;pending=None
 assert all(any(x['phase']==k for x,y in done) for k in range(3))
 print(mode,'complete chronologies by phase/R57:',sorted(counts.items()))
 evidence[mode]=done
before=lambda m:[(p['cycle'],word(p),stored(q)) for p,q in evidence[m] if p['phase']==0]
assert before('A')==before('B')
diverges=[]; available={r['cycle']:(r,s) for r,s in evidence['A']}
for b,q in evidence['B']:
 if b['phase']==1 and b['cycle'] in available:
  a,r=available[b['cycle']]
  if all(a[x]==b[x] for x in ('r50','r52','r56','r57','word4472','D2')) and stored(r)!=stored(q):
   diverges.append((a,r,b,q))
assert diverges,'No real matched-input causal difference'
a,r,b,q=diverges[0]
present=lambda r: f"0x{r:08X}"
print('First aligned changed case',a['cycle'],'W_in',present(word(a)),'R56',a['r56'],'R57',a['r57'],'stock',present(stored(r)),'B',present(stored(q)),'delta',stored(q)-stored(r))
assert (stored(q)-stored(r))&0xffffffff==256*9
restored=next((r,s) for r,s in evidence['B'] if r['phase']==2 and r['r57'] and independent(r,51)!=stored(s))
assert restored[0]['slot']==50
print('First eligible restored at',restored[0]['cycle'],'W_in',present(word(restored[0])),'with stock',present(stored(restored[1])),'if 51 were retained',present(independent(restored[0],51)))
assert len(evidence['A'])==len(evidence['B'])==299
paired={t:{r['cycle']:r for r in seq[t] if r['kind']=='exec' and r['pc']==0x93d0} for t in 'AB'}
assert paired['A'].keys()==paired['B'].keys() and len(paired['A'])==301
quantized=[(cy,x['byte46ce'],paired['B'][cy]['byte46ce'])
           for cy,x in paired['A'].items() if x['byte46ce']!=paired['B'][cy]['byte46ce']]
assert quantized==[(12060448,14,15),(23924622,24,25),(36071362,31,32)]
a2=[q for r,q in evidence['A'] if r['phase']==2]
b2=[q for r,q in evidence['B'] if r['phase']==2]
assert [r['cycle'] for r in a2]==[s['cycle'] for s in b2]
gaps=[stored(s)-stored(r) for r,s in zip(a2,b2)]
assert gaps[0]==228798 and gaps[-1]==218106 and all(x>=y>0 for x,y in zip(gaps,gaps[1:]))
print('Post-rollback accumulator gap',gaps[0], '->',gaps[-1],'not zero; differing 46CE publications:',quantized)
ulog=(p/'replay.log').read_text()
assert ulog.count('ROM_check=PASS;b732;cal=cf78 original_final=1')==2
print('Trace SHA',hashlib.sha256(trace.read_bytes()).hexdigest())

