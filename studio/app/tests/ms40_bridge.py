"""The owner's virtual MS40 behind a pseudo-terminal, in real time, with the echo of a single-wire K-Line. For tests/car_frame.cjs only.
Same commands as frame_bridge.py: vm rpm <n> <air>, ask <payload>, off, on, sent, stop."""
import os, select, sys, time, tty
sys.path.insert(0, sys.argv[1])
from engine import *
from fast import Fast, frame
baud, image = int(sys.argv[2]), sys.argv[3]
e = boot(image); g = Engine(e, 900, 40); g.on = False; q = Fast(e, round(750000 / baud) - 1)
master, slave = os.openpty(); tty.setraw(slave); tty.setraw(master); print(os.ttyname(slave), flush=True)
seen = L.emu_txn(e.e); on, sent, start, base = True, bytearray(), time.monotonic(), e.now
def out():
    global seen
    d = bytes(L.emu_txb(e.e, i) for i in range(seen, L.emu_txn(e.e))); seen += len(d); return d
while True:
    ahead = (e.now - base) / MS / 1000 - (time.monotonic() - start)
    r = select.select([master, sys.stdin], [], [], max(0, ahead))[0]
    if master in r:
        d = os.read(master, 256); sent += d; os.write(master, d)
        if on: q.send(d)
    if sys.stdin in r:
        w = sys.stdin.readline().split()
        if not w or w[0] == 'stop': break
        a = 'ok'
        if w[0] == 'vm': g.rpm, g.air, g.on = int(w[2]), int(w[3]), True
        elif w[0] == 'ask': q.byte(0xA5); e.run(60); out(); q.send(frame(bytes.fromhex(w[1]))); e.run(400); a = out().hex() or '-'
        elif w[0] == 'sent': a = sent.hex()
        else: on = w[0] == 'on'
        print(a, flush=True)
    if (e.now - base) / MS / 1000 <= time.monotonic() - start: e.run(8)
    t = out()
    if t and on: os.write(master, t)
