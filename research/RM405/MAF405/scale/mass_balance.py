"""Only local BIN and independent mass balance. No XDF or online sources."""
from pathlib import Path
import csv,sys,math,statistics,struct,hashlib
src=Path(__file__).resolve().parents[2]/'ENG7951/inputs/old7951.dat'
b=src.read_bytes()
assert hashlib.sha256(b).hexdigest()=='f1ff34956dafd1b74ab06f8e9d41d719a68331ff80e3c171407abbad550abf01'
def check(pc,expected):
    code=bytes.fromhex(expected)
    assert b[pc-32768:pc-32768+len(code)]==code,hex(pc)
check(0xe271,'4f6916008c40 0d0140  db0e 8f01724440 dd07 8b01d24440 d105 a301d24440 c301d04440')
check(0xe2e8,'c301ce4442')
check(0xe40b,'4f01e2444238 b3014e463c 133c 0c3c38')
check(0xe49f,'a3011a4138')
check(0xe4bc,'67015a4542')
check(0xe4d5,'c301d84442')
check(0xe545,'a14e0e3a a1001c38 8f01724438 d504 a1ffff38 884238 d103 a04238')
check(0xe562,'6701da4438 a701dc443a')
check(0xe582,'c70148463c c301da4438 c301dc443a')
check(0xe949,'a301d8443c 013e 8d06003c')
word=lambda i:struct.unpack_from('<H',b,i)[0]
K=word(0x6a16)
N=word(0x6546)*65536+word(0x654a)
assert N==240000000 and K==43478
print('7951 byte patterns OK. K =',K,'N =',N)
# Conditional only. G absorbs actual downstream gain, timing and scheduling.
def effective_rate(c,afr=14.7):
    return 1000*N/(6*60*2*K*c*afr)
for c in (4,4.6,5,8):
    print('raw/kg_h',c,'required effective g/min per injector at AFR 14.7',round(effective_rate(c),4))
def balance(raw,grams,seconds,afr):
    if not all(math.isfinite(v) and v>0 for v in [raw,grams,seconds,afr]):
        raise ValueError('Нужны положительные измерения')
    q=3.6*grams*afr/seconds
    return q,raw/q
assert balance(360,10,10,12.5)==(45,8)
if len(sys.argv)>1:
    path=Path(sys.argv[1])
    with path.open(encoding='utf-8-sig') as f:
        rows=list(csv.DictReader(f,delimiter=';'))
    out=[]
    for r in rows:
        if r['mode'].lower()!='maf' or r['stable']!='1':continue
        x=float(r['maf_avg'])
        q,k=balance(x,float(r['fuel_g']),float(r['seconds']),float(r['afr_mass']))
        out.append((x,q,k))
    if len(set(q for x,q,k in out))<3:raise ValueError('Нужны хотя бы три разных расхода')
    print('raw, independent kg/h, raw/(kg/h)')
    for row in out:print(*row)
    print('Median raw per kg/h',statistics.median(k for x,q,k in out))
    dest=path.with_name(path.stem+'_reference.csv')
    with dest.open('x',newline='') as f:
        w=csv.writer(f,delimiter=';');w.writerow(['maf_avg','reference_kg_h'])
        w.writerows((x,q) for x,q,k in out)
