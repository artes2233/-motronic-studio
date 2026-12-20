from pathlib import Path
from heapq import merge
p=Path(__file__).resolve().parent
f=p.parent/'agent_411a_native/adc3_800.csv'
def emit(src,tag,steps,cap=None):
 with src.open() as a,(p/(tag+'.csv')).open('w') as o:
  for t,x in merge(((int(y.partition(';')[0]),y) for y in a),steps):
   if cap and t>cap:break
   o.write(x)
def e(t,k,i,v):return t,f'{t};{k};{i};{v}\n'
emit(f,'load-sweep',[e(4_000_000+j*4_000_000,'ADC',0,x) for j,x in enumerate((460,500,550,600,650,700,450))],35_000_000)
emit(f,'c968-b25',[e(1540000000,'ADC',0,560)])
emit(f,'c968-b20',[e(1149999999,'MUX',1,260),e(1150000000,'ADC',0,600)])
emit(p/'c968-b20.csv','admitted-b20',[e(1150000001,'ADC',6,400)])
emit(p/'extended.csv','admitted-b25',[e(1540000000,'ADC',6,400)])
