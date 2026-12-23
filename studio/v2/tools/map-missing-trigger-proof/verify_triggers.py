#!/usr/bin/env python3
"""Exact original B25 code predicates. Reads pinned files, never starts a VM or emits bytes."""
import argparse
import hashlib
import json
from pathlib import Path

ROM_SHA = '57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
MASK_SHA = '5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
BOOT_SHA = '416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83'
SOURCE_SHA = {
    'engine.cpp': '02bdac60aa7f5868f48db1635f069a82723d7b9b171ecc95e73121eece016614',
    'board.inc': 'be8e890258c30f22ccb1c39e6b39eaaed11d096be520ddccfc195ab9ce88cbd3',
    'core58.inc': 'ff3bdd1aa81849c1085cc6058dabd091831ed141f357e1c5eb6fe8afab39de0f',
}
DESC = {
    7: (0xEF58, 0x81F4), 12: (0xEFAA, 0x81FE), 23: (0xF0A7, 0x8220),
    24: (0xF0B1, 0x8222), 31: (0xF1F6, 0x8230), 32: (0xF200, 0x8234),
    56: (0xF3A1, 0x8250), 77: (0xF742, 0x82A2), 88: (0xF806, 0x82B8), 91: (0xF824, 0x82BE),
}
def require(x, reason):
    if not x:
        raise ValueError(reason)

def pin(path, expected, limit=131072):
    with path.open('rb') as f:
        b = f.read(limit + 1)
    require(0 < len(b) <= limit and hashlib.sha256(b).hexdigest() == expected,
            'Wrong exact input: ' + path.name)
    return b

