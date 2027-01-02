#!/usr/bin/env python3
"""Build a narrow reference-only profile for the exact public LG23 ROM.

No ROM is shipped with the catalogue. The community definition names the two
ignition tables and a minimum injection scalar; no other family is relocated.
Only CRC-32/MPEG-2 is qualified here; MO3 and RSA are not claimed.
"""
from pathlib import Path
import hashlib
import json
import struct
import sys
import xml.etree.ElementTree as ET

D = Path(__file__).resolve().parent
SHA = "45fab3b0c6c2aa09ba783d2e6cd59be63c973f55d32f99f9d24e1e1e75fef653"
C = 0x40000

def crc_mpeg(data):
    crc = 0xFFFFFFFF
    for v in data:
        crc ^= v << 24
        for _ in range(8):
            crc = ((crc << 1) ^ (0x04C11DB7 if crc & 0x80000000 else 0)) & 0xFFFFFFFF
    return crc

def make(path, definition):
    rom = Path(path).read_bytes()
    assert len(rom) == 0x100000 and hashlib.sha256(rom).hexdigest() == SHA
    assert rom[C+0x13:C+0x21] == b"4570LG23S0OI6M"
    assert rom[C+0x104:C+0x110].hex() == "00000001ffe40200ffe5cfff"
    assert crc_mpeg(b"123456789") == 0x0376E6E7
    assert crc_mpeg(rom[C+0x200:C+0x1D000]) == int.from_bytes(rom[C+0x100:C+0x104],"big") == 0x987D2455
    # The published late MO3 formula is deliberately not added as a sum:
    # its value has no matching storage pair in this exact earlier image.
    mo3 = (0x0123456789ABCDEF + sum(struct.unpack(">354I", rom[C+0x240:C+0x7C8]))) & ((1<<64)-1)
    assert mo3.to_bytes(8,"big") not in rom[C:C+0x1D000]
    xml = ET.parse(definition).getroot()
    full = next(r for r in xml.findall("rom") if r.findtext("romid/internalidstring") == "4570LG23" and r.findtext("romid/filesize") == "1024kb")
    partial = next(r for r in xml.findall("rom") if r.findtext("romid/internalidstring") == "4570LG23" and r.findtext("romid/filesize") == "116kb")
    base = next(r for r in xml.findall("rom") if r.findtext("romid/xmlid") == "BMWMS45BASE")
    lookup = lambda r,n: next(t for t in r.findall("table") if t.get("name")==n)
    def at(t): return int(t.get("storageaddress"),16)
    def axial(t, side): return next(a for a in t.findall("table") if a.get("type")==side)
    maps=[]
    shape={}
    for name,octane,std in [
        ("Basic ignition angle for RON 98",98,"ip_iga_bas_ron_98__n__maf"),
        ("Basic ignition angle for RON 91",91,"ip_iga_bas_ron_91__n__maf")]:
        t, tp, tb=lookup(full,name),lookup(partial,name),lookup(base,name)
        addr=at(t); assert addr == C+at(tp)
        assert tb.get("storagetype")=="uint8" and tb.get("sizex")=="16" and tb.get("sizey")=="20"
        assert tb.find("scaling").get("expression")=="(x*.375)-35.625"
        axes=[]
        for side,n,label,k,dec in [
            ("Y Axis",20,"Обороты, об/мин",1,0),
            ("X Axis",16,"Нагрузка, мг воздуха на ход",0.0212,1)]:
            a=at(axial(t,side)); assert a == C+at(axial(tp,side))
            ab=axial(tb,side)
            assert ab.get("storagetype")=="uint16" and ab.get("endian")=="big"
            assert ab.find("scaling").get("expression") == ("x" if side=="Y Axis" else "x*.0212")
            assert int.from_bytes(rom[a-2:a],"big")==n
            raw=list(struct.unpack(f">{n}H",rom[a:a+2*n]))
            assert all(v<w for v,w in zip(raw,raw[1:]))
            shape[a-2]=n.to_bytes(2,"big").hex()
            axes.append(dict(var="N",t=label,k=k,b=0,dec=dec,at=a,enc="word",raw=raw,no="",be=True))
        assert C <= addr < addr+320 <= C+0x1D000
        maps.append(dict(id=addr,addr=addr,rows=20,cols=16,bits=8,axes=axes,
            title=f"Угол зажигания: основная карта, бензин {octane} ({std})",group="Зажигание",main=True,
            proof="xdf",scale=dict(k=.375,b=-35.625,unit="°",dec=2),no="",std=std,
            note="Адрес, размер и шкала из точного community-описания LG23; длины и монотонность осей проверены по этому BIN. Только просмотр; поведение мотора не проверено."))
    name="Minimum Injection Time"
    t,tp,tb=lookup(full,name),lookup(partial,name),lookup(base,name)
    addr=at(t); assert addr==C+at(tp)==0x41A80
    assert tb.get("storagetype")=="uint16" and tb.get("endian")=="big" and tb.get("sizex")=="1"
    assert tb.find("scaling").get("expression")=="x/250"
    assert int.from_bytes(rom[addr:addr+2],"big")==250
    maps.append(dict(id=addr,addr=addr,rows=1,cols=1,bits=16,axes=[dict(var="-",raw=[0])],
        title="Наименьшее время впрыска (c_ti_min)",group="Топливо",main=True,proof="xdf",
        scale=dict(k=.004,b=0,unit="мс",dec=3),no="",std="c_ti_min",be=True,const=True,
        note="Точный адрес и масштаб community-описания LG23; исходное RAW 250. Только просмотр."))
    regions=sorted((m["addr"],m["addr"]+m["rows"]*m["cols"]*m["bits"]//8) for m in maps)
    assert all(b<=c for (a,b),(c,d) in zip(regions,regions[1:]))
    return [dict(id="ms45_4570lg23_ref",title="Siemens MS45.1, 4570LG23S (справочно)",
        engine="M56, 325i (по имени архивного файла)",code="4570LG23S0OI6M",size=len(rom),base=0,start=C,end=C+0x1D000,
        sums=[dict(a=C+0x200,b=C+0x1D000,at=C+0x100,hi=True,kind="q",parts=[])],
        sign=[dict(at=C+0x13,hex=rom[C+0x13:C+0x21].hex())],same=[],shape=[dict(at=a,hex=h) for a,h in sorted(shape.items())],
        program=dict(sha=SHA,parts=[[0,len(rom)]]),ref="Точный внешний архивный образ 1 МиБ; происхождение OEM не подтверждено",
        refCode=False,referenceOnly=True,dir=0,desc=0,proto=dict(kind="file",name="Siemens MS45.1"),cells={},maps=maps,
        caution="PARTIAL_CHECKSUM_EVIDENCE: проверен только CRC-32/MPEG-2 калибровки (0x40200–0x5CFFF). MO3 и RSA не квалифицированы; внутренняя программа MPC не получена. Точный справочный образ, без редактирования, транспорта и стенда.")]

if __name__=="__main__":
    assert len(sys.argv) in (3,4), "usage: gen_ms45_lg23.py EXACT_ROM PINNED_RR_XML [OUTPUT]"
    result=make(sys.argv[1],sys.argv[2])
    out=Path(sys.argv[3]) if len(sys.argv)==4 else D/"ms45_lg23_reference.json"
    out.write_text(json.dumps(result,ensure_ascii=False,separators=(",",":"))+"\n")
    print("3 entries, exact 1 MiB, one qualified calibration CRC, immutable reference")
