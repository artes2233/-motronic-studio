from pathlib import Path
import heapq
p=Path(__file__).resolve().parent
init=[x for x in (p/'scenario650.csv').read_text().splitlines() if x.startswith('0;')]
init=['0;MUX;0;350','0;MUX;1;200','0;MUX;6;350']+[x.replace('0;ADC;0;250','0;ADC;0;400') for x in init]
def hsi():
 for k in range(9000):
  start=120000+k*180000
  for u in range(1,117): yield start+1500*u,'HSI',1,int(u%2)
def cam():
 for k in range(1,4500):
  t=k*360000+4500
  yield t,'P23',0,0
  yield t+5000,'P23',0,1
def waves():
 for i,t in enumerate(range(800000,1600000000,1200000)):
  yield t,'ADC',6,111 if i%2 else 650
for name,w in [('long400',False),('long_alt',True)]:
 with (p/f'{name}.csv').open('w') as f:
  f.write('\n'.join(init)+'\n')
  for e in heapq.merge(hsi(),cam(),waves() if w else []): f.write(';'.join(map(str,e))+'\n')
