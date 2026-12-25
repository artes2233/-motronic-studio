#!/usr/bin/env python3
"""Make zerocal.json: Zero Cal as patches, taken from the owner's pairs "factory image, image with Zero Cal".
Needs the owner's archives unpacked side by side (not in this repository): build_zerocal.py <folder>.
One place is corrected here. In the 18750 and 31250 images of 413 and M3 the telemetry list starts at an odd address (BEB3, BEC3).
The 80C196 reads words from even addresses only, so the ECU answers command 06 with constant rubbish. The list is moved up by one byte."""
import glob, json, os, pathlib, re, sys
B = sys.argv[1].rstrip('/') + '/'
here = pathlib.Path(__file__).parent; root = here.parents[2]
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
        n=os.path.basename(f);k,b=re.match(r'(.*)_ZERO_CAL_R4_(\d+)\.bin',n).groups();s=rd(R+'заводские/'+k+'.bin');z=rd(f)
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
json.dump(out, open(here/'zerocal.json', 'w'), separators=(',', ':')); print(len(out), 'patches')
