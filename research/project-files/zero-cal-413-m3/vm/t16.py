import sys;from pathlib import Path;H=str(Path(__file__).resolve().parent);sys.path.insert(0,H)
from t8 import *
import random
r=random.Random(5);e=Ecu(img(T));e('run 500');e.enter();overlay(e);ref=e.b(0x18c8,8)+e.b(DIR,0x1ffc-DIR)
for i in range(60):
    p=bytes([3,0x80+i,0x1a]+[r.randrange(256) for _ in range(8)]);f=bytearray([0x3C,len(p)])+p+bytes([(sum(p)+len(p))&255,0]);x=len(p)
    for c in p:x^=c
    f[-1]=x;j=r.randrange(len(f));f[j]^=1<<r.randrange(8);e.send(f);e('run 60')
    if i%4==0: e.send(bytes(r.randrange(256) for _ in range(20)));e('run 60')
e('run 100');print('60 damaged writes, memory intact:',ref==e.b(0x18c8,8)+e.b(DIR,0x1ffc-DIR),e('rst'),'still answers',e.cmd([1]))
e('w 1a90 77');e('reset');e('run 400');print('damaged RAM + reset -> mode',e.b(0x18d0).hex(),'sig',e.b(0x18c8,2).hex(),'enter',e.enter(),e.cmd([7,1]))
e.mode(2);
for i in range(5): e('reset');e('run 60');print('reset',i+1,'mode',e.b(0x18d0).hex(),'boots',e.b(0x18dc).hex(),end='; ')
print();e.enter();print('after 5 resets: edits kept',e.mode(1),e.cmd([6])[-2:].hex())
