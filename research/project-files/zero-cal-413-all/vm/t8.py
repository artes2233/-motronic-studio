import sys;from pathlib import Path;H=str(Path(__file__).resolve().parent);sys.path.insert(0,H)
from cl import *
from scen import drive
import time
# 1. stock vs patched, no session, same drive; 2. with overlay of all main maps; 3. edits equal to the same edits in ROM
from cfg import *
PTS=[(850,200,100),(1500,300,200),(2500,500,400),(4000,700,700),(5500,850,900),(3000,60,90),(900,200,100)]
def meas(e,comm=False):
    out=[]
    for r,maf,tps in PTS:
        e(f'adc 2 {tps}');e(f'adc 0 {maf}');e(f'ramp {r} 500');e('run 1200');e('hso')
        if comm:
            for _ in range(12): assert e.cmd([6]) is not None
        else: e('run 600')
        h=[tuple(map(float,x.split(','))) for x in e('hso').split()]
        inj=[]
        for _ in range(20): e('run 7');inj.append(e.w(0x1568))
        out.append((sum(inj)/20,e.b(0xd5)[0],e.w(0x14cc),[round(b/max(a,1)*1000)/1000 for a,b in h[:5]]))
    return out
def start(e): e('run 500');e('rpm 250');e('run 1200');e('ramp 850 500');e('run 1500')
def overlay(e):
    assert e.mode(2);p=SLOT
    for i,a,n in maps: assert e.copy(p,a,n) and e.ptr(i,p);p+=n
    return p
if __name__=='__main__':
  for t in ([T] if T in SRC else T):
    s=VM(SRC[t]);start(s);a=meas(s)
    p=VM(img(t));start(p);b=meas(p)
    e=Ecu(img(t));e('run 500');assert e.enter();overlay(e);start(e);
    e.cmd([6]) or e.enter();print('mode/boots',e.cmd([6])[-2:].hex());c=meas(e,True)
    for x,y,z in zip(a,b,c): print(t,x,y[:3],z[:3], [round(q-w,2) for q,w in zip(z[3],x[3])])
    print([q('rst') for q in(s,p,e)],'retries',e.retries,'sp',s('run 1'))
