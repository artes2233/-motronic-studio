import sys,itertools
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'ENG7951'))
from RM_test import Board
def audit(raw):
 d=Board.__new__(Board);d.cycles=0
 d.m=m=bytearray(32768)+bytearray(raw)
 for base in [0xea00,0x5000]:
  d.put(0x68,base)
  for f,x,y in itertools.product(range(256),[0,4],[0,255]):
   m[base+248]=f;m[185]=x;m[199]=y
   d.run(0x8dec,{0x8dff})
   assert m[199]==((y&251)|(4 if f&128 and x else 0))
   m[168]=x*2;m[184]=y
   d.run(0x8f94,{0x8d6e})
   assert m[184]==((y|64) if f&2 and x else y&63)
   assert d.run(0xc61b,{0xc5e2,0xc623})==(0xc623 if f&4 else 0xc5e2)
if __name__=='__main__':
 for p in Path('Banks').glob('*.dat'):
  audit(p.read_bytes());print(p.name,'6144 branch checks OK')
def knots(raw,maps):
 from RM_test import Board,FILE,u
 dev=Board(FILE.read_bytes());mem=dev.m
 mem[8192:16384]=(Path(__file__).resolve().parent.parent/'ENG7951/inputs/mask.dat').read_bytes()
 mem[32768:]=raw
 dev.put(0x6e,0xf8ce)
 def axis(p):
  a=[];v=256
  for n in reversed(mem[p+2:p+2+mem[p+1]]):
   v-=n;a.append(v)
  return a[::-1]
 total=0
 for r in maps:
  p=r['header']+32768;second=p+r['x']+2
  xs=axis(p);ys=axis(second) if '/' in r['axes'] else [None]
  desc=int(r['descriptor'].split(',')[0],16)
  assert len(xs)==r['x'] and len(ys)==r['y']
  for i,x in enumerate(xs):
   for j,y in enumerate(ys):
    mem[mem[p]]=x
    if y is not None:mem[mem[second]]=y
    dev.put(26,desc);dev.put(24,252);dev.put(252,0x1234)
    dev.run(0x363d,{0x1234})
    assert u(mem,26)==desc+2 and mem[73]==raw[r['pos']+i*len(ys)+j],(r['id'],i,j,hex(u(mem,26)))
    total+=1
 assert total==1565
 return total
