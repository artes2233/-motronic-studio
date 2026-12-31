"""Adds the V12 programs of Motronic 1.7 and 1.7.1 to docs/blocks/maps_m17.json from the published descriptions of GT-Drones/ECUuntoucher (MIT).
usage: gen17.py <folder xdf of ECUuntoucher> [<read of 0261200352>]
The other layouts of the file were coded earlier and are left alone. With a read every axis header is compared with it, the list of maps and the fingerprint of the program are taken from it."""
import gzip, hashlib, json, pathlib, re, sys, xml.etree.ElementTree as E
OUT = pathlib.Path(__file__).resolve().parents[3]/'docs/blocks/maps_m17.json'
CELL = {0x3B: 'Engine speed', 0x40: 'Load', 0x38: 'Coolant temperature', 0x37: 'Intake air temperature', 0x36: 'Battery voltage', 0x04: 'Sensor reading'}
# Two names of the source are not taken over: the "intake air trim" has the engine temperature on its axis, and which of the idle speeds is for what is not known.
def title(t, n, axes):
    if t == 'Fuel - Intake Air Temperature Trim': return f"Map {n:03d}: " + ' x '.join(a[3].lower() for a in axes)
    t = re.sub(r'^Idle Speed (\d)$', r'Idle Speed Target - Variant \1', t); t = {'Fuel - Idle 2': 'Fuel - Idle - Variant 2'}.get(t, t)
    return re.sub(r'^(Ignition - Part Load - Low Load) (\d)$', r'\1 - Variant \2', t)
def layout(ident, program, start, read, xdf):
    r = E.fromstring(gzip.open(xdf/f'M1.7_{program}.xdf.gz').read()); items = []; hexint = lambda v: int(v, 16)
    for n, t in enumerate(r.findall('XDFCONSTANT') + r.findall('XDFTABLE')):
        const = t.tag == 'XDFCONSTANT'; z = t if const else t.find("XDFAXIS[@id='z']"); e = z.find('EMBEDDEDDATA').attrib; name, unit, eq = t.findtext('title'), z.findtext('units'), z.find('MATH').get('equation'); axes = []
        for q in ('y', 'x'):
            a = None if const else t.find(f"XDFAXIS[@id='{q}']")
            if a is None or a.find('BOSCHAXIS') is None: continue
            b = a.find('BOSCHAXIS').attrib; cell = hexint(b['input']); axes.append([hexint(b['address']), cell, int(b['count']), CELL.get(cell, 'Input 0x%02X' % cell)])
        at, rows, cols = hexint(e['mmedaddress']), int(e['mmedrowcount']), int(e['mmedcolcount'])
        m = re.fullmatch(r'(\d+)/x|x(?:\*([\d.]+))?(?:([-+][\d.]+))?', eq); assert m, eq
        items.append(dict(t=title(name, n, axes), at=at, rows=rows, cols=cols, s=int(m[1]) if m[1] else [float(m[2] or 1) if m[2] else 1, float(m[3] or 0) if m[3] else 0], u=unit, ax=axes))
    items.sort(key=lambda x: x['at']); end = max(x['at'] + x['rows']*x['cols'] for x in items)
    L = dict(id=ident, programs=[program], size=0x8000, start=start, end=end, label=0x1E00)
    if read:
        for x in items:
            for a in x['ax']: assert (read[a[0] - 2], read[a[0] - 1]) == (a[1], a[2]), (x['t'], a)
        heads = [min(a[0] for a in x['ax']) - 2 for x in items if x['ax']]; at = read.index(heads[0].to_bytes(2, 'big') + heads[1].to_bytes(2, 'big')); n = at
        while heads[0] <= (read[n] << 8 | read[n + 1]) < end: n += 2
        assert {read[i] << 8 | read[i + 1] for i in range(at, n, 2)} >= set(heads)
        assert (0xB51F + sum(read[:0x1E00]) + sum(read[0x2000:])) & 0xFFFF == read[0x1E00] << 8 | read[0x1E01]
        parts = [[0, 0x1E00], [0x2000, start], [end, 0x8000]]; L |= dict(dir=[at, read[at:n].hex()], program=dict(sha=[hashlib.sha256(b''.join(read[a:b] for a, b in parts)).hexdigest()], parts=parts))
    else: # no read at hand: told by the axes of its four biggest maps, and every other axis is checked when a file is opened
        big = sorted((x for x in items if len(x['ax']) == 2), key=lambda x: -x['rows']*x['cols'])[:4]; L |= dict(sign=[[a[0] - 2, '%02x%02x' % (a[1], a[2])] for x in big for a in x['ax']], unread=1)
    return L | dict(items=items)
if __name__ == '__main__':
    xdf, read = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]).read_bytes() if len(sys.argv) > 2 else None
    J = json.load(open(OUT, encoding='utf-8')); new = [layout('m17_352', '0261200352_1267356566', 0x4296, read, xdf), layout('m171_069', '0261203069_1267357954', 0x42C7, None, xdf)]
    J['layouts'] = [L for L in J['layouts'] if L['id'] not in {n['id'] for n in new}] + new
    p = next(L for L in J['layouts'] if L['id'] == 'm17_660')['programs']; '0261203661_1267358788' in p or p.append('0261203661_1267358788') # the same program and places, other settings
    OUT.write_text(json.dumps(J, ensure_ascii=False, separators=(',', ':')) + ('\n' if OUT.read_text(encoding='utf-8').endswith('\n') else ''), encoding='utf-8')
