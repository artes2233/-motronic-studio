from pathlib import Path
from heapq import merge
p=Path(__file__).resolve().parent
for per in (4800,5100,5500):
 init=[x.replace('0;ADC;0;400','0;ADC;0;252') for x in (p/'adc3_800.csv').read_text().splitlines() if x.startswith('0;')]
 def hsi():
  for i in range(1_700_000_000//(120*per)):
   s=120000+i*120*per
   for j in range(1,117): yield s+per*j,'HSI',1,j%2
 def cam():
  for i in range(1,1_700_000_000//(240*per)):
   t=i*240*per+120000-77*per
   yield t,'P23',0,0
   yield t+max(4000,3*per),'P23',0,1
 def adc():
  for t,v in [(1150000000,200),(1430000000,200)]:
   yield t,'ADC',0,v
 with open(p/f'steady{per}.csv','w') as f:
  f.write('\n'.join(init)+'\n')
  for e in merge(hsi(),cam(),adc()):f.write(';'.join(map(str,e))+'\n')
