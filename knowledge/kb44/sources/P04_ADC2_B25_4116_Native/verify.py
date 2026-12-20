import csv
from pathlib import Path
p=Path(__file__).resolve().parent
N=lambda r,k:int(r[k])
for name,update,first in [('control',1540901584,1817),('target',1540899630,2001)]:
 stem='b25-'+name
 with (p/f'{stem}.trace.csv').open() as f: rows=list(csv.DictReader(f,delimiter=';'))
 log=(p/f'{stem}.log').read_text()
 assert all(x in log for x in ('steps=117000000','resets=0','wd=0','HSI_lost=0','HSO_overwrite=0','ROM_check=PASS','cal=cf78'))
 at=lambda pc,cy:next(r for r in rows if r['pc']==pc and N(r,'cycle')==cy)
 w,=[r for r in rows if r['pc']=='cc6d' and r['old4116']!=r['w4116']]
 assert (N(w,'cycle'),N(w,'old4116'),N(w,'w4116'),N(w,'w4114'),N(w,'w44de'),N(w,'c2')&1)==(update,0,65533,0,24576,1)
 assert (N(w,'new4006')&1,N(w,'newbd')&1)==(int(name=='target'),0)
 enc=next(r for r in rows if r['pc']=='cce4' and N(r,'cycle')>update)
 post=next(r for r in rows if r['pc']=='e4d5' and N(r,'cycle')>update)
 assert N(enc,'w411a')==N(post,'w411a')==0x8000 and N(post,'w44d8')==first
 if name=='target':
  setf=at('c42e',1540893128); gate=at('cb8a',1540898914); path=at('cbb3',1540899224); latch=at('a6ac',1540920784)
  assert N(at('c121',1540892540),'newr27')&1 and N(setf,'raw463f')==250
  assert (N(setf,'old4006')&1,N(setf,'new4006')&1,N(setf,'newbd')&1)==(0,1,0)
  assert gate['next']=='cb8d' and path['next']=='cbb6'
  assert all(N(r,'new4006')&1 and not N(r,'newbd')&1 for r in (gate,path,w))
  assert (N(latch,'oldbd')&1,N(latch,'newbd')&1,N(post,'newbd')&1)==(0,1,1)
 else:
  assert not any((N(r,'old4006')^N(r,'new4006'))&1 for r in rows)
 print(stem,update,first,'PASS')
