import sys;sys.argv=['t12.py','rom','A']
from t12 import *
import t12
def m(e):
    o=[]
    for r,maf,tps in PTS[:4]:
        e(f'adc 2 {tps}');e(f'adc 0 {maf}');e(f'ramp {r} 400');e('run 1000');q=[]
        for _ in range(6): e('run 150');q.append((e.b(0xAE)[0],coil(e)[0]))
        o.append((r,q))
    return o
a=VM(f'{H}/edA.bin');start(a);print('rom',m(a))
e=Ecu(img('A'));e('run 500');e.enter();overlay(e);q=SLOT
for _,x,n in maps6: assert e.wr(q,edit(base,x,n));q+=n
e.cmd([8]);e('run 50');start(e);print('oved',m(e))
