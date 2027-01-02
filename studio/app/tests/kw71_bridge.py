"""The virtual ECU with its factory program behind a pseudo-terminal, in real time and in 1 ms steps, with the echo of a single-wire K-Line.
For tests/car_stock.cjs and car_diag_frame.cjs only. A pseudo-terminal carries no line level, so the slow wake-up address comes through a file: 0 = low, 1 = high.
Usage: kw71_bridge.py worker image file [adapter delay, ms]. MOTRONIC_MASK: another inner ROM (Motronic 1.3 and 1.7). Commands on stdin: start, kill, pedal N, load N, off, on, echo 0/1, wake 0/1, injectors X, fault PART 0/1, frame, rpm, sent, stop."""
import os, pathlib, select, subprocess, sys, time, tty
FW = pathlib.Path(__file__).resolve().parents[3]/'firmware'
image, level = sys.argv[2], sys.argv[3]; delay = float(sys.argv[4])/1000 if len(sys.argv) > 4 else 0
# the other programs: MOTRONIC_WORKER holds the arguments of their worker, for example "--meter d2a0" or "--v8 --meter c30c"
p = subprocess.Popen([sys.argv[1], *os.environ.get('MOTRONIC_WORKER', '').split(), '--rom', image if os.path.isabs(image) else str(FW/image), '--mask', os.environ.get('MOTRONIC_MASK') or str(FW/'7951/mask.bin')], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
def c(x): p.stdin.write(x + '\n'); p.stdin.flush(); return p.stdout.readline().strip()
master, slave = os.openpty(); tty.setraw(slave); tty.setraw(master); print(os.ttyname(slave), flush=True)
open(level, 'w').close(); seen, on, echo, wake, sent, rpm = 0, True, True, True, bytearray(), '0'
c('RUN_SLOTS 10'); due = time.monotonic(); late = []
log = open(os.environ['KW71_LOG'], 'w', 1) if 'KW71_LOG' in os.environ else None # every byte with its time, for a broken link
def note(way, d): log and log.write(f'{time.monotonic():.3f} {way} {d.hex()}\n')
def host(d): note('<', d); late.append((time.monotonic() + delay, d))
def heard(f): # what the ECU said meanwhile goes to the adapter, whoever asked for the frame
    out = next((t[5:] for t in f.split() if t.startswith('line=')), '')
    if out and on: host(bytes.fromhex(out))
    return f
while True:
    r = select.select([master, sys.stdin], [], [], max(0, due - time.monotonic()))[0]
    if master in r:
        d = os.read(master, 256); sent += d; note('>', d)
        if echo: host(d)
        if on: c(f'KSEND {d.hex()} 13750 0')
    if sys.stdin in r:
        w = sys.stdin.readline().split()
        if not w or w[0] == 'stop': break
        if w[0] == 'start': c('START_ENGINE')
        elif w[0] == 'kill': c('STOP_ENGINE')
        elif w[0] in ('pedal', 'load'): c(f'SET_{w[0].upper()} {w[1]}')
        elif w[0] == 'injectors': c(f'SET_HARDWARE {w[1]} 1 0 {w[2] if len(w) > 2 else 2.5}') # weaker injectors: the ECU's own lambda control must add fuel; then the litres of the engine
        elif w[0] == 'fault': c(f'SET_FAULT {w[1]} {w[2]}')
        elif w[0] in ('off', 'on'): on = w[0] == 'on'
        elif w[0] == 'echo': echo = w[1] == '1'
        elif w[0] == 'wake': wake = w[1] == '1'
        if w[0] == 'frame': due += .01 # a frame takes ten milliseconds of the ECU's time
        print(heard(c('RUN_SLOTS 1')) if w[0] == 'frame' else sent.hex() if w[0] == 'sent' else rpm if w[0] == 'rpm' else 'ok', flush=True)
    now = time.monotonic()
    if now >= due:
        with open(level) as f: f.seek(seen); new = f.read()
        seen += len(new)
        if '0' in new and echo: host(b'\0') # the adapter hears its own slow bits as rubbish
        step = ' '.join(f'{x} {i*10}' for i, x in enumerate(new)) if on and wake else ''
        late_by = now - due; n = min(20, 1 + int(late_by/.001)) # catch up in one go
        f = heard(c(f'RUN_US {n*1000} {step}')); due += n*.001
        if now - due > .3: due = now # the computer was busy: ECU time slips, nothing is skipped
        rpm = next((t[4:] for t in f.split() if t.startswith('rpm=')), rpm)
    while late and late[0][0] <= time.monotonic(): os.write(master, late.pop(0)[1])