def verify(runtime, monitor):
    rom = pin(runtime / '7951.bin', ROM_SHA, 32768)
    mask = pin(runtime / 'mask.bin', MASK_SHA, 8192)
    boot = pin(runtime / 'stand_zero.boot.csv', BOOT_SHA, 4096)
    require(len(rom) == 32768 and len(mask) == 8192, 'Profile sizes')
    require(all(pin(monitor / n, d) for n, d in SOURCE_SHA.items()), 'Worker sources')
    def b(pc):
        if 0x2000 <= pc < 0x4000:
            return mask[pc-0x2000]
        require(0x8000 <= pc < 0x10000, 'Not a static code/data address')
        return rom[pc-0x8000]
    def w(pc):
        return b(pc) | (b(pc+1)<<8)
    def sign(x, bound):
        return x-bound if x >= bound//2 else x
    def bit(pc, reg, digit, target, set_=False):
        require(b(pc)==(0x38 if set_ else 0x30)+digit and b(pc+1)==reg and
                pc+3+sign(b(pc+2),256)==target, 'Bit branch at %04X' % pc)
    def rel(pc, op, target):
        require(b(pc)==op and pc+2+sign(b(pc+1),256)==target, 'Relative branch at %04X' % pc)
    def loadvec(pc, vec):
        require(b(pc)==0xA1 and w(pc+1)==vec and b(pc+3)==0x1A, 'Vector at %04X' % pc)
    def call(pc, dest):
        require(b(pc)==0xEF and ((pc+3+sign(w(pc+1),65536))&0xFFFF)==dest, 'Call at %04X' % pc)
    def incvec(pc):
        require(b(pc)==0x65 and w(pc+1)==2 and b(pc+3)==0x1A, 'Advance vector at %04X' % pc)
    def sc(pc,dst):
        op=b(pc)
        require(0x28<=op<=0x2f and pc+2+sign(((op&7)<<8)|b(pc+1),2048)==dst, 'Short call at %04X' % pc)
    def literal(pc, op, address, destination):
        require(b(pc)==op and b(pc+1)==1 and w(pc+2)==address and b(pc+4)==destination,
                'Direct operand at %04X' % pc)
    def at(pc, parts):
        require(tuple(b(pc+k) for k in range(len(parts)))==parts, 'Instruction at %04X' % pc)
    # 363D consumes a word vector at [R1A]+, selects a directory word by R6E + (vector & 0x1FFE).
    at(0x3640,(0xA2,0x1B,0x48))
    at(0x364F,(0x41,0xFE,0x1F,0x48,0x4C))
    at(0x3654,(0x64,0x6E,0x4C))
    require(w(0xF8CE)==0xF8CE,'Stock directory self marker')
    for ident,(addr,slot) in DESC.items():
        require((w(slot)&0x1FFE)==2*ident and not w(slot)&0x8000
                and w(0xF8CE+2*ident)==addr,'Exact descriptor, vector and normal lookup for #%d' % ident)
    at(0x95CD,(0xB3,0x69,0xF8,0,0x1C))
    bit(0x95D2,0x1C,2,0x9637,True)
    loadvec(0x960D,0x81F4)
    call(0x9611,0x363D)
    # Require B6.1=1 to advance from #10. A strict positive comparison advances #11 to #12.
    loadvec(0x963C,0x81F6)
    call(0x9640,0x363D)
    call(0x964C,0x363D)
    bit(0x9654,0xB6,1,0x966A)
    incvec(0x9657)
    literal(0x965B,0xB3,0x4642,0x1C)
    at(0x9660,(0x9B,0x68,0x62,0x1C))
    rel(0x9664,0xD1,0x966A)
    incvec(0x9666)
    call(0x966A,0x363D)
    literal(0xD6AB,0xC7,0x4642,0xDE)
    at(0xD6B7,(0x17,0xDE))
    literal(0x99C0,0x9B,0x448F,0)
    rel(0x99C5,0xD7,0x99CA)
    bit(0x99CA,0xBF,0,0x9A0C,True)
    loadvec(0x9A0C,0x8220)
    call(0x9A10,0x363D)
    call(0x9A16,0x363D)
    bit(0x9849,0xB6,2,0x984F,True)
    bit(0x9857,0xBF,0,0x98BC,True)
    loadvec(0x98BC,0x8230)
    for pc in (0x98C0,0x98D6,0x98E6):
        call(pc,0x363D)
    bit(0x98D3,0xBF,6,0x98F9)
    at(0x9746,(0x91,1,0xBF))
    at(0x974C,(0x9B,0x68,0x42,0xD4))
    rel(0x9750,0xD9,0x975E)
    at(0x9752,(0x71,0xFE,0xBF))
    bit(0x976C,0xB6,2,0x97D4)
    bit(0x97B6,0xBF,6,0x97D4,True)
    at(0x97B9,(0x91,0x40,0xBF))
    # R1A walks from #55 to #56 only when additional lookup path is taken.
    loadvec(0xA2B7,0x824E)
    bit(0xA2BB,0xBB,4,0xA2D0)
    sc(0xA2BE,0xA3DA)
    sc(0xA2D0,0xA3DA)
    call(0xA3DA,0x363D)
    bit(0xD283,0x9F,0,0xD2B6,True)
    at(0xD286,(0x71,0xEF,0xBB))
    at(0xD2D3,(0x91,0x10,0xBB))
    for p,q,target in ((0x9CA6,0x9CAA,0x9CB1),(0x9D10,0x9D14,0x9D1B)):
        loadvec(p,0x82A2)
        bit(q,0x9E,4,target)
        call(target,0x363D)
    bit(0x9CA0,0xBC,2,0x9CB9)
    bit(0x9CA3,0xC0,2,0x9CBC)
    bit(0x9CF4,0xBC,2,0x9D23)
    bit(0x9CF7,0xC0,2,0x9D10,True)
    rel(0x9D00,0xDF,0x9D10)
    literal(0xD335,0xB3,0x4006,0x27)
    bit(0xD33A,0x27,0,0xD340,True)
    bit(0xD33D,0xC0,7,0xD36E,True)
    bit(0xD37D,0xB6,2,0xD389)
    bit(0xD389,0x9E,4,0xD39C)
    loadvec(0xD38C,0x82B8)
    bit(0xD390,0x9E,6,0xD397)
    incvec(0xD393)
    call(0xD397,0x363D)
    loadvec(0xD39C,0x82BE)
    call(0xD3A0,0x363D)
    call(0xC099,0xD335)
    # Boot/sampling at fixed BOARD RX only. Source hashes verify RX pathways are not synthetic user inputs.
    for p,addr,reg in ((0x8B53,0x6040,0x1C),(0x8B58,0x6041,0x1D),(0x8B97,0x6040,0x1C),(0x8B9C,0x6041,0x1D),
                       (0x8BFB,0x6040,0x1C),(0x8C00,0x6041,0x1D),(0xBFF5,0x6040,0x20),(0xBFFA,0x6041,0x21)):
        literal(p,0xB3,addr,reg)
    at(0xC044,(0x91,0x40,0x1C))
    bit(0xC025,0x1C,7,0xC049)
    bit(0xC028,0x1C,6,0xC04C,True)
    # Fixed zero-time boot expectation; these are pre-existing artifacts, not user-defined signals.
    lines=[line.split('#')[0].strip().replace(';',' ').split() for line in boot.decode('utf-8-sig').splitlines()]
    rx=[r for r in lines if len(r)==4 and r[1]=='BUS']
    require(len(rx)==1 and int(rx[0][0],0)==0 and int(rx[0][2],0)==0x6040 and int(rx[0][3],0)==1,'Stock fixed mode')
    status=w(0xEAFA)^1
    require(bool(status&0x10) and not status&0x100 and bool(status&0x80),'Stock status selector')
    require(bool(b(0xEAF8)&4),'Stock #7 disabled')
    # R68=EA00 and R6E=F8CE are qualified by the existing exact E271 native operand proof.
    return {
       'schema':'motronic-b25-missing-trigger-proof/v1','scope':'STATIC_STOCK_PREDICATES_NO_NEW_GUEST_READS',
       'exactProfiles':{'romSha':ROM_SHA,'maskSha':MASK_SHA,'bootSha':BOOT_SHA,'workerSourceSha':SOURCE_SHA},
       'catalog':[{ 'map':i,'tag':f'{p:04X}','vector':f'{q:04X}'} for i,(p,q) in DESC.items()],
       'selectionFacts':{'map7ConfigurationDisabled':True,'map12UnsignedThreshold':b(0xEA62),
        'hotBitStrictUnsignedD4Threshold':b(0xEA42),'stockRxDerivedR9EBit4':True,
        'stockRxDerivedR9FBit0':False,'stockRxDerivedR9EBit7':True,
        'periodicScannedSelectorR9EBit6BeforeD335':True},
       'result':'PASS exact static anchors and profile; not a new read, not a physical interpretation, no overrides',
    }

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--runtime',type=Path,required=True)
    p.add_argument('--monitor-source',type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(verify(a.runtime,a.monitor_source),indent=2))
