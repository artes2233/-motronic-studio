#!/usr/bin/env python3
"""Local-only Motronic B25 stock VM launcher; no hardware interfaces."""
import argparse
import fresh_bridge
import paused_runtime
import paused_contract
import adc2_profile
import rpm_profile
import rpm_aba_profile
import f20a_lesson
import f8ca_lesson
import f13a_lesson
import f482_lesson
import hashlib
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler,HTTPServer
import json
from pathlib import Path
import secrets
import signal
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parent
HTML_SHA="30eb08301ff42d371902d54a645fdb757db42fda48001d0037a6baf71fc5c753"
REQ_MAX=16384
REP_MAX=6*1024*1024

FRESH_ROUTES=('/api/mvp03/run','/api/mvp03/window','/api/mvp03/event','/api/mvp03/export','/api/mvp03/release')

LESSON_ROUTES=tuple(f20a_lesson.URI_PREFIX+x for x in f20a_lesson.ROUTES)
F8CA_ROUTES=tuple(f8ca_lesson.URI_PREFIX+x for x in f8ca_lesson.ROUTES)
F13A_ROUTES=tuple(f13a_lesson.URI_PREFIX+x for x in f13a_lesson.ROUTES)
F482_ROUTES=tuple(f482_lesson.URI_PREFIX+x for x in f482_lesson.ROUTES)

def retire(*active):
    for work in active:work.close()

