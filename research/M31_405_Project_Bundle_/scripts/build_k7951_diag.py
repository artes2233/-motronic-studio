"""Build bench diagnostic 64K BIN for K7951_AFR.exe:
- Immediate UART init (2400 8N1, div=77) in boot (does not block on 0x5000 copy)
- Drains 40th TX byte echo in txdone before resetting NT=0
- Non-blocking 4-bank SRAM test (0x4148, 0x4948, 0x5148, 0x5948 -> 0x4C60..0x4C66)
- Reports 4 bank readbacks in diag.Text fields (457C, 44CC, R8C, 4554) + live MAF_ADC in 0x4C50
"""
from pathlib import Path
import struct, json

BASE_DIR = Path(__file__).resolve().parent
BENCH_BIN = BASE_DIR / "k7951_bench" / "K7951_BENCH_64K.bin"
BUILD_JSON = BASE_DIR / "k7951_bench" / "build.json"
OUT_BIN = BASE_DIR.parent / "output" / "K7951_BENCH_DIAG_64K.bin"

def w(v): return struct.pack("<H", v & 0xFFFF)
def u(b, i): return int.from_bytes(b[i:i+2], "little")
def rel(op, p, q): return bytes([op]) + w(q - p - 3)

def seal(b):
    b[0x799c:0x799e] = (sum(b[0x6a00:0x799c]) & 0xFFFF).to_bytes(2, "big")
    b[0x7ffc:0x7ffe] = w(sum(b[:0x6a00]))
    return bytes(b) * 2

class Asm:
    def __init__(self):
        self.b = bytearray()
        self.labels = {}
        self.fix = []
    @property
    def pc(self): return 0xf9a0 + len(self.b)
    def emit(self, *args):
        for x in args:
            self.b.extend(x if isinstance(x, (bytes, bytearray)) else [x])
    def label(self, name):
        assert name not in self.labels, name
        self.labels[name] = self.pc
    def j(self, name, op=0xe7):
        self.emit(op)
        self.fix.append((len(self.b), name, 2))
        self.emit(0, 0)
    def br(self, op, name, *args):
        self.emit(op, *args)
        self.fix.append((len(self.b), name, 1))
        self.emit(0)
    def finish(self):
        for k, n, size in self.fix:
            v = (self.labels[n] if isinstance(n, str) else n) - (0xf9a0 + k + size)
            if size == 1 and not -128 <= v <= 127:
                raise ValueError((n, v))
            self.b[k:k+size] = w(v)[:size]
        assert self.pc <= 0xfdc6, hex(self.pc)
        return self.b

CUR, ACT, NR, NT, CRC, TICK = 0x4c00, 0x4c02, 0x4c04, 0x4c06, 0x4c08, 0x4c0a
RX, TX = 0x4c10, 0x4c20
T0, T1, T2, T3 = 0x4c60, 0x4c62, 0x4c64, 0x4c66

