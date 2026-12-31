import sys;from pathlib import Path;H=str(Path(__file__).resolve().parent);sys.path.insert(0,H)
from t8 import *
k=sys.argv[1];n=0;R=[]
for i in range(12):
    if k=='stock': s=VM(SRC[T])
    else: s=Ecu(img(T))
    s('run 500')
    if k in('sess','ov','idle'): s.enter()
    if k=='ov': overlay(s)
    if k=='idle': s.cmd([8]);s('run 20')
    s(f'run {100+i*13.7}');s(f'rpm {200+i*10}');s('run 1200');s('ramp 850 500');s('run 1200')
    R.append(s('rst') or '-')
print(k,R)
