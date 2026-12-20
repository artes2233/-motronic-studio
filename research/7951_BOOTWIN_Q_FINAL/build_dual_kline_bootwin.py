#!/usr/bin/env python3
"""
Build 7951_B25_DUAL_KLINE_BOOTWIN.bin:
- Base: 7951_B25_DUAL_STOCK_DIAG.bin (100% stock 7951.bin calibrations, PURE_RAM, LOCKED 0x5000..0x5ECD)
- ZERO race with factory KW71!
- RAM flags (0 refs in mask/7951/patch):
    0x4814 = MODE (0 = BOOT_WINDOW ~1.5s, 1 = Online 951, 2 = Factory KW71)
    0x4815 = reserved (0)
    0x4816 = BOOT_TIMER (150 loops @ ~100 Hz ≈ 1.5 s)
- During BOOT_WINDOW (first ~1.5s):
    diag_gate skips 2F9A/219A so UART belongs 100% to trigger!
    On 0xA5 byte received -> MODE_1 (0x4814=1, 0x480B=1, 0x4804=1, SBUF=0xAA -> LJMP 0xFA8A)
- After timeout (~1.5s silence):
    sets 0x4814 = 2 permanently until next ignition cycle (pure factory KW71, zero RI polling!)
- Keeps 0x7DC6..0x7DD5 = 16B 0xFF for mask.bin boot scan!
- BAUD_RATE lo byte file offset = 0x69E2 (0x0C = 14400 emulator; 0x4D = 2400 physical ECU per RM_K7951.md)
"""
import hashlib

IN_PATH = "artifacts/file_generation/ttl=63d/output/7951_B25_DUAL_STOCK_DIAG.bin"
STOCK_PATH = "artifacts/file_generation/ttl=63d/intermediate/vecu405/7951.bin"
OUT_PATH = "artifacts/file_generation/ttl=63d/output/7951_B25_DUAL_KLINE_BOOTWIN.bin"

rom = bytearray(open(IN_PATH, "rb").read())
stock = open(STOCK_PATH, "rb").read()
assert len(rom) == 32768

def ljmp(src_cpu, dst_cpu):
    off = (dst_cpu - (src_cpu + 3)) & 0xFFFF
    return bytes([0xE7, off & 0xFF, (off >> 8) & 0xFF])

class Asm:
    def __init__(self, file_off, max_len):
        self.base = file_off
        self.max_len = max_len
        self.buf = bytearray()
    @property
    def pc(self):
        return 0x8000 + self.base + len(self.buf)
    def emit(self, *bs):
        self.buf.extend(bs)
    def raw(self, data):
        self.buf.extend(data)
    def ljmp(self, target_cpu):
        self.raw(ljmp(self.pc, target_cpu))
    def jne_label(self, name):
        self.buf.extend([0xD7, 0x00])
        self.fixups = getattr(self, "fixups", [])
        self.fixups.append((len(self.buf)-1, name))
    def je_label(self, name):
        self.buf.extend([0xDF, 0x00])
        self.fixups = getattr(self, "fixups", [])
        self.fixups.append((len(self.buf)-1, name))
    def jbs_label(self, reg, bit, name):
        self.buf.extend([0x38 + (bit & 7), reg, 0x00])
        self.fixups = getattr(self, "fixups", [])
        self.fixups.append((len(self.buf)-1, name))
    def label(self, name):
        self.labels = getattr(self, "labels", {})
        self.labels[name] = len(self.buf)
    def finish(self, rom, allow_overwrite=False):
        for pos, name in getattr(self, "fixups", []):
            diff = self.labels[name] - (pos + 1)
            assert -128 <= diff <= 127, f"rel8 overflow to {name}: {diff}"
            self.buf[pos] = diff & 0xFF
        assert len(self.buf) <= self.max_len, f"block 0x{self.base:04X}: {len(self.buf)} > {self.max_len}"
        if not allow_overwrite:
            for i in range(len(self.buf)):
                assert rom[self.base + i] == 0xFF, f"non-FF at 0x{self.base+i:04X}: 0x{rom[self.base+i]:02X}"
        rom[self.base:self.base + len(self.buf)] = self.buf
        print(f"Placed 0x{self.base:04X}..0x{self.base+len(self.buf)-1:04X} ({len(self.buf):2d}/{self.max_len:2d} B, CPU 0x{0x8000+self.base:04X})")

