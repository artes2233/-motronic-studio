#!/usr/bin/env python3
"""Build a SHA-pinned, read-only catalogue for one original MS41.0/0659.
Validate only explicitly selected dynamic RomRaider ID59 tables with
stored axis pointers, dimensions, increasing RAW axes and explicitly named
linear RomRaider engineering scales. No ambiguous correction multiplier is
assigned a physical unit. Never write the ROM, derive a transport or import
switch/diagnostic tables.
"""
import copy
import hashlib
import json
import sys
from pathlib import Path
import xml.etree.ElementTree as E

PART_SHA = "b9abaa97baf9b8d69728396024399deca98500b875cf7d2f41f06efaed168332"
SHA = "ee1f0e61762e3db62bac47535990a1f4ca636852f8fe30d9b044ea5a4bf3c606"
XML_SHA = "8f9c848a88607f63d331b26234427bbb7f59d59749cb1963add4f1431d9e0c88"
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
# Explicitly checked base-table scaling tuples:
# expression, RR units, positive gain, offset, Studio unit, decimals.
# The two VANOS corrections have an offset but XML's "Multiplier" is
# ambiguous (zero at unsigned midpoint); do not guess a physical unit.
VALUE_SCALE = {
    "Fuel Injection - Base": ("x*.0053", "Injector Pulsewidth (ms)", .0053, 0, "мс", 2),
    "Ignition Timing - Base": ("(x*.375)-23.6", "°BTDC", .375, -23.6, "° до ВМТ", 2),
    "Fuel Injection - Open Loop Enrichment": ("x*.392", "Enrichment (%)", .392, 0, "%", 1),
    "IACV - PWM": ("x*(100/65535)", "IACV PWM Duty Cycle %", 100/65535, 0, "%", 1),
    "IACV - Latency": ("(x-128)*(200/255)", "%", 200/255, -128*(200/255), "%", 0),
    "IACV - Cranking": ("x*(100/255)", "%", 100/255, 0, "%", 0),
    "VANOS - Min. Load (Light Throttle) (AT)": ("x*(1389/255)", "mg/stroke [Limit = 1389]", 1389/255, 0, "мг/ход", 0),
    "VANOS - Min. Load (Light Throttle) (MT)": ("x*(1389/255)", "mg/stroke [Limit = 1389]", 1389/255, 0, "мг/ход", 0),
}
AXIS_SCALE = {
    ("Load", "x*(1389/65535)", "mg/stroke [Limit = 1389]"): (1389/65535, 0, "Нагрузка, мг воздуха на ход", 0),
    ("Engine Speed", "x", "RPM"): (1, 0, "Обороты, об/мин", 0),
    ("Engine Speed", "x*32", "RPM"): (32, 0, "Обороты, об/мин", 0),
    ("IACV", "x*(100/65535)", "%"): (100/65535, 0, "РХХ, %", 1),
    ("Battery", "x*.10196", "Volts"): (.10196, 0, "Напряжение, В", 1),
    ("Coolant Temperature", "x*.75-48", "°C"): (.75, -48, "Температура ОЖ, °C", 0),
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
    assert hashlib.sha256(Path(xml).read_bytes()).hexdigest()==XML_SHA, "Wrong pinned definition"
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
        assert w==1 or bt.get('endian')=='little', (name,'value endian')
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
            assert aw==1 or ba.get('endian')=='little', (name,kind,'axis endian')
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
            sc=ba.find('scaling')
            k,b,label,dec=AXIS_SCALE[(ba.get('name'),sc.get('expression'),sc.get('units'))]
            assert k>0
            axes.append(dict(var='N',t=label,k=k,b=b,dec=dec,at=at,
                             enc='word' if aw==2 else 'byte',raw=raw,no=f'{p:04X}',be=False))
        # Studio expects row (Y) before column (X).
        axes.reverse()
        shapes[z-2*n]=d[z-2*n:z].hex()
        ranges.append((z,z+rows*cols*w))
        scale=None
        proof='none'
        note='Точный ID59: указатели осей, размеры и шкалы осей сверены с источником. Единица поправки VANOS не подтверждена: значения RAW. Только просмотр.'
        sc=bt.find('scaling')
        if name in VALUE_SCALE:
            expr,units,k,b,unit,dec=VALUE_SCALE[name]
            assert (sc.get('expression'),sc.get('units'))==(expr,units),(name,'value scale mismatch')
            raw_values=[le(d,z+i*w,w) for i in range(rows*cols)]
            assert all(0<=v<(1<<(8*w)) for v in raw_values)
            scale=dict(k=k,b=b,unit=unit,dec=dec)
            title=title.removesuffix(' (RAW)')
            proof='xdf'
            note='Точный ID59: указатели, размеры, порядок байтов и шкала из закреплённого RomRaider XML. Физически не проверено, только просмотр.'
        else:
            ambiguous={'Ignition Timing - Base - VANOS Correction':'(x-128)*.392','Fuel Injection - Base - VANOS Correction':'(x-32768)*.001526'}
            assert sc.get('units')=='Multiplier' and sc.get('expression')==ambiguous[name]
        maps.append(dict(id=100000+z,addr=z,rows=rows,cols=cols,bits=8*w,axes=axes,
                         title=title,group=group,main=True,proof=proof,scale=scale,no='',be=False,
                         note=note))
    assert len(maps)==len(SELECT)
    ranges.sort()
    assert all(z<=a for (_,z),(a,_) in zip(ranges,ranges[1:]))
    out=dict(id='ms41_1429373_0659',title='Siemens MS41.0, BMW 1429373 / 0659 (справочно)',
        engine='M52 (объём не подтверждён)',code='0659 / 1429373',size=len(d),base=0,start=BASE,end=end,
        sums=sums,sign=[dict(at=0x6025,hex=d[0x6025:0x602C].hex()),dict(at=BASE+0xC,hex=d[BASE+0xC:BASE+0x10].hex())],
        same=[],shape=[dict(at=a,hex=h) for a,h in sorted(shapes.items())],
        program=dict(sha=SHA,parts=[[0,len(d)]]),
        ref='Точный полный stock BIN OpenMS41',refCode=False,referenceOnly=True,dir=0,desc=0,
        caution='Справочный просмотр: 10 таблиц, 8 шкал значений и все шкалы осей из точного RomRaider XML; 2 поправки VANOS оставлены RAW. Физически не проверено, полный каталог и стенд не подтверждены.',
        proto=dict(kind='file',name='Siemens MS41.0'),cells={},maps=maps)
    assert sum(m['scale'] is not None for m in maps)==8
    print('Qualified',len(maps),'tables, 8 display scales, 2 RAW; ',len(sums),'matching CRCs;',len(shapes),'shape records')
    return [out]

def standalone(full, partial, profile):
    """Admit only the independent public 24 KiB acquisition, never build a ROM.

    MS41 tools return 16 KiB of calibrations followed by the separate 8 KiB
    segment. Only maps/axes/CRC in the first segment are presented. The two
    windows are compared as evidence; all 24 KiB of the original input file
    are retained on export. The last 8 KiB is NOT treated as executable code.
    """
    assert len(partial)==0x6000 and hashlib.sha256(partial).hexdigest()==PART_SHA, "Wrong standalone acquisition"
    assert partial[:0x4000]==full[0x14000:0x18000], "First segment differs"
    assert partial[0x4000:]==full[0x10000:0x12000], "Second segment differs"
    assert partial!=full[0x14000:0x1A000], "A contiguous slice is not this read"
    out=copy.deepcopy(profile)
    out.update(id='ms41_1429373_0659_cal24',
        title='Siemens MS41.0, ID59 / 0659 — калибровки 24 КБ (чтение)',
        code='0659 / ID59 (только калибровки)',size=len(partial),base=BASE,
        start=0,end=profile['end']-BASE,calibrationOnly=True,referenceSha=PART_SHA,
        ref='Точное независимое чтение OpenMS41, 24 КБ',
        caution='24 КБ калибровок, не полный файл 256 КБ. Два сегмента подтверждены сравнением с независимым полным образом; 15 CRC только калибровочной цепочки. Полный программный код отсутствует; запись и стенд недоступны.')
    del out['program']
    # The complete image identifies BMW 1429373 at 0x6025. That field is not
    # present in the calibration acquisition, so do not inherit its identity.
    out['sign']=[dict(at=0xC,hex=partial[0xC:0x10].hex())]
    assert partial[0xC:0x10]==b'0659'
    def local(v,width=0):
        v-=BASE
        assert 0<=v<=0x4000-width, "Descriptor escapes first segment"
        return v
    for shape in out['shape']:
        raw=bytes.fromhex(shape['hex'])
        shape['at']=local(shape['at'],len(raw))
        assert partial[shape['at']:shape['at']+len(raw)]==raw
    for s in out['sums']:
        for k,width in [('a',0),('b',0),('at',2),('seed',2)]: s[k]=local(s[k],width)
        seed=int.from_bytes(partial[s['seed']:s['seed']+2],'big')
        assert crc16(partial,s['a'],s['b'],seed)==le(partial,s['at'])
    for m in out['maps']:
        m['addr']=local(m['addr'],m['rows']*m['cols']*m['bits']//8)
        for a in m['axes']:
            w=2 if a['enc']=='word' else 1
            a['at']=local(a['at'],len(a['raw'])*w)
            assert [le(partial,a['at']+i*w,w) for i in range(len(a['raw']))]==a['raw']
    assert out['end']<=0x4000 and len(out['sums'])==15
    print('Qualified independent 24 KiB MS41 acquisition: 10 maps, 15 CRCs; no complete program')
    return out

if __name__=='__main__':
    source,xml,part,out=map(Path,sys.argv[1:])
    full=source.read_bytes(); rows=create(full,xml)
    rows.append(standalone(full,part.read_bytes(),rows[0]))
    out.write_text(json.dumps(rows,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
