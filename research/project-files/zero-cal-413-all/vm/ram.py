from t8 import *
from scen import drive
import sys
# longest check that the stock code leaves our RAM alone: drive, sensor faults, KW71 off
k=int(sys.argv[1]);e=VM(SRC[T]);e(f'adc 5 {(512,180,900)[k]}');drive(e)
for ch,v in ((0,0),(1,1023),(1,0),(2,0),(2,1023),(3,560),(5,0),(5,1023),(6,1000))[k::3]:
    e('ramp 2500 300');e('run 5000');e(f'adc {ch} {v}')
    for r in (900,3500,6300): e(f'ramp {r} 300');e('run 1200')
print(k,'above 18C5:',[x for x in e('ram').split() if int(x.split(':')[0],16)>0x18C5],e('rst'))
