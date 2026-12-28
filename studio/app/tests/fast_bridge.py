"""The virtual ECU with its factory program behind a pseudo-terminal, for the fast mode (187500 baud). For tests/car_fast.cjs only.
Real time in steps of 1 ms, the echo of a single-wire K-Line, and a USB adapter that hands over what it heard only every DELAY ms or 62 bytes, as an FTDI chip does.
Usage: fast_bridge.py worker image meter|- DELAY [--v8]. Commands on stdin: start, kill, pedal N, load N, hold RPM, off, on, echo 0/1, noise N, deaf N, truth, forget, fault PART 0/1, rpm, sent, stop."""
import os, pathlib, random, select, subprocess, sys, time, tty
FW = pathlib.Path(__file__).resolve().parents[3]/'firmware'
worker, image, meter, delay = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])/1000
p = subprocess.Popen([worker, '--rom', str(FW/image), '--mask', str(FW/'7951/mask.bin')] + ([] if meter == '-' else ['--meter', meter]) + sys.argv[5:], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
def c(x): p.stdin.write(x + '\n'); p.stdin.flush(); return p.stdout.readline().strip()
master, slave = os.openpty(); tty.setraw(slave); tty.setraw(master); print(os.ttyname(slave), flush=True)
c('RUN_SLOTS 10'); on, echo, noise, deaf, sent, rpm, usb = True, True, 0, 0, bytearray(), '0', bytearray(); due = flush = time.monotonic(); rnd = random.Random(1)
log = open(os.environ['FAST_LOG'], 'w', 1) if 'FAST_LOG' in os.environ else None
def host(d):
    global noise
    if noise and d and rnd.random() < .02: noise -= 1; d = d[1:] # a byte the adapter lost
    usb.extend(d)
while True:
    r = select.select([master, sys.stdin], [], [], max(0, due - time.monotonic()))[0]
    if master in r:
        d = os.read(master, 256); sent += d; log and log.write(f'{time.monotonic():.3f} > {d.hex()}\n')
        if echo: host(d)
        if on and deaf and rnd.random() < .06: deaf -= 1 # a byte the ECU did not hear
        elif on: c(f'KSEND {d.hex()} 704 0')
    if sys.stdin in r:
        w = sys.stdin.readline().split()
        if not w or w[0] == 'stop': break
        if w[0] == 'start': c('START_ENGINE')
        elif w[0] == 'kill': c('STOP_ENGINE')
        elif w[0] in ('pedal', 'load'): c(f'SET_{w[0].upper()} {w[1]}')
        elif w[0] == 'hold': c(f'SET_RPM {w[1]}') # a dyno that keeps the speed, 0 = lets go
        elif w[0] == 'fault': c(f'SET_FAULT {w[1]} {w[2]}')
        elif w[0] == 'fuel': c(f'SET_KNOCK {w[1]}')
        elif w[0] in ('off', 'on'): on = w[0] == 'on'
        elif w[0] == 'echo': echo = w[1] == '1'
        elif w[0] == 'noise': noise = int(w[1])
        elif w[0] == 'deaf': deaf = int(w[1])
        elif w[0] == 'truth': # what the board and the engine have at this moment, past the wire
            truth = dict(t.split('=', 1) for t in c('RUN_SLOTS 1').split() if '=' in t); host(bytes.fromhex(truth.get('line', ''))); due += .04
        elif w[0] == 'forget': sent.clear()
        print(sent.hex() if w[0] == 'sent' else rpm if w[0] == 'rpm' else ' '.join([truth['ecu_fuel_word'], truth['iac'], truth['air_gs'], *truth['adc'].split(',')]) if w[0] == 'truth' else str(deaf) if w[0] == 'left' else 'ok', flush=True)
    now = time.monotonic()
    if now >= due:
        n = min(20, 1 + int((now - due)/.001)); f = c(f'RUN_US {n*1000}'); due += n*.001
        if now - due > .3: due = now # the computer was busy: ECU time slips, nothing is skipped
        for t in f.split():
            if t.startswith('rpm='): rpm = t[4:]
            elif t.startswith('line=') and on: host(bytes.fromhex(t[5:]))
    if usb and (len(usb) >= 62 or time.monotonic() - flush >= delay):
        os.write(master, usb); log and log.write(f'{time.monotonic():.3f} < {usb.hex()}\n'); usb.clear()
    if not usb: flush = time.monotonic()