for s, e in [(0x00C0, 0x00D1), (0x69CF, 0x69FD), (0x6E63, 0x6E6B), (0x7879, 0x788B), (0x7DB6, 0x7DD5), (0x7E4D, 0x7E56)]:
    assert all(b == 0xFF for b in rom[s:e+1]), f"Area 0x{s:04X}..0x{e:04X} not empty!"

# 1. diag_gate (0x7E38..0x7E4C): call factory 2F9A/219A ONLY when 0x4814 == 2!
assert rom[0x7E3A:0x7E42] == bytes([0xB3, 0x01, 0x0E, 0x48, 0x1C, 0x99, 0x00, 0x1C])
rom[0x7E3C] = 0x14  # 0x480E -> 0x4814
rom[0x7E40] = 0x02  # #0 -> #2 (MODE_0 factory KW71)

# 2. boot_ext at 0x69CF (39B / 47B):
boot_ext = Asm(0x69CF, 39)
boot_ext.emit(0xC7, 0x01, 0x14, 0x48, 0x00)  # 5: 0x4814 = 0 (BOOT_WINDOW)
boot_ext.emit(0xB1, 0x96, 0x1C)              # 3: R1C = 150 (~1.5s @ 100Hz)
boot_ext.emit(0xC7, 0x01, 0x16, 0x48, 0x1C)  # 5: 0x4816 = 150
boot_ext.emit(0x71, 0xBF, 0x08)              # 3: ANB INT_MASK, #0xBF
baud_off = 0x69CF + len(boot_ext.buf) + 1
boot_ext.emit(0xB1, 0x0C, 0x0E)              # 3: BAUD_RATE lo = 0x0C (14400 model; 0x4D = 2400 HW)
boot_ext.emit(0xB1, 0x80, 0x0E)              # 3: BAUD_RATE hi = 0x80
boot_ext.emit(0xB1, 0x09, 0x11)              # 3: SP_CON = 0x09
boot_ext.emit(0x71, 0xDE, 0xC7)              # 3: orig 0x7A43
boot_ext.emit(0x91, 0x04, 0xC7)              # 3: orig 0x7A46
boot_ext.ljmp(0xFA68)                        # 3: POP R22..R1C; return (34B / 39B!)
boot_ext.finish(rom)
print(f"  BAUD_RATE lo byte file offset = 0x{baud_off:04X} (value 0x{rom[baud_off]:02X})")

# Hook boot_gate 0x7FA4..0x7FB9 -> 0xE9CF
rom[0x7FA4:0x7FBA] = ljmp(0xFFA4, 0xE9CF) + bytes([0xFD] * (22 - 3))

# 2b. save_timer at 0x69F6 (8B exact): STB R1C, 0x4816; LJMP 0xFDAD
st = Asm(0x69F6, 8)
st.emit(0xC7, 0x01, 0x16, 0x48, 0x1C)        # 5
st.ljmp(0xFDAD)                              # 3
st.finish(rom)

# 3. loop_gate at 0x7FD6..0x7FE5 (16B exact):
lg = Asm(0x7FD6, 16)
lg.emit(0xB3, 0x01, 0x14, 0x48, 0x1E)        # 5: R1E = 0x4814
lg.emit(0x99, 0x01, 0x1E)                    # 3: R1E == 1?
lg.je_label("m1")                            # 2
lg.ljmp(0xF879)                              # 3 -> BOOT_WINDOW (0) or KW71 (2)
lg.label("m1")
lg.ljmp(0xFA8A)                              # 3 -> MODE_1 online!
lg.finish(rom, allow_overwrite=True)

# 4. MODE_1 entry + TX kickstart at 0x7A49..0x7A67 (27B / 31B):
m1 = Asm(0x7A49, 31)
m1.emit(0xB1, 0x01, 0x1C)                    # 3: R1C = 1
m1.emit(0xC7, 0x01, 0x14, 0x48, 0x1C)        # 5: 0x4814 = 1 (MODE_1!)
m1.emit(0xC7, 0x01, 0x0B, 0x48, 0x1C)        # 5: 0x480B = 1 (TX kickstart!)
m1.emit(0xC7, 0x01, 0x04, 0x48, 0x1C)        # 5: 0x4804 = 1 (TX state=1!)
m1.emit(0xB1, 0xAA, 0x1C)                    # 3: R1C = 0xAA
m1.emit(0xB0, 0x1C, 0x07)                    # 3: SBUF = 0xAA
m1.ljmp(0xFA8A)                              # 3: enter normal 951 online loop!
m1.finish(rom, allow_overwrite=True)

