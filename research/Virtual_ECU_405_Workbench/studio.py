import base64, json, os, secrets, subprocess, tempfile, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from bench import META, ROOT, pins, rom_diff_info, run

token = secrets.token_hex(16)
url = ''

def experiment(speed, raw, channel=1, long=False, patch_name=None, patch_b64=None, adc0=None, adc2=None, adc3=None):
    if type(speed) != int or type(raw) != int or type(channel) != int:
        raise ValueError('speed, raw and channel must be ints')
    for a in (adc0, adc2, adc3):
        if a is not None and (type(a) != int or not 0 <= a <= 1023):
            raise ValueError('ADC values must be int 0..1023')
    if type(long) != bool:
        raise ValueError('long must be bool')
    tmp_path = None
    try:
        if patch_b64:
            rom_bytes = base64.b64decode(patch_b64, validate=True)
            info = rom_diff_info(rom_bytes)
            fd, tmp_name = tempfile.mkstemp(suffix='.bin', prefix='vecu405_')
            os.close(fd)
            tmp_path = Path(tmp_name)
            tmp_path.write_bytes(rom_bytes)
            source = 'VM_PATCH' if not info['is_stock'] else 'VM_STOCK'
            label = str(patch_name or 'patch.bin')[:80]
        else:
            info = rom_diff_info((ROOT / '7951.bin').read_bytes())
            source = 'VM_STOCK'
            label = '7951.bin (stock)'
        rows, wire, end = run(speed / 100, channel, raw, long=long, rom_path=tmp_path, adc0=adc0, adc2=adc2, adc3=adc3)
        return dict(
            source=source,
            patch_name=label,
            patch_info=info,
            speed=speed,
            raw=raw,
            channel=channel,
            adc0=adc0,
            adc2=adc2,
            adc3=adc3,
            long=long,
            rows=rows,
            wire=wire,
            closed=end,
            hso_hw=getattr(run, 'last_hso_hw', None),
            hashes=pins,
            profile=META['sha256'],
        )
    finally:
        if tmp_path and tmp_path.exists():
            tmp_path.unlink()

class Page(BaseHTTPRequestHandler):
    def reply(self, kind, data):
        self.send_response(200)
        self.send_header('Content-Type', kind + '; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path != '/' + token:
            return self.send_error(404)
        self.reply('text/html', (ROOT / 'panel.html').read_bytes())

    def do_POST(self):
        ctype = (self.headers.get('Content-Type') or '').split(';')[0].strip().lower()
        if self.path != '/' + token or self.headers.get('Origin') != url or ctype != 'application/json':
            return self.send_error(403)
        try:
            n = int(self.headers.get('Content-Length', 0))
            if not 1 <= n <= 120_000:
                raise ValueError('payload size out of range')
            payload = json.loads(self.rfile.read(n))
            if not isinstance(payload, dict):
                raise ValueError('JSON object expected')
            data = experiment(**payload)
        except Exception as e:
            print('ERR:', e)
            return self.send_error(422)
        self.reply('application/json', json.dumps(data).encode())

if __name__ == '__main__':
    os.chdir(ROOT)
    bin_name = 'ecu.exe' if os.name == 'nt' else 'ecu'
    subprocess.run(['g++', '-std=c++17', '-O2', '-fwrapv', 'ecu.cpp', '-o', bin_name], check=True)
    server = ThreadingHTTPServer(('127.0.0.1', 0), Page)
    url = 'http://127.0.0.1:' + str(server.server_port)
    print(url + '/' + token, flush=True)
    webbrowser.open(url + '/' + token)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
