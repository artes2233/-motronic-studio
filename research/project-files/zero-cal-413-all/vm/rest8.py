import os,sys;t=os.environ['T']=sys.argv[1];sys.path.insert(0,'/tmp/g/vm')
import vm
from t8 import *
vm.AUTH=t!='N'
for nm in('stock','zc','sess'):
  o=[];f=[];keep=0
  for d in range(24):
    e=VM(SRC[t]) if nm=='stock' else Ecu(img(t));e('run 500')
    if nm=='sess':e.enter();overlay(e)
    for ph in range(6):   # find clean first start
        e(f'run {200+ph*3.1:.2f}');start(e)
        if not e('rst'):break
        e('rpm 0');e('run 3000');break
    a=len(e('rst').split());e('run 500');e('rpm 0');e(f'run {4000+d*1.37:.2f}');b=len(e('rst').split())
    e('rpm 250');e('run 1200');e('ramp 850 500');e('run 1500');o.append(len(e('rst').split())-b);f.append(e.w(0x1568))
    if nm=='sess':
        e.enter();keep+=e.rd(SLOT,16)==ROM[maps[0][1]:maps[0][1]+16]
  print(t,nm,sum(x>0 for x in o),o,f,'kept',keep,flush=True)
