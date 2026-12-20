#!/usr/bin/env python3
"""
Build 7951_B25_DUAL_KLINE_BOOTWIN_ZERO_CAL.bin:
- Starts from 7951_B25_DUAL_KLINE_BOOTWIN_Q.bin
- Restores ALL 44 bytes inside CAL (0x6A00..0x799B / CPU 0xEA00..0xF99B) back to 100% stock 7951.bin:
    * 0x6E63..0x6E6A (EE4C..EE6B table) -> stock 0xFF
    * 0x6EC5..0x6EC9 (EEC5..EEC9 RAM shadow) -> stock 0xFF
    * 0x7070..0x7076 (F043 map #18) -> stock 0xFF
    * 0x7879..0x788B (F838 map #93) -> stock 0xFF
    * 0x7894..0x7898 (F88C map #94) -> stock 0xFF
- Unhooks 0x7ACA..0x7ACC back to stock LJMP 0xFD28 (E7 5B 02) (removes cmd_Q from CAL).
- Compacts to1 + bw_disp into the 19 dead NOP bytes ALREADY inside our own
  non-CAL boot_gate trampoline (file 0x7FA7..0x7FB9 / CPU 0xFFA7..0xFFB9):
    0xFFA7: LDB  R1C, #2          (B1 02 1C)        [3B] <- to1
    0xFFAA: STB  R1C, 0x4814      (C7 01 14 48 1C)  [5B]
    0xFFAF: LJMP 0xFDAD           (E7 FB FD)        [3B] <- shared exit
    0xFFB2: DECB R1E              (05 1E)           [2B] <- bw_disp (0->FF C=0; >=2->C=1)
    0xFFB4: JC   -7 (-> 0xFFAF)   (DB F9)           [2B] (R1E>=2 -> LJMP 0xFDAD)
    0xFFB6: LJMP 0x80C0           (E7 07 81)        [3B] (R1E==0 -> rx_poll)
    0xFFB9: NOP                   (FD)              [1B]
  Total = 18 bytes inside 19-byte non-CAL dead NOP slot (1 byte spare).
  Note: R1E at 0xFFB2 is only ever 0 or 2 (loop_gate 0x7FD6..0x7FE5 already handles R1E==1).
  0xFDAD immediately pops R1E; 0x80C0 immediately overwrites R1E from SP_STAT.
- Updates callers:
    * tick_timer 0x7DBF..0x7DC1 (CPU 0xFDBF) -> LJMP 0xFFA7 (to1)
    * loop_gate  0x7FE0..0x7FE2 (CPU 0xFFE0) -> LJMP 0xFFB2 (bw_disp)
- Preserves 0x7DC6..0x7DD5 = 16B 0xFF for mask.bin boot scan.
"""
import hashlib

STOCK_PATH = "/working_dir/c_6e4d95f58ca78c3a/artifacts/file_generation/ttl=63d/intermediate/vecu405/7951.bin"
IN_PATH = "/working_dir/c_6e4d95f58ca78c3a/artifacts/file_generation/ttl=63d/output/7951_B25_DUAL_KLINE_BOOTWIN_Q.bin"
OUT_PATH = "/working_dir/c_6e4d95f58ca78c3a/artifacts/file_generation/ttl=63d/output/7951_B25_DUAL_KLINE_BOOTWIN_ZERO_CAL.bin"

stock = open(STOCK_PATH, "rb").read()
rom = bytearray(open(IN_PATH, "rb").read())
assert len(stock) == 32768 and len(rom) == 32768

def ljmp(src_cpu, dst_cpu):
    off = (dst_cpu - (src_cpu + 3)) & 0xFFFF
    return bytes([0xE7, off & 0xFF, (off >> 8) & 0xFF])

# 1. Verify our 19 dead NOP bytes at 0x7FA7..0x7FB9
assert all(b == 0xFD for b in rom[0x7FA7:0x7FBA]), rom[0x7FA7:0x7FBA].hex()

# 2. Place compacted to1 + bw_disp at 0x7FA7..0x7FB9 (CPU 0xFFA7..0xFFB9)
block = (
    bytes([0xB1, 0x02, 0x1C])                # 0xFFA7 (to1): LDB R1C, #2
    + bytes([0xC7, 0x01, 0x14, 0x48, 0x1C])  # 0xFFAA: STB R1C, 0x4814
    + ljmp(0xFFAF, 0xFDAD)                   # 0xFFAF: LJMP 0xFDAD (shared)
    + bytes([0x05, 0x1E])                    # 0xFFB2 (bw_disp): DECB R1E
    + bytes([0xDB, 0xF9])                    # 0xFFB4: JC -7 (0xFFB6 - 7 = 0xFFAF)
    + ljmp(0xFFB6, 0x80C0)                   # 0xFFB6: LJMP 0x80C0 (rx_poll)
    + bytes([0xFD])                          # 0xFFB9: NOP
)
assert len(block) == 19, len(block)
rom[0x7FA7:0x7FBA] = block

# 3. Update callers to new non-CAL addresses
rom[0x7DBF:0x7DC2] = ljmp(0xFDBF, 0xFFA7)   # tick_timer -> to1
rom[0x7FE0:0x7FE3] = ljmp(0xFFE0, 0xFFB2)   # loop_gate  -> bw_disp

# 4. Restore 0x7ACA dispatch hook back to original LJMP 0xFD28 (E7 5B 02)
rom[0x7ACA:0x7ACD] = bytes([0xE7, 0x5B, 0x02])

# 5. Restore ALL 44 bytes inside CAL (0x6A00..0x799B) back to 100% stock 7951.bin!
rom[0x6A00:0x799C] = stock[0x6A00:0x799C]

# Verify ZERO diffs inside CAL (0x6A00..0x799B) vs stock 7951.bin
cal_diffs = [a for a in range(0x6A00, 0x799C) if rom[a] != stock[a]]
assert len(cal_diffs) == 0, f"CAL diffs remaining: {cal_diffs}"

# Verify 0x7DC6..0x7DD5 still 16B 0xFF
assert all(b == 0xFF for b in rom[0x7DC6:0x7DD6])

open(OUT_PATH, "wb").write(rom)
h = hashlib.sha256(rom).hexdigest()
print(f"WROTE {OUT_PATH} ({len(rom)} B) sha256={h}")
print(f"  CAL diffs vs stock 7951.bin (0x6A00..0x799B): {len(cal_diffs)} (ZERO!)")
print(f"  0x7DC6..0x7DD5 all 0xFF: True")
print(f"  block @ 0x7FA7..0x7FB9: {block.hex(' ')}")
