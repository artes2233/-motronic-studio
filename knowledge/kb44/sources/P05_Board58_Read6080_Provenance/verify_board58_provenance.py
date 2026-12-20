import hashlib
from pathlib import Path
PINS="e733fa9e3a4faf20ec5941ba59e547c6f0aba57818082b87f43f55135f796d3c  agent_s750_boundary/b20/bus.csv\nb5db93f917d4c86f834bc8f8d343ca12a36c66ddb320c9e15d6a8437cc4de532  agent_s750_boundary/b20/exchange.csv\ned700786ec7609e8ad0cbedc2efab0d21c30db9728794d6b8b8a6d228f932067  agent_s750_boundary/b20/hso_commits.csv\n3f8dfbac7de418987ff98a8e1e063f84bbab9d6358e1cadf150be5b17828cdcb  agent_s750_boundary/b25/bus.csv\nd0daa48e7d2d618ca3baefd4c583e24d0e185f99474f15ca721abdd66934f844  agent_s750_boundary/b25/exchange.csv\n46c489170c72f011a20e42e6f527d0d4d11204269c7c2bb649859eb768c97c91  agent_s750_boundary/b25/hso_commits.csv\n3f8dfbac7de418987ff98a8e1e063f84bbab9d6358e1cadf150be5b17828cdcb  agent_s750_boundary/cfaf/bus.csv\nd0daa48e7d2d618ca3baefd4c583e24d0e185f99474f15ca721abdd66934f844  agent_s750_boundary/cfaf/exchange.csv\n46c489170c72f011a20e42e6f527d0d4d11204269c7c2bb649859eb768c97c91  agent_s750_boundary/cfaf/hso_commits.csv\n43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b  coord47/deps/board.inc\n9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963  coord47/candidate/core58.inc\n36e6585472b47ffd1854401c8477ca2269bf015ce8c3e0b7225e5e33c7a615a9  agent_s750_boundary/Motronic_405_S750_6040_HSO_Boundary_P04.zip\ne211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44  stock25/b20/7951.bin\n57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822  stock25/b25/7951.bin\n7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35  temp_audit/7951.bin\n5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8  temp_audit/mask.bin"
for l in PINS.splitlines():
 want,p=l.split(maxsplit=1); p=Path(p)
 assert hashlib.sha256(p.read_bytes()).hexdigest()==want,p

from pathlib import Path
from collections import Counter
from bisect import bisect_left
import csv
def rows(p):
 with p.open() as f:return list(csv.DictReader(f,delimiter=';'))
S=(0x8ef2,0x8f05,0x8f17,0x8f29,0x8f3c,0x8f53,0x8f60,0x8f6d,0x8f7f)
O=(0xdf00,0xdf05,0xe22d,0xe3fc,0xe401,0xe504,0xe509,0xe622,0xe627)
D=((0,1),(3,4),(5,6),(7,8))
H={0x86dd:((0x86d3,0x01,-24,3),(0x86e5,0x21,22,9)),
   0x329f:((0x329a,0x01,-12,3),(0x32a7,0x21,22,8)),
   0x8e9a:((0x8e90,0x01,-24,3),(0x8ea2,0x21,22,9))}
for rom,num in [('b20',313),('b25',314),('cfaf',314)]:
 d=Path('agent_s750_boundary')/rom
 h=[(int(r['cycle']),int(r['pc'],16),int(r['command_hex'],16),(int(r['compare'])-int(r['t1']))&65535) for r in rows(d/'hso_commits.csv')]
 h1=[q for q in h if q[2]&15==1]
 b=[(int(r['cycles']),int(r['pc_hex'],16),r['rw'],int(r['address_hex'],16),int(r['byte_hex'],16)) for r in rows(d/'bus.csv')]
 b=[(t,p,v) for t,p,rw,a,v in b if (a,rw) in ((0x6080,'R'),(0x6040,'W'))]
 assert [p for _,p,_ in b[:13]]==[0x86dd,0x329f,0x8e9a,*S,0x8f8c]
 assert len(h1)==6
 for t,p,_ in b[:3]:
  assert tuple((q,c,u-t,delta) for u,q,c,delta in h1 if abs(u-t)<=128)==H[p]
 assert not any(abs(u-b[12][0])<=128 for u,*_ in h1)
 groups=[b[i:i+10] for i in range(13,len(b),10)]
 assert len(groups)==num
 ex=rows(d/'exchange.csv')
 assert len(ex)==num+1 and bytes.fromhex(ex[0]['data_hex'])==bytes(v for _,_,v in b[3:12])
 pairs=Counter(); ir=Counter(); before=[]; after=[]; hdistance=[]
 for g,f in zip(groups,ex[1:]):
  t0,p0,_=g[0]
  assert p0==0xdefb and tuple(p for _,p,_ in g[1:])==O
  assert int(f['length'])==5
  w=g[1:]
  for a,z in D:
   assert w[a][2]==w[z][2]
   pairs[w[z][0]-w[a][0]]+=1
   if w[z][0]-w[a][0]>20:ir[(hex(w[a][1]),tuple((hex(pc),hex(cmd)) for t,pc,cmd,delta in h if w[a][0]<t<w[z][0]))]+=1
  assert bytes(w[j][2] for j in (0,2,3,5,7))==bytes.fromhex(f['data_hex'])
  assert int(f['ack_cycle'])==w[7][0]+32
  assert not any(t0-128<=t<=w[-1][0]+128 for t,*_ in h1)
  before.append(w[0][0]-t0);after.append(w[-1][0]-t0);hdistance.append(min(t0-t for t,*_ in h1 if t<t0))
 long={'b20':13,'b25':14,'cfaf':14}[rom]
 assert pairs=={16:num*4-long,922:long}
 assert sum(ir.values())==long and all(key[1]==(('0xda6c','0x18'),) for key in ir)
 assert (min(before),max(before),min(after),max(after))==(14,14,4432,5748)
 print('delay inside',ir)
 print(rom,'cycles',num,'strobes',9*num,'duplicate delta',dict(pairs),'R6080-to-first',min(before),max(before),'R6080-to-last',min(after),max(after),'nearest preceding channel1 cycles',min(hdistance),'read_sync_pairs',len(H))

