"""Offline regression. Arguments: firmware/archive, reference 5705.bin, 705 definitions.xml, old catalog, output.csv."""
import copy, csv, hashlib, json, subprocess, sys, tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

DATA = Path(__file__).resolve().parents[1]/'data'
sys.path.insert(0, str(DATA))
import gen_m13_6c as g

def sha(d):
    return hashlib.sha256(d).hexdigest()

def run(archive, refbin, definitions, old_json, report):
    ref = refbin.read_bytes()
    assert sha(ref) == 'f34e8efc2b5308cae1c39cfe157e526d641d728fdacfdcc0a14a5f6b3672330f'
    assert sha(definitions.read_bytes()) == '2e53829a634404318926192cc3f788aae96af1aebc41756050f690a8bc310170'
    assert ref[0x1f02:0x1f0c][::-1] == b'0261200173' and ref[0x1f0c:0x1f16][::-1] == b'1267355705'
    assert (sum(ref[:0x1f00])+sum(ref[0x2000:])+0xb51f)%65536 == int.from_bytes(ref[0x1f00:0x1f02],'big')
    roms = {r.findtext('romid/xmlid'): r for r in ET.parse(definitions).getroot().findall('rom')}
    rom = roms['M1.3 173 (705)']
    base = {t.get('name'):t for t in roms[rom.get('base')].findall('table')}
    records_file = DATA/'m13_6c_manifest.json'
    records = json.loads(records_file.read_text(encoding='utf8'))
    old = json.loads(old_json.read_text(encoding='utf8'))
    new_file = DATA/'m13_6c_profiles.json'
    new = json.loads(new_file.read_text(encoding='utf8'))
    with tempfile.TemporaryDirectory() as td:
        rebuilt = Path(td)/'test.json'
        subprocess.run([sys.executable, str(DATA/'gen_m13_6c.py'), str(archive), str(records_file), str(rebuilt)],check=True)
        assert new_file.read_bytes() == rebuilt.read_bytes()
    print('PASS 9 pinned inputs, catalog rebuilt byte for byte')
    assert len(new)==len(old)==7
    check=copy.deepcopy(new)
    changes=[]
    for p,q in zip(old,check):
        assert p['referenceOnly'] and q['referenceOnly'] and len(p['maps'])==len(q['maps'])
        for x,y in zip(p['maps'],q['maps']):
            if x==y:
                continue
            assert y['title'].startswith('Предп. ') and y['title'].endswith(x['title'])
            assert y['note'].startswith('Гипотеза') and y['scale'] is None and y['proof']=='none'
            changes.append([q['id'], f"{y['addr']:04X}",y['rows'],y['cols'],y['title'].split(' · ')[0]])
            for k in ('title','note'):
                y[k]=x[k]
    assert old==check and len(changes)==29
    print('PASS only 29 title/note pairs changed in',sum(len(p['maps']) for p in new),'tables, 7 reference-only profiles')
    full=next(p for p in new if p['id']=='m13_6c_173_6203')
    maps={m['addr']:m for m in full['maps']}
    assert len(maps)==214
    match=set()
    for t in rom.findall('table'):
        children=t.findall('table')
        if not children:
            continue
        spec=base[t.get('name')]
        addr=int(t.get('storageaddress'),0)
        m=maps[addr]
        nx,ny=int(spec.get('sizex')),int(spec.get('sizey','1'))
        assert spec.get('storagetype')=='uint8'
        assert (m['rows'],m['cols'])==((ny,nx) if ny>1 else (nx,1))
        assert [int(z.get('storageaddress'),0) for z in children]==[u['at'] for u in m['axes'][::-1]]
        assert m['title'].startswith('Предп. ') and addr not in match
        match.add(addr)
    assert len(match)==23 and match==set(g._HINTS_6203)
    print('PASS 23 XML tables matched by data address, shape, width, axis order and addresses')
    for rec in records:
        img=(archive/rec['path']).read_bytes()
        p=g.parse(img,rec)
        marked=[m for m in p['maps'] if m['title'].startswith('Предп. ')]
        assert len(marked)==(23 if rec['sw']=='1267356203' else 1)
        if len(marked)==23:
            assert img[rec['dir']:p['end']]==ref[rec['dir']:p['end']]
            print('PASS 5705 vs 6203 directory and tables identical, bytes:',p['end']-rec['dir'])
        ect=next(m for m in marked if m['addr']==g.word(img,rec['dir']+2)+14)
        start=ect['addr']-14
        assert img[start:start+26]==ref[0x4c06:0x4c20] and img.count(img[start:start+26])==1
        assert ect['axes'][0]['no']=='04' and (ect['rows'],ect['cols'])==(12,1)
        for offset in (start,start+5,start+23,rec['dir']+2):
            suspect=bytearray(img)
            suspect[offset]^=1
            clean=copy.deepcopy(next(b for b in old if b['id']==p['id'])['maps'])
            g.reference_hints(suspect,rec,clean)
            assert all(not m['title'].startswith('Предп.') for m in clean)
    assert not any(m['axes'][0]['at']-2 in {0x587d,0x5947,0x60f0,0x61e8} for m in maps.values())
    print('PASS unique ECT structure in 9/9 images; 36 altered in-memory cases unlabelled; 4 previously excluded headers still excluded')
    with report.open('w',encoding='utf-8-sig',newline='') as stream:
        w=csv.writer(stream,delimiter=';')
        w.writerow(['Профиль','Адрес HEX','Строк','Столбцов','Подсказка без подтверждения функции'])
        w.writerows(changes)
    print('PASS')
if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Assertions must be enabled')
    run(*map(Path,sys.argv[1:]))