class LocalServer(HTTPServer):
    paused_lab=None
    def service_actions(self):
        if self.paused_lab:self.paused_lab.expire()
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
        try:self.wfile.write(body);return True
        except (BrokenPipeError,ConnectionResetError,TimeoutError):return False
    def json(self,status,obj):
        data=json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8')
        if len(data)>REP_MAX:self.fail(503,'Ответ VM слишком большой.');return
        return self.send_data(status,data)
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
        if self.path!='/':self.fail(404,'Нет такого ресурса.');return
        nonce=secrets.token_urlsafe(24)
        page=self.server.page.replace('<script>','<script nonce="'+nonce+'">')
        page=page.replace('<script id="fullOnlineRawData"', '<script nonce="'+nonce+'" id="fullOnlineRawData"')
        page=page.replace('<script id="fullOnlineSemanticData"', '<script nonce="'+nonce+'" id="fullOnlineSemanticData"')
        if self.server.paused_lab is not None:
            page=page.replace('M405_PAUSED_UI_DISABLED','M405_PAUSED_UI_ENABLED',1)
        page=page.replace('NAME_LOCAL_TOKEN_VALUE',self.server.token)
        self.send_data(200,page.encode('utf-8'),'text/html; charset=utf-8',
           "default-src 'none'; script-src 'nonce-"+nonce+"'; style-src 'unsafe-inline'; connect-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'")
    def do_POST(self):
        if not self.local():return
        extra=tuple(paused_contract.PREFIX+x for x in paused_contract.ROUTES) if self.server.paused_lab else ()
        if self.path not in FRESH_ROUTES+LESSON_ROUTES+F8CA_ROUTES+F13A_ROUTES+F482_ROUTES+extra:self.fail(404,'Нет такого ресурса.');return
        token=self.one('X-Bench-Token')
        if (self.one('Origin')!='http://'+self.server.host or token is None or not token.isascii()
            or not compare_digest(token,self.server.token) or
            (self.headers.get_all('Sec-Fetch-Site') and self.one('Sec-Fetch-Site')!='same-origin')):
            self.fail(403,'Запрос разрешён только с локальной страницы текущего запуска.');return
        if self.server.paused_lab:
            self.server.paused_lab.expire()
            if self.server.paused_lab.active and self.path not in extra and self.path.endswith('/run'):
                self.fail(409,'PAUSE_RELEASE_BEFORE_SWITCHING');return
        if self.headers.get_all('Transfer-Encoding') or self.one('Content-Type')!='application/json':
            self.fail(415,'Нужен обычный JSON без трансферного кодирования.');return
        text=self.one('Content-Length')
        if text is None or not text.isascii() or not text.isdecimal() or len(text)>6 or not 1<=int(text)<=REQ_MAX:
            self.fail(413,'Некорректный размер запроса.');return
        try:
            raw=self.rfile.read(int(text))
            if len(raw)!=int(text):raise ValueError()
            config=fresh_bridge.parse(raw)
        except (ValueError,UnicodeError,TimeoutError,RecursionError):
            if self.path=='/api/mvp03/run':self.server.fresh.close()
            self.fail(400,'Некорректный bench-v1: только RPM/фаза, ADC0–7 и ступени ADC.');return
        if self.path in extra:
            try:
                op=self.path.rsplit('/',1)[-1]
                clear=(lambda:retire(self.server.fresh,self.server.lesson,self.server.f8ca,self.server.f13a,self.server.f482)) if op=='start' else None
                out=self.server.paused_lab.request(op,config,clear)
                if isinstance(out,bytes):sent=self.send_data(200,out,'application/zip')
                else:sent=self.json(200,out)
                if sent is False:self.server.paused_lab.close()
            except ValueError as exc:self.fail(409,str(exc))
            except (subprocess.TimeoutExpired,TimeoutError):self.fail(504,'PAUSE_WORKER_TIMEOUT')
            except (BrokenPipeError,ConnectionResetError):
                self.server.paused_lab.close()
            except (OSError,RuntimeError,OverflowError):self.fail(503,'PAUSE_WORKER_OR_PROOF_FAILED')
            return
        if self.path in F482_ROUTES:
            try:
                end=self.path.rsplit('/',1)[-1]
                def clear():
                    pause=getattr(self.server,'paused_lab',None)
                    if pause is not None and pause.active is not None:
                        raise ValueError('PAUSE_RELEASE_BEFORE_SWITCHING')
                    retire(self.server.fresh,self.server.lesson,self.server.f8ca,self.server.f13a)
                out=self.server.f482.request(end,config,clear if end=='run' else None)
                if isinstance(out,bytes):self.send_data(200,out,'application/zip')
                else:self.json(200,out)
            except subprocess.TimeoutExpired:self.fail(504,'Фиксированная F482 VM не уложилась в лимит.')
            except ValueError as exc:self.fail(409,str(exc))
            except (OSError,RuntimeError,OverflowError):self.fail(503,'Фиксированный опыт F482 не подтверждён.')
            return
        if self.path in F13A_ROUTES:
            try:
                end=self.path.rsplit('/',1)[-1]
                clear=(lambda:retire(self.server.fresh,self.server.lesson,self.server.f8ca,self.server.f482)) if end=='run' else None
                out=self.server.f13a.request(end,config,clear)
                if isinstance(out,bytes):self.send_data(200,out,'application/zip')
                else:self.json(200,out)
            except subprocess.TimeoutExpired:self.fail(504,'Фиксированная F13A VM не уложилась в лимит.')
            except ValueError as exc:self.fail(409,str(exc))
            except (OSError,RuntimeError,OverflowError):self.fail(503,'Фиксированный опыт F13A не подтверждён.')
            return
        if self.path in F8CA_ROUTES:
            try:
                end=self.path.rsplit('/',1)[-1]
                clear=(lambda:retire(self.server.fresh,self.server.lesson,self.server.f13a,self.server.f482)) if end=='run' else None
                out=self.server.f8ca.request(end,config,clear)
                if isinstance(out,bytes):self.send_data(200,out,'application/zip')
                else:self.json(200,out)
            except subprocess.TimeoutExpired:self.fail(504,'Фиксированная F8CA VM не уложилась в лимит.')
            except ValueError as exc:self.fail(409,str(exc))
            except (OSError,RuntimeError,OverflowError):self.fail(503,'Фиксированный опыт F8CA не подтверждён.')
            return
        if self.path in LESSON_ROUTES:
            try:
                end=self.path.rsplit('/',1)[-1]
                out=self.server.lesson.request(end,config,(lambda:retire(self.server.fresh,self.server.f8ca,self.server.f13a,self.server.f482)) if end=='run' else None)
                if isinstance(out,bytes):
                    self.send_data(200,out,'application/zip')
                else:
                    self.json(200,out)
            except subprocess.TimeoutExpired:self.fail(504,'Фиксированный F20A VM не уложился в лимит.')
            except ValueError as exc:self.fail(409,str(exc))
            except (OSError,RuntimeError,OverflowError):self.fail(503,'Фиксированный урок F20A не подтверждён.')
            return
        if self.path in FRESH_ROUTES:
            try:
                endpoint=self.path.rsplit('/',1)[-1]
                if endpoint=='run':
                    if type(config) is dict and config.get("schema")==fresh_bridge.engine_plans.SCHEMA:
                        self.server.fresh.preflight_engine(config) # reject invalid/replayed plans before retirement
                    elif self.server.f482.current is not None:
                        fresh_bridge.render(config) # reject invalid legacy plans before retiring an active F482 lane
                    retire(self.server.lesson,self.server.f8ca,self.server.f13a,self.server.f482)
                if endpoint=='release':
                    current=self.server.fresh.current
                    if current is None:raise ValueError('NO_ACTIVE_RUN')
                    current.check(config)
                    self.server.fresh.close()
                    out={'status':'released',**config}
                else:
                    out=self.server.fresh.request(endpoint,config)
                if isinstance(out,bytes):
                    self.send_data(200,out,'application/zip')
                else:
                    self.json(200,out)
            except subprocess.TimeoutExpired:self.fail(504,'Локальная VM не уложилась в лимит времени.')
            except ValueError as exc:self.fail(409,str(exc))
            except (OSError,RuntimeError,OverflowError):self.fail(503,'Новый прогон или экспорт не подтверждён.')
            return

