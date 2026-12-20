import struct, sys
sys.path.insert(0, "artifacts/file_generation/ttl=63d/intermediate")
import disasm_80c196 as d

with open("/working_dir/c_6e4d95f58ca78c3a/downloads/motronic_405.bin", "rb") as f:
    rom = bytearray(f.read())

# Verified unused RAM state (0x46F0..0x46F6):
MAGIC_ADDR = 0x46F0   # 0xA5 when initialized
TX_IDX     = 0x46F1   # 0..19
TX_SUM     = 0x46F2   # running checksum of bytes 2..18
RX_STATE   = 0x46F3   # 0..3
RX_LO      = 0x46F4
RX_HI      = 0x46F5
ECHO_CNT   = 0x46F6   # increments on TX, decrements on echo RX

# Verified unused RAM blocks for live 2D maps:
LIVE_FUEL_RAM = 0x4148  # 8x8 = 64 bytes (0x4148..0x4187)
LIVE_IGN_RAM  = 0x4369  # 6x6 = 36 bytes (0x4369..0x438C)


class Asm:
    def __init__(self, org):
        self.org = org
        self.buf = bytearray()
        self.labels = {}
        self.fixups = []

    def pc(self):
        return self.org + len(self.buf)

    def label(self, name):
        self.labels[name] = self.pc()

    def emit(self, *bs):
        self.buf.extend(bs)

    def u16(self, v):
        self.buf.extend(struct.pack("<H", v & 0xFFFF))

    def jbc(self, reg, bit, lbl):
        self.emit(0x30 | bit, reg)
        self.fixups.append(("s8", len(self.buf), lbl))
        self.emit(0)

    def jbs(self, reg, bit, lbl):
        self.emit(0x38 | bit, reg)
        self.fixups.append(("s8", len(self.buf), lbl))
        self.emit(0)

    def jcc(self, op, lbl):
        self.emit(op)
        self.fixups.append(("s8", len(self.buf), lbl))
        self.emit(0)

    def sjmp(self, lbl):
        self.emit(0x20)
        self.fixups.append(("s8", len(self.buf), lbl))
        self.emit(0)

    def ljmp(self, lbl):
        self.emit(0xE7)
        self.fixups.append(("s16", len(self.buf), lbl))
        self.u16(0)

    def scall(self, lbl):
        self.emit(0x28)
        self.fixups.append(("s11", len(self.buf) - 1, lbl))
        self.emit(0)

    def djnz(self, reg, lbl):
        self.emit(0xE0, reg)
        self.fixups.append(("s8", len(self.buf), lbl))
        self.emit(0)

    def ldb_imm(self, reg, val):
        self.emit(0xB1, val & 0xFF, reg)

    def ldb_abs(self, reg, addr):
        self.emit(0xB3, 0x01)
        self.u16(addr)
        self.emit(reg)

    def stb_abs(self, reg, addr):
        self.emit(0xC7, 0x01)
        self.u16(addr)
        self.emit(reg)

    def ld_imm(self, reg, val):
        self.emit(0xA1)
        self.u16(val)
        self.emit(reg)

    def ld_lbl(self, reg, lbl):
        self.emit(0xA1)
        self.fixups.append(("u16", len(self.buf), lbl))
        self.u16(0)
        self.emit(reg)

    def ldb_idx16(self, dst, base_reg, table_lbl):
        self.emit(0xB3, base_reg | 1)
        self.fixups.append(("u16", len(self.buf), table_lbl))
        self.u16(0)
        self.emit(dst)

    def ld_idx16(self, dst, base_reg, table_lbl):
        self.emit(0xA3, base_reg | 1)
        self.fixups.append(("u16", len(self.buf), table_lbl))
        self.u16(0)
        self.emit(dst)

    def resolve(self):
        for kind, pos, lbl in self.fixups:
            tgt = self.labels[lbl]
            if kind == "s8":
                disp = tgt - (self.org + pos + 1)
                assert -128 <= disp <= 127, f"Branch out of range to {lbl}: {disp}"
                self.buf[pos] = disp & 0xFF
            elif kind == "s11":
                disp = tgt - (self.org + pos + 2)
                assert -1024 <= disp <= 1023, f"SCALL out of range to {lbl}: {disp}"
                val = disp & 0x7FF
                self.buf[pos] = (self.buf[pos] & 0xF8) | ((val >> 8) & 0x07)
                self.buf[pos + 1] = val & 0xFF
            elif kind == "s16":
                disp = tgt - (self.org + pos + 2)
                self.buf[pos:pos+2] = struct.pack("<h", disp)
            elif kind == "u16":
                self.buf[pos:pos+2] = struct.pack("<H", tgt)


