from pathlib import Path
from hashlib import sha256
import re
root=Path(__file__).resolve().parents[2]
rom=(root/'ENG7951/inputs/old7951.dat').read_bytes()
mask=(root/'ENG7951/inputs/mask.dat').read_bytes()
assert sha256(rom).hexdigest()=='f1ff34956dafd1b74ab06f8e9d41d719a68331ff80e3c171407abbad550abf01'
ops={}
for line in (root/'RM_mine.lst').read_bytes().decode('latin1').splitlines():
    m=re.match(r'^    ([A-F0-9]{4}):    ((?:[0-9A-F]{2} )+)',line)
    if m: ops[int(m[1],16)]=bytes.fromhex(m[2])
for start,stop in [(0xDC8A,0xDC8F),(0xDDC4,0xDDF0),(0x383c,0x3864),(0x8f94,0x8fab),(0x9209,0x9285),(0xe195,0xe1f0),(0xe398,0xe3a3),(0xe7a0,0xe81b),(0xe98b,0xe997)]:
    p=start
    while p<stop:
        code=ops[p]
        b,i=(mask,p-8192) if p<0x8000 else (rom,p-32768)
        assert b[i:i+len(code)]==code,hex(p)
        p+=len(code)
    assert p==stop
    print(hex(start),hex(stop),'OK')
assert rom[0x6af8]==0x7c and not rom[0x6af8]&2
for sample in (0,1):
    a=0x55
    for i in range(8):
        a=((a<<1)|sample)&255
        assert a not in (0x55,0xaa) or (i==0 and sample==0)
    assert a==255*sample
print('EAf8 bit 1 clear, constant signal model OK')

for i in range(6):
    one=1<<i
    pair=one|(1<<((i+3)%6))
    assert rom[0x176+i]==one and rom[0x166+i]==255-one
    assert rom[0x17e+i]==pair and rom[0x16e+i]==255-pair
    print(i,hex(one),hex(pair))
