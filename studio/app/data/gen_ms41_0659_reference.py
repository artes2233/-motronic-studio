#!/usr/bin/env python3
"""Build a SHA-pinned, read-only catalogue for one original MS41.0/0659.
Validate only explicitly selected dynamic RomRaider ID59 tables with
stored axis pointers, dimensions, and increasing RAW axes. Never write
the ROM, derive a new transport, use a calibration as full firmware,
or import unsupported unit conversions or switch/diagnostic tables.
"""
import hashlib
import json
import sys
from pathlib import Path
import xml.etree.ElementTree as E

SHA = "ee1f0e61762e3db62bac47535990a1f4ca636852f8fe30d9b044ea5a4bf3c606"
BASE = 0x14000
SELECT = {
    "Fuel Injection - Base": ("Топливо: базовая таблица (RAW)", "Топливо"),
    "Ignition Timing - Base": ("Зажигание: базовая таблица (RAW)", "Зажигание"),
    "Ignition Timing - Base - VANOS Correction": ("Зажигание: коррекция VANOS (RAW)", "Зажигание"),
    "Fuel Injection - Open Loop Enrichment": ("Топливо: обогащение без обратной связи (RAW)", "Топливо"),
    "Fuel Injection - Base - VANOS Correction": ("Топливо: коррекция VANOS (RAW)", "Топливо"),
    "IACV - PWM": ("РХХ: характеристика PWM (RAW)", "Холостой ход"),
    "IACV - Latency": ("РХХ: коррекция задержки (RAW)", "Холостой ход"),
    "IACV - Cranking": ("РХХ: пуск (RAW)", "Холостой ход"),
    "VANOS - Min. Load (Light Throttle) (AT)": ("VANOS: минимальная нагрузка, АКПП (RAW)", "VANOS"),
    "VANOS - Min. Load (Light Throttle) (MT)": ("VANOS: минимальная нагрузка, МКПП (RAW)", "VANOS"),
}
# Excluded: static/switch/config/limits and any safety- or diagnostics-related
# functions. The heavy-throttle VANOS entry has ambiguous second dimension.
def le(d,p,n=2):
    assert 0 <= p <= len(d)-n
    return int.from_bytes(d[p:p+n],"little")

def crc16(d,a,z,seed):
    v=seed
    for b in d[a:z]:
        v ^= b
        for _ in range(8):
            v=(v>>1)^ (0xA001 if v&1 else 0)
    return v

def checksums(d):
    # MS41 checksum chain stores each next checksum offset as a LE16 word at
    # region start. Shared big-endian seed at +0xE. Same read-only CRC as
    # existing Studio and gbeaty/ms41-checksum; no fixer is run.
    seed=int.from_bytes(d[BASE+0xE:BASE+0x10],"big")
    a=0; sums=[]
    while True:
        z=le(d,BASE+a)
        if z==0xFFFF:
            break
        assert a<z<0x3FFE and len(sums)<32, "Invalid checksum chain"
        assert crc16(d,BASE+a,BASE+z,seed)==le(d,BASE+z), "Original checksum mismatch"
        sums.append(dict(a=BASE+a,b=BASE+z,at=BASE+z,hi=False,seed=BASE+0xE))
        a=z+2
    assert 10<=len(sums)<=16
    return sums, BASE+a

