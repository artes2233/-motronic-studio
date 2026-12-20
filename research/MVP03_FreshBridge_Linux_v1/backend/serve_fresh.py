#!/usr/bin/env python3
"""Local-only Motronic B25 stock VM launcher; no hardware interfaces."""
import argparse
import fresh_bridge
import csv
import hashlib
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler,HTTPServer
import importlib.util
import io
import json
from pathlib import Path
import resource
import secrets
import signal
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parent
PINS={
    'mux_runner':'756b7145c0a8c6fc8ec4cbdfc607638c359a474ebf764a34ff7c69c8cdd48273',
    'live_runner':'01e9c89ab25651a7e91e43aaed4bacdf4554175b5148c284caeb1026e6de671f',
    'runner':'d6569ae30fbcee48a554e03072b24498c88a0a41f5c2888953983a6a218c5c07',
    'renderer':'79115fe2045997a4b84b51b675c076e816194e2e08bf215efd8cb2e776488af7',
    'rom':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
    'mask':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
}
local_api_spec=importlib.util.spec_from_file_location('_motronic_live_api',ROOT/'live_api.py')
local_api=importlib.util.module_from_spec(local_api_spec);local_api_spec.loader.exec_module(local_api)
MAP_HASH='33d5e0336e09dcdf054d610a1a76056e139456d42fd2c5ebc7aed6620e1cd3b5'
def map_bytes():
    with (ROOT/'map_preview.json').open('rb') as f:data=f.read(262145)
    if len(data)>262144 or hashlib.sha256(data).hexdigest()!=MAP_HASH:
        raise ValueError('Каталог карт не соответствует закреплённому SHA-256.')
    return data
REQ_MAX=16384
FILE_MAX=4*1024*1024
REP_MAX=6*1024*1024

def pinned(path, kind, maximum):
    with path.open('rb') as f: data=f.read(maximum+1)
    if len(data)>maximum or hashlib.sha256(data).hexdigest()!=PINS[kind]:
        raise ValueError(f'{kind}: SHA-256 не совпадает с закреплённым набором.')
    return data

# Execute only this bundled, source-pinned renderer module, no browser-provided code.
renderer={'__name__':'_pinned_bench_renderer'}
exec(compile(pinned(ROOT/'run405.py','renderer',65536),'pinned_run405.py','exec'),renderer)

FRESH_ROUTES=('/api/mvp03/run','/api/mvp03/window','/api/mvp03/event','/api/mvp03/export')

def limits():
    resource.setrlimit(resource.RLIMIT_FSIZE,(FILE_MAX,FILE_MAX))
    resource.setrlimit(resource.RLIMIT_CPU,(12,12))
    resource.setrlimit(resource.RLIMIT_AS,(768*1024*1024,768*1024*1024))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))

def read_data(path,max_bytes):
    with path.open('rb') as f: data=f.read(max_bytes+1)
    if len(data)>max_bytes:raise RuntimeError('Превышен предел вывода VM.')
    return data.decode('ascii')

class Bench:
    def __init__(self, private,rom,mask):
        self.private=private;self.root_files={}
        for key,src,maximum in (('runner',ROOT/'bench405',4*1024*1024),('live_runner',ROOT/'bench_adc_live',4*1024*1024),('mux_runner',ROOT/'mux_live',4*1024*1024),('rom',rom,32768),('mask',mask,8192)):
            out=private/key
            with out.open('xb') as f:f.write(pinned(src,key,maximum))
            out.chmod(0o500 if key in ('runner','live_runner','mux_runner') else 0o400)
            self.root_files[key]=out
    def run(self,config):
        c=renderer['validate'](config)
        with tempfile.TemporaryDirectory(prefix='run-',dir=self.private) as tmp:
            out=Path(tmp)
            scenario=renderer['render'](c)
            tape=out/'scenario.csv'
            with tape.open('x',encoding='ascii') as f:f.write(scenario)
            argv=[str(self.root_files[k]) for k in ('runner','rom','mask')]
            argv += [str(tape),str(out),str(c['duration_model_cycles'])]
            with (out/'native.log').open('xb') as log:
                p=subprocess.run(argv,cwd=out,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                   env={'LANG':'C','LC_ALL':'C'},close_fds=True,timeout=16,preexec_fn=limits,check=False)
            if p.returncode!=0:raise RuntimeError('VM не завершился штатно; результаты не показаны.')
            summary=read_data(out/'summary.txt',8192).strip()
            required=('status=complete','resets=0','watchdog=0','HSI_lost=0','HSO_overwrite=0','overruns=0',
                      'collisions=0','ROM_check=PASS','offline_no_uart_client=1')
            if not all(k in summary.split() for k in required):
                raise RuntimeError('Проверки выполнения штатного VM не пройдены.')
            trace=read_data(out/'trace.csv',FILE_MAX)
            last=next(reversed(list(csv.DictReader(io.StringIO(trace),delimiter=';'))),None)
            if not last or int(last['cycles'])<c['duration_model_cycles']:
                raise RuntimeError('Трасса VM не дошла до запрошенной длительности.')
            return {'status':'complete','mode':'offline_stock_B25_VM_no_UART_client',
                    'config':c,'trace_csv':trace,'summary':summary,'final_trace':last,
                    'scenario_sha256':hashlib.sha256(scenario.encode('ascii')).hexdigest(),
                    'trace_sha256':hashlib.sha256(trace.encode('ascii')).hexdigest(),
                    'inputs_sha256':{k:PINS[k] for k in ('runner','rom','mask')}}
class LocalServer(HTTPServer):
    def service_actions(self):
        if hasattr(self,'live'):self.live.expire()
    def get_request(self):
        s,addr=super().get_request();s.settimeout(3);return s,addr