a = Asm(0xFA06)

# 1. Check init magic
a.ldb_abs(0x1C, MAGIC_ADDR)
a.emit(0x99, 0xA5, 0x1C)         # CMPB r1C, #0xA5
a.jcc(0xDF, "already_init")      # JE already_init

# One-time init
a.ldb_imm(0x1C, 0xA5)
a.stb_abs(0x1C, MAGIC_ADDR)
a.ldb_imm(0x1C, 0x1E)            # 0x4303 = 0x1E (0 offset)
a.stb_abs(0x1C, 0x4303)
a.ldb_imm(0x1C, 0x80)            # 0x4304..0x4306 = 0x80 (1.00x fuel, 0.0 deg ign)
a.stb_abs(0x1C, 0x4304)
a.stb_abs(0x1C, 0x4305)
a.stb_abs(0x1C, 0x4306)
a.stb_abs(0x00, 0x4307)          # 0x4307 = 0

# Init 8x8 Live Fuel Map (0x4148..0x4187) = 0x80
a.ld_imm(0x20, LIVE_FUEL_RAM)
a.ldb_imm(0x1D, 64)
a.label("init_fuel_loop")
a.emit(0xC6, 0x21, 0x1C)         # STB r1C, [r20]+
a.djnz(0x1D, "init_fuel_loop")

# Init 6x6 Live Ign Map (0x4369..0x438C) = 0x80
a.ld_imm(0x20, LIVE_IGN_RAM)
a.ldb_imm(0x1D, 36)
a.label("init_ign_loop")
a.emit(0xC6, 0x21, 0x1C)         # STB r1C, [r20]+
a.djnz(0x1D, "init_ign_loop")

a.stb_abs(0x00, TX_SUM)
a.stb_abs(0x00, RX_STATE)
a.stb_abs(0x00, ECHO_CNT)
a.emit(0x71, 0xDE, 0xC7)         # ANDB rC7, #0xDE (clear rC7.0 & rC7.5)
a.emit(0x91, 0x04, 0xC7)         # ORB rC7, #0x04 (enable rC7.2 live trims!)
a.emit(0x71, 0xBF, 0x08)         # ANDB INT_MASK, #0xBF (disable UART int)
a.ldb_imm(0x0E, 0x11)            # BAUD_RATE lo = 0x11 (10416.7 baud @ 12MHz/64)
a.ldb_imm(0x0E, 0x80)            # BAUD_RATE hi = 0x80
a.ldb_imm(0x11, 0x09)            # SP_CON = 0x09 (Mode 1, 8N1, REN=1)
# Kick off first byte 0xAA into SBUF
a.ldb_imm(0x1C, 0xAA)
a.emit(0xB0, 0x1C, 0x07)         # LDB SBUF, r1C
a.ldb_imm(0x1C, 0x01)
a.stb_abs(0x1C, ECHO_CNT)
a.stb_abs(0x1C, TX_IDX)
a.emit(0xF0)                     # RET

a.label("already_init")
# Read SP_STAT once (reading clears RI/TI flags in hardware!)
a.emit(0xB0, 0x11, 0x1D)         # LDB r1D, SP_STAT