def create(d,xml):
    assert len(d)==262144 and hashlib.sha256(d).hexdigest()==SHA, "Wrong stock input"
    assert d[0x6025:0x602C]==b"1429373" and d[BASE+0xC:BASE+0x10]==b"0659"
    sums,end=checksums(d)
    root=E.parse(xml).getroot()
    base=next(r for r in root.findall('rom') if r.findtext('romid/xmlid')=='BMWMS41BASE')
    rom=next(r for r in root.findall('rom') if r.findtext('romid/ecuid')=='1429373' and r.findtext('romid/filesize')=='24kb')
    assert rom.findtext('romid/internalidstring')=='59'
    maps=[]; shapes={}; ranges=[]
    for name,(title,group) in SELECT.items():
        bt=next(t for t in base.findall('table') if t.get('name')==name)
        rt=next(t for t in rom.findall('table') if t.get('name')==name)
        z=int(rt.get('storageaddress'),16)+BASE
        w={'uint8':1,'uint16':2}[bt.get('storagetype')]
        rows=int(bt.get('sizey')); cols=int(bt.get('sizex','1'))
        kinds=['Y Axis'] if cols==1 else ['X Axis','Y Axis']
        n=len(kinds)
        assert BASE<=z-2*n<z<z+rows*cols*w<=end
        axes=[]
        for i,kind in enumerate(kinds):
            ra=next(t for t in rt.findall('table') if t.get('type')==kind)
            ba=next(t for t in bt.findall('table') if t.get('type')==kind)
            rr_at=int(ra.get('storageaddress'),16)
            aw={'uint8':1,'uint16':2}[ba.get('storagetype')]
            count=cols if kind=='X Axis' else rows
            p=le(d,z-2*n+2*i)
            # Exact definition may point at the length field or first value.
            # The ROM's own pointer must select the explicit definition.
            assert rr_at in (p,p+aw), (name,kind,"pointer mismatch")
            length_at=BASE+p
            assert BASE<=length_at and length_at+aw*(1+count)<=end
            assert le(d,length_at,aw)==count,(name,kind,"length mismatch")
            at=length_at+aw
            raw=[le(d,at+aw*k,aw) for k in range(count)]
            assert all(a<b for a,b in zip(raw,raw[1:])),(name,kind,"nonmonotonic")
            shapes[length_at]=d[length_at:at].hex()
            axes.append(dict(var='N',t=('Ось X' if kind=='X Axis' else 'Ось Y')+', RAW',k=1,b=0,dec=0,at=at,
                             enc='word' if aw==2 else 'byte',raw=raw,no=f'{p:04X}'))
        # Studio expects row (Y) before column (X).
        axes.reverse()
        shapes[z-2*n]=d[z-2*n:z].hex()
        ranges.append((z,z+rows*cols*w))
        maps.append(dict(id=100000+z,addr=z,rows=rows,cols=cols,bits=8*w,axes=axes,
                         title=title,group=group,main=True,proof='none',scale=None,no='',
                         note='Точное описание ID59: указатели осей и размеры сверены с оригиналом. Только RAW и просмотр.'))
    assert len(maps)==len(SELECT)
    ranges.sort()
    assert all(z<=a for (_,z),(a,_) in zip(ranges,ranges[1:]))
    out=dict(id='ms41_1429373_0659',title='Siemens MS41.0, BMW 1429373 / 0659 (справочно)',
        engine='M52 (объём не подтверждён)',code='0659 / 1429373',size=len(d),base=0,start=BASE,end=end,
        sums=sums,sign=[dict(at=0x6025,hex=d[0x6025:0x602C].hex()),dict(at=BASE+0xC,hex=d[BASE+0xC:BASE+0x10].hex())],
        same=[],shape=[dict(at=a,hex=h) for a,h in sorted(shapes.items())],
        program=dict(sha=SHA,parts=[[0,len(d)]]),
        ref='Точный полный stock BIN OpenMS41',refCode=False,referenceOnly=True,dir=0,desc=0,
        caution='Справочный просмотр: 10 структурно проверенных таблиц; физические шкалы, полный каталог и стенд не подтверждены.',
        proto=dict(kind='file',name='Siemens MS41.0'),cells={},maps=maps)
    print('Qualified',len(maps),'tables',len(sums),'matching CRCs;',len(shapes),'shape records')
    return [out]

if __name__=='__main__':
    source,xml,out=map(Path,sys.argv[1:])
    out.write_text(json.dumps(create(source.read_bytes(),xml),ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
