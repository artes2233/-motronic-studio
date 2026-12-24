"""Static 7951 checks and conditional timing model. No hardware access."""
from mass_balance import check,word,N
from fractions import Fraction
from pathlib import Path
import csv
check(0x8b72,'a180841c a11e001e 8c921c d504 a1ffff1c c30172441c')
check(0xde73,'a1808438 a11e003a 8c9238 d504 a1ffff38 c301724438')
check(0xdb82,'a02892 a00428 c0820c 48922892')
check(0xe024,'a0403e 4b0166442a3c ab016a443e c30166442a c3016a4440')
check(0xe03c,'a1005a40 a1620242 88003e df09 0c0140 0c013c e7f2ff 8c3c40 d504 a1ffff40 c301724440')
short=word(0x5e74)+(word(0x5e78)<<16)
long=word(0x603d)+(word(0x6041)<<16)
assert short==2000000 and long==20*short and N==6*long
def calc(dt):
    s=max(0,dt.bit_length()-16)
    return min(65535,(long>>s)//(dt>>s))
deltas=[]
for x in range(1,65536): deltas.append(calc(20*x)-min(65535,short//x))
assert (min(deltas),max(deltas),deltas.count(1))==(0,1,13)
print('65535 pairs, 13 differ by one, first at',deltas.index(1)+1)
with Path(__file__).with_name('rpm_timing.csv').open('w',newline='') as f:
    w=csv.writer(f,delimiter=';')
    w.writerow(['assumed_rpm','ticks_120deg_at_2us','4472','N_div_4472_uncapped','actual_period_us'])
    for rpm in (100,150,200,500,800,1000,2000,3000,6000):
        d=round(Fraction(10000000,rpm))
        v=calc(d)
        w.writerow([rpm,d,v,N//v,60000000/rpm])
        print(rpm,d,v,N//v)