# 2. Check RX (bit 6 = RI)
a.jbs(0x1D, 6, "rx_has_byte")
a.ljmp("update_live_maps")
a.label("rx_has_byte")
a.emit(0xB0, 0x07, 0x1E)         # LDB r1E, SBUF

# Echo cancellation
a.ldb_abs(0x1C, ECHO_CNT)
a.emit(0x98, 0x00, 0x1C)         # CMPB r1C, ZERO
a.jcc(0xDF, "rx_parse")          # JE rx_parse
a.emit(0x15, 0x1C)               # DECB r1C
a.stb_abs(0x1C, ECHO_CNT)
a.sjmp("update_live_maps")

a.label("rx_parse")
a.ldb_abs(0x1C, RX_STATE)
a.emit(0x98, 0x00, 0x1C)         # CMPB r1C, #0
a.jcc(0xD7, "rx_s1")
a.emit(0x99, 0x57, 0x1E)         # CMPB r1E, #'W' (0x57)
a.jcc(0xD7, "update_live_maps")
a.ldb_imm(0x1C, 0x01)
a.stb_abs(0x1C, RX_STATE)
a.sjmp("update_live_maps")

a.label("rx_s1")
a.emit(0x99, 0x01, 0x1C)         # CMPB r1C, #1
a.jcc(0xD7, "rx_s2")
a.stb_abs(0x1E, RX_LO)
a.ldb_imm(0x1C, 0x02)
a.stb_abs(0x1C, RX_STATE)
a.sjmp("update_live_maps")

a.label("rx_s2")
a.emit(0x99, 0x02, 0x1C)         # CMPB r1C, #2
a.jcc(0xD7, "rx_s3")
a.stb_abs(0x1E, RX_HI)
a.ldb_imm(0x1C, 0x03)
a.stb_abs(0x1C, RX_STATE)
a.sjmp("update_live_maps")

a.label("rx_s3")
a.stb_abs(0x00, RX_STATE)
a.ldb_abs(0x20, RX_LO)
a.ldb_abs(0x21, RX_HI)

# Allow 0x4148..0x4187 (Live Fuel 8x8)
a.emit(0x89, 0x48, 0x41, 0x20)   # CMP r20, #0x4148
a.jcc(0xD3, "rx_chk_4303")       # JNC (< 0x4148)
a.emit(0x89, 0x87, 0x41, 0x20)   # CMP r20, #0x4187
a.jcc(0xD1, "rx_write_ok")       # JNH (<= 0x4187)

a.label("rx_chk_4303")
# Allow 0x4303..0x4307
a.emit(0x89, 0x03, 0x43, 0x20)   # CMP r20, #0x4303
a.jcc(0xD3, "update_live_maps")
a.emit(0x89, 0x07, 0x43, 0x20)   # CMP r20, #0x4307
a.jcc(0xD1, "rx_write_ok")

# Allow 0x4369..0x438C (Live Ign 6x6)
a.emit(0x89, 0x69, 0x43, 0x20)   # CMP r20, #0x4369
a.jcc(0xD3, "update_live_maps")
a.emit(0x89, 0x8C, 0x43, 0x20)   # CMP r20, #0x438C
a.jcc(0xD9, "update_live_maps")  # JH (> 0x438C)

a.label("rx_write_ok")
a.emit(0xC6, 0x20, 0x1E)         # STB r1E, [r20]

# 3. Update 0x4304 (Fuel) & 0x4306 (Ign) from live 2D RAM maps
a.label("update_live_maps")
a.emit(0xC8, 0x1D)               # PUSH r1D (preserve SP_STAT!)
a.emit(0xC8, 0x24)               # PUSH r24
a.emit(0xC8, 0x26)               # PUSH r26
a.emit(0xC8, 0x28)               # PUSH r28
a.emit(0xC8, 0x2A)               # PUSH r2A

a.ld_lbl(0x20, "desc_fuel")
a.scall("interp_2d")
a.stb_abs(0x1E, 0x4304)

