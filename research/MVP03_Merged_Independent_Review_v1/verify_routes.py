#!/usr/bin/env python3
"""Run production handler methods in-process with stub streams. No socket or worker."""
import argparse, ast, hashlib, importlib, io, json, re, sys
from email.message import Message
from pathlib import Path
from types import SimpleNamespace

def need(ok,msg):
    if not ok:raise AssertionError(msg)

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('package',type=Path);p.add_argument('--serve-sha',required=True);p.add_argument('--html-sha',required=True)
    a=p.parse_args();d=a.package.resolve()
    src=d/'serve.py';html=d/'START_RU.html'
    need(sha(src)==a.serve_sha and sha(html)==a.html_sha,'served HTML or handler pin')
    fixed={'fresh_bridge.py':'2a223eec873f9fb393201a05a0449848e49d4cc0b12b6c153367f212ba11fe32',
           'full_journal_shared.py':'4334871d0734791ab87616bf4e66897a1ad9a0d449353ecb241f3ad48dcb52e1',
           'native_ui_window_shared.py':'31bc2508f9637563de98dd89db96a40eb3d85dccea5bb66dc3cf3d2033c49224',
           'run405.py':'79115fe2045997a4b84b51b675c076e816194e2e08bf215efd8cb2e776488af7',
           'observer':'ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416'}
    need(all(sha(d/n)==v for n,v in fixed.items()),'runner module or native binary pin')
    tree=ast.parse(src.read_text())
    starts=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='LocalServer']
    need(len(starts)==1 and isinstance(starts[0].args[0],ast.Tuple) and
         starts[0].args[0].elts[0].value=='127.0.0.1','only one loopback server')
    need({n.names[0].name for n in ast.walk(tree) if isinstance(n,ast.Import)}
         .isdisjoint({'serial','can','pyusb','socket','bluetooth'}),'unexpected physical route')
    sys.path.insert(0,str(d))
    serve=importlib.import_module('serve')
    need(Path(serve.__file__).resolve()==src and serve.HTML_SHA==a.html_sha,'import identity and HTML preflight')
    ok={'job_id':'job-'+'1'*32,'run_id':'run-'+'2'*32,'launcher_nonce':'3'*48}
    class FreshStub:
        def __init__(self):
            self.current=serve.fresh_bridge.Capture.__new__(serve.fresh_bridge.Capture)
            self.current.ids=dict(ok)
            self.closed=0
        def close(self):
            self.closed+=1
            self.current=None
        def request(self,type,value):
            raise AssertionError('no launcher invocation expected: '+type)
    stub=FreshStub()
    server=SimpleNamespace(host='127.0.0.1:4444',token='A'*43,fresh=stub,page=html.read_text())
    def request(path,body=None,extra=None, addr='127.0.0.1'):
        caller=serve.Handler.__new__(serve.Handler)
        caller.client_address=(addr,9999); caller.server=server; caller.path=path
        caller.headers=Message()
        payload=json.dumps(body).encode() if body is not None else b''
        base={'Host':server.host,'Origin':'http://'+server.host,'X-Bench-Token':server.token,
              'Content-Type':'application/json','Content-Length':str(len(payload)),'Sec-Fetch-Site':'same-origin'}
        for k,v in {**base,**(extra or {})}.items():caller.headers[k]=v
        caller.rfile=io.BytesIO(payload)
        replies=[]
        caller.send_data=lambda status,b,mime='application/json',csp=None:replies.append((status,b,mime,csp))
        caller.do_POST() if body is not None else caller.do_GET()
        need(len(replies)==1,'one response')
        return replies[0]
    status,data,mime,csp=request('/')
    need(status==200 and b'NAME_LOCAL_TOKEN_VALUE' not in data and server.token.encode() in data,'served token')
    nonces=re.findall(rb'<script nonce="([A-Za-z0-9_-]+)"',data)
    script_count=len(re.findall(rb'<script(?:\s|>)',data))
    need(script_count==len(nonces) and len(set(nonces))==1 and
         f"script-src 'nonce-{nonces[0].decode()}'" in csp and "connect-src 'self'" in csp and
         "frame-ancestors 'none'" in csp,'CSP nonce normalization')
    need(request('/api/maps')[0]==404 and request('/api/live/command',ok)[0]==404 and
         request('/api/run',ok)[0]==404,'legacy and unqualified routes rejected')
    need(request('/api/mvp03/release',ok,{'Origin':'http://invalid.example'})[0]==403
         and request('/api/mvp03/release',ok,{'X-Bench-Token':'bad'})[0]==403
         and request('/api/mvp03/release',ok,addr='192.0.2.1')[0]==403 and
         request('/api/mvp03/release',ok,{'Host':'localhost:4444'})[0]==403,'origin token and exact loopback')
    stale=dict(ok,run_id='run-'+'9'*32)
    bad=request('/api/mvp03/release',stale)
    need(bad[0]==409 and json.loads(bad[1])['error']=='STALE_OR_FOREIGN_RUN' and stub.closed==0,'stale request did not close active')
    good=request('/api/mvp03/release',ok)
    need(good[0]==200 and json.loads(good[1])=={'status':'released',**ok} and stub.closed==1 and stub.current is None,'active release only once')
    need(request('/api/mvp03/release',ok)[0]==409 and stub.closed==1,'not released twice')
    print(json.dumps({'scope':'EXACT_SERVER_HANDLER_UNIT_TEST_NO_NETWORK_OR_WORKER','only_loopback_listener':True,
         'registered_api':list(serve.FRESH_ROUTES),'worker_sha256':fixed['observer'],'html_sha256':a.html_sha,'serve_sha256':a.serve_sha,
         'nonce_protected_scripts_including_data':script_count,'unauthorized_boundary_status':403,
         'legacy_routes_status':404,'stale_release_status':bad[0],'current_release_status':good[0]},indent=2))
if __name__=='__main__':main()
