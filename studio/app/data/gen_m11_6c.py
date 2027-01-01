#!/usr/bin/env python3
"""Read-only archive references for Bosch Motronic 1.1, no checksum fixing.

All source data must be exact pinned owner-archive files. The empirically
observed additive invariant is checked only in this generator; the OEM
checksum algorithm/origin is unqualified, so runtime sums are intentionally
empty rather than reporting a valid factory checksum or changing it.
"""
import hashlib
import json
from collections import defaultdict
from pathlib import Path
import sys

AXIS_CODES = {3, 4, 0x36, 0x37, 0x38, 0x39, 0x3a, 0x42, 0x61, 0x94, 0x96, 0x9a}

def word(d, a):
    return int.from_bytes(d[a:a+2], 'big')

def axis(d, a, z):
    assert a+2 <= z
    code, n = d[a:a+2]
    assert code in AXIS_CODES and 1 <= n <= 64 and a+2+n <= z
    step = d[a+2:a+2+n]
    assert 1 <= sum(step) <= 256 and all(step[:-1])
    raw = [256-sum(step[i:]) for i in range(n)]
    assert all(0 <= v <= 255 for v in raw)
    assert all(a < b for a,b in zip(raw,raw[1:]))
    return {'var':'N','t':f'Ось {code:02X}, RAW','k':1,'b':0,'dec':0,
            'at':a+2,'raw':raw,'no':f'{code:02X}'}

def parse(d, rec):
    assert len(d)==32768 and hashlib.sha256(d).hexdigest()==rec['sha']
    for a,n,key in [(0x1f02,10,'hw'),(0x1f0c,10,'sw'),(0x1f16,7,'bmw')]:
        assert d[a:a+n][::-1].decode('ascii')==rec[key]
    # A residual invariant on ten distinct archived input hashes, not proof
    # of the OEM checksum algorithm and never used to rewrite a ROM.
    assert word(d,0x1f00)==rec['stored']
    assert (word(d,0x1f00)-sum(d[:0x1f00])-sum(d[0x2000:])) & 0xffff == 0xdf85
    dr,n=rec['dir'],rec['num']
    enddir=dr+2*n
    assert (dr,n) in ((0x6590,103),(0x65a0,181))
    assert d[dr-2:dr]==b'\xff\xff' and d[enddir:enddir+2]==b'\xff\xff'
    raw=d[dr:enddir]
    p=sorted(set(word(raw,a) for a in range(0,len(raw),2)))
    assert len(p)==rec['unique'] and len(p) in (98,176)
    assert enddir<p[0]<p[-1]<0x8000
    # The directory proves all intermediate bounds; omit the last pointer
    # because its upper bound is not independently established.
    maps,shape=[],[]
    for j,(a,z) in enumerate(zip(p,p[1:]),1):
        x=axis(d,a,z)
        axes=[x]; u=x['at']+len(x['raw']); rows=len(x['raw']); cols=1
        if u+rows!=z:
            y=axis(d,u,z); axes.append(y); cols=len(y['raw'])
            u=y['at']+cols
        assert u+rows*cols==z
        shape.extend(dict(at=x['at']-2,hex=d[x['at']-2:x['at']].hex()) for x in axes)
        maps.append(dict(id=100000+u,addr=u,rows=rows,cols=cols,bits=8,axes=axes,
            title=f'Таблица {j:03d}, {u:04X} (RAW)',group='Справочные таблицы RAW',
            main=False,proof='none',scale=None,no='',
            note='Указатель, форма и монотонные оси совпадают. Назначение и единицы не проверены; только просмотр.'))
    assert len(maps)==rec['tableCount']==len(p)-1
    assert len({m['id'] for m in maps})==len(maps)
    hw,sw=rec['hw'],rec['sw']
    return dict(id='m11_6c_'+hw[-3:]+'_'+sw[-4:],
        title=f'Bosch Motronic 1.1, {hw} / {sw} (архивный кандидат)',
        engine='6 цилиндров; точный объём не квалифицирован',code=sw,size=len(d),base=0,
        start=p[0],end=p[-1],sums=[],sign=[dict(at=0x1f02,hex=d[0x1f02:0x1f1d].hex()),
        dict(at=dr,hex=raw.hex())],same=[],shape=shape,
        program=dict(sha=rec['sha'],parts=[[0,len(d)]]),
        ref='Точный архивный кандидат владельца',refCode=False,referenceOnly=True,dir=0,
        caution='Только просмотр точного архивного образа. Заводское происхождение и алгоритм контрольной суммы не квалифицированы. Стенд недоступен.',
        proto=dict(kind='file',name='Bosch Motronic 1.1'),cells={},desc=0,maps=maps)

def main(root,manifest,out):
    groups=defaultdict(list)
    records=json.loads(manifest.read_text(encoding='utf-8'))
    assert len(records)==10 and len({r['sha'] for r in records})==10
    for rec in records:
        groups_id=parse((root/rec['path']).read_bytes(),rec)
        groups[groups_id['id']].append(groups_id)
    profiles=[]
    for key,ps in sorted(groups.items()):
        p=ps[0]
        for q in ps:
            assert {k:v for k,v in p.items() if k!='program'}=={k:v for k,v in q.items() if k!='program'}
        p['program']['sha']=' '.join(sorted({q['program']['sha'] for q in ps}))
        profiles.append(p)
        print(f"{key}: {len(ps)} inputs, {len(p['maps'])} RAW tables; OEM checksum unqualified")
    assert len(profiles)==8
    out.write_text(json.dumps(profiles,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')

if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