# 5. bw_disp at 0x7879..0x7883 (11B / 19B; leaves 0x7884..0x788B = 8B for to2!):
bw = Asm(0x7879, 11)
bw.emit(0x99, 0x00, 0x1E)                    # 3: R1E == 0 (BOOT_WINDOW)?
bw.je_label("win")                           # 2
bw.ljmp(0xFDAD)                              # 3: MODE_0 (2) -> instant return!
bw.label("win")
bw.ljmp(0x80C0)                              # 3 -> rx_poll at 0x00C0
bw.finish(rom)

# 5b. timeout tail to2 at 0x7884..0x788B (8B exact):
to2 = Asm(0x7884, 8)
to2.emit(0xC7, 0x01, 0x14, 0x48, 0x1C)       # 5: 0x4814 = 2 (KW71!)
to2.ljmp(0xFDAD)                             # 3: return
to2.finish(rom)

# 6. rx_poll at 0x00C0..0x00D1 (18B exact):
rxp = Asm(0x00C0, 18)
rxp.emit(0xB0, 0x11, 0x1E)                   # 3: R1E = SP_STAT
rxp.jbs_label(0x1E, 6, "got")                # 3: RI set?
rxp.ljmp(0xFDB6)                             # 3: no rx -> tick_timer!
rxp.label("got")
rxp.emit(0xB0, 0x07, 0x1E)                   # 3: R1E = SBUF
rxp.emit(0x99, 0xA5, 0x1E)                   # 3: CMPB R1E, #0xA5 (sets Z flag!)
rxp.ljmp(0xFE4D)                             # 3: branch on Z (PSW preserved across LJMP!)
rxp.finish(rom)

# 6b. rx_branch at 0x7E4D..0x7E56 (8B / 10B):
rxb = Asm(0x7E4D, 10)
rxb.je_label("go")                           # 2: if rx == 0xA5 -> go
rxb.ljmp(0xFDAD)                             # 3: ignore non-0xA5 noise
rxb.label("go")
rxb.ljmp(0xFA49)                             # 3 -> MODE_1 entry + TX kickstart!
rxb.finish(rom)

# 7. tick_timer at 0x7DB6..0x7DC5 (15B / 16B — keeps 0x7DC6..0x7DD5 = 16B 0xFF!):
tt = Asm(0x7DB6, 16)
tt.emit(0xB3, 0x01, 0x16, 0x48, 0x1C)        # 5: R1C = 0x4816
tt.emit(0x05, 0x1C)                          # 2: DECB R1C
tt.jne_label("save")                         # 2
tt.ljmp(0xEE63)                              # 3 -> timeout: set 0x4814 = 2 (KW71)!
tt.label("save")
tt.ljmp(0xE9F6)                              # 3 -> STB R1C, 0x4816; LJMP 0xFDAD
tt.finish(rom)

# 8. timeout at 0x6E63..0x6E6B (6B / 9B):
to1 = Asm(0x6E63, 9)
to1.emit(0xB1, 0x02, 0x1C)                   # 3: R1C = 2
to1.ljmp(0xF884)                             # 3 -> STB R1C, 0x4814; LJMP 0xFDAD
to1.finish(rom)

# Verify stock calibrations 0x6A00..0x799B untouched outside FF caves
cal_diffs = [i for i in range(0x6A00, 0x799C) if rom[i] != stock[i]]
non_cave = [i for i in cal_diffs if not (0x7879 <= i <= 0x788B or 0x6E63 <= i <= 0x6E6B)]
assert len(non_cave) == 0, non_cave

open(OUT_PATH, "wb").write(rom)
h = hashlib.sha256(rom).hexdigest()
print(f"WROTE {OUT_PATH} ({len(rom)} B) sha256={h}")