from pathlib import Path
from collections import Counter
import csv
class Model:
 def __init__(self, slow_pair=True):
  self.slow_pair=slow_pair
  self.t=self.due=self.last=self.tx=0
  self.pos=[]
  self.length=9
  self.paired=self.pending=self.rearm=False
  self.high=True
  self.done=[]
  self.count=Counter()
 def tick(self,t):
  if self.pos and t-self.last>12000 and (not self.pending or t>=self.due+12000):
   self.count['abort']+=1
   self.pending=False;self.pos=[];self.length=9;self.high=True
  if self.pending and t>=self.due:
   self.pending=False;self.high=not self.high;self.count['ack']+=1
   if len(self.pos)==self.length:
    self.done.append((self.due,bytes(self.pos)))
    self.pos=[];self.rearm=True;self.due+=2048;self.length=9
  if self.rearm and t>=self.due:self.high=True;self.rearm=False
 def advance(self,t):
  if t<self.t:raise ValueError((self.t,t))
  while True:
   n=[]
   if self.pending or self.rearm:n.append(self.due)
   if self.pos:
    deadline=self.last+12002
    n.append(max(deadline,self.due+12000) if self.pending else deadline)
   if not n or min(n)>t:break
   u=min(n)
   if u<self.t:raise ValueError((self.t,u,t))
   self.t=u;self.tick(u)
  self.t=t
 def event(self,t,rw,a,v):
  self.advance(t)
  if (rw,a)!=('W',0x6040):return
  if self.rearm and self.done[-1][1] and len(self.done[-1][1])==5 and not self.paired and v==self.tx and self.last:
   self.count['pair']+=1;self.paired=True;self.last=t;return
  if self.pos and v==self.tx and self.last and (t-self.last<=20 or (self.slow_pair and self.length==5 and len(self.pos)>=3 and t-self.last<10000 and not self.paired)):
   self.count['pair']+=1;self.paired=True
   if len(self.pos)==1:self.length=5
   self.last=t;return
  self.tx=v;self.last=t;self.paired=False
  if self.pending or self.rearm:
   self.count['early']+=1
   return
  self.pos.append(v);self.pending=True;self.due=t+32
for k in ['b20','b25','cfaf']:
 d=Path('agent_s750_boundary')/k
 base=Model(); no6080=Model(); strict=Model(False)
 with (d/'bus.csv').open() as f:
  for r in csv.DictReader(f, delimiter=';'):
   t=int(r['cycles']);rw=r['rw'];a=int(r['address_hex'],16);v=int(r['byte_hex'],16)
   base.event(t,rw,a,v);strict.event(t,rw,a,v)
   if (rw,a)!=('R',0x6080):no6080.event(t,rw,a,v)
 assert base.done==no6080.done and base.count==no6080.count
 with (d/'exchange.csv').open() as f:
  exp=[(int(r['ack_cycle']),bytes.fromhex(r['data_hex'])) for r in csv.DictReader(f,delimiter=';')]
 assert base.done==exp, (k,len(base.done),len(exp),[(x,y) for x,y in zip(exp,base.done) if x!=y][:3])
 x=set(base.done); y=set(strict.done)
 assert len(base.done)==len(strict.done)=={'b20':314,'b25':315,'cfaf':315}[k]
 delta={'b20':13,'b25':14,'cfaf':14}[k]
 assert len(x-y)==len(y-x)==strict.count['early']==delta
 assert sum(a[1]!=b[1] for a,b in zip(base.done,strict.done))==delta
 assert sum(a[0]!=b[0] for a,b in zip(base.done,strict.done))==delta
 if k=='b25':assert (base.done[153],strict.done[153])==((18737160,bytes.fromhex('00b3137a06')),(18736474,bytes.fromhex('00b3137a7a')))
 z=[(i,a,b) for i,(a,b) in enumerate(zip(base.done,strict.done)) if a!=b]
 print('num changed payload / stamp',sum(a[1]!=b[1] for _,a,b in z),sum(a[0]!=b[0] for _,a,b in z),'example', [(i,a[0],a[1].hex(),b[0],b[1].hex()) for i,a,b in z[:3]])
 print(k, 'source_frames',len(exp),'model',dict(base.count),'remove_6080_same',True,'20_clocks_only',dict(strict.count),'strict total',len(strict.done),'original missing',len(x-y),'strict extra frames',len(y-x))

