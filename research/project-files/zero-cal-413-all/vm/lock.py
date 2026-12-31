import os,sys;os.environ['T']='K';sys.path.insert(0,'/tmp/g/vm')
import vm;vm.AUTH=False
from t8 import *
s=VM(SRC[T]);s('run 3000')
e=Ecu(img(T));e('run 500');print('enter locked',e.enter());overlay(e);e('run 2000');n=sum(e.cmd([6]) is not None for _ in range(50))
print('tele',n,'RE3 stock',s.b(0xe3).hex(),'ours',e.b(0xe3).hex(),e('rst'))
for q in(s,e):q('rpm 250');q('run 1500');q('rpm 400');q('run 1000')
print('crank locked: inj',s.w(0x1568),e.w(0x1568),'RE3',s.b(0xe3).hex(),e.b(0xe3).hex(),'resets',s('rst'),'|',e('rst'))
h=[q('hso') for q in(s,e)];print(h, s('link 2'),e('link 2'))
print('ram',[x for x in s('ram').split() if int(x.split(':')[0],16)>=0x18C8])
