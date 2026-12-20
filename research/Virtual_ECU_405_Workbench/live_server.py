"""Local HTTP bridge exposing real 80C196KB ecu_live processor to panel.html.

Endpoints:
  GET  /            -> serves panel.html
  POST /api/step    -> JSON {step_ms, rpm, adc0, adc2, adc3, mux1, adc6, mux0}
                       returns real 80C196KB JSON (cd, ae, d2, spd, b6, r9e, cf,
                       r44de, r44e2, r4114, r455a, r44d8, c1, hso_events, pin_toggles, cam_peak)
  POST /api/reset   -> restarts ecu_live process
"""
import json, os, subprocess, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HZ = 8_000_000
LOCK = threading.Lock()
PROC = None


def _start_proc(rom=None):
    global PROC
    if PROC and PROC.poll() is None:
        try:
            PROC.stdin.write("QUIT\n")
            PROC.stdin.flush()
            PROC.wait(timeout=2)
        except Exception:
            PROC.kill()
    exe = ROOT / ('ecu_live.exe' if os.name == 'nt' else 'ecu_live')
    rom_path = Path(rom) if rom else (ROOT / '7951.bin')
    PROC = subprocess.Popen(
        [str(exe), str(rom_path), str(ROOT / 'mask.bin')],
        cwd=ROOT, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE
    )
    ready = json.loads(PROC.stdout.readline())
    if ready.get('ready') != 1:
        raise RuntimeError(f'ecu_live failed to start: {ready}')


def step_ecu(body: dict) -> dict:
    with LOCK:
        if PROC is None or PROC.poll() is not None:
            _start_proc()
        step_ticks = max(8000, min(8_000_000, round(float(body.get('step_ms', 100)) * HZ / 1000.0)))
        rpm = max(0.0, min(8000.0, float(body.get('rpm', 850.0))))
        a0 = int(body.get('adc0', 117)) & 1023
        a2 = int(body.get('adc2', 0)) & 1023
        a3 = int(body.get('adc3', 822)) & 1023
        m1 = int(body.get('mux1', 260)) & 1023
        a6 = int(body.get('adc6', 360)) & 1023
        m0 = int(body.get('mux0', 300)) & 1023
        cmd = f"STEP {step_ticks} {rpm:.2f} {a0} {a2} {a3} {m1} {a6} {m0}\n"
        PROC.stdin.write(cmd)
        PROC.stdin.flush()
        return json.loads(PROC.stdout.readline())


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, code, obj):
        raw = json.dumps(obj).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path in ('/', '/panel.html'):
            data = (ROOT / 'panel.html').read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self._send_json(404, {'error': 'not_found'})

    def do_POST(self):
        try:
            length = int(self.headers.get('Content-Length', '0'))
            body = json.loads(self.rfile.read(length).decode('utf-8')) if length > 0 else {}
            if self.path == '/api/step':
                self._send_json(200, step_ecu(body))
                return
            if self.path == '/api/reset':
                with LOCK:
                    _start_proc()
                self._send_json(200, {'reset': True})
                return
            self._send_json(404, {'error': 'not_found'})
        except Exception as e:
            self._send_json(500, {'error': str(e)})

    def log_message(self, fmt, *args):
        pass


if __name__ == '__main__':
    port = int(os.environ.get('PORT', '8765'))
    _start_proc()
    srv = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    print(f'live_server.py listening on http://127.0.0.1:{port} (ecu_live 7951.bin ready)')
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        with LOCK:
            if PROC and PROC.poll() is None:
                PROC.stdin.write('QUIT\n'); PROC.stdin.flush(); PROC.wait(timeout=2)