class Handler(BaseHTTPRequestHandler):
    server_version='MotronicLocal'
    sys_version=''
    protocol_version='HTTP/1.0'
    def log_message(self,*_):pass
    def send_data(self,status,body,mime='application/json; charset=utf-8',csp="default-src 'none'"):
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Connection','close')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Content-Security-Policy',csp)
        self.end_headers()
        try:self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError,TimeoutError):pass
    def json(self,status,obj):
        data=json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8')
        if len(data)>REP_MAX:self.fail(503,'Ответ VM слишком большой.');return
        self.send_data(status,data)
    def fail(self,status,message):self.json(status,{'status':'error','error':message})
    def one(self,k):
        a=self.headers.get_all(k,[])
        return a[0] if len(a)==1 else None
    def local(self):
        if self.client_address[0]!='127.0.0.1' or self.one('Host')!=self.server.host:
            self.fail(403,'Только точный локальный адрес.');return False
        return True
    def do_GET(self):
        if not self.local():return
        if self.path=='/api/maps':
            self.send_data(200,self.server.map_bytes)
            return
        if self.path!='/':self.fail(404,'Нет такого ресурса.');return
        nonce=secrets.token_urlsafe(24)
        page=self.server.page.replace('<script>','<script nonce="'+nonce+'">')
        page=page.replace('NAME_LOCAL_TOKEN_VALUE',self.server.token)
        self.send_data(200,page.encode('utf-8'),'text/html; charset=utf-8',
           "default-src 'none'; script-src 'nonce-"+nonce+"'; style-src 'unsafe-inline'; connect-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'")
    def do_POST(self):
        if not self.local():return
        if self.path not in ('/api/run','/api/live/start','/api/live/mux/start','/api/live/command')+FRESH_ROUTES:self.fail(404,'Нет такого ресурса.');return
        token=self.one('X-Bench-Token')
        if (self.one('Origin')!='http://'+self.server.host or token is None or not token.isascii()
            or not compare_digest(token,self.server.token) or
            (self.headers.get_all('Sec-Fetch-Site') and self.one('Sec-Fetch-Site')!='same-origin')):
            self.fail(403,'Запрос разрешён только с локальной страницы текущего запуска.');return
        if self.headers.get_all('Transfer-Encoding') or self.one('Content-Type')!='application/json':
            self.fail(415,'Нужен обычный JSON без трансферного кодирования.');return
        text=self.one('Content-Length')
        if text is None or not text.isascii() or not text.isdecimal() or len(text)>6 or not 1<=int(text)<=REQ_MAX:
            self.fail(413,'Некорректный размер запроса.');return
        try:
            raw=self.rfile.read(int(text))
            if len(raw)!=int(text):raise ValueError()
            config=json.loads(raw.decode('utf-8'),object_pairs_hook=renderer['no_aliases'])
            if self.path not in FRESH_ROUTES and self.path!='/api/live/command':config=renderer['validate'](config)
        except (ValueError,UnicodeError,TimeoutError,RecursionError):
            if self.path=='/api/mvp03/run':self.server.fresh.close()
            self.fail(400,'Некорректный bench-v1: только RPM/фаза, ADC0–7 и ступени ADC.');return
        if self.path in FRESH_ROUTES:
            try:
                out=self.server.fresh.request(self.path.rsplit('/',1)[-1],config)
                if isinstance(out,bytes):
                    self.send_data(200,out,'application/zip')
                else:
                    self.json(200,out)
            except subprocess.TimeoutExpired:self.fail(504,'Локальная VM не уложилась в лимит времени.')
            except ValueError as exc:self.fail(409,str(exc))
            except (OSError,RuntimeError,OverflowError):self.fail(503,'Новый прогон или экспорт не подтверждён.')
            return
        try:
            if self.path=='/api/live/start':res=self.server.live.start(config)
            elif self.path=='/api/live/mux/start':res=self.server.live.start(config,profile='mux')
            elif self.path=='/api/live/command':res=self.server.live.command(config)
            else:res=self.server.bench.run(config)
        except local_api.Reject as exc:self.fail(409,str(exc));return
        except subprocess.TimeoutExpired:self.fail(504,'VM не завершился до предела времени.');return
        except (OSError,RuntimeError,ValueError):self.fail(503,'Штатный VM не завершил проверенный прогон.');return
        self.json(200,res)

def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--rom',type=Path,required=True);ap.add_argument('--mask',type=Path,required=True)
    ap.add_argument('--port',type=int,default=8765,help='0: select a free loopback port')
    a=ap.parse_args(argv)
    def stop(_signum,_frame):raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM,stop)
    try:
        if not sys.platform.startswith('linux'):raise ValueError('Нужен Linux x86-64 или WSL2.')
        with tempfile.TemporaryDirectory(prefix='motronic-b25-') as td:
            bench=Bench(Path(td),a.rom,a.mask)
            with LocalServer(('127.0.0.1',a.port),Handler) as s:
                s.host='127.0.0.1:'+str(s.server_port);s.token=secrets.token_urlsafe(32)
                s.bench=bench;s.live=local_api.ADCManager(bench,renderer,limits,read_data,FILE_MAX);s.page=(ROOT/'Fresh_NativeDetail68.html').read_text(encoding='utf-8')
                s.fresh=fresh_bridge.FreshBridge(Path(td),ROOT/'observer',a.rom,a.mask)
                print('http://'+s.host+'/',flush=True)
                s.map_bytes=map_bytes()
                try:s.serve_forever(poll_interval=0.25)
                finally:
                    s.fresh.close()
                    s.live.close()
    except KeyboardInterrupt:return 0
    except (OSError,ValueError,OverflowError) as exc:
        print('Стенд не запущен: '+str(exc),file=sys.stderr);return 1
    return 0
if __name__=='__main__':raise SystemExit(main())
