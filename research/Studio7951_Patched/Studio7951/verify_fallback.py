from verify_limits import *
def test(b,k=0,j=0):
 d=Board(FILE.read_bytes());m=d.m;m[32768:]=b
 d.put(0x4102,0x4012);d.put(0x4472,4000)
 def step(signal,flag,start=0,count=0):
  m[0x27]=flag;m[0xb6]=start;m[0x46c6]=count;d.put(0x457c,signal)
  d.run(0xc35b-k,{0xc433-k})
  m[0x43]=m[0x4006];d.put(0x38,signal);d.put(0x44cc,117)
  d.run(0xe0b3-j,{0xe0c4-j,0xe0cc-j})
  assert u(m,0x8c)==(117 if m[0x4006]&4 else signal)
  return m[0x4006]&4
 assert not step(0,0,4)
 assert step(0,0)
 print(m[0x4012:0x4018].hex(),end=' ')
 assert not step(100,4)
 assert step(u(m,0xebb4)+1,0)
 assert not step(1000,0,0,199)
 assert step(1000,0,0,200)
 m[0x27]=5;m[0xcd]=0;m[0x465b]=3
 d.run(0xc30f-k,{0xc35b-k})
 assert u(m,0x44cc)==m[0xebba]*25*4000//u(m,0xea16)+3
 print('OK',u(m,0x44cc))
for p in Path('Banks').glob('*.dat'):
 print(p.name,end=' ');test(p.read_bytes())
p=next(Path('../../bmw').glob('*ZL01*'))
b=p.read_bytes()
assert b[:32768]==b[32768:]
assert [u(b,i) for i in (0x6a00,0x6afe,0x6bfa)]==[0xea00,0xeafe,0xebfa]
print(p.name,end=' ')
test(b[:32768],0xb7,0xe3)
d=Board(FILE.read_bytes());m=d.m;m[32768:]=b[:32768];d.put(0x4472,4000)
groups=[[],[],[]]
for adc in range(256):
 val=u(m,0xebfc+adc*2);d.put(0x457c,val);d.put(0x4102,0x4012)
 m[0x27]=m[0xb6]=m[0x46c6]=0
 d.run(0xc2a4,{0xc37c})
 groups[2 if m[0x4006]&4 else int(bool(m[0x46c6]))].append(adc)
for g in groups:
 print(len(g),min(g),max(g),[i for i in g if i+1 not in g])
