#!/usr/bin/env python3
"""
Build 7951_B25_DUAL_KLINE_BOOTWIN_Q.bin from 7951_B25_DUAL_KLINE_BOOTWIN.bin:
- Adds factory-safe 'Q' (0x51) exit command inside MODE_1 command parser (0x7ACA, ONLY when 0x4806==0!):
    - Payload bytes equal to 0x51 inside W/B/R/C commands CANNOT trigger exit!
    - On 'Q' command: sets 0x4814 = 2 (MODE_0 factory KW71), stops online loop (0xFA8A),
      immediately restores native 0x2F9A / 0x219A calls without ignition cycle!
    - Preserves tuned PURE_RAM maps (0x5000..0x5ECD) so INPA/KW71 sees live data on current tune.
- Keeps 0x7DC6..0x7DD5 = 16B 0xFF for mask.bin boot scan!
"""
import hashlib

IN_PATH = "artifacts/file_generation/ttl=63d/output/7951_B25_DUAL_KLINE_BOOTWIN.bin"
OUT_PATH = "artifacts/file_generation/ttl=63d/output/7951_B25_DUAL_KLINE_BOOTWIN_Q.bin"

rom = bytearray(open(IN_PATH, "rb").read())
assert len(rom) == 32768

def ljmp(src_cpu, dst_cpu):
    off = (dst_cpu - (src_cpu + 3)) & 0xFFFF
    return bytes([0xE7, off & 0xFF, (off >> 8) & 0xFF])

# Verify original dispatch instruction at 0x7ACA..0x7ACC: LJMP 0xFD28 (E7 5B 02)
assert rom[0x7ACA:0x7ACD] == bytes([0xE7, 0x5B, 0x02]), rom[0x7ACA:0x7ACD].hex()
# Verify free areas: 0x6EC5..0x6ECB (7B), 0x7894..0x7899 (6B), 0x6E69..0x6E6B (3B)
assert all(b == 0xFF for b in rom[0x6EC5:0x6ECC])
assert all(b == 0xFF for b in rom[0x7894:0x789A])
assert all(b == 0xFF for b in rom[0x6E69:0x6E6C])
# Verify old to1 at 0x6E63..0x6E68 (6B) and tick_timer ljmp at 0x7DBF..0x7DC1
assert rom[0x6E63:0x6E66] == bytes([0xB1, 0x02, 0x1C]), rom[0x6E63:0x6E69].hex()
assert rom[0x7DBF:0x7DC2] == ljmp(0xFDBF, 0xEE63), rom[0x7DBF:0x7DC2].hex()

# 1. Move to1 (6B) -> 0x7894..0x7899 (CPU 0xF894)
rom[0x7894:0x789A] = bytes([0xB1, 0x02, 0x1C]) + ljmp(0xF897, 0xF884)
# Update tick_timer jump target 0xEE63 -> 0xF894
rom[0x7DBF:0x7DC2] = ljmp(0xFDBF, 0xF894)

# 2. Place cmd_Q compare at 0x6EC5..0x6ECA (6B / 7B, CPU 0xEEC5)
#    CMPB R1E, #'Q' (0x51); LJMP 0xEE63 (PSW preserved!)
rom[0x6EC5:0x6ECB] = bytes([0x99, 0x51, 0x1E]) + ljmp(0xEEC8, 0xEE63)

# 3. Place cmd_Q branch at 0x6E63..0x6E6A (8B / 9B, CPU 0xEE63)
#    JE +3 -> LJMP 0xF070 (balance R24/R22 then MODE_0!); else -> LJMP 0xFD28 (orig unknown cmd)
rom[0x6E63:0x6E6B] = bytes([0xDF, 0x03]) + ljmp(0xEE65, 0xFD28) + ljmp(0xEE68, 0xF070)
rom[0x6E6B] = 0xFF

# 3b. Stack balance for cmd_Q (0x7070..0x7076, 7B exact, CPU 0xF070):
#     cmd_Q is inside 0xFA8A (5 regs pushed: R1C..R24); 0xFDAD pops 3 (R1C..R20).
#     Pop R24 + R22 here first so stack pointer is 100% balanced (rst=0, wd=0)!
assert all(b == 0xFF for b in rom[0x7070:0x7077])
rom[0x7070:0x7077] = bytes([0xCC, 0x24, 0xCC, 0x22]) + ljmp(0xF074, 0xF894)

# 4. Hook 0x7ACA..0x7ACC -> LJMP 0xEEC5
rom[0x7ACA:0x7ACD] = ljmp(0xFACA, 0xEEC5)

# Verify 0x7DC6..0x7DD5 still 16B 0xFF
assert all(b == 0xFF for b in rom[0x7DC6:0x7DD6])

open(OUT_PATH, "wb").write(rom)
h = hashlib.sha256(rom).hexdigest()
print(f"WROTE {OUT_PATH} ({len(rom)} B) sha256={h}")
print("  BAUD_RATE lo byte file offset = 0x69E0 (0x0C=14400, 0x4D=2400)")
print("  BOOT_WINDOW ticks file offset  = 0x69D5 (0x96=150)")
