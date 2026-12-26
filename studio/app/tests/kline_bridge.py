"""The virtual ECU behind a pseudo-terminal, in real time, with the echo of a single-wire K-Line. For tests/car.cjs only.
Prints the port name, then answers simple commands on stdin: start, kill, pedal N, load N, off, on, echo 0/1, sent, stop."""
import os, pathlib, select, subprocess, sys, termios, time, tty
FW = pathlib.Path(__file__).resolve().parents[3]/'firmware/7951'
baud, image = int(sys.argv[2]), sys.argv[3]
p = subprocess.Popen([sys.argv[1], '--rom', str(FW/image), '--mask', str(FW/'mask.bin')], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
def c(x): p.stdin.write(x + '\n'); p.stdin.flush(); return p.stdout.readline().strip()
master, slave = os.openpty(); tty.setraw(slave); tty.setraw(master); print(os.ttyname(slave), flush=True)
c('RUN_SLOTS 10'); on, echo, sent, buf, due = True, True, bytearray(), b'', time.monotonic()
bit, gap = 120000000 // baud, 48000 if baud == 14400 and 'R3' in image else 0
def live(us):
    out = next((t[5:] for t in c(f'RUN_US {us}').split() if t.startswith('line=')), '')
    if out and on: os.write(master, bytes.fromhex(out))
while True:
    r = select.select([master, sys.stdin], [], [], max(0, due - time.monotonic()))[0]
    if master in r:
        d = os.read(master, 256); sent += d
        # the ECU first lives up to this moment: a question that comes three milliseconds after an answer must reach it three milliseconds after
        late = int((time.monotonic() - (due - .01)) * 1e6)
        if late >= 500: live(min(late, 10000)); due += min(late, 10000) / 1e6
        if echo: os.write(master, d)
        if on: c(f'KSEND {d.hex()} {bit} {gap}')
    if sys.stdin in r:
        w = sys.stdin.readline().split()
        if not w or w[0] == 'stop': break
        if w[0] == 'start': c('START_ENGINE')
        elif w[0] == 'kill': c('STOP_ENGINE')
        elif w[0] in ('pedal', 'load'): c(f'SET_{w[0].upper()} {w[1]}')
        elif w[0] in ('off', 'on'): on = w[0] == 'on'
        elif w[0] == 'echo': echo = w[1] == '1'
        print(sent.hex() if w[0] == 'sent' else 'ok', flush=True)
    if time.monotonic() >= due:
        due = max(due + .01, time.monotonic() - .2); live(10000) # ten milliseconds of the ECU's life at a time, about what a USB adapter hands over
