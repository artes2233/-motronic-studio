
from pathlib import Path
import sys
def rr(path):
 return [s.split(';') for s in Path(path).read_text().splitlines() if ';' in s]
def pcs(rs):
 return {int(r[1],16):int(r[2]) for r in rs if r[0]=='PC'}
def compare_trace(a,ops,direction,expected):
 got=[(int(r[4],16),int(r[5],16)) for r in a if r[0]=='RAM' and r[3]==direction and int(r[2],16) in ops]
 assert got==expected,(ops,len(got),len(expected),next(((k,x,y) for k,(x,y) in enumerate(zip(got,expected)) if x!=y),None))
r=rr(sys.argv[1]); pc=pcs(r)
assert pc.get(0x3b42)==1 and pc.get(0xb46f)==1 and not pc.get(0x8d4f)
done=[x for x in r if x[0]=='COMPLETE']
assert len(done)==1 and done[0][2:5]==['b472','ebfa','f8ce'] and not int(done[0][5],16)&2
waits=[x for x in r if x[0]=='STATE' and x[2]=='b448']
assert len(waits)==7 and [int(x[4],16) for x in waits]==list(range(7))
assert len([x for x in r if x[0]=='STATE' and x[2]=='b459' and x[-1]=='00'])==1
a,z=0x4400,0x6000
alternating=[(j,(0xaa,0x55)[(j-a+i)%2]) for i in (0,1) for j in range(a,z)]
progress=[(j,1+(j-a)%255) for j in range(a,z)]
compare_trace(r,(0x3b63,0x3b66),'W',alternating)
compare_trace(r,(0x3b8f,0x3b94),'R',alternating)
compare_trace(r,(0x3bd4,0x3bdc,0x3be4,0x3bec),'W',progress)
compare_trace(r,(0x3c1c,0x3c26,0x3c30,0x3c3a),'R',progress)
assert sum(pc.values())=={'valid_low.log':1140051,'valid_b25.log':1138283,'valid_cfaf.log':1138283}[Path(sys.argv[1]).name]
for q in sys.argv[2:]:
 nr=rr(q); np=pcs(nr); assert not any(np.get(i) for i in [0xb46f,0x3b42,0x8d4f])
 assert not any(x[0] in ('RAM','COMPLETE') for x in nr)
 if Path(q).name=='valid_high.log':
  assert sum(np.values())==900771 and np.get(0xb3c6)==83 and not np.get(0xb459)
 else:
  assert sum(np.values())==864708 and np.get(0xb459)==1
  assert [x for x in nr if x[0]=='RESET']==[['RESET','9437284','b45c','1','0']]
print('PASS 0x4400-0x5fff, stock control flow, 7 waits, 2 word patterns + byte progression')


import hashlib
from collections import Counter
def rams(rows,ops,rw):
 return [(int(r[4],16),int(r[5],16)) for r in rows if r[0]=='RAM' and r[3]==rw and int(r[2],16) in ops]
def twice_alt(lo,hi):
 return [(j,(0xaa,0x55)[(j-lo+i)%2]) for i in (0,1) for j in range(lo,hi)]
def sequence(lo,hi):
 return [(j,1+(j-lo)%255) for j in range(lo,hi)]
def shift(tx,o):return [(j+o,v) for j,v in tx]
lower0,lower1=0x4000,0x4400
compare_trace(r,(0x3d01,0x3d04),'W',twice_alt(lower0,lower1))
compare_trace(r,(0x3d2d,0x3d32),'R',twice_alt(lower0,lower1))
compare_trace(r,(0x3d72,0x3d7a,0x3d82,0x3d8a),'W',sequence(lower0,lower1))
compare_trace(r,(0x3dba,0x3dc4,0x3dce,0x3dd8),'R',sequence(lower0,lower1))
orig=rams(r,(0x3c72,),'R')
assert [j for j,_ in orig]==list(range(lower0,lower1))
assert rams(r,(0x3c5e,),'W')==[(0x4002,0),(0x4003,0)] and orig[2:4]==[(0x4002,0),(0x4003,0)]
for ops,rw,off in [((0x3c75,),'R',0),((0x3c7a,),'W',0x400),((0x3c7d,),'R',0x400),((0x3cad,0x3cb0),'R',0x400)]:
 compare_trace(r,ops,rw,shift(orig,off))
csum=sum(orig[i][1]+256*orig[i+1][1] for i in range(0,len(orig),2))&0xffff
cor=orig.copy()
cor[2]=(0x4002,csum&255)
cor[3]=(0x4003,csum>>8)
compare_trace(r,(0x3ccf,),'W',shift(cor[2:4],0x400))
for ops,rw,off in [((0x3e0f,),'R',0x400),((0x3e12,),'R',0x400),((0x3e1d,),'W',0),((0x3e20,),'R',0)]:
 compare_trace(r,ops,rw,shift(cor,off))
compare_trace(r,(0x3e44,),'R',cor[2:4])
markers=rams(r,(0x3e5c,0x3e61,0x3e66,0x3e6b),'W')
assert markers==[(j,204) for a in (0x4000,0x419c,0x4300,0x4312) for j in (a,a+1)]
assert not pc.get(0x3e89) and pc.get(0x3e88)==1
counts=Counter((x[3],int(x[4],16)>=0x4400) for x in r if x[0]=='RAM')
assert counts=={('R',True):25600,('W',True):22530,('R',False):6147,('W',False):4114}
for direction in ('R','W'):
 assert {int(x[4],16) for x in r if x[0]=='RAM' and x[3]==direction}==set(range(0x4000,0x6000))
print('lower test+backup+restore PASS, original post-clear lower SHA256',hashlib.sha256(bytes(v for _,v in orig)).hexdigest(),'checksum',hex(csum),'reads/writes',counts)

