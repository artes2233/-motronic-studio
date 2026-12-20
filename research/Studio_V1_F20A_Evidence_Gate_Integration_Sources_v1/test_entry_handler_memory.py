#!/usr/bin/env python3
"""Call the exact assembled production handler methods on in-memory request/response objects.
No sockets, subprocess, imported service module, or VM. This is HTTP shape testing, not an HTTP run.
"""
import ast
import re
import json
from hashlib import sha256
from hmac import compare_digest
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from email.message import Message
import sys

app=Path(sys.argv[1]);target=Path(sys.argv[2])
def h(x):return sha256(x).hexdigest()
def demand(x,label):
    if not x:raise ValueError(label)
def text(o):return (json.dumps(o,ensure_ascii=False,indent=2)+"\n").encode()
def no_io(event,args):
    if event.startswith("socket.") or event.startswith("subprocess.") or event in ("os.exec","os.system","os.posix_spawn"):
        raise RuntimeError("EXTERNAL_IO_FORBIDDEN_IN_QA:"+event)
sys.addaudithook(no_io)
pins=json.loads((app/"Build_Receipt.json").read_bytes())
prog=(app/"serve.py").read_bytes();entry=(app/"START_RU.html").read_bytes()
demand(h(prog)==pins["runtime_serving_source_sha256"] and h(entry)==pins["full_active_entry_sha256"],"ASSEMBLED_PIN")
tree=ast.parse(prog)
stub_fields={}
def finite_ast(x):
    if isinstance(x,ast.BinOp) and isinstance(x.op,ast.Mult):
        a,b=finite_ast(x.left),finite_ast(x.right)
        demand(type(a) is int and type(b) is int and 0<a*b<=16<<20,'SAFE_CONSTANT_PRODUCT')
        return a*b
    return ast.literal_eval(x)
for n in tree.body:
    if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ("HTML_SHA","REQ_MAX","REP_MAX","FRESH_ROUTES"):
        stub_fields[n.targets[0].id]=finite_ast(n.value)
demand(stub_fields["HTML_SHA"]==h(entry),"HOST_REMAINS_STRICT_EXACT_ENTRY")
host="127.0.0.1:50001";token="u"*43;nonce="n"*32
def nodes_from(file,*names):
    seq=[x for x in ast.parse(file.read_bytes()).body if isinstance(x,ast.FunctionDef) and x.name in names]
    demand({x.name for x in seq}==set(names),"EXACT_MINIMUM_PURE_PARSE_FUNCTIONS")
    return ast.Module(body=seq,type_ignores=[])
ns0={"json":json}
exec(compile(nodes_from(app/"fresh_bridge.py","need","parse","unambiguous"),str(app/"fresh_bridge.py"),"exec"),ns0)
events=[]
class FakeBase:
    def send_response(self,v):self.code=v
    def send_header(self,k,v):self.response[k]=v
    def end_headers(self):pass
class DryEditor:
    def request(self,op,config,evict):
        events.append({"family":"editor","operation":op,"entered_stub":True})
        if op=="info" and config=={}:return {"source":"IN_MEMORY_REQUEST_DOUBLE","catalog":True}
        if op=="status":return {"source":"IN_MEMORY_REQUEST_DOUBLE","state":"TEST_ONLY"}
        raise ValueError("NOT_THE_TEST_REQUEST")
    def shutdown(self):events.append({"family":"editor","simulated_release":True})
class DryOther:
    def __init__(self,k):self.k=k
    def close(self):events.append({"family":self.k,"simulated_close":True})
    def request(self,name,args,permit=None):
        events.append({"family":self.k,"operation":name,"entered_stub":True})
        if name in ("run","apply","restore"):raise ValueError("GUEST OPERATIONS FORBIDDEN HERE")
        return {"source":"IN_MEMORY_REQUEST_DOUBLE","family":self.k,"test":True}
def fixed_token(n):
    demand(n==24,"CSP_NONCE_SHAPE_NOT_EXPECTED")
    return nonce
ps={"BaseHTTPRequestHandler":FakeBase,"secrets":SimpleNamespace(token_urlsafe=fixed_token),
    "json":json,"compare_digest":compare_digest,"fresh_bridge":SimpleNamespace(parse=ns0["parse"]),
    "subprocess":SimpleNamespace(SubprocessError=RuntimeError,TimeoutExpired=TimeoutError),
    "LESSON_ROUTES":tuple("/api/mvp03/f20a-lesson/"+x for x in ("run","graph","export","release")),
    "EDIT_ROUTES":tuple("/api/f20a-edit/"+x for x in ("info","read","stage","apply","restore","loss","status","receipt")),
    **stub_fields}
handler=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="Handler")
demand({n.name for n in handler.body if isinstance(n,ast.FunctionDef)}=={"log_message","send_data","json","fail","one","local","do_GET","do_POST"},
       "ONLY_KNOWN_ENTRY_HANDLER_CODE")
