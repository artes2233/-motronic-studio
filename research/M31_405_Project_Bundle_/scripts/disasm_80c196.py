import struct

# Compact 80C196KB disassembler for analysis
REGS = {
    0x00: "ZERO", 0x02: "AD_RESULT_L", 0x03: "AD_RESULT_H",
    0x04: "HSI_TIME_L", 0x05: "HSI_TIME_H", 0x06: "HSO_TIME_L",
    0x07: "SBUF", 0x08: "INT_MASK", 0x09: "INT_PEND",
    0x0A: "WATCHDOG", 0x0B: "TIMER1_L", 0x0C: "TIMER1_H",
    0x0D: "TIMER2_L", 0x0E: "BAUD_RATE", 0x0F: "PORT0",
    0x10: "PORT1", 0x11: "SP_CON_STAT", 0x12: "INT_PEND1",
    0x13: "INT_MASK1", 0x14: "WSR", 0x15: "IOC0",
    0x16: "IOS1_IOC1", 0x17: "IOS2_PWM", 0x18: "SP_L", 0x19: "SP_H",
}

def reg_name(r):
    return REGS.get(r, f"r{r:02X}")

def s8(b):
    return b - 256 if b >= 128 else b

def s16(w):
    return w - 65536 if w >= 32768 else w

# Addressing modes for ALU ops:
# 0: direct (1 byte: reg)
# 1: immediate (1 or 2 bytes)
# 2: indirect (1 byte: [reg] or [reg]+)
# 3: indexed (1 byte base, + 1 or 2 byte offset)
def decode_src(mem, pc, mode, is_byte):
    if mode == 0:
        r = mem[pc]
        return reg_name(r), 1
    elif mode == 1:
        if is_byte:
            return f"#0x{mem[pc]:02X}", 1
        else:
            w = mem[pc] | (mem[pc+1] << 8)
            return f"#0x{w:04X}", 2
    elif mode == 2:
        r = mem[pc]
        if r & 1:
            return f"[{reg_name(r & 0xFE)}]+", 1
        return f"[{reg_name(r)}]", 1
    elif mode == 3:
        r = mem[pc]
        if r & 1:
            off = s16(mem[pc+1] | (mem[pc+2] << 8))
            base = r & 0xFE
            if base == 0:
                return f"0x{off & 0xFFFF:04X}", 3
            return f"0x{off & 0xFFFF:04X}[{reg_name(base)}]", 3
        else:
            off = s8(mem[pc+1])
            if r == 0:
                return f"0x{off & 0xFFFF:04X}", 2
            return f"{off:+d}[{reg_name(r)}]", 2

