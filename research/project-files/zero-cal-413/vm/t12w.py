"""Полный газ на горячем моторе: правки карт полного газа онлайн против тех же правок в ПЗУ.
T=A|U python3 t12w.py. Для 0701 счётчик 127C сбрасывается вручную: он ждёт несколько минут."""
from t8 import *
from t12a import coil
W=[(0x5E,34,1.1),(0x60,34,1.1)]+[(i,122,.9) for i in IDX[4:6]]
def edit(p,n,f):
    nx=ROM[p+1];h=2+nx if n==34 else 4+nx+ROM[p+3+nx]
    return bytes(ROM[p:p+h])+bytes(min(255,round(v*f)) for v in ROM[p+h:p+n])
def go(e):
    e('adc 5 180');e('run 500');e('rpm 250');e('run 1300');e('ramp 1500 700');e('run 9500')
    if not M3: e('w 127c 0 0')
    e('romclr');o=[]
    for r,maf in((2500,500),(3500,600),(4200,650),(5500,700)):
        e('adc 2 960');e(f'adc 0 {maf}');e(f'ramp {r} 300');e('run 1500')
        inj=sum((e('run 9'),e.w(0x1568))[1] for _ in range(12))/12
        o.append((r,round(inj),e.b(0xAE)[0],coil(e)[0],'WOT',e.b(0xB6)[0]&1,'VANOS',(e.b(0x1886)[0]>>3&1)^1))
    return o
s=VM(SRC[T]);print('stock',go(s))
d=bytearray(ROM)
for i,n,f in W: d[w(DIRROM+i):w(DIRROM+i)+n]=edit(w(DIRROM+i),n,f)
open(f'{H}/edw{T}.bin','wb').write(d);r=VM(f'{H}/edw{T}.bin');a=go(r);print('rom  ',a)
e=Ecu(img(T));e('run 500');assert e.enter() and e.mode(2);q=SLOT
for i,n,f in W: p=w(DIRROM+i);assert e.copy(q,p,n) and e.ptr(i,q) and e.wr(q,edit(p,n,f));q+=n
e.cmd([8]);e('run 50');b=go(e);print('live ',b)
rr=[int(x.split(':')[0],16) for x in e('rom').split()]
print('rom reads inside overlaid maps:',sum(any(w(DIRROM+i)<=x<w(DIRROM+i)+n for i,n,_ in W) for x in rr),[x('rst') for x in(s,r,e)])
