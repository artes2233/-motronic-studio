#!/usr/bin/env python3
"""Read-only exact archive references discovered by internal identifiers.

No engine configuration, OEM origin, firmware writes or live capability
is inferred from a filename, family resemblance or the checksum residue.
"""
import hashlib
import json
from pathlib import Path
import sys

AXIS_CODES={3,4,0x30,0x32,0x33,0x35,0x36,0x37,0x38,0x39,0x3a,0x3b,0x40,0x42,
            0x5a,0x61,0x94,0x96,0x9a,0x9d,0x9f,0xa3,0xa4}

def word(d,a):
    return int.from_bytes(d[a:a+2], 'big')

def axis(d,a,z):
    if a+2>z: return None
    code,n=d[a:a+2]
    if code not in AXIS_CODES or not 1<=n<=64 or a+2+n>z:return None
    steps=d[a+2:a+2+n]
    if not 1<=sum(steps)<=256 or not all(steps[:-1]):return None
    raw=[256-sum(steps[i:]) for i in range(n)]
    if not all(0<=v<=255 for v in raw) or not all(x<y for x,y in zip(raw,raw[1:])):return None
    return {'var':'N','t':f'Ось {code:02X}, RAW','k':1,'b':0,'dec':0,'at':a+2,'raw':raw,'no':f'{code:02X}'}

def parse(d,rec):
    assert len(d)==32768 and hashlib.sha256(d).hexdigest()==rec['sha']
    for a,n,k in [(0x1f02,10,'hw'),(0x1f0c,10,'sw'),(0x1f16,7,'bmw')]:
        assert d[a:a+n][::-1].decode('ascii')==rec[k]
    assert rec['residual'] in (0xdf85,0xb51f)
    assert word(d,0x1f00)==rec['stored']
    assert (word(d,0x1f00)-sum(d[:0x1f00])-sum(d[0x2000:]))&0xffff==rec['residual']
    dr,n=rec['dir'],rec['num'];zdr=dr+2*n
    assert d[dr-2:dr]==b'\xff\xff' and d[zdr:zdr+2]==b'\xff\xff'
    raw=d[dr:zdr];p=sorted(set(word(raw,a) for a in range(0,len(raw),2)))
    assert len(p)==rec['unique'] and zdr<=p[0]<p[-1]<0x8000
    maps,shape,om=[],[],[]
    for j,(a,z) in enumerate(zip(p,p[1:]),1):
        x=axis(d,a,z)
        if x is None:om.append(a);continue
        rows=len(x['raw']);axes=[x];u=x['at']+rows;cols=1
        if u+rows!=z:
            y=axis(d,u,z)
            if y is None:om.append(a);continue
            cols=len(y['raw']);u=y['at']+cols
            if u+rows*cols!=z:om.append(a);continue
            axes.append(y)
        assert u+rows*cols==z
        shape.extend(dict(at=a['at']-2,hex=d[a['at']-2:a['at']].hex()) for a in axes)
        maps.append(dict(id=100000+u,addr=u,rows=rows,cols=cols,bits=8,axes=axes,
            title=f'Таблица {j:03d}, {u:04X} (RAW)',group='Справочные таблицы RAW',
            main=False,proof='none',scale=None,no='',
            note='Указатель, форма и монотонные оси совпадают. Назначение и единицы не проверены; только просмотр.'))
    assert om==rec['omitted'] and len(maps)==rec['tableCount']
    assert len(maps)+len(om)==len(p)-1 and len({m['id'] for m in maps})==len(maps)
    hw,sw=rec['hw'],rec['sw']
    return dict(id='m1x_arc_'+hw[-3:]+'_'+sw[-4:],title=f'Bosch Motronic, {hw} / {sw} (архивный кандидат)',
        engine='Точная конфигурация двигателя не квалифицирована',code=sw,size=len(d),
        base=0,start=p[0],end=p[-1],sums=[],sign=[dict(at=0x1f02,hex=d[0x1f02:0x1f1d].hex()),
        dict(at=dr,hex=raw.hex())],same=[],shape=shape,program=dict(sha=rec['sha'],parts=[[0,len(d)]]),
        ref='Точный архивный кандидат владельца',refCode=False,referenceOnly=True,dir=0,
        caution='Только просмотр точного архивного образа. Заводское происхождение и алгоритм контрольной суммы не квалифицированы для записи. Стенд недоступен.',
        proto=dict(kind='file',name='Bosch Motronic'),cells={},desc=0,maps=maps)

def main(root,manifest,out):
    records=json.loads(manifest.read_text(encoding='utf-8'))
    assert len(records)==7 and len({r['sha'] for r in records})==7
    profiles=sorted([parse((root/r['path']).read_bytes(),r) for r in records],key=lambda p:p['id'])
    assert len({p['id'] for p in profiles})==7
    for p in profiles:print(f"{p['id']}: {len(p['maps'])} bounded RAW, OEM origin unqualified")
    out.write_text(json.dumps(profiles,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
if __name__=='__main__':main(*map(Path,sys.argv[1:]))