def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--rom',type=Path,required=True);ap.add_argument('--mask',type=Path,required=True)
    ap.add_argument('--port',type=int,default=8765,help='0: select a free loopback port')
    ap.add_argument('--paused-lab',action='store_true',help='optional bounded no-UI paused ADC proof')
    a=ap.parse_args(argv)
    def stop(_signum,_frame):raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM,stop)
    try:
        if not sys.platform.startswith('linux'):raise ValueError('Нужен Linux x86-64 или WSL2.')
        with tempfile.TemporaryDirectory(prefix='motronic-b25-') as td:
            with LocalServer(('127.0.0.1',a.port),Handler) as s:
                s.host='127.0.0.1:'+str(s.server_port);s.token=secrets.token_urlsafe(32)
                page=(ROOT/'START_RU.html').read_bytes()
                if hashlib.sha256(page).hexdigest()!=HTML_SHA:raise ValueError('START_RU.html: SHA-256 mismatch')
                s.page=page.decode('utf-8')
                s.fresh=rpm_aba_profile.ProfileBridge(Path(td),ROOT/'observer',a.rom,a.mask)
                s.lesson=f20a_lesson.Lesson(Path(td),a.rom,a.mask)
                s.f8ca=f8ca_lesson.Lesson(Path(td),a.rom,a.mask)
                s.f13a=f13a_lesson.Lesson(Path(td),a.rom,a.mask)
                s.f482=f482_lesson.Lesson(Path(td),a.rom,a.mask)
                if a.paused_lab:
                    s.paused_lab=paused_runtime.Lab(Path(td),ROOT/'paused_worker',a.rom,a.mask)
                print('http://'+s.host+'/',flush=True)
                try:s.serve_forever(poll_interval=0.25)
                finally:
                    if s.paused_lab:s.paused_lab.close()
                    retire(s.f482,s.f13a,s.f8ca,s.lesson,s.fresh)
    except KeyboardInterrupt:return 0
    except (OSError,ValueError,OverflowError) as exc:
        print('Стенд не запущен: '+str(exc),file=sys.stderr);return 1
    return 0
if __name__=='__main__':raise SystemExit(main())
