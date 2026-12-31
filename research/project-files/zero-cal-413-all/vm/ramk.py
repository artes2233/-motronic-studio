import os,sys;os.environ['T']=sys.argv[1];sys.path.insert(0,'/tmp/g/vm')
from t8 import *;from scen import drive
k=int(sys.argv[2]);e=VM(SRC[T]);
if k==3: e.auth=0
e(f'adc 5 {(512,180,900,512)[k]}');drive(e)
for ch,v in ((0,0),(1,1023),(1,0),(2,0),(2,1023),(3,560),(5,0),(5,1023),(6,1000))[k::3]:
    e('ramp 2500 300');e('run 5000');e(f'adc {ch} {v}')
    for r in (900,3500,6300): e(f'ramp {r} 300');e('run 1200')
print(T,k,'above 18C8:',[x for x in e('ram').split() if int(x.split(':')[0],16)>=0x18C8],e('rst'))
