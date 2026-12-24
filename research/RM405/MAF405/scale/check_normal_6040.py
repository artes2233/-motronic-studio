"""Static instruction checks plus a model of successful 6040 writes."""
from pathlib import Path
import re,csv,hashlib
root=Path(__file__).resolve().parents[2]
rom=(root/'ENG7951/inputs/old7951.dat').read_bytes()
assert hashlib.sha256(rom).hexdigest()=='f1ff34956dafd1b74ab06f8e9d41d719a68331ff80e3c171407abbad550abf01'
ops={}
for line in (root/'RM_mine.lst').read_bytes().decode('latin1').splitlines():
    m=re.match(r'^    ([A-F0-9]{4}):    ((?:[0-9A-F]{2} )+)',line)
    if m: ops[int(m[1],16)]=bytes.fromhex(m[2])
writes=[]
for start,end in [(0xb783,0xb86f),(0xdef8,0xdf0f),(0xe1fc,0xe24a),(0xe398,0xe40b),(0xe4e2,0xe513),(0xe600,0xe631)]:
    p=start
    while p<end:
        op=ops[p]
        assert op==rom[p-32768:p-32768+len(op)],hex(p)
        if op.startswith(bytes.fromhex('c7014060')):writes.append(p)
        p+=len(op)
    assert p==end
assert writes==[0xdf00,0xdf05,0xe22d,0xe3fc,0xe401,0xe504,0xe509,0xe622,0xe627]
def word(cpu):return int.from_bytes(rom[cpu-32768:cpu-32766],'little')
assert [word(0xf8ce+(word(p)&8190)) for p in range(0x8286,0x828f,2)]==[0xf5fa,0xf608,0xf63c,0xf64a,0xf658]
assert rom[0x6bf6]==40
def cmd(i,c5,level,f4004,b6):
    value=(c5&0xb8)|i
    if c5&0x47:value|=64
    if level>=40 and not f4004&64 and not b6&4:value|=32
    return value
for i in range(6):
    for c in range(256):
        for level in [39,40]:
            for f in [0,64]:
                for b in [0,4]:
                    v=cmd(i,c,level,f,b)
                    assert v&7==i and v&0x98==c&0x98
                    assert bool(v&64)==bool(c&0x47)
                    assert bool(v&32)==bool(c&32 or (level==40 and f==b==0))
p=10
rows=[]
for j in range(11):
    addr=word(0x80d6+p)
    rows.append([j,hex(p),hex(addr),hex(rom[addr-32768]) if addr>=32768 else 'runtime'])
    p=p+2 if p<8 else 0
assert [r[2] for r in rows]==['0x93']+['0x80e4','0x4649','0x80e3','0x80e2','0x464b']*2
with Path(__file__).with_name('6040_rotation.csv').open('w',newline='') as out:
    w=csv.writer(out,delimiter=';')
    w.writerow(['step','R76','source','value'])
    w.writerows(rows)
print('6 ranges OK, 9 stores, 12288 command cases, rotation OK')
