"""Studio session API, numeric loopback only. Run python3 -I -B serve.py."""
import json
import secrets
import sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import TCPServer
sys.path.insert(0,str(Path(__file__).resolve().parent))
from controller import Studio, Fault, blank, require

PREFIX = '/studio/v1/'
ROUTES = {PREFIX+x:x for x in ('open','input','applied','next','state','close')}

def unique(pairs):
    out = {}
    for k,v in pairs:
        require(k not in out,'DUPLICATE_KEY',400)
        out[k] = v
    return out

class Server(ThreadingHTTPServer):
    def server_bind(self):
        TCPServer.server_bind(self)
        self.origin = '127.0.0.1:'+str(self.server_address[1])
        self.key = secrets.token_urlsafe(32)
        self.studio = Studio()

class API(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(3)
    def log_message(self,*unused):
        pass
    def one(self,k):
        v = self.headers.get_all(k,[])
        return v[0] if len(v)==1 else None
    def send_data(self,status,answer):
        data = json.dumps(answer,allow_nan=False,separators=(',',':')).encode()
        self.send_response(status)
        self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Connection','close')
        self.end_headers()
        self.wfile.write(data)
    def call(self):
        require(self.client_address[0]=='127.0.0.1' and self.one('Host')==self.server.origin,
                'LOCAL_ONLY',403)
        key = self.one('X-Studio-Key')
        require(key and key.isascii() and secrets.compare_digest(key,self.server.key),'LOCAL_KEY',403)
        require('Origin' not in self.headers or self.one('Origin')=='http://'+self.server.origin,
                'LOCAL_ORIGIN',403)
        require(self.path in ROUTES,'NO_ROUTE',404)
        n = self.one('Content-Length')
        require('Transfer-Encoding' not in self.headers and self.one('Content-Type')=='application/json'
                and n and n.isascii() and n.isdecimal() and len(n)<=4 and 1<=int(n)<=1024,'JSON_SIZE',400)
        data = self.rfile.read(int(n))
        require(len(data)==int(n),'TRUNCATED',400)
        def bad(_):
            raise Fault('BAD_NUMBER',400)
        body = json.loads(data.decode('utf-8'),object_pairs_hook=unique,parse_constant=bad)
        return self.server.studio.handle(ROUTES[self.path],body)
    def do_POST(self):
        try:
            status,answer = self.call()
        except Fault as exc:
            status,answer = exc.http,blank(exc.code)
        except (ValueError,RecursionError,TimeoutError):
            status,answer = 400,blank('BAD_JSON')
        except Exception:
            status,answer = 500,blank('INTERNAL_FAULT')
        self.send_data(status,answer)
    def do_GET(self):
        self.send_data(405,blank('POST_ONLY'))

if __name__=='__main__':
    with Server(('127.0.0.1',0),API) as h:
        print(json.dumps(dict(origin=h.origin,base=PREFIX,key=h.key)),flush=True)
        try:
            h.serve_forever(poll_interval=0.1)
        except KeyboardInterrupt:
            pass
        finally:
            with h.studio.cv:
                if h.studio.device:
                    h.studio.device.close_model()
