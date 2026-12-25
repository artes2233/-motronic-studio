"""The owner's virtual 413 / 404 / 484 behind a pseudo-terminal, in real time, with the echo of a single-wire K-Line. For tests/car_frame.cjs only.
Prints the port name, then answers simple commands on stdin: vm <line for the virtual ECU>, ask <payload>, off, on, sent, stop."""
import os, select, subprocess, sys, time, tty
exe, baud, image = sys.argv[1], int(sys.argv[2]), sys.argv[3]
new = 'vm404' in exe
p = subprocess.Popen([exe, image], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
def c(x): p.stdin.write(x + '\n'); p.stdin.flush(); return p.stdout.readline().strip()
def put(d): c(f'rxb {1e6 / baud:.2f} n {d.hex()}' if new else f'rx {1e7 / baud:.0f} {d.hex()}')
def ask(p): # another tester on the same wire, used by the test to change the ECU's RAM copy
    put(b'\xa5'); c('run 60'); x = s = len(p)
    for b in p: x ^= b; s += b
    c('tx'); put(bytes([0x3C, len(p)]) + p + bytes([s & 255, x])); c('run 300'); return bytes(int(t.split(':')[1], 16) for t in c('tx').split()).hex()
master, slave = os.openpty(); tty.setraw(slave); tty.setraw(master); print(os.ttyname(slave), flush=True)
c('echo 0'); c('adc 5 180'); c('run 500'); on, sent, due, step = True, bytearray(), time.monotonic(), .01
while True:
    r = select.select([master, sys.stdin], [], [], max(0, due - time.monotonic()))[0]
    if master in r:
        d = os.read(master, 256); sent += d; os.write(master, d)
        if on: put(d)
    if sys.stdin in r:
        w = sys.stdin.readline().strip()
        if w in ('', 'stop'): break
        out = 'ok'
        if w.startswith('vm '): out = c(w[3:]) or 'ok'
        elif w.startswith('ask '): out = ask(bytes.fromhex(w[4:])) or '-'
        elif w == 'sent': out = sent.hex()
        elif w in ('off', 'on'): on = w == 'on'
        print(out, flush=True)
    if time.monotonic() >= due:
        c('run %d' % (step * 1000)); due = max(due + step, time.monotonic() - .2)
        t = bytes(int(x.split(':')[1], 16) for x in c('tx').split())
        if t and on: os.write(master, t)
