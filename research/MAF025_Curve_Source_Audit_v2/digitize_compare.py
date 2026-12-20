from pathlib import Path
from PIL import Image
from statistics import mean,median
from collections import deque
from math import sqrt
import csv,json,struct,hashlib
p=Path(__file__).resolve().parent
im=Image.open(p/'hlm_plot_1.png').convert('RGB')
def xy(x,y):
 return 1.5+(x-181)*3/(808-181), (428-y)*500/(428-63)
blue={(x,y) for x in range(126,900) for y in range(61,445) if im.getpixel((x,y))==(31,119,180)}
pts=[]
while blue:
 a=blue.pop(); stack=[a]; segment=[a]
 while stack:
  x,y=stack.pop()
  for x0,y0 in ((x+dx,y+dy) for dx in range(-3,4) for dy in range(-3,4)):
   if (x0,y0) in blue:blue.remove((x0,y0)); stack.append((x0,y0)); segment.append((x0,y0))
 x=mean([i[0] for i in segment]);y=mean([i[1] for i in segment])
 if y>90 or x>200:pts.append((*xy(x,y),'blue marker'))
pts.sort()
assert len(pts)==8,pts
for v in (1.75,2.,2.15,2.5,2.85,3.15,3.5,3.75,4.,4.5):
 x=181+(v-1.5)*(808-181)/3
 c=[(xx,y)for xx in range(round(x)-3,round(x)+4)for y in range(61,445)if im.getpixel((xx,y))==(255,127,14)]
 assert c,(v,x)
 pts.append((*xy(median(a[0]for a in c),median(a[1]for a in c)),'orange spline'))
pts.sort()
b=(p.parent/'stock25/b20/7951.bin').read_bytes()
t=struct.unpack_from('<256H',b,0xebfc-0x8000)
def lut(volts,f): 
 z=min(255,max(0,256*volts/f)); i=int(z); j=min(255,i+1)
 return t[i]+(t[j]-t[i])*(z-i)
with (p/'plot_points.csv').open('w') as out:
 w=csv.writer(out);w.writerow(['V','kg_h','class','raw_fs5','raw4_fs5','raw8_fs5','raw_fs5.15','raw4_fs5.15','raw8_fs5.15'])
 for v,q,c in pts:
  raw=[lut(v,f)for f in (5,5.15)]
  w.writerow([round(v,3),round(q,1),c,*[round(x,2)for a in raw for x in [a,a/4,a/8]]])
print('sha_plot',hashlib.sha256((p/'hlm_plot_1.png').read_bytes()).hexdigest())
print('sha_rom',hashlib.sha256(b).hexdigest())
for f in (5,5.15):
 for k in (4,8):
  rs=[lut(v,f)/k-q for v,q,c in pts if c=='blue marker']
  print('vfs',f,'k',k,'RMSE',sqrt(mean(x*x for x in rs)),'deltas',list(map(lambda x:round(x,1),rs)))
