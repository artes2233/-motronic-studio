from pathlib import Path
import struct,hashlib,csv,sys,math
from statistics import median
root=Path(__file__).resolve().parents[2]
b=(root/'ENG7951/inputs/old7951.dat').read_bytes()
assert hashlib.sha256(b).hexdigest()=='f1ff34956dafd1b74ab06f8e9d41d719a68331ff80e3c171407abbad550abf01'
def verify(pc,h):
    expected=bytes.fromhex(h)
    assert b[pc-32768:pc-32768+len(expected)]==expected,hex(pc)
verify(0xdabb,'ac0346 b04402 644646 646c46 a347020046 078a 644664 a40066')
verify(0xe08e,'b301064043 448e8e3e a0663a 4b3fa8446438 ab3fb4443a 4b3fc0448a3c 8c3c38 c3017c4538 32430b a301cc4438 c08c38 38430b c08c38')
verify(0xe24a,'32b624')
verify(0xe271,'4f6916008c40 0d0140 db0e 8f01724440 dd07 8b01d24440 d105 a301d24440 c301d04440')
verify(0x91f8,'a08c1e 08041e 98001f df03 b1ff1e c4c91e')
verify(0xfdd6,'ea00eafeebfa')
t=struct.unpack_from('<256H',b,0x6bfc)
K=struct.unpack_from('<H',b,0x6a16)[0]
assert K==43478
print('7951 ADC, average, selector, C9 and load byte patterns verified, K =',K)
# For positive rpm_reg and numeric word inputs. No transient/load filtering here.
def tl(raw,rpm_reg,limit):
    return min(limit,raw*K*2//rpm_reg)
print('raw=800, [4472]=12000, test limit=65535, load=',tl(800,12000,65535))
for c in [4,4.6,5,8]:
    print('scale',c,'kg/h',800/c,'effective gain',K*c)
    for r in t:
        for n in [3200,4000,12000,20000,26000]:
            assert tl(r,n,65535)==min(65535,round((r/c)*(K*c)*2)//n)
print('Internal load alone does not discriminate scales.')
if len(sys.argv)>1:
    with open(sys.argv[1],encoding='utf-8-sig') as f:
        rows=list(csv.DictReader(f,delimiter=';'))
    pairs=[(float(r['maf_avg']),float(r['reference_kg_h'])) for r in rows]
    if len(pairs)<3 or any(not(0<x<=65535 and 0<y and math.isfinite(y)) for x,y in pairs) or len(set(y for x,y in pairs))<3:
        raise SystemExit('Нужны минимум три разные стационарные точки')
    k=median(x/y for x,y in pairs)
    print('Median raw/(kg/h)',k)
    for c in [4,4.6,5,8,k]:
        e=[abs(x/c/y-1)*100 for x,y in pairs]
        print('Scale',c,'median %',median(e),'max %',max(e))
    mx=sum(x for x,y in pairs)/len(pairs);my=sum(y for x,y in pairs)/len(pairs)
    slope=sum((x-mx)*(y-my) for x,y in pairs)/sum((y-my)**2 for x,y in pairs)
    print('Linear fit raw =',slope,'* kg/h +',mx-slope*my)