def generate(div=77):
    a = Asm(); e = a.emit; L = a.label; j = a.j; b = a.br
    def ld(r, n): e(0xa1, w(n), r)
    def lb(r, n): e(0xb1, n, r)
    def get(r, p, byte=False): e(0xb3 if byte else 0xa3, 1, w(p), r)
    def put(r, p, byte=False): e(0xc7 if byte else 0xc3, 1, w(p), r)
    def cb(r, n): e(0x99, n, r)
    def cmp(r, n): e(0x89, w(n), r)
    def feed(): lb(10, 30); lb(10, 225)
    def call(n): j(n, 0xef)

    L("boot")
    feed()
    ld(0x1c, 0xffff); put(0x1c, 0x4c50)
    put(0, CUR); put(0, ACT); put(0, NR); put(0, NT)
    # 4-bank SRAM probe (CC151 already initialized before 0x86EB)
    ld(0x1c, 0x1111); put(0x1c, 0x4148)
    ld(0x1c, 0x2222); put(0x1c, 0x4948)
    ld(0x1c, 0x3333); put(0x1c, 0x5148)
    ld(0x1c, 0x4444); put(0x1c, 0x5948)
    get(0x1c, 0x4148); put(0x1c, T0)
    get(0x1c, 0x4948); put(0x1c, T1)
    get(0x1c, 0x5148); put(0x1c, T2)
    get(0x1c, 0x5948); put(0x1c, T3)
    # Immediate UART init (2400 8N1 for div=77)
    e(0x71, 0xbf, 8, 0x71, 0xbf, 9)
    lb(14, div); lb(14, 128); lb(17, 9)
    j(0x86f1)

    L("service")
    feed()
    regs = range(0x1c, 0x28, 2)
    for r in regs: e(0xc8, r)
    call("ready")
    for r in reversed(regs): e(0xcc, r)
    j(0xbd31)

    L("ready")
    e(0xb0, 17, 0x26)  # R26 = SP_STAT
    get(0x20, NT); cmp(0x20, 0); b(0xdf, "rx")
    b(0x33, "idle", 0x26)  # JBC R26.3 (TI=0 -> idle)
    cmp(0x20, 41); b(0xdb, "txdone")
    e(0xb3, 0x21, w(TX - 1), 0x24, 0xb0, 0x24, 7)  # SBUF = TX[NT-1]
    cmp(0x20, 39); b(0xdb, "sent")
    get(0x1c, CRC); call("crc"); put(0x1c, CRC); put(0x1c, TX + 38)
    L("sent")
    e(0x07, 0x20); put(0x20, NT)
    L("idle"); e(0xf0)

    L("txdone")
    put(0, NT)
    e(0xb0, 7, 0x24)  # drain 40th TX byte echo from SBUF (R07)
    e(0xf0)

    L("rx")
    b(0x36, "idle", 0x26)  # JBC R26.6 (RI=0 -> idle)
    e(0xb0, 7, 0x24)       # R24 = SBUF
    b(0x3a, "bad", 0x26)   # JBS R26.2 (FE)
    b(0x3c, "bad", 0x26)   # JBS R26.4 (OE)
    get(0x20, NR); get(0x22, TICK); e(0x48, 0x22, 10, 0x22); put(10, TICK)
    cmp(0x22, 12000); b(0xd3, "timeok"); e(1, 0x20)
    L("timeok")
    cmp(0x20, 10); b(0xdb, "bad"); cmp(0x20, 0); b(0xd7, "next")
    cb(0x24, 0xd5); b(0xd7, "bad")
    ld(0x1c, 0xffff); put(0x1c, CRC)
    L("next")
    e(0xc7, 0x21, w(RX), 0x24)
    get(0x1c, CRC); call("crc"); put(0x1c, CRC)
    e(7, 0x20); cmp(0x20, 10); b(0xdf, "packet"); put(0x20, NR); e(0xf0)

    L("bad"); put(0, NR); e(0xf0)

    L("packet")
    put(0, NR); cmp(0x1c, 0); b(0xd7, "bad")
    get(0x20, RX + 2); put(0x20, TX + 2)
    get(0x20, RX + 4); put(0x20, TX + 4)
    get(0x22, RX + 6); get(0x24, RX); e(0x01, 0x26)
    cb(0x21, 0x97); b(0xd7, "invalid")
    cb(0x25, 0); b(0xdf, "poll")
    cb(0x25, 3); b(0xdf, "poll")
    cb(0x25, 1); b(0xd7, "invalid")
    # op == 1: read stock ROM so K7951_AFR.exe Scan() completes cleanly
    e(0x11, 0x21); get(0x1e, RX + 3, True)
    cb(0x1e, 0); b(0xdf, "maf")
    cb(0x1e, 1); b(0xdf, "kti")
    cb(0x1e, 2); b(0xd7, "invalid")
    cmp(0x20, 5); b(0xdb, "invalid")
    e(0x65, w(0xef71), 0x20)
    e(0xae, 0x20, 0x26); j("reply")

    L("kti")
    cmp(0x20, 0); b(0xd7, "invalid")
    ld(0x20, 0xea16); e(0xa2, 0x20, 0x26); j("reply")

    L("maf")
    e(0x64, 0x20, 0x20, 0x65, w(0xebfc), 0x20)
    e(0xa2, 0x20, 0x26); j("reply")

    L("invalid"); lb(0x25, 0xff)
    L("poll")
    L("reply")
    lb(0x24, 0xd6); put(0x24, TX); put(0x26, TX + 6)
    ld(0x20, TX + 8)
    # 9 words -> slots 0..2, 3..8 (bytes/words):
    # slot0(4472), slot1(T0=0x4148), slot2(T1=0x4948), 4006, 4648, 4642, 4C50(MAF_ADC), 5016, ACT(0)
    for p in [0x4472, T0, T1, 0x4006, 0x4648, 0x4642, 0x4c50, 0xea16, ACT]:
        get(0x22, p); e(0xc2, 0x21, 0x22)
    for r in [0xcd, 0xd2, 0xcb, 0xd4, 0xd5, 0xd0]:
        e(0xc6, 0x21, r)
    # slot18(R8C -> T2=0x5148), slot19(4554 -> T3=0x5948), R8B6, 46C6
    get(0x22, T2); e(0xc2, 0x21, 0x22)
    get(0x22, T3); e(0xc2, 0x21, 0x22)
    e(0xc6, 0x21, 0xb6)
    get(0x22, 0x46c6, True); e(0xc6, 0x21, 0x22)
    ld(0x1c, 0xffff); put(0x1c, CRC); ld(0x20, 1); put(0x20, NT); e(0xf0)

    L("crc")
    e(0x94, 0x24, 0x1c); lb(0x1e, 8)
    L("bit"); e(8, 1, 0x1c); b(0xd3, "skip"); e(0x85, w(0xa001), 0x1c)
    L("skip"); b(0xe0, "bit", 0x1e); e(0xf0)

    L("adc")
    put(0x46, 0x4c50); e(0x64, 0x46, 0x46); j(0xdac4)
    return a

