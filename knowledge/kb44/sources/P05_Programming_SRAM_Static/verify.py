from pathlib import Path
from csv import reader
p=Path('.')
mask=(p/'temp_audit/mask.bin').read_bytes()
for v,f in [('b20','stock25/b20/7951.bin'),('b25','stock25/b25/7951.bin'),('cfaf','temp_audit/7951.bin')]:
 m=bytes(0x2000)+mask+bytes(0x4000)+(p/f).read_bytes()
 checks={0x2080:'e79d5f',0x8020:'e71806',0x86f1:'89204b6ed703ef5506',0x8d4f:'a100481cc21d0089024b1cd1f7a1204b1ca1d0821ec21d1e89e84b1cd3f7f0',0x8b3c:'8900486cd70b89204b6ed7f330c7f0200689204b6edfe8',0x3654:'646e4ca24c4c',0x8cd9:'9b6d960226',0x9aa1:'af1bbe0226',0x806c:'0c',0x8082:'f9',0x2618:'9b016c8026d70e8b01724400df02208ab10ae2',0x2837:'efef57',0x8029:'e72939',0xb965:'990ae2d703e75c01',0xbb4f:'e7a872',0x2e21:'ef5ff2',0xba47:'ef3966',0x2083:'910421c40f2171f721c40f21',0x20ad:'b22400c301fe1f1e71fb21c40f21',0x2119:'b1011c2036',0x214c:'b1021c9a241edf',0x2e55:'c701974600b10322',0x2e7b:'c7019a4622b1071cc70194461cb30182801cc70196461c'}
 for a,s in checks.items():
  q=bytes.fromhex(s);assert m[a:a+len(q)]==q,(v,hex(a))
 a=int.from_bytes(m[0x80a4:0x80a6],'little');assert a==0xfdf5
 while True:
  a-=16;assert a>=0x800f
  if m[a-15:a+1]==b'\xff'*16:break
 assert a==0xfdd5
 ptr=tuple(int.from_bytes(m[x:x+2],'big') for x in range(a+1,a+9,2))
 assert ptr==(0xea00,0xeafe,0xebfa,0xf8ce)
 with (p/'agent_hw_cmd01'/v/'coverage.csv').open() as f:
  rr=reader(f,delimiter=';');next(rr);hits={int(a,16):int(n) for a,n in rr}
 assert all(hits.get(k)==1 for k in [0x2080,0x8020,0x863b,0x3982,0x855e,0x8638,0x3a2e,0x3b3f,0x803e,0x86eb,0x86f1,0x86f5,0x86fa,0x8b3c,0x8b40,0x8b4d,0x8b51,0x8b53])
 assert all(not hits.get(k) for k in [0x86f7,0x8d4f,0x8b42,0x8b48,0x8b3b,0x2628,0xb96a,0xbac9,0x2e21,0x2083])
 print(v,'PASS',*[f'{x:04X}' for x in ptr])