a.ld_lbl(0x20, "desc_ign")
a.scall("interp_2d")
a.stb_abs(0x1E, 0x4306)

a.emit(0xCC, 0x2A)               # POP r2A
a.emit(0xCC, 0x28)               # POP r28
a.emit(0xCC, 0x26)               # POP r26
a.emit(0xCC, 0x24)               # POP r24
a.emit(0xCC, 0x1D)               # POP r1D (restore SP_STAT)

# 4. Check TX (bit 5 = TI)
a.label("check_tx")
a.jbc(0x1D, 5, "done")

# Increment ECHO_CNT
a.ldb_abs(0x1C, ECHO_CNT)
a.emit(0x17, 0x1C)               # INCB r1C
a.stb_abs(0x1C, ECHO_CNT)

a.ldb_abs(0x1C, TX_IDX)          # r1C = tx_idx (0..19)
a.emit(0x98, 0x00, 0x1C)         # CMPB r1C, #0
a.jcc(0xD7, "tx_not0")
a.ldb_imm(0x1E, 0xAA)
a.stb_abs(0x00, TX_SUM)
a.sjmp("tx_send")

a.label("tx_not0")
a.emit(0x99, 0x01, 0x1C)         # CMPB r1C, #1
a.jcc(0xD7, "tx_not1")
a.ldb_imm(0x1E, 0x55)
a.sjmp("tx_send")

a.label("tx_not1")
a.emit(0x99, 0x13, 0x1C)         # CMPB r1C, #19 (checksum byte)
a.jcc(0xD7, "tx_payload")
a.ldb_abs(0x1E, TX_SUM)
a.sjmp("tx_send")

a.label("tx_payload")
a.emit(0x69, 0x02, 0x00, 0x1C)   # SUB r1C, #2
a.emit(0x11, 0x1D)               # CLRB r1D
a.emit(0x09, 0x01, 0x1C)         # SHL r1C, #1
a.ld_idx16(0x20, 0x1C, "ptr_table")
a.emit(0xB2, 0x20, 0x1E)         # LDB r1E, [r20]
a.ldb_abs(0x22, TX_SUM)
a.emit(0x74, 0x1E, 0x22)         # ADDB r22, r1E
a.stb_abs(0x22, TX_SUM)
a.ldb_abs(0x1C, TX_IDX)

a.label("tx_send")
a.emit(0xB0, 0x1E, 0x07)         # LDB SBUF, r1E
a.emit(0x17, 0x1C)               # INCB r1C
a.emit(0x99, 0x14, 0x1C)         # CMPB r1C, #20
a.jcc(0xD3, "tx_save_idx")       # JNC (< 20)
a.emit(0x11, 0x1C)               # CLRB r1C
a.label("tx_save_idx")
a.stb_abs(0x1C, TX_IDX)

a.label("done")
a.emit(0xF0)                     # RET

# ==============================================================================
# Subroutine: interp_2d
# Input:  r20 -> descriptor [N (word), ram_base (word), x_axis (N B), y_axis (N B)]
# Uses:   r1C, r1D, r1E, r20, r22, r24, r26, r28, r2A
# Output: r1E = bilinearly interpolated byte (0..255)
# ==============================================================================
a.label("interp_2d")
a.emit(0xA2, 0x21, 0x24)         # LD r24, [r20]+   (r24 = N)
a.emit(0xA2, 0x21, 0x26)         # LD r26, [r20]+   (r26 = ram_base)

# --- Find X index (r28 lo) and frac_x (r28 hi) using rCD (RPM/40) ---
a.emit(0xB0, 0xCD, 0x1C)         # LDB r1C, rCD
a.scall("axis_lookup")
a.emit(0xB0, 0x1E, 0x28)         # LDB r28, r1E     (col idx i)
a.emit(0xB0, 0x1F, 0x29)         # LDB r29, r1F     (frac_x 0..255)

