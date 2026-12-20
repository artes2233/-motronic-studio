
from pathlib import Path
import csv,sys
p=Path(sys.argv[1]) if len(sys.argv)>1 else Path('agent_cfaf_adc2_phase')
N=lambda r,n:int(r[n])
expected={
 'b25':(1540812574,1540908970,1540897808,'cb8d',1540898524,1541060770,1541157718),
 'cfaf':(1540818944,1540883206,1540898532,'cbb0',1541141828,1541051316,1541122746),
}
for k,(rise,lat,gate,branch,update,fall,unlat) in expected.items():
 log=(p/f'{k}.log').read_text()
 assert all(s in log for s in ('steps=117000000','resets=0','wd=0','HSI_lost=0','HSO_overwrite=0','ROM_check=PASS','final411a=32772'))
 with (p/f'{k}.trace.csv').open() as f: rows=list(csv.DictReader(f,delimiter=';'))
 def at(pc,t):
  r,=[x for x in rows if x['pc']==pc and N(x,'cycle')==t]
  return r
 on=at('c42e',rise); off=at('c42e',fall); l=at('a6ac',lat); u=at('a6a7',unlat)
 assert (N(on,'raw463f'),N(off,'raw463f'))==(250,83)
 assert (N(on,'old4006')&1,N(on,'new4006')&1,N(off,'old4006')&1,N(off,'new4006')&1)==(0,1,1,0)
 assert (N(l,'oldbd')&1,N(l,'newbd')&1,N(u,'oldbd')&1,N(u,'newbd')&1)==(0,1,1,0)
 assert all(x['next']==('cbb0' if N(x,'newbd')&1 else 'cb8d') for x in rows if x['pc']=='cb8a')
 g=at('cb8a',gate); assert g['next']==branch and (N(g,'new4006')&1,N(g,'w4302')&255,N(g,'w4116'))==(1,1,0)
 w,=[x for x in rows if x['pc']=='cc6d' and x['w4116']!=x['old4116']]
 assert (N(w,'cycle'),N(w,'old4116'),N(w,'w4116'),N(w,'w410e'),N(w,'w4114'),N(w,'w44de'),N(w,'d2'),N(w,'w4302')&255)==(update,0,65533,64768,0,24576,54,6)
 assert (N(w,'new4006')&1,N(w,'newbd')&1)==(int(k=='b25'),0)
 if k=='b25':
  assert rise<gate<update<lat and N(at('cc4e',1540898434),'w4302')&255==0
 else:
  assert rise<lat<gate<fall<unlat<update
  assert at('cbb0',1540898550)['next']=='cca3'
  assert all((N(x,'w4302')&255,N(x,'w4116'))==(1,0) for x in rows if gate<=N(x,'cycle')<unlat)
  assert at('cb8a',1541141112)['next']=='cb8d'
 print(k,'PASS:',branch,update)
assert expected['cfaf'][4]-expected['b25'][4]==243304

