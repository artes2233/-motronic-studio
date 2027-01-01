#!/usr/bin/env python3
"""Read-only Bosch M1.3 six-cylinder catalogue, derived from pinned archive images.
No firmware modifications, transport, ECU start, or physical scales inferred.
Usage: gen_m13_6c.py <archive root> <manifest.json> <output.json>
"""
import hashlib
import json
from collections import defaultdict, Counter
from pathlib import Path
import sys

# Descriptor codes already documented structurally in maps_m17.json.
# We do not transfer their names or numerical units to the six-cylinder ROMs.
AXIS_CODES = {0x03, 0x04, 0x30, 0x32, 0x33, 0x35, 0x36, 0x37, 0x38,
              0x3a, 0x3b, 0x40, 0x5a, 0x9d, 0x9f, 0xa3, 0xa4}
LAST = bytes.fromhex('36 05 2c 1d 1e 1d 15 80 80 80 80 80')

def word(d, at):
    return int.from_bytes(d[at:at+2], 'big')

def axis(d, a, z):
    if a+2 > z:
        return None
    code, n = d[a:a+2]
    if code not in AXIS_CODES or not 1 <= n <= 64 or a+2+n > z:
        return None
    steps = d[a+2:a+2+n]
    if not 1 <= sum(steps) <= 256 or not all(steps[:-1]):
        return None
    raw = [256-sum(steps[i:]) for i in range(n)]
    if not all(0 <= v <= 255 for v in raw) or not all(x < y for x, y in zip(raw,raw[1:])):
        return None
    return dict(var='N', t=f'Ось {code:02X}, RAW', k=1, b=0, dec=0,
                at=a+2, raw=raw, no=f'{code:02X}'), a+2+n

def parse(d, rec):
    assert len(d)==32768 and hashlib.sha256(d).hexdigest()==rec['sha'], 'Wrong archive reference'
    for a,n,key in [(0x1f02,10,'hw'),(0x1f0c,10,'sw'),(0x1f16,7,'bmw')]:
        assert d[a:a+n][::-1].decode('ascii') == rec[key], 'Wrong embedded identification'
    assert (0xb51f + sum(d[:0x1f00]) + sum(d[0x2000:])) & 0xffff == word(d,0x1f00)
    directory, n = rec['dir'], rec['num']
    raw = d[directory:directory+2*n]
    assert len(raw)==2*n
    ptr = [word(raw,a) for a in range(0,len(raw),2)]
    p = sorted(set(ptr))
    assert min(p) >= directory+2*n and max(p) < 0x7000
    assert len(p) in (171,177,217,218)
    # The final identical 12-byte structure is bounded by erased data across
    # every accepted ROM. Treat it separately instead of scanning padding.
    end = p[-1]+len(LAST)
    assert d[p[-1]:end] == LAST and d[end:end+32] == b'\xff'*32
    maps, shape, omitted, ranges = [], [], [], []
    for j,(a,z) in enumerate(zip(p,p[1:]+[end]),1):
        r = axis(d,a,z)
        if r is None:
            omitted.append(a); continue
        x,u = r
        axes=[x]; rows=len(x['raw']); cols=1
        if u+rows != z:
            r=axis(d,u,z)
            if r is None:
                omitted.append(a); continue
            y,u=r; axes.append(y); cols=len(y['raw'])
            if u+rows*cols != z:
                omitted.append(a); continue
        assert u+rows*cols == z
        shape.extend(dict(at=x['at']-2,hex=d[x['at']-2:x['at']].hex()) for x in axes)
        ranges.append((u,z))
        maps.append(dict(id=100000+u,addr=u,rows=rows,cols=cols,bits=8,axes=axes,
                         title=f'Таблица {j:03d}, {u:04X} (RAW)',group='Справочные таблицы RAW',
                         main=False,proof='none',scale=None,no='',
                         note='Штатный указатель, заголовок, длина подтверждены. Назначение и единицы неизвестны; только просмотр.'))
    assert len(omitted)==rec['omitted']
    if omitted:
        # Repeated breakpoint steps in this exact archive reference; omit
        # rather than invent a monotone display axis or modify a byte.
        assert rec['sw']=='1267356203' and omitted==[0x587d,0x5947,0x60f0,0x61e8]
    assert len(maps)+len(omitted)==len(p)
    assert len({m['id'] for m in maps})==len(maps)
    assert all(z<=a for (_,z),(a,_) in zip(ranges,ranges[1:]))
    assert all(min(p)<=a<z<=end for a,z in ranges)
    ident='m13_6c_'+rec['hw'][-3:]+'_'+rec['sw'][-4:]
    return dict(id=ident,title=f"Bosch Motronic 1.3, {rec['hw']} / {rec['sw']} (справочно)",
                engine=rec['engine'],code=rec['sw'],size=len(d),base=0,start=p[0],end=end,
                sums=[dict(a=0,b=len(d),at=0x1f00,hi=True,init=0xb51f,parts=[[0,0x1f00],[0x2000,len(d)]])],
                sign=[dict(at=0x1f02,hex=d[0x1f02:0x1f1d].hex()),dict(at=directory,hex=raw.hex())],
                same=[],shape=shape,program=dict(sha=rec['sha'],parts=[[0,len(d)]]),
                ref='Байтовая копия из архива владельца',refCode=False,referenceOnly=True,dir=0,
                caution='Только справочный просмотр точного образа. Шкалы, назначение карт и стенд не квалифицированы.',
                proto=dict(kind='file',name='Bosch Motronic 1.3'),cells={},desc=0,maps=maps)

def main(root,manifest,out):
    groups=defaultdict(list)
    records=json.loads(manifest.read_text(encoding='utf-8'))
    for rec in records:
        p=parse((root/rec['path']).read_bytes(),rec)
        groups[p['id']].append(p)
    profiles=[]
    for key,ps in sorted(groups.items()):
        p=ps[0]
        hashes=[q['program']['sha'] for q in ps]
        for q in ps:
            assert {k:v for k,v in p.items() if k!='program'} == {k:v for k,v in q.items() if k!='program'}, 'Layout mismatch'
        p['program']['sha']=' '.join(sorted(set(hashes)))
        profiles.append(p)
        print(key,len(ps),'images',len(p['maps']),'tables',dict(Counter(m['cols']>1 for m in p['maps'])))
    assert len(records)==9 and len(profiles)==7
    out.write_text(json.dumps(profiles,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')

if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
