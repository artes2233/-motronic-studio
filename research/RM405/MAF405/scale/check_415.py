"""Offline arithmetic checks, not an ECU or injector timing simulation."""
from mass_balance import check,word,b,K,N
from math import sqrt
from pathlib import Path
import csv
check(0x981d,'b1ea20 a10e821a ef169e')
check(0x9835,'b32557001f 111e 4c481e1c 0f271c 782720 750820')
check(0x9a55,'4c481e1c 0f271c 782720 750820 790720')
check(0x9b80,'32c717 b301044349 1148 4c481e1c 0f271c 782720 750820 790720 c301d4441e c7014a4620')
check(0xc5e2,'a301d4441c b3014a461e fa c301e2441c c7014e461e')
check(0xc60e,'a3691c0026 c301de4426')
check(0xc6c9,'4f01d444201c 0f201c b3014a4621 782021 1721')
check(0xc6e0,'c301e2441e c7014e4621')
check(0xe380,'6580003a 4c423a40 4180ff4238 df06 a1ffff42 2003 0d0940')
check(0xe40b,'4f01e2444238 b3014e463c 133c 0c3c38')
check(0xe448,'113c 38b807 b33972023d 2005 b33982023d 4c423c38 99c03b d306 a1ffff3a 2003 0d0238 c0423a')
assert word(0x6a1c)==0x8000 and b[0x6a57:0x6a5f]==bytes([128])*8
assert word(0x20e)==0x201c and word(0x78ce+0x1c)==0xefd4
assert b[0x6fd4:0x6fd6]==bytes([0xc9,8]) and b[0x6fde:0x6fe0]==bytes([0xd0,5])
assert word(0x7dda+0)==0xfaeb
extra=b[0x6bfa+0x272:0x6bfa+0x292]
assert len(extra)==32 and min(extra)==64
print('Additional byte checks OK. Conditional E459 factors',min(extra)/64,max(extra)/64)
# Effective multiplier = mantissa * 2**exponent. For any legal normalization
# shift n, high(P << n) * 2**(e-n+1) is approx P * 2**(e-15).
def stage(m,e,q,adjust=1):
    product=m*q
    assert 0<product<2**32
    n=32-product.bit_length()
    return (product<<n)>>16, e-n+adjust
m,e=stage(b[0x6a57]<<8,-22,128<<8,8)
assert (m,e)==(32768,-15)
for _ in range(4):
    m,e=stage(m,e,128<<8)
    assert (m,e)==(32768,-15)
for q in (0x4000,0x8000,0xc000):
    M,E=stage(m,e,q)
    assert M*2**E==q/32768
    for x in range(65536):
        assert (x*M)>>(-E)==x*q//32768
    print(f'C6C9 input {q:04X}, mantissa {M:04X}, exponent {E}, factor {M*2**E}')
flow=120.4*sqrt(3.5/3)
print('n-heptane estimate g/min',flow)
with Path('415_sensitivity.csv').open('w',newline='') as f:
    w=csv.writer(f,delimiter=';')
    w.writerow(['assumed_AFR','assumed_g_min','raw_per_kg_h','required_G'])
    for c in (4,4.6,5,8):
        G=N*1000/(6*60*2*K*c*14.7*flow)
        w.writerow([14.7,flow,c,G])
        print(c,'requires G=',round(G,6))
print('Conditional examples only. No physical scale asserted.')
