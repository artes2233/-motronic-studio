"""An AEM 30-0300 on a pseudo-terminal: a line with the reading ten times a second. A new number on stdin changes it, "-" is the warm-up."""
import os, select, sys, tty
m, s = os.openpty(); tty.setraw(s); tty.setraw(m); print(os.ttyname(s), flush=True); v = '----'
while True:
    if select.select([sys.stdin], [], [], .1)[0]:
        w = sys.stdin.readline().strip()
        if not w: break
        v = '----' if w == '-' else w
    try: os.write(m, (v + '\r\n').encode())
    except BlockingIOError: pass