def disasm_one(mem, pc):
    start = pc
    prefix_fe = False
    if mem[pc] == 0xFE:
        prefix_fe = True
        pc += 1
    op = mem[pc]
    pc += 1

    # 3-operand / 2-operand ALU groups
    alu3 = {0x40: "AND", 0x44: "ADD", 0x48: "SUB", 0x4C: "MULU", 0x50: "ANDB", 0x54: "ADDB", 0x58: "SUBB", 0x5C: "MULUB"}
    alu2 = {0x60: "AND", 0x64: "ADD", 0x68: "SUB", 0x6C: "MULU", 0x70: "ANDB", 0x74: "ADDB", 0x78: "SUBB", 0x7C: "MULUB",
            0x80: "OR", 0x84: "XOR", 0x88: "CMP", 0x8C: "DIVU", 0x90: "ORB", 0x94: "XORB", 0x98: "CMPB", 0x9C: "DIVUB",
            0xA0: "LD", 0xA4: "ADDC", 0xA8: "SUBC", 0xAC: "LDBZE", 0xB0: "LDB", 0xB4: "ADDCB", 0xB8: "SUBCB", 0xBC: "LDBSE"}

    base_op = op & 0xFC
    mode = op & 0x03
    if base_op in alu3:
        mnem = alu3[base_op]
        if prefix_fe and "MUL" in mnem: mnem = mnem.replace("MULU", "MUL")
        is_byte = mnem in {"ANDB","ADDB","SUBB","MULUB","ORB","XORB","CMPB","DIVUB","LDB","ADDCB","SUBCB","LDBZE","LDBSE"}
        s, n = decode_src(mem, pc, mode, is_byte)
        pc += n
        r2 = reg_name(mem[pc]); pc += 1
        r3 = reg_name(mem[pc]); pc += 1
        return f"{mnem:6s} {r3}, {r2}, {s}", pc - start
    if base_op in alu2:
        mnem = alu2[base_op]
        if prefix_fe and ("MUL" in mnem or "DIV" in mnem):
            mnem = mnem.replace("MULU", "MUL").replace("DIVU", "DIV")
        is_byte = mnem in {"ANDB","ADDB","SUBB","MULUB","ORB","XORB","CMPB","DIVUB","LDB","ADDCB","SUBCB","LDBZE","LDBSE"}
        if mnem in ("LDBZE", "LDBSE"): is_byte = True
        s, n = decode_src(mem, pc, mode, is_byte)
        pc += n
        r2 = reg_name(mem[pc]); pc += 1
        return f"{mnem:6s} {r2}, {s}", pc - start

    # ST / STB
    if op in (0xC0, 0xC2, 0xC3):
        m = {0xC0: 0, 0xC2: 2, 0xC3: 3}[op]
        d, n = decode_src(mem, pc, m, False); pc += n
        r = reg_name(mem[pc]); pc += 1
        return f"ST     {r}, {d}", pc - start
    if op in (0xC4, 0xC6, 0xC7):
        m = {0xC4: 0, 0xC6: 2, 0xC7: 3}[op]
        d, n = decode_src(mem, pc, m, True); pc += n
        r = reg_name(mem[pc]); pc += 1
        return f"STB    {r}, {d}", pc - start

    # 1-reg ops
    op1 = {
        0x01: "CLR", 0x02: "NOT", 0x03: "NEG", 0x05: "DEC", 0x06: "EXT", 0x07: "INC",
        0x11: "CLRB", 0x12: "NOTB", 0x13: "NEGB", 0x15: "DECB", 0x16: "EXTB", 0x17: "INCB",
        0xC8: "PUSH", 0xCC: "POP",
    }
    if op in op1:
        r = reg_name(mem[pc]); pc += 1
        return f"{op1[op]:6s} {r}", pc - start

    if op == 0xC9:
        w = mem[pc] | (mem[pc+1] << 8); pc += 2
        return f"PUSH   #0x{w:04X}", pc - start
    if op == 0xCA:
        r = reg_name(mem[pc]); pc += 1
        return f"PUSH   [{r}]", pc - start
    if op == 0xCB:
        r = mem[pc]
        if r & 1:
            off = s16(mem[pc+1] | (mem[pc+2] << 8)); pc += 3
            return f"PUSH   0x{off & 0xFFFF:04X}[{reg_name(r&0xFE)}]", pc - start
        else:
            off = s8(mem[pc+1]); pc += 2
            return f"PUSH   {off:+d}[{reg_name(r)}]", pc - start

    # Shifts
    sh = {0x08: "SHR", 0x09: "SHL", 0x0A: "SHRA", 0x0C: "SHRL", 0x0D: "SHLL", 0x0E: "SHRAL",
          0x18: "SHRB", 0x19: "SHLB", 0x1A: "SHRAB"}
    if op in sh:
        cnt = mem[pc]; r = reg_name(mem[pc+1]); pc += 2
        cstr = f"#{cnt}" if cnt < 16 else reg_name(cnt)
        return f"{sh[op]:6s} {r}, {cstr}", pc - start

    # JBC / JBS
    if 0x30 <= op <= 0x3F:
        bit = op & 7
        mnem = "JBC" if op < 0x38 else "JBS"
        r = reg_name(mem[pc]); disp = s8(mem[pc+1]); pc += 2
        return f"{mnem:6s} {r}.{bit}, 0x{(pc+disp)&0xFFFF:04X}", pc - start

    # Conditional jumps D0..DF
    jcc = {0xD0:"JNE",0xD1:"JNH",0xD2:"JGT",0xD3:"JNC",0xD4:"JNVT",0xD5:"JNV",0xD6:"JGE",0xD7:"JNE",
           0xD8:"JST",0xD9:"JH",0xDA:"JLE",0xDB:"JC",0xDC:"JVT",0xDD:"JV",0xDE:"JLT",0xDF:"JE"}
    if op in jcc:
        disp = s8(mem[pc]); pc += 1
        return f"{jcc[op]:6s} 0x{(pc+disp)&0xFFFF:04X}", pc - start

    if op == 0xE0:
        r = reg_name(mem[pc]); disp = s8(mem[pc+1]); pc += 2
        return f"DJNZ   {r}, 0x{(pc+disp)&0xFFFF:04X}", pc - start
    if op == 0xE1:
        r = reg_name(mem[pc]); disp = s8(mem[pc+1]); pc += 2
        return f"DJNZW  {r}, 0x{(pc+disp)&0xFFFF:04X}", pc - start
    if op == 0xE3:
        r = reg_name(mem[pc]); pc += 1
        return f"BR     [{r}]", pc - start
    if op == 0xE7:
        disp = s16(mem[pc] | (mem[pc+1] << 8)); pc += 2
        return f"LJMP   0x{(pc+disp)&0xFFFF:04X}", pc - start
    if op == 0xEF:
        disp = s16(mem[pc] | (mem[pc+1] << 8)); pc += 2
        return f"LCALL  0x{(pc+disp)&0xFFFF:04X}", pc - start
    if 0x20 <= op <= 0x2F:
        disp = ((op & 0x07) << 8) | mem[pc]
        if disp & 0x400: disp -= 2048
        pc += 1
        mnem = "SJMP" if op < 0x28 else "SCALL"
        return f"{mnem:6s} 0x{(pc+disp)&0xFFFF:04X}", pc - start

    simple = {
        0xF0:"RET", 0xF2:"PUSHF", 0xF3:"POPF", 0xF4:"PUSHA", 0xF5:"POPA",
        0xF6:"IDLPD", 0xF7:"TRAP", 0xF8:"CLRC", 0xF9:"SETC", 0xFA:"DI",
        0xFB:"EI", 0xFC:"CLRVT", 0xFD:"NOP", 0xFF:"RST",
    }
    if op in simple:
        return simple[op], pc - start

    if op == 0x0F: # NORML
        r1 = reg_name(mem[pc]); r2 = reg_name(mem[pc+1]); pc += 2
        return f"NORML  {r2}, {r1}", pc - start
    if op == 0xC1: # BMOV
        r1 = reg_name(mem[pc]); r2 = reg_name(mem[pc+1]); pc += 2
        return f"BMOV   {r2}, {r1}", pc - start
    if op == 0xCD: # BMOVI
        r1 = reg_name(mem[pc]); r2 = reg_name(mem[pc+1]); pc += 2
        return f"BMOVI  {r2}, {r1}", pc - start

    return f"DB     0x{mem[start]:02X}", 1

def disasm_range(mem, start, end):
    pc = start
    lines = []
    while pc < end:
        txt, ln = disasm_one(mem, pc)
        hx = " ".join(f"{mem[pc+i]:02X}" for i in range(ln))
        lines.append(f"{pc:04X}: {hx:<15s} {txt}")
        pc += ln
    return "\n".join(lines)

if __name__ == "__main__":
    import sys
    with open("/working_dir/c_6e4d95f58ca78c3a/user_uploaded_files/ttl=63d/user_uploaded/m31_405_internal_rom.bin", "rb") as f:
        irom = f.read()
    with open("/working_dir/c_6e4d95f58ca78c3a/downloads/motronic_405.bin", "rb") as f:
        erom = f.read()
    mem = bytearray(b'\xFF' * 0x10000)
    mem[0x2000:0x4000] = irom
    mem[0x8000:0x10000] = erom
    s = int(sys.argv[1], 16)
    e = int(sys.argv[2], 16)
    print(disasm_range(mem, s, e))
