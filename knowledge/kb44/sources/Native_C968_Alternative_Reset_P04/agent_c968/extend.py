from heapq import merge
from pathlib import Path
p=Path(__file__).resolve().parent
def hsi():
 for k in range(12400):
  start=120000+k*180000
  for u in range(1,117):yield start+1500*u,'HSI',1,u%2
def cam():
 for k in range(1,6200):
  t=k*360000+4500
  yield t,'P23',0,0
  yield t+5000,'P23',0,1
with (p.parent/'agent_411a_native/adc3_800.csv').open() as f,(p/'extended.csv').open('w') as o:
 for x in f:
  if not x.startswith('0;'):break
  o.write(x)
 for e in merge(hsi(),cam()):o.write(';'.join(map(str,e))+'\n')
