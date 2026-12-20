#!/usr/bin/env python3
"""Exact unified handler test; synthetic streams, no socket or native process."""
import argparse, ast, hashlib, importlib, io, json, re, sys
from email.message import Message
from pathlib import Path
from types import SimpleNamespace

EXPECTED_STOCK=['run','window','event','export','release']
EXPECTED_LESSON=['run','graph','export','release']
PREFIX='/api/mvp03/'
def need(x,msg):
    if not x:raise AssertionError(msg)
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('package',type=Path);p.add_argument('--html-sha',required=True);p.add_argument('--serve-sha',required=True);a=p.parse_args()
    d=a.package.resolve()
    sources={'START_RU.html':a.html_sha,'serve.py':a.serve_sha,
        'f20a_lesson.py':'fd916af8d4adbc3caa8de0d7e602e12ebceb046023e3cd16914220939f193bce',
        'fresh_bridge.py':'2a223eec873f9fb393201a05a0449848e49d4cc0b12b6c153367f212ba11fe32',
        'observer':'ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416',
        'f20a_material/map_qualified':'c8d428dca36c036c26e8546e168f307450a45bbf4de107d5c7f76c398a627cb4',
        'f20a_material/input_tape.csv':'aca734a2da6c0c5f12b56b9bf787ec0dc6c7c0c116a029734afc8ea21225cde2'}
    need(all(sha(d/n)==v for n,v in sources.items()),'unrecognized unified production input')
    tree=ast.parse((d/'serve.py').read_text())
    listeners=[x for x in ast.walk(tree) if isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id=='LocalServer']
    need(len(listeners)==1 and listeners[0].args[0].elts[0].value=='127.0.0.1','not a single local listener')
    sys.path.insert(0,str(d));S=importlib.import_module('serve')
    need(Path(S.__file__).resolve()==d/'serve.py' and S.HTML_SHA==a.html_sha,'production HTML identity')
    need(S.f20a_lesson.ROM_SHA==S.fresh_bridge.ROM_SHA and S.f20a_lesson.MASK_SHA==S.fresh_bridge.MASK_SHA,'stock profile shifted')
    need(tuple(PREFIX+k for k in EXPECTED_STOCK)==S.FRESH_ROUTES and
         tuple(PREFIX+'f20a-lesson/'+k for k in EXPECTED_LESSON)==S.LESSON_ROUTES,'route allowlist')
    calls=[]
    def mark(*a):calls.append(list(a));return {'ok':True}
    # Real invalid-request validation under a fresh placeholder. If it reaches an effect, fail.
    L=S.f20a_lesson.Lesson.__new__(S.f20a_lesson.Lesson);L.used={'1'*32};L.current=None
    def no_effect(*a,**k):raise AssertionError('forbidden process/file action')
    L.ensure_inputs=no_effect;L.close=no_effect
    F=SimpleNamespace(close=lambda:mark('stock_close'),request=lambda n,data:mark('stock',n,data))
    server=SimpleNamespace(host='127.0.0.1:5073',token='A'*43,lesson=L,fresh=F,page=(d/'START_RU.html').read_text())
    def req(path,body=None,extra=None):
        h=S.Handler.__new__(S.Handler);h.server=server;h.client_address=('127.0.0.1',12);h.path=path
        payload=json.dumps(body).encode() if body is not None else b''
        h.headers=Message();v={'Host':server.host,'Origin':'http://'+server.host,'Sec-Fetch-Site':'same-origin',
             'X-Bench-Token':server.token,'Content-Type':'application/json','Content-Length':str(len(payload))}
        for k,x in {**v,**(extra or {})}.items():h.headers[k]=x
        h.rfile=io.BytesIO(payload)
        o=[];h.send_data=lambda status,data,mime='application/json',csp=None:o.append((status,data,mime,csp))
        h.do_POST() if body is not None else h.do_GET()
        need(len(o)==1,'single unambiguous response')
        return o[0]
    st,html,fmt,csp=req('/')
    scripts=re.findall(rb'<script(?:\s|>)',html)
    nonces=re.findall(rb'<script nonce="([A-Za-z0-9_-]+)"',html)
    need(st==200 and len(scripts)==len(nonces) and len(set(nonces))==1 and "connect-src 'self'" in csp and
         "frame-ancestors 'none'" in csp and server.token.encode() in html,'strict served script nonce')
    packet={**S.f20a_lesson.BASE_REQ,'request_nonce':'1'*32}
    lesson=PREFIX+'f20a-lesson/'
    cases={
        'explicit_write_route':req('/api/write',packet)[0],
        'physical_probe_route':req('/api/serial',packet)[0],
        'missing_same_origin':req(lesson+'run',packet,{'Origin':'http://invalid.example'})[0],
        'alternate_cell':req(lesson+'run',{**packet,'column_index':4})[0],
        'same_nonce':req(lesson+'run',packet)[0],
        'stock_ids_not_lesson':req(lesson+'graph',{'job_id':'job-'+'1'*32,'run_id':'run-'+'2'*32,'launcher_nonce':'f'*48})[0],
    }
    need(list(cases.values())==[404,404,403,409,409,409] and not calls,'bad lesson had effects')
    need(req(PREFIX+'window',{'probe':'dispatch-only'})[0]==200 and calls==[['stock','window',{'probe':'dispatch-only'}]],'stock not isolated')
    print(json.dumps({'scope':'UNIFIED_HANDLER_STUBS_NO_SOCKET_OR_VIRTUAL_PROCESS','bound_address':'127.0.0.1','source_pins':sources,
      'stock_routes':list(S.FRESH_ROUTES),'lesson_routes':list(S.LESSON_ROUTES),'all_scripts_have_nonce_including_data':len(scripts),
      'six_reject_paths_no_effect':cases,'stock_endpoint_independent':True},sort_keys=True,indent=2))
if __name__=='__main__':main()