exec(compile(ast.Module(body=[handler],type_ignores=[]),str(app/"serve.py"),"exec"),ps)
def make(path="/",headers=None,body=b"{}",client="127.0.0.1"):
    obj=ps["Handler"]()
    obj.server=SimpleNamespace(host=host,token=token,page=entry.decode("utf-8"),editor=DryEditor(),fresh=DryOther("stock"),lesson=DryOther("lesson"))
    obj.path=path;obj.client_address=(client,0)
    obj.headers=Message();obj.wfile=BytesIO();obj.rfile=BytesIO(body);obj.code=None;obj.response={}
    for k,v in headers or [("Host",host)]:obj.headers[k]=v
    return obj
qa=[]
def add(label,x):
    demand(x,label);qa.append({"case":label,"status":"PASS"})
obj=make();obj.do_GET()
payload=obj.wfile.getvalue()
csp=obj.response.get("Content-Security-Policy","")
add("exact root rendering and content length",obj.code==200 and len(payload)==int(obj.response["Content-Length"]) and
    obj.response["Content-Type"].startswith("text/html") and obj.response["Cache-Control"]=="no-store")
chunks=re.findall(rb'<script([^>]*)>(.*?)</script>',payload,re.S)
add("CSP nonce complete, document token bound to this host mock",len(chunks)==10 and
    all(b'nonce="'+nonce.encode()+b'"' in a for a,b in chunks) and nonce in csp and
    "script-src 'nonce-" in csp and "connect-src 'self'" in csp and ("content='"+token+"'").encode() not in payload
    and (b'content="'+token.encode()+b'"') in payload)
add("real script at entry gate is precise full inline candidate",
    chunks[-1][1].strip()==(app/"editor_ui.js").read_bytes().strip() and
    h((app/"editor_ui.js").read_bytes())==pins["editor_gate_sha256"])
no=make("/",[("Host","outside.invalid")]);no.do_GET()
add("foreign host rejected before html",no.code==403 and b'M405_STUDIO_ONE_CELL' not in no.wfile.getvalue())
no=make("/",[("Host",host)],client="192.0.2.1");no.do_GET()
add("non-loopback peer rejected",no.code==403)
no=make("/archive-preview");no.do_GET()
add("unknown page route refused",no.code==404)
route="/api/f20a-edit/info"
def postrequest(path=route,body=b"{}",extra=(),outside=False,wrong=False,mime="application/json",len0=None):
    a=[("Host",host),("Content-Type",mime),("X-Bench-Token","wrong" if wrong else token),
       ("Origin","https://invalid.example" if outside else "http://"+host),
       ("Content-Length",str(len(body) if len0 is None else len0)),*extra]
    a=make(path,a,body=body);a.do_POST();return a
before=len(events)
add("path allowlist unchanged",postrequest("/rejected-route").code==404 and len(events)==before)
add("origin mismatch rejected before dispatch",postrequest(outside=True).code==403 and len(events)==before)
add("wrong or duplicate local token rejected",postrequest(wrong=True).code==403 and
    postrequest(extra=[("X-Bench-Token",token)]).code==403 and len(events)==before)
add("foreign fetch-site header denied",postrequest(extra=[("Sec-Fetch-Site","cross-site")]).code==403 and len(events)==before)
add("content type and transfer framing remain strict",postrequest(mime="text/plain").code==415 and
    postrequest(extra=[("Transfer-Encoding","chunked")]).code==415 and len(events)==before)
add("payload bound and strict existing JSON parser preserve rejection",postrequest(len0=100000).code==413 and
    postrequest(body=b'{"x":1,"x":2}').code==400 and postrequest(body=b'{"y":NaN}').code==400 and len(events)==before)
ok=postrequest()
add("admitted local info reaches only in-memory Editor double",ok.code==200 and
    len(events)==before+1 and events[-1]["family"]=="editor" and events[-1]["operation"]=="info" and
    json.loads(ok.wfile.getvalue())["source"]=="IN_MEMORY_REQUEST_DOUBLE")
ok=postrequest("/api/mvp03/f20a-lesson/graph")
add("neighbor lesson routing enters only an in-memory double",ok.code==200 and events[-1]["family"]=="lesson")
ok=postrequest("/api/mvp03/window")
add("neighbor stock window routing enters only an in-memory double",ok.code==200 and events[-1]["family"]=="stock")
target.mkdir(exist_ok=False)
(target/"START_RU_rendered_by_handler.html").write_bytes(payload)
(target/"Entry_Handler_Regression.json").write_bytes(text({"status":"PASS_ENTRY_HANDLER_DIRECT_NO_NETWORK","passed":len(qa),"failed":0,
 "checked_entry_sha256":h(entry),"checked_serve_sha256":h(prog),"rendered_entry_sha256":h(payload),
 "exact_gate_sha256":pins["editor_gate_sha256"],"fixtures_origin":"in-memory direct invocation of copied application request handler",
 "socket_opened":False,"native_processor_started":False,"tests":qa,"application_dispatch_trace":events}))
print("ENTRY_HANDLER_PASS",len(qa),h(payload))
