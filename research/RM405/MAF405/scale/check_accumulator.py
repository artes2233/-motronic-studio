"""7951 accumulator, not a model of hardware behind 6009."""
from mass_balance import check,b,N
from pathlib import Path
import csv
check(0x8682,'c701096000')
check(0x8851,'c701484600 c301da4400 c301dc4400')
check(0xd8f2,'b38f5e819c')
check(0xdf40,'570148460043 df07 1543 c701096043')
check(0xe1e6,'078e 8905008e d102 018e')
check(0xe513,'c701484600 3bb676 32b615 fe4d06004238 6701da4438 a701dc443a 309c56 203c')
check(0xe533,'b301044038 3e380a 0138 538f7681da00 d71b')
check(0xe560,'013a 6701da4438 a701dc443a 309c18 b30139003c 88003a df03 b1ff3c 783c39 a8003a c70148463c c301da4438 c301dc443a 71fe9c')
flags=b[0x15e:0x164]
assert list(flags)==[10,2,7]*2
assert b[0x176:0x17c]==bytes(1<<i for i in range(6))
def step(a,i,t,rpm4,b6=0,da=0,f=0,current=None):
    if current is None:current=(i+1)%6
    if b6&8:return a,0
    if b6&4:
        assert 0<=t<32768
        add=6*t
    elif not f&64 and da&b[0x176+current]:add=0
    else:add=min(t,65535,N//rpm4)
    s=a+add
    assert 0<=s<2**32
    q=min(255,s>>8) if flags[i]&1 else 0
    return s-256*q,q
assert step(256,2,100,8000,8)==(256,0)
assert step(0,2,100,8000,4)==(88,2)
assert step(0,2,100,8000,0,8)==(0,0)
assert step(0,2,100,8000,0,8,64)==(100,0)
assert step(0,2,50000,8000)==(30000-117*256,117)
assert step(65536,2,0,8000)==(256,255)
rows=[]
a=0
for k in range(12):
    i=k%6
    a,q=step(a,i,3000,8000)
    rows.append((i,flags[i],3000,q,a,q-1 if q else ''))
    assert sum(r[3] for r in rows)*256+a==(k+1)*3000
assert [r[3] for r in rows if r[3]]==[35,35,35,35]
with Path(__file__).with_name('accumulator.csv').open('w',newline='') as out:
    w=csv.writer(out,delimiter=';')
    w.writerow(['index_before_increment','R9C_decimal','contribution','4648','remainder','6009_if_DF40_reads_this_value'])
    w.writerows(rows)
print('OK',flags.hex(),rows[:6])