# Advance r20 to Y-axis: r20 already points to x_axis? Wait: axis_lookup leaves r20 unchanged?
# Let's advance r20 += N after axis_lookup!
a.emit(0x64, 0x24, 0x20)         # ADD r20, r24
a.emit(0xB0, 0xD2, 0x1C)         # LDB r1C, rD2     (Load)
a.scall("axis_lookup")
a.emit(0xB0, 0x1E, 0x2A)         # LDB r2A, r1E     (row idx j)
a.emit(0xB0, 0x1F, 0x2B)         # LDB r2B, r1F     (frac_y 0..255)

# Compute ptr = ram_base + j * N + i
a.emit(0xAC, 0x2A, 0x20)         # LDBZE r20, r2A   (j)
a.emit(0x7C, 0x24, 0x20)         # MULUB r20, r24   (j * N)
a.emit(0xAC, 0x28, 0x22)         # LDBZE r22, r28   (i)
a.emit(0x64, 0x22, 0x20)         # ADD r20, r22
a.emit(0x64, 0x26, 0x20)         # ADD r20, r26     (r20 -> v00)

# Top row: v00 = [r20], v01 = [r20+1]
a.emit(0xB2, 0x21, 0x1C)         # LDB r1C, [r20]+  (v00)
a.emit(0xB2, 0x20, 0x1D)         # LDB r1D, [r20]   (v01)
a.emit(0xB0, 0x29, 0x1E)         # LDB r1E, r29     (frac_x)
a.scall("lerp8")
a.emit(0xB0, 0x1E, 0x28)         # LDB r28, r1E     (top)

# Bottom row: r20 += (N - 1) -> v10
a.emit(0x64, 0x24, 0x20)         # ADD r20, r24
a.emit(0x05, 0x20)               # DEC r20
a.emit(0xB2, 0x21, 0x1C)         # LDB r1C, [r20]+  (v10)
a.emit(0xB2, 0x20, 0x1D)         # LDB r1D, [r20]   (v11)
a.emit(0xB0, 0x29, 0x1E)         # LDB r1E, r29     (frac_x)
a.scall("lerp8")                 # r1E = bot

# Vertical lerp(top, bot, frac_y)
a.emit(0xB0, 0x28, 0x1C)         # LDB r1C, r28     (top)
a.emit(0xB0, 0x1E, 0x1D)         # LDB r1D, r1E     (bot)
a.emit(0xB0, 0x2B, 0x1E)         # LDB r1E, r2B     (frac_y)
# Fall through to lerp8 -> returns result in r1E!

# lerp8(a=r1C, b=r1D, frac=r1E) -> r1E = a + ((b - a) * frac) / 256
a.label("lerp8")
a.emit(0x98, 0x1C, 0x1D)         # CMPB r1D, r1C     (b vs a)
a.jcc(0xDB, "lerp_ge")           # JNC (unsigned b >= a)
# b < a: diff = a - b
# Wait: r1C is 'a', r1D is 'b' (a > b). Compute diff in r22:
a.emit(0xB0, 0x1C, 0x22)         # LDB r22, r1C
a.emit(0x78, 0x1D, 0x22)         # SUBB r22, r1D    (r22 = a - b)
a.emit(0xAC, 0x22, 0x22)         # LDBZE r22, r22
a.emit(0x7C, 0x1E, 0x22)         # MULUB r22, r1E   (r22 = diff * frac)
a.emit(0xB0, 0x1C, 0x1E)         # LDB r1E, r1C
a.emit(0x78, 0x23, 0x1E)         # SUBB r1E, r23    (a - (diff * frac >> 8))
a.emit(0xF0)

a.label("lerp_ge")
a.emit(0xB0, 0x1D, 0x22)         # LDB r22, r1D
a.emit(0x78, 0x1C, 0x22)         # SUBB r22, r1C    (r22 = b - a)
a.emit(0xAC, 0x22, 0x22)         # LDBZE r22, r22
a.emit(0x7C, 0x1E, 0x22)         # MULUB r22, r1E
a.emit(0xB0, 0x1C, 0x1E)         # LDB r1E, r1C
a.emit(0x74, 0x23, 0x1E)         # ADDB r1E, r23    (a + (diff * frac >> 8))
a.emit(0xF0)

