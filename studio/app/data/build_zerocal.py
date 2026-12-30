#!/usr/bin/env python3
"""Make zerocal.json: Full Online as patches, taken from the owner's pairs "factory image, image with Full Online".
Needs the owner's archives unpacked side by side (not in this repository): build_zerocal.py <folder>. Without a folder only R5 is made anew from the R4 in zerocal.json.
R5 of 405, 403 and 400 is R4 with another list of cells in the frame AA 55; the code of the patch is the same to the byte. See r5().
R6 has a frame of its own, 23 bytes with a place that goes round the slow cells, and answers a write by what then stands in the memory. See r6().
R7 is R6 with the measured air in the frame and six more slow pairs. R3 to R6 send 44CC as air: that is the air the program works out from the throttle and
wants for the case that the air meter fails (C356, E0B6), up to twice the measured one at idle. The measured one is 8C.
One place is corrected here. In the 18750 and 31250 images of 413 and M3 the telemetry list starts at an odd address (BEB3, BEC3).
The 80C196 reads words from even addresses only, so the ECU answers command 06 with constant rubbish. The list is moved up by one byte."""
import glob, json, os, pathlib, re, sys
here = pathlib.Path(__file__).parent; root = here.parents[2]; sys.path.insert(0, str(here))
import live41

LIST4 = '7244 7344 7c45 7d45 cc44 cd44 d844 d944 0248 d200 cb00 d400 d000 d500 c800 d900 ea44 eb44 0640 c200 0148 5b46 4046'
# spark AE where C8 stood (always 70), the flags that choose the maps B6 and B7 for D9 and C2, the quick correction by the oxygen sensor 44DE for the second air reading
LIST5 = '7244 7344 de44 df44 cc44 cd44 d844 d944 0248 d200 cb00 d400 d000 d500 ae00 b600 ea44 eb44 0640 b700 0148 5b46 4046'
def r5(k):
    """R4 with the 23 cells of the frame named anew and the version mark R5. Only addresses in a list are changed, and the ECU only reads by them."""
    old, new = (x.replace(' ', '') for x in (LIST4, LIST5)); p = []
    for a, o, n in k['patch']:
        if a == 0x7EE2: assert n == old; n = new
        if a == 0x7F9D: z = bytes.fromhex(n); assert z[6:7] == b'4'; n = (z[:6] + b'5' + z[7:]).hex()
        p.append([a, o, n])
    assert sum(x != y for x, y in zip(p, k['patch'])) == 2
    return dict(k, rev='R5', mark=k['mark'][:-1] + '5', patch=p)
