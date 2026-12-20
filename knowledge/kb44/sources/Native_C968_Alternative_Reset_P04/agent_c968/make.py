from pathlib import Path
from heapq import merge
import re
p=Path(__file__).resolve().parent
src=(p.parent/'agent_411a_native/passive.cpp').read_text()
# Preserve summary and coverage. Suppress unrelated archival writes to keep long native runs compact.
src=re.sub(r'dir/"([^"]+)"',lambda m:m.group(0) if m.group(1) in ('summary.txt','coverage.csv') else '"/dev/null"',src)
key='   step(c);'
src=src.replace(key,'''   static ofstream sc(dir/"c968.csv");
   static bool sh=(sc<<"cycle;pc;next;r23;d0;d4;ad3;d5;b7;cd;a7;r55;r27;r53;46ce;4534;prev4534;4114;prev4114;4116;4118;4112;410e;4110;411a;c5;b6;bd;c2;44ec;46d4;adc0;adc6;44e2\\n",true);
   bool track=pc==0x9357||pc==0x935e||pc==0x9382||pc==0x93ba||pc==0x93d0||pc==0xc922||pc==0xc935||pc==0xc93e||pc==0xc968||pc==0xcc33||pc==0xe40b;
   int old34=c.mem[0x4534],old14=w(0x4114); 
   step(c);
   if(track&&pc==c.PPC){
    sc<<dec<<cy<<';'<<hex<<pc<<';'<<c.PC<<dec;
    for(int q:{0x23,0xd0,0xd4,0x463e,0xd5,0xb7,0xcd,0xa7,0x55,0x27,0x53,0x46ce,0x4534})sc<<';'<<int(c.mem[q]);
    sc<<';'<<old34<<';'<<w(0x4114)<<';'<<old14;
    for(int q:{0x4116,0x4118,0x4112,0x410e,0x4110,0x411a})sc<<';'<<w(q);
    for(int q:{0xc5,0xb6,0xbd,0xc2})sc<<';'<<int(c.mem[q]);
    sc<<';'<<w(0x44ec)<<';'<<int(c.mem[0x46d4])<<';'<<int(c.analog[0])<<';'<<int(c.mem[0x4640])<<';'<<w(0x44e2)<<'\\n';
   }
''')
(p/'native.cpp').write_text(src)
f=p.parent/'agent_411a_native/adc3_800.csv'
def extend(name,steps,horizon=1640000000):
 with f.open() as a,(p/(name+'.csv')).open('w') as o:
  lines=((int(x.partition(';')[0]),x) for x in a)
  for t,x in merge(lines,steps):
   if t>horizon:break
   o.write(x)
steps=[]
for j,x in enumerate((600,700,780,840,900,940,444,1000,660,800)):
 t=1_000_000+j*3_000_000
 steps.append((t,f'{t};ADC;3;{x}\n'))
for j,x in enumerate((0,50,120,200,260,350,440,550,650)):
 t=33_000_000+j*3_000_000
 steps.append((t,f'{t};MUX;0;{x}\n'))
for j,x in enumerate((0,50,120,200,260,350,440,550,650)):
 t=63_000_000+j*3_000_000
 steps.append((t,f'{t};MUX;1;{x}\n'))
extend('sweep',steps,94000000)
