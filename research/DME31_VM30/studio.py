import json, subprocess, webbrowser, secrets, os
from http.server import HTTPServer,BaseHTTPRequestHandler
from bench import ROOT,run,pins,META
token=secrets.token_hex(16)
def experiment(speed,raw):
    if type(speed)!=int or type(raw)!=int:raise ValueError()
    rows,wire,end=run(speed/100,1,raw)
    return dict(source='VM_ONLY',speed=speed,raw=raw,rows=rows,wire=wire,closed=end,hashes=pins,profile=META['sha256'])
class Page(BaseHTTPRequestHandler):
    def reply(self,kind,data):
        self.send_response(200)
        self.send_header('Content-Type',kind+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if self.path!='/'+token:return self.send_error(404)
        self.reply('text/html',(ROOT/'panel.html').read_bytes())
    def do_POST(self):
        if self.path!='/'+token or self.headers.get('Origin')!=url or self.headers.get('Content-Type')!='application/json':return self.send_error(403)
        try:
            n=int(self.headers.get('Content-Length',0))
            if not 1<=n<=100:raise ValueError()
            data=experiment(**json.loads(self.rfile.read(n)))
        except Exception as e:
            print(e);return self.send_error(422)
        self.reply('application/json',json.dumps(data).encode())
if __name__=='__main__':
    os.chdir(ROOT)
    subprocess.run(['g++','-std=c++17','-O2','-fwrapv','ecu.cpp','-o','ecu.exe' if os.name=='nt' else 'ecu'],check=True)
    server=HTTPServer(('127.0.0.1',0),Page)
    url='http://127.0.0.1:'+str(server.server_port)
    print(url+'/'+token,flush=True)
    webbrowser.open(url+'/'+token)
    try:server.serve_forever()
    except KeyboardInterrupt:server.server_close()