# axis_lookup(val=r1C, axis_ptr=r20, N=r24) -> idx=r1E, frac=r1F (preserves r20, r24)
a.label("axis_lookup")
a.emit(0xB2, 0x20, 0x22)         # LDB r22, [r20]   (axis[0])
a.emit(0x98, 0x22, 0x1C)         # CMPB r1C, r22
a.jcc(0xDB, "ax_chk_hi")         # JNC (val >= axis[0])
a.ldb_imm(0x1E, 0x00)
a.ldb_imm(0x1F, 0x00)
a.emit(0xF0)

a.label("ax_chk_hi")
a.emit(0xA0, 0x20, 0x22)         # LD r22, r20
a.emit(0x64, 0x24, 0x22)         # ADD r22, r24
a.emit(0x05, 0x22)               # DEC r22          (r22 -> axis[N-1])
a.emit(0xB2, 0x22, 0x23)         # LDB r23, [r22]   (wait: r23 is hi byte of r22! Save r22 first!)
# Better: use r1D as temp for axis[N-1]
# Rewrite ax_chk_hi cleanly without clobbering r22:
a.buf = a.buf[:-3]               # remove LDB r23, [r22]
a.emit(0xB2, 0x22, 0x1D)         # LDB r1D, [r22]   (axis[N-1])
a.emit(0x98, 0x1D, 0x1C)         # CMPB r1C, r1D
a.jcc(0xD3, "ax_scan")           # JNC (val < axis[N-1])
a.emit(0xB0, 0x24, 0x1E)         # LDB r1E, r24
a.emit(0x69, 0x02, 0x00, 0x1E)   # SUB r1E, #2? Wait: 16-bit SUB on r1E clobbers r1F! Use SUBB!
a.buf = a.buf[:-4]
a.emit(0x79, 0x02, 0x1E)         # SUBB r1E, #2     (i = N - 2)
a.ldb_imm(0x1F, 0xFF)            # frac = 255
a.emit(0xF0)

a.label("ax_scan")
a.ldb_imm(0x1E, 0x00)            # i = 0
a.emit(0xA0, 0x20, 0x22)         # LD r22, r20      (ptr = axis)
a.emit(0x07, 0x22)               # INC r22          (ptr -> axis[1])
a.label("ax_loop")
a.emit(0xB2, 0x22, 0x1D)         # LDB r1D, [r22]   (axis[i+1])
a.emit(0x98, 0x1D, 0x1C)         # CMPB r1C, r1D
a.jcc(0xD3, "ax_found")          # JNC (val < axis[i+1])
a.emit(0x17, 0x1E)               # INCB r1E
a.emit(0x07, 0x22)               # INC r22
a.sjmp("ax_loop")

a.label("ax_found")
# r22 -> axis[i+1], r1D = axis[i+1], r1E = i
a.emit(0x05, 0x22)               # DEC r22          (r22 -> axis[i])
a.emit(0xB2, 0x22, 0x23)         # LDB r23, [r22]   (axis[i]; clobbers r22, ok!)
a.emit(0x78, 0x23, 0x1D)         # SUBB r1D, r23    (dx = axis[i+1] - axis[i])
a.emit(0xB0, 0x1C, 0x22)         # LDB r22, r1C
a.emit(0x78, 0x23, 0x22)         # SUBB r22, r23    (rem = val - axis[i])
# Compute frac = (rem * 256) / dx -> r23 = rem, r22 = 0 -> r22 / r1D!
a.emit(0xB0, 0x22, 0x23)         # LDB r23, r22
a.emit(0x11, 0x22)               # CLRB r22         (r22:r23 = rem * 256)
a.emit(0x9C, 0x1D, 0x22)         # DIVUB r22, r1D   (quotient in r22!)
a.emit(0xB0, 0x22, 0x1F)         # LDB r1F, r22     (frac)
a.emit(0xF0)                     # RET