def main():
    raw = BENCH_BIN.read_bytes()
    assert len(raw) == 65536 and raw[:32768] == raw[32768:]
    rom = bytearray(raw[:32768])
    info = json.loads(BUILD_JSON.read_text())

    # Revert all K7951_BENCH patches back to clean 1267357951
    for pc_str, (old_hex, new_hex) in info["patches"].items():
        pc = int(pc_str, 16)
        i = pc - 0x8000
        old_b = bytes.fromhex(old_hex)
        new_b = bytes.fromhex(new_hex)
        assert rom[i:i+len(new_b)] == new_b, f"Mismatch at {pc_str}"
        rom[i:i+len(old_b)] = old_b
    rom[0x79a0:0x7dd6] = b"\xff" * 0x436

    a = generate(div=77)
    payload = a.finish()
    rom[0x79a0:0x79a0+len(payload)] = payload

    # Apply only boot, service, UART-disable (stock diag calls), and adc hook
    def patch(pc, old, new):
        i = pc - 0x8000
        assert rom[i:i+len(old)] == old and len(old) == len(new), hex(pc)
        rom[i:i+len(old)] = new

    for pc, name in [(0x86eb, "boot"), (0xbd2b, "service")]:
        patch(pc, bytes.fromhex("b11e0ab1e10a"), rel(0xe7, pc, a.labels[name]) + b"\xfd" * 3)
    for pc in (0x8ce8, 0x8d2a, 0xc07f):
        patch(pc, rel(0xef, pc, 0x2f9a) + rel(0xef, pc + 3, 0x219a), bytes([0xfd]) * 6)
    patch(0xdac1, bytes.fromhex("644646"), rel(0xe7, 0xdac1, a.labels["adc"]))

    out = seal(rom)
    OUT_BIN.write_bytes(out)
    print(f"Built {OUT_BIN} ({len(out)} B), payload={len(payload)} B, cal=0x{out[0x799c:0x799e].hex()}, code=0x{u(out, 0x7ffc):04X}")
    print("Labels:", {k: hex(v) for k, v in a.labels.items()})

if __name__ == "__main__":
    main()
