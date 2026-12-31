import os,sys;os.environ['T']='N';sys.path.insert(0,'/tmp/g/vm')
import vm
from t8 import *
vm.AUTH=sys.argv[1]=='1'
for nm in('stock','zc','sess'):
  o=[]
  for d in range(60):
    e=VM(SRC[T]) if nm=='stock' else Ecu(img(T));e('run 500')
    if nm=='sess':e.enter()
    e(f'run {200+d*1.37:.2f}');start(e);o.append(len(e('rst').split()))
  print(sys.argv[1],nm,sum(x>0 for x in o),o,flush=True)
