from pathlib import Path
import re
root=Path(__file__).resolve().parents[2]
rom=(root/'ENG7951/inputs/old7951.dat').read_bytes()
mask=(root/'ENG7951/inputs/mask.dat').read_bytes()
lines=(root/'RM_mine.lst').read_bytes().decode('latin1').splitlines()
ops={}
for line in lines:
    m=re.match(r'^    ([A-F0-9]{4}):    ((?:[0-9A-F]{2} )+)',line)
    if m: ops[int(m[1],16)]=bytes.fromhex(m[2])
for start,last in [(0x31fb,0x3273),(0xc564,0xc5cc),(0xcca3,0xccf3),(0xe49c,0xe513),(0xe600,0xe62c),(0xe8b1,0xe983)]:
    data,base=(rom,0x8000) if start>=0x8000 else (mask,0x2000)
    p=start
    while p<=last:
        code=ops[p]
        assert data[p-base:p-base+len(code)]==code,hex(p)
        if p==last: break
        p+=len(code)
    assert p==last
    print(hex(start),hex(last),'OK')
assert all(bytes.fromhex(x) not in mask for x in ('d844','d944'))
for x in range(65536):
    lo,hi=x&255,x>>8
    assert lo+256*hi==x
    assert (x//6)*6<=x<(x//6+1)*6
print('80E3 80E2 EABD',rom[0xe3],rom[0xe2],rom[0x6abd])