MAIN6 = (0x4472, 0x4473, 0x44CC, 0x44CD, 0x44D8, 0x44D9, 0x4802, 0xD2, 0xCB, 0xAE, 0xB6, 0xB7, 0x44DE, 0x44DF, 0x4640, 0xC5, 0x4801)
# two cells at a time, this one and the next: temperatures, supply, valve, the rest of the correction by the oxygen sensor, the flags and values that tell which maps work
PAGES6 = (0xD4, 0xD0, 0x465A, 0x44EA, 0xBB, 0x4114, 0xBF, 0x9E, 0xA7, 0xAB, 0x4006, 0x448F, 0x4498, 0x449A, 0x4642, 0xC9, 0xCF, 0xD3)
# 4116, 4118 what the ECU has learnt to add to every injection; 46CF the phase of the tank vent (bit 1: venting, the ECU learns only in between), 46D1 how far its valve is open;
# 410E the whole correction at idle, 410A the learnt air of the idle valve
MAIN7 = tuple({0x44CC: 0x8C, 0x44CD: 0x8D}.get(c, c) for c in MAIN6)
PAGES7 = PAGES6 + (0x4116, 0x4118, 0x46CF, 0x46D1, 0x410E, 0x410A)
def r6(k, MAIN6=MAIN6, PAGES6=PAGES6, rev='6'):
    """R4 whose frame is put together by new code in the free place FF10-FF9C, the same in all three programs. Calls and jumps are the 80C196's own; the page counter is 4815, a cell no program touches.
    TELE replaces the start of the frame builder FC9B, ACK the end of the write command FC3C."""
    code, at = bytearray(), {}; BASE = 0xFEE2; w = lambda v: (v & 255, v >> 8 & 255); pc = lambda: BASE + len(code)
    def b(*x): code.extend(x)
    def go(op, to): b(op, *w(to - pc() - 3 & 0xFFFF))
    for c in MAIN6: b(*w(c))
    at['pages'] = pc()
    for c in PAGES6: b(*w(c))
    OUT, HEAD, TAIL, READ, PAGE = 0xFCED, 0xFCE6, 0xFCB9, 0xFC66, 0x4815
    at['tele'] = pc()
    go(0xEF, HEAD); b(0xB1, 0x55, 0x1C); go(0xEF, OUT); b(0x11, 0x1E, 0xB1, len(MAIN6), 0x1D, 0xA1, *w(BASE), 0x20)
    loop = pc(); b(0xA2, 0x21, 0x22, 0xB2, 0x22, 0x1C); go(0xEF, OUT); b(0xE0, 0x1D, loop - pc() - 3 & 255)
    b(0xB3, 0x01, *w(PAGE), 0x1C, 0x17, 0x1C, 0x99, len(PAGES6), 0x1C, 0xD3, 2, 0x11, 0x1C, 0xC7, 0x01, *w(PAGE), 0x1C) # next page, from the last to the first
    b(0xAC, 0x1C, 0x20, 0x64, 0x20, 0x20, 0xA3, 0x21, *w(at['pages']), 0x22); go(0xEF, OUT) # its number, then its two cells
    b(0xB2, 0x23, 0x1C); go(0xEF, OUT); b(0xB2, 0x22, 0x1C); go(0xEF, OUT); go(0xE7, TAIL)
    at['ack'] = pc()
    b(0xA3, 0x01, 0x22, 0x48, 0x20, 0xB1, 1, 0x22, 0xB3, 0x01, 0x21, 0x48, 0x1C, 0x99, 0x42, 0x1C, 0xD7, 5, 0xB3, 0x01, 0x24, 0x48, 0x22); go(0xE7, READ) # W is one byte, B says how many
    assert pc() <= 0xFF9D, hex(pc())
    z = {}
    for a, o, n in k['patch']:
        for i in range(len(o)//2): z[a+i] = (int(o[2*i:2*i+2], 16), int(n[2*i:2*i+2], 16))
    def put(a, old, new):
        for i, v in enumerate(new):
            was = z.get(a-0x8000+i); assert (was[1] if was else 0xFF) == old[i] if old else True, hex(a+i); z[a-0x8000+i] = (was[0] if was else 0xFF, v)
    put(BASE, None, code)
    d = at['tele'] - 0xFC9E & 0xFFFF; put(0xFC9B, bytes.fromhex('ef4800'), (0xE7, d & 255, d >> 8))
    d = at['ack'] - 0xFC3E; assert 0 <= d <= 1023; put(0xFC3C, bytes.fromhex('2025'), (0x20 | d >> 8, d & 255))
    assert z[0x7F9D+6][1] == ord('4'); z[0x7F9D+6] = (0xFF, ord(rev))
    r = []
    for a in sorted(z):
        if r and a == r[-1][0] + len(r[-1][1])//2: r[-1][1] += '%02x' % z[a][0]; r[-1][2] += '%02x' % z[a][1]
        else: r.append([a, '%02x' % z[a][0], '%02x' % z[a][1]])
    return dict(k, rev='R'+rev, mark=k['mark'][:-1] + rev, patch=r)
def save(out):
    out = [k for k in out if k['rev'] not in ('R5', 'R6', 'R7') and k['block'] not in live41.PROG]; new = []
    for k in out: new += [r6(k, MAIN7, PAGES7, '7'), r6(k), r5(k), k] if k['rev'] == 'R4' else [k]
    new += [live41.kit(id) for id in live41.PROG] # MS41 and MS41.3: our own addition, made without any image
    json.dump(new, open(here/'zerocal.json', 'w'), separators=(',', ':')); print(len(new), 'patches')
if len(sys.argv) < 2: save(json.load(open(here/'zerocal.json'))); sys.exit()

B = sys.argv[1].rstrip('/') + '/'
R = B+'r4/zero-cal-r4/'
rd=lambda p:open(p,'rb').read()
def runs(s,z,skip):
    r=[]
    for i in range(len(s)):
        if s[i]!=z[i] and not any(a<=i<b for a,b in skip):
            if r and i-r[-1][1]<=4: r[-1][1]=i
            else: r.append([i,i])
    return [[a,s[a:b+1].hex(),z[a:b+1].hex()] for a,b in r]
O=[]
def add(block,rev,baud,mark,p,src,ram):
    for o in O:
        if (o['block'],o['baud'],o['patch'])==(block,baud,p): o['src'].append(src);return
    O.append(dict(block=block,rev=rev,baud=baud,mark=mark,patch=p,src=[src]))
for d,_ in(('405',0),('400',0),('403',0)):
    for f in sorted(glob.glob(R+d+'/*.bin')):
        n=os.path.basename(f);k,b=re.match(r'(.*)_FULL_ONLINE_R4_(\d+)\.bin',n).groups();s=rd(R+'заводские/'+k+'.bin');z=rd(f)
        mark=z[0x7F9D:0x7FA4].decode();blk={'ZCAL-R4':'7951','Z403-R4':'403','Z400-R4':'400'}[mark]
        add(blk,'R4',int(b),mark,runs(s,z,[]),k,0)
def pair(block,rev,src,pat,skip=()):
    s=rd(glob.glob(B+src)[0])
    for f in sorted(glob.glob(B+pat)):
        b=int(re.search(r'_(\d+)\.bin$',f)[1]);z=rd(f);m=re.search(rb'ZCAL4\w\w\w?-\w\w?',z);add(block,rev,b,m.group().decode(),runs(s,z,skip),os.path.basename(f),0)
SP='speeds/*/'
pair('413','R1','413/*/vm/img/U.bin',SP+'413/*.bin')
pair('413m3','M1','413m3/*/vm/img/A.bin',SP+'413_M3*/*.bin')
pair('413m3','M1','413m3/*/vm/img/A.bin','new/506/*/M3_506*/*.bin',[(0xD002,0xE7C0)])
pair('404','R1','404/*/404_MT*.bin',SP+'404_M60B40_MT/*.bin')
pair('404ews','R1','404ews/*/404_сер*.bin',SP+'404_M60B30_AT_EWS/*.bin')
for k in sorted(os.listdir(glob.glob(B+'new/484/*')[0])):
    if k.startswith('M60'): pair('484','R1',f'new/484/*/{k}/*исх*.bin',f'new/484/*/{k}/*ZERO*.bin')
for v in '01': pair('ms40_'+v,'FAST',f'ms40/*/firmware/MS40.{v}_source.bin',f'ms40/*/firmware/MS40.{v}_FAST*.bin')

SIG = bytes.fromhex('cc14cd14d5008a008b00') # first words of the telemetry list
def even_list(o, d):
    """d: factory image. Returns the patch with the list on an even address and the code checksum corrected."""
    z = bytearray(d)
    for a, _, n in o['patch']: z[a:a+len(n)//2] = bytes.fromhex(n)
    t = z.find(SIG)
    if t < 0 or t % 2 == 0: return o['patch']
    ref = [i for i in range(0x2000, 0xFFFF) if z[i] == 0xA1 and z[i+1] | z[i+2] << 8 == t]; assert len(ref) == 1 and z[t+48:t+52] == b'\xff'*4
    z[t+1:t+49] = z[t:t+48]; z[t] = 0xFF; z[ref[0]+1] += 1
    assert sum(d[0x4000:0xD002]) & 0xFFFF == d[0xFFFC] | d[0xFFFD] << 8
    c = sum(z[0x4000:0xD002]) & 0xFFFF; z[0xFFFC], z[0xFFFD] = c & 255, c >> 8
    print('telemetry list moved to an even address:', o['block'], o['baud'], hex(t+1)); return runs(d, z, [])
blocks = {b['id']: b for b in json.load(open(here/'blocks.json'))}; out = []
for o in O:
    if o['block'] == '413m3' and '506' in o['src'][0]: continue # the same program as in the aza file
    b = blocks[o['block']]; sums = {s['at']+k for s in b['sums'] for k in (0, 1)}
    if o['block'] in ('413', '413m3'): o['patch'] = even_list(o, (root/'firmware/blocks'/(o['block']+'.bin')).read_bytes())
    keep = []
    for a, old, new in o['patch']:
        n = len(old)//2
        if all(a+i in sums for i in range(n) if old[2*i:2*i+2] != new[2*i:2*i+2]): continue
        assert a+n <= b['start'] or a >= b['end'], (o['block'], hex(a)); keep.append([a, old, new])
    out.append(dict(block=o['block'], rev=o['rev'], baud=o['baud'], mark=o['mark'], patch=keep))
save(out)
