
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
assert [int(x[4],16) for x in r if x[0]=='STATE' and x[2]=='b459']==[7]
assert [int(x[4],16) for x in r if x[0]=='STATE' and x[2]=='b46f']==[8]
assert len([x for x in r if x[0]=='STATE' and x[2]=='b459' and x[-1]=='00'])==1
a,z=0x4400,0x6000
alternating=[(j,(0xaa,0x55)[(j-a+i)%2]) for i in (0,1) for j in range(a,z)]
progress=[(j,1+(j-a)%255) for j in range(a,z)]
compare_trace(r,(0x3b63,0x3b66),'W',alternating)
compare_trace(r,(0x3b8f,0x3b94),'R',alternating)
compare_trace(r,(0x3bd4,0x3bdc,0x3be4,0x3bec),'W',progress)
compare_trace(r,(0x3c1c,0x3c26,0x3c30,0x3c3a),'R',progress)
for q in sys.argv[2:]:
 nr=rr(q); np=pcs(nr); assert not any(np.get(i) for i in [0xb46f,0x3b42,0x8d4f])
 assert not any(x[0] in ('RAM','COMPLETE') for x in nr)
print('PASS 0x4400-0x5fff, stock control flow, 7 B448 increments and final counter8, 2 word patterns + byte progression')