# Descriptors for 8x8 Live Fuel and 6x6 Live Ign
a.label("desc_fuel")
a.u16(8)
a.u16(LIVE_FUEL_RAM)
a.emit(20, 35, 50, 70, 90, 110, 135, 160)   # RPM/40: 800..6400
a.emit(20, 40, 60, 80, 100, 120, 150, 180)  # Load rD2

a.label("desc_ign")
a.u16(6)
a.u16(LIVE_IGN_RAM)
a.emit(20, 40, 65, 95, 125, 155)            # RPM/40: 800..6200
a.emit(20, 50, 80, 110, 140, 180)           # Load rD2

# 17 pointers (bytes 2..18)
a.label("ptr_table")
for addr in [
    0x4472, 0x4473,  # 2..3: RPM * 4
    0x008C, 0x008D,  # 4..5: MAF (reg_8C)
    0x44D0, 0x44D1,  # 6..7: Load tl
    0x44D4, 0x44D5,  # 8..9: Inj ti
    0x00C8,          # 10: Ignition Advance (rC8)
    0x00D4,          # 11: Coolant Temp (rD4)
    0x00D5,          # 12: Battery V (rD5)
    0x00CB,          # 13: TPS (rCB)
    0x4643,          # 14: Lambda O2 (0x4643)
    0x00B6,          # 15: Mode flags (rB6)
    0x00B7,          # 16: Fuel cut flags (rB7)
    0x4304,          # 17: Live Fuel Trim (interpolated)
    0x4306,          # 18: Live Ign Trim (interpolated)
]:
    a.u16(addr)

a.resolve()

print(f"Generated patch code: {len(a.buf)} bytes (0xFA06..0x{0xFA06+len(a.buf)-1:04X})")
assert all(b == 0xFF for b in rom[0x7A06:0x7A06+len(a.buf)]), "Target EPROM area not 0xFF!"

# Install hooks at 0x0CE4 (NOP NOP NOP) and 0x0CE7 (LCALL 0xFA06)
assert rom[0x0CE4:0x0CEA] == bytes([0xEF, 0xB3, 0xA2, 0xEF, 0xB0, 0x94]), "Unexpected bytes at 0x0CE4!"
rom[0x0CE4:0x0CE7] = bytes([0xFD, 0xFD, 0xFD])  # NOP NOP NOP
disp = (0xFA06 - 0x8CEA) & 0xFFFF
rom[0x0CE7:0x0CEA] = bytes([0xEF, disp & 0xFF, (disp >> 8) & 0xFF])  # LCALL 0xFA06

# Copy payload to 0x7A06 (CPU 0xFA06)
rom[0x7A06:0x7A06+len(a.buf)] = a.buf

# Update Code Checksum at 0x7FFC (sum8(0x0000..0x69FF))
cs = sum(rom[0x0000:0x6A00]) & 0xFFFF
rom[0x7FFC:0x7FFE] = struct.pack("<H", cs)
print(f"Updated Code Checksum 0x7FFC = 0x{cs:04X}")

out32 = "artifacts/file_generation/ttl=63d/output/p405_logger_online_32k.bin"
out64 = "artifacts/file_generation/ttl=63d/output/p405_w27c512_logger_online_64k.bin"
with open(out32, "wb") as f:
    f.write(rom)
with open(out64, "wb") as f:
    f.write(rom + rom)
print("Wrote:", out32, out64)

# Disassemble code region (up to desc_fuel)
mem = bytearray(65536)
mem[0x8000:0x10000] = rom
pc = 0xFA06
end_code = a.labels["desc_fuel"]
print(f"\n=== Disassembly 0xFA06..0x{end_code:04X} ===")
while pc < end_code:
    txt, ln = d.disasm_one(mem, pc)
    print(f"0x{pc:04X}: {txt}")
    pc += ln
