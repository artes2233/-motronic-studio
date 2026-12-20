from heapq import merge
from pathlib import Path
import sys
p=Path(sys.argv[1])
with p.open('w') as f:
 for x in ['0;BOARD;0;32','0;P23;0;1',*[f'0;ADC;{i};{v}' for i,v in enumerate([400,222,333,800,555,666,650,888])],'0;MUX;0;350','0;MUX;1;200','0;MUX;6;350']:f.write(x+'\n')
 def hsi():
  for k in range(12400):
   for u in range(1,117):yield 120000+k*180000+1500*u,'HSI',1,u%2
 def cam():
  for k in range(1,6200):
   t=k*360000+4500;yield t,'P23',0,0;yield t+5000,'P23',0,1
 for x in merge(hsi(),cam(),[(1540000000,'ADC',6,400)]):f.write(';'.join(map(str,x))+'\n')
