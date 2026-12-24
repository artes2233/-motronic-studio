#!/usr/bin/env python3
"""Zero Cal R3 on the virtual ECU, over the wire: enter with the engine off, read, edit while running, poll under load.
Usage: test_zero_cal.py <worker>. No COM port is opened. A pass here says nothing about a real ECU."""
import pathlib, random, re, subprocess, sys
from functools import reduce
ROOT = pathlib.Path(__file__).resolve().parents[2]; FW = ROOT/'firmware/7951'; STOCK = (FW/'7951.bin').read_bytes()
ram = lambda off: off - 0x6A00 + 0x5000

class Ecu:
    def __init__(s, image, baud):
        s.p = subprocess.Popen([sys.argv[1], '--rom', str(image), '--mask', str(FW/'mask.bin')], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        s.byte, s.gap, s.retries = 120000000 // baud, 0 if baud == 2400 else 48000, 0
    def c(s, x): s.p.stdin.write(x + '\n'); s.p.stdin.flush(); return s.p.stdout.readline().strip()
    def run(s, n): return dict(re.findall(r'(\w+)=(\S+)', s.c(f'RUN_SLOTS {n}')))
    def line(s, data, slots): return bytes.fromhex(s.c(f"KLINE {data.hex() or '-'} {s.byte} {s.gap} {slots}")[6:])
    def ask(s, payload, reply):
        f = bytes(payload) + bytes([reduce(lambda a, b: a ^ b, payload)])
        return s.line(f, int((len(f) * (s.byte + s.gap) + reply * (s.byte + 30000)) / 480000) + 4)
    def read(s, a, n):
        for t in range(6):
            if t: s.retries += 1; s.line(b'', 8)
            r = s.ask([82, a & 255, a >> 8, n], n + 5)
            for i in range(len(r) - n - 4):
                q = r[i:i + n + 5]
                if q[:4] == bytes([0x5B, a & 255, a >> 8, n]) and sum(q[1:-1]) & 255 == q[-1]: return q[4:-1]
    def write(s, a, d):
        for t in range(6):
            if t: s.line(b'', 8)
            s.ask([66, a & 255, a >> 8, len(d)] + list(d), 0)
            if s.read(a, len(d)) == bytes(d): return True
        return False
    def table(s, off, n, f): return all(s.write(ram(a), bytes(max(0, min(255, round(f(v)))) for v in STOCK[a:min(a + 16, off + n)])) for a in range(off, off + n, 16))

for baud in (2400, 14400):
    image = FW/f'zero_cal_r3/7951_ZERO_CAL_R3_{baud}.bin'; e = Ecu(image, baud); ok = lambda t: print('PASS', baud, t, flush=True)
    e.run(20); assert e.read(0x5000, 4) is None; ok('silent before A5')
    for _ in range(10): e.line(b'\xa5', 2)
    e.line(b'', 6); assert e.read(0x5000, 4) == bytes.fromhex('00eab400'); ok('enters online with the engine off')
    assert e.read(0xFF9D, 7) == b'ZCAL-R3'; ok('version mark ZCAL-R3')
    got = b''.join(e.read(a, min(32, 0x5ECE - a)) for a in range(0x5000, 0x5ECE, 32)); assert got == STOCK[0x6A00:0x78CE]; ok('whole window equals the stock calibration')
    was = e.read(0x5ECE, 2); assert not e.write(0x5ECE, [1, 2]) and e.read(0x5ECE, 2) == was; ok('map pointers are locked')
    e.c('SET_FAULT lambda 1'); e.c('START_ENGINE'); e.run(300); e.c('SET_PEDAL 15'); e.c('SET_LOAD 50'); a = float(e.run(200)['ign'])
    assert e.table(0x7445, 192, lambda v: v + 4); d = float(e.run(80)['ign']) - a; assert abs(d - 3) < 1.6, d; ok(f'spark table +3.0 moves the running engine by {d:.2f}')
    assert e.table(0x7445, 192, lambda v: v); a = float(e.run(80)['lambda_afr']); assert e.table(0x711C, 192, lambda v: v * 1.1); b = float(e.run(80)['lambda_afr']); assert 1.05 < a / b < 1.15; ok(f'fuel table +10 %: AFR {a:.1f} -> {b:.1f}')
    # telemetry bytes new in R3: idle valve command and the oxygen sensor, against the drive and the voltage seen on the bench
    e.table(0x711C, 192, lambda v: v); worst = [0, 0]; n = 0
    for pedal in (0, 8, 15):
        e.c(f'SET_PEDAL {pedal}'); e.run(100)
        for _ in range(6):
            r = e.ask([67, 3, 1], 26); i = r.find(b'\xaa\x55')
            if i < 0 or len(r) < i + 26: e.line(b'', 8); continue
            q = r[i:i + 26]; f = e.run(1); n += 1
            worst[0] = max(worst[0], abs(25.9 + .249 * q[23] - float(f['idle_share']))); worst[1] = max(worst[1], abs(q[24] * .005 - int(f['adc'].split(',')[2]) * .00125))
    print('    telemetry', n, 'frames, worst error: idle', round(worst[0], 1), '%, lambda', round(worst[1], 3), 'V'); assert n > 8 and worst[0] < 6
    r = random.Random(1); n = e.retries = 0
    for _ in range(40):
        p = r.choice([0, 5, 12, 20, 40, 70, 100]); e.c(f'SET_PEDAL {p}'); e.c(f'SET_LOAD {0 if p == 0 else 40 if p < 20 else r.choice([60, 120, 180])}')
        for _ in range(4): n += 1; assert e.read(0x5000 + r.randrange(3700), 32) is not None
        e.run(25)
    f = e.run(1); assert f['resets'] == '0' and f['wd_resets'] == '0' and float(f['rpm']) > 300; ok(f'{n} reads under load, {e.retries} repeats, no restarts'); e.c('BYE')
