import sys;from pathlib import Path;H=str(Path(__file__).resolve().parent);sys.path.insert(0,H)
from t8 import *
from t12a import coil
k=sys.argv[1]
def st(e): return (e.w(0x14cc)//4,e.w(0x1568),coil(e),'mode',e.b(0x18d0).hex())
def ready(e,ov=True):
    e('run 500');assert e.enter()
    if ov: overlay(e)
    start(e);e.enter()
if k=='sens':
  for ch,val in ((0,0),(1,1023),(1,0),(2,0),(2,1023),(3,560),(5,0),(5,1023),(6,0),(6,1000)):
    a=VM(SRC[T]);start(a);a('run 300');b=Ecu(img(T));ready(b);b.retries=0
    for q in(a,b):
        q('ramp 2000 500');q(f'adc {ch} {val}');q('run 2500')
    n=sum(b.cmd([6]) is not None for _ in range(15));print('sensor',ch,val,st(a),st(b),n,'/15 retries',b.retries,a('rst'),b('rst'),'faults',a.w(0x11dc)-0x1038,b.w(0x11dc)-0x1038)
if k=='off':
    e=Ecu(img(T));ready(e);e('run 1000');e.wr(SLOT,[1]*20);print('run',st(e))
    # stall, ignition stays on
    e('rpm 0');e('run 3000');print('stall',e('rst'),'enter',e.enter(),e.cmd([6])[-2:].hex(),e.rd(SLOT,20).hex(),st(e))
    e('rpm 250');e('run 1200');e('ramp 850 500');e('run 1500');print('restart',e('rst'),st(e))
    for img_,nm in ((SRC[T],'stock'),(None,'zc')):
        if img_: q=VM(img_);start(q)
        else: q=e
        q('p2in 10');q('ramp 60 800');q('rpm 0');q('run 9000');print(nm,'off',q('run 1'),q('rst')[-40:],'ram1900',q.b(SLOT,8).hex());q('p2in 0');q('run 800');print('  on again',q('rst')[-60:],'mode',q.b(0x18d0).hex(),'1018',q.b(0x1018,8).hex())
    print('enter',e.enter(),e.cmd([7,1]),e.cmd([6])[-2:].hex());e('rpm 250');e('run 1200');e('ramp 850 500');e('run 1500');print(st(e))
if k=='stop':  # engine never runs, everything over the wire at 2400 and 10400
  for b in (2400,10400):
    e=Ecu(img(T,b),b);e('run 500');e.enter();overlay(e);e.retries=0
    ok=sum(e.rd(SLOT+i*7,28)==open(SRC[T],'rb').read()[F0+i*7:F0+i*7+28] for i in range(25));print('stop',b,ok,'/25 retries',e.retries,e('rst'))
    e('run 11000');print(' timeout sess',e.b(0x18d1).hex(),'mode',e.b(0x18d0).hex(),'enter again',e.enter())
if k=='load':
  import random
  for b in (2400,10400):
    r=random.Random(3);e=Ecu(img(T,b),b);ready(e);e('w e4 '+' '.join(['5a']*12));n=g=0;e.retries=0
    for i in range(12 if b==2400 else 24):
        e(f'adc 0 {r.choice([150,300,600,850])}');e(f'adc 2 {r.choice([100,300,900])}');e(f'ramp {r.choice([800,1500,3000,5000,6500])} 300')
        for _ in range(4): n+=1;g+=e.rd(0x1000+r.randrange(0x800),28) is not None
    print('load',b,g,'/',n,'retries',e.retries,e('rst'),'stack',e.b(0xe4,12).hex(),st(e))
