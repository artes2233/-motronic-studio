#!/usr/bin/env python3
"""Direct defensive validation of one local authorization/arbitration handler; no real HTTP or VM."""
import argparse, ast, importlib, io, json, re, sys
from pathlib import Path
from email.message import Message
from types import SimpleNamespace
from unittest.mock import patch
from verify_two_recipe_evidence import BASE, PROFILE, RECIPE, WORKER, ROM, MASK, OLD08_REC, OLD_F20A_MOD, pin, need, sha

STOCK="/api/mvp03/"
F20="/api/mvp03/f20a-lesson/"
F8="/api/mvp03/f8ca-lesson/"
STOCK_WORKER="ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416"
F20_WORKER="c8d428dca36c036c26e8546e168f307450a45bbf4de107d5c7f76c398a627cb4"
class Cutoff(BaseException):pass

def ident(namespace):
    # The same arbitrary random suffixes still cannot cross a typed namespace.
    return {"job_id":namespace+"job-"+"1"*32,"run_id":namespace+"run-"+"2"*32,"launcher_nonce":"3"*48}

def test(a):
    p=a.package.resolve()
    pins={"START_RU.html":a.html_sha,"serve.py":a.serve_sha,"f20a_lesson.py":OLD_F20A_MOD,
          "f8ca_lesson.py":a.f8ca_sha,"observer":STOCK_WORKER,
          "f20a_material/map_qualified":F20_WORKER,"f8ca_material/f8ca_vm_fixed":WORKER,
          "f8ca_material/qualification_receipt.json":OLD08_REC}
    inp={n:pin(p/n,h) for n,h in pins.items()}
    tree=ast.parse(inp["serve.py"])
    ls=[x for x in ast.walk(tree) if isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id=="LocalServer"]
    need(len(ls)==1 and ast.literal_eval(ls[0].args[0].elts[0])=="127.0.0.1","one local listener")
    sys.path.insert(0,str(p))
    S=importlib.import_module("serve");M=S.f8ca_lesson;L=S.f20a_lesson
    need(Path(S.__file__).resolve()==p/"serve.py" and Path(M.__file__).resolve()==p/"f8ca_lesson.py" and S.HTML_SHA==a.html_sha,
         "exact imported host/recipe module")
    need(S.F8CA_ROUTES==tuple(F8+x for x in ("run","graph","export","release")) and
         S.LESSON_ROUTES==tuple(F20+x for x in ("run","graph","export","release")) and
         S.FRESH_ROUTES==tuple(STOCK+x for x in ("run","window","event","export","release")), "exact 13 local routes")
    need(M.BASE_REQ==BASE and M.PROFILE==PROFILE and M.RECIPE==RECIPE,"exact new recipe")
    need(M.ROM_SHA==L.ROM_SHA==S.fresh_bridge.ROM_SHA==ROM and M.MASK_SHA==L.MASK_SHA==S.fresh_bridge.MASK_SHA==MASK,
         "same actual pinned stock firmware in all three service legs")
    events=[]
    # The actual lesson object performs the complete static archive/original-byte verification, without executing.
    v8=M.Lesson(p,a.rom,a.mask)
    v20=L.Lesson(p,a.rom,a.mask)
    rom_path=v8.rom_path
    v8.rom_path=a.b20
    rom_guard=False
    try:v8.ensure_inputs()
    except ValueError as exc:rom_guard=str(exc).startswith("PIN_OR_SIZE:")
    need(rom_guard and v8.current is None and not v8.used,"B20 with same directory rejected before mutation")
    v8.rom_path=rom_path
    with patch.object(M,"sealed",wraps=M.sealed) as hook:
        true=M.sealed
        hook.side_effect=lambda path,*k,**kw: (
            bytes([v8.source.mask[0]^1])+v8.source.mask[1:]
            if Path(path)==v8.mask_path else hook._mock_wraps(path,*k,**kw))
        try:v8.ensure_inputs()
        except ValueError as exc:need(str(exc)=="F8CA_RUNTIME_SOURCE_CHANGED","actual mask-change guard")
        else:raise ValueError("changed mask passed initial source check")
    ctx=SimpleNamespace(host="127.0.0.1:8751",token="X"*43,page=inp["START_RU.html"].decode(),f8ca=v8,lesson=v20)
    s8,s20,sstock=ident("f8ca"),ident("f20a"),ident("")
    def activate(label,i):
        t=SimpleNamespace(cleanup=lambda:events.append(("close",label)))
        return SimpleNamespace(ids=i,temp=t,receipt={**i,"test_profile":label},graph_bytes=b"{}",export_bytes=b"dummy archive")
    def stock_dispatch(op,data):
        events.append(("stock_dispatch",op))
        if op=="run":raise Cutoff()
        return {"status":"observed mock"}
    def stock_close():
        if ctx.fresh.current:events.append(("close","stock"))
        ctx.fresh.current=None
    s=S.fresh_bridge.Capture.__new__(S.fresh_bridge.Capture);s.ids=sstock
    ctx.fresh=SimpleNamespace(current=s,close=stock_close,request=stock_dispatch)
    def activate_all():
        v8.current=activate("f8ca",s8);v20.current=activate("f20a",s20);ctx.fresh.current=s;events.clear()
    activate_all()
    q={**BASE,"request_nonce":"5"*32}
    c20={**L.BASE_REQ,"request_nonce":"6"*32}
    v8.used={q["request_nonce"]}
    def call(route,body=None,headers=None):
        g=S.Handler.__new__(S.Handler);g.server=ctx;g.client_address=("127.0.0.1",12345);g.path=route
        if isinstance(body,bytes):raw=body
        elif body is None:raw=b""
        else:raw=json.dumps(body,separators=(",",":")).encode()
        g.headers=Message()
        for k,v in {**{"Host":ctx.host,"Origin":"http://"+ctx.host,"X-Bench-Token":ctx.token,
                     "Sec-Fetch-Site":"same-origin","Content-Length":str(len(raw)),"Content-Type":"application/json"},
                    **(headers or {})}.items():
            g.headers.add_header(k,v)
        g.rfile=io.BytesIO(raw)
        out=[]
        g.send_data=lambda st,b,mime=None,csp=None:out.append((st,b,mime,csp))
        if route=="/" and body is None:g.do_GET()
        else:g.do_POST()
        need(len(out)==1,"one local handler response per request")
        return out[0]
    st,html,_,policy=call("/")
    nonces=re.findall(rb'<script nonce="([\w-]+)"',html);scripts=re.findall(rb'<script\b',html)
    need(st==200 and len(nonces)==len(scripts) and len(set(nonces))==1 and "connect-src 'self'" in policy and
         "frame-ancestors 'none'" in policy and b'NAME_LOCAL_TOKEN_VALUE' not in html,"one nonce all exact served scripts")
    results={}
    with patch("socket.socket",side_effect=AssertionError("unexpected real socket")), \
         patch("subprocess.Popen",side_effect=AssertionError("unexpected native process")), \
         patch("subprocess.run",side_effect=AssertionError("unexpected native process")), \
         patch("tempfile.TemporaryDirectory",side_effect=Cutoff(),autospec=True):
        for name,uri,b,expected,reason,headers in (
           ("F8CB decoy cell",F8+"run",{**q,"cell_index":1},409,"F8CA_EXACT_RECIPE_REQUIRED",{}),
           ("previous F8CC cell",F8+"run",{**q,"cell_index":2},409,"F8CA_EXACT_RECIPE_REQUIRED",{}),
           ("bool cell alias",F8+"run",{**q,"cell_index":False},409,"F8CA_EXACT_RECIPE_REQUIRED",{}),
           ("other new raw",F8+"run",{**q,"new_raw":39},409,"F8CA_EXACT_RECIPE_REQUIRED",{}),
           ("unqualified generic address",F8+"run",{**q,"cpu_addr":"F8CA"},409,"F8CA_EXACT_RECIPE_REQUIRED",{}),
           ("unqualified raw tape",F8+"run",{**q,"tape":"another"},409,"F8CA_EXACT_RECIPE_REQUIRED",{}),
           ("unqualified path",F8+"run",{**q,"path":"another"},409,"F8CA_EXACT_RECIPE_REQUIRED",{}),
           ("F20A request against F8CA",F8+"run",c20,409,"F8CA_EXACT_RECIPE_REQUIRED",{}),
           ("F8CA request against F20A",F20+"run",q,409,"LESSON_EXACT_ALLOWED_REQUEST_REQUIRED",{}),
           ("authenticated exact replayed F8CA nonce",F8+"run",q,409,"F8CA_REQUEST_REPLAY",{}),
           ("same-looking F20A job on F8CA graph",F8+"graph",s20,409,"F8CA_EXACT_RECIPE_IDS_REQUIRED",{}),
           ("stock job on F8CA release",F8+"release",sstock,409,"F8CA_EXACT_RECIPE_IDS_REQUIRED",{}),
           ("F8CA job on F20A export",F20+"export",s8,409,"LESSON_EXACT_IDS_REQUIRED",{}),
           ("F8CA job on stock release",STOCK+"release",s8,409,"RUN_IDENTITY",{}),
           ("matched lane but stale receipt",F8+"release",{**s8,"launcher_nonce":"4"*48},409,"F8CA_STALE_OR_FOREIGN_RUN",{}),
           ("not exact local origin",F8+"run",q,403,None,{"Origin":"http://foreign.invalid"}),
           ("invalid token",F8+"run",q,403,None,{"X-Bench-Token":"bad"}),
           ("unapproved writer route","/api/mvp03/write",q,404,None,{}),
           ("unapproved transport route","/api/kline/connect",q,404,None,{}),
           ("duplicate recipe key",F8+"run",b'{"map_id":"F8C4","map_id":"F20A"}',400,None,{}),
        ):
            st,g,*_=call(uri,b,headers)
            need(st==expected and (reason is None or str(json.loads(g)["error"])==reason),
                 "wrong validation result "+name+": "+str(g))
            need(not events and v8.current is not None and v20.current is not None and ctx.fresh.current is s,
                 "denial unexpectedly retired other authorized mode")
            results[name]=st
        # Actual matching identity works narrowly in its own route.
        need(call(F8+"graph",s8)[0]==200 and call(F20+"graph",s20)[0]==200,"typed graph queries match exactly")
        # A valid switch is tested by stopping *before* a new work directory or worker can exist.
        order=[]
        for target,uri,body in (
                ("f8ca",F8+"run",{**q,"request_nonce":"7"*32}),
                ("f20a",F20+"run",c20),
                ("stock",STOCK+"run",{"schema":"cutoff before native pending"})):
            activate_all()
            try:call(uri,body)
            except Cutoff:pass
            else:raise ValueError("normally accepted route did not reach the guarded work boundary "+target)
            names=[label for event,label in events if event=="close"]
            if target in ("f8ca","f20a"):
                need(len(names)==3 and set(names)=={"f8ca","f20a","stock"} and names[0]==target and
                     ctx.fresh.current is None and v8.current is None and v20.current is None,
                     "accepted lesson didn't retire each old handle before launch")
            else:
                need(set(names)=={"f8ca","f20a"} and events[-1]==("stock_dispatch","run") and
                     v8.current is None and v20.current is None,"stock request preserves exactly one service focus")
            order.append({"accepted_target":target,"prior_modes_closed_at_boundary":names})
    return {"scope":"exact real handler, stubs intercept every workdir/VM/socket; no new run",
            "source_pins":pins,"bound_to_one_loopback_server":True,"all_served_scripts_nonce":len(nonces),
            "original_bytes_guards":{"wrong_B20":True,"changed_mask_rw_simulated":True},
            "refusals_without_retiring_current":results,"normally_accepted_switch_callbacks":order}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("package","rom","mask","b20"):p.add_argument("--"+k,type=Path,required=True)
    for k in ("html-sha","serve-sha","f8ca-sha"):p.add_argument("--"+k,required=True)
    print(json.dumps(test(p.parse_args()),indent=2,sort_keys=True))
if __name__=="__main__":main()
