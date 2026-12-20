#!/usr/bin/env python3
"""Defensive checks on actual host methods; patch both actual socket and launch."""
import argparse, ast, importlib, io, json, re, sys, tempfile
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from f13a_oracle import ROM, MASK, TAPE, H, need
from verify_f13a_qualification import WORKER, RECIPE, pin
from verify_live_f13a import PROFILE, REQ

ROOT="/api/mvp03/"
ROUTE=ROOT+"f13a-lesson/"
TAPE_BYTES=98573
class Cutoff(BaseException):pass
def mkid(pre):
    return dict(job_id=pre+"job-"+"1"*32,run_id=pre+"run-"+"2"*32,launcher_nonce="3"*48)

def checks(a):
    root=a.package.resolve();base=a.base.resolve()
    bt=pin(root/"START_RU.html",a.html_sha);host=pin(root/"serve.py",a.host_sha)
    mod=pin(root/"f13a_lesson.py",a.module_sha)
    # Only one production listener target; no generic packet/io/physical interface.
    ss=ast.parse(host);mm=ast.parse(mod)
    calls=[n for n in ast.walk(ss) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=="LocalServer"]
    need(len(calls)==1 and ast.literal_eval(calls[0].args[0].elts[0])=="127.0.0.1","exact one loopback service")
    need(b'("tape",98573,TAPE_SHA,98573)' in mod and
         b'sealed(p/"input_tape.csv",98573,TAPE_SHA,98573)' in mod and
         b'sealed(assets/"input_tape.csv",98573,TAPE_SHA,98573)' in mod and
         b'sealed(stage/k,n,h,e)' in mod,"strict size and SHA at source, before and after worker")
    calls=[n for n in ast.walk(mm) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)
       and isinstance(n.func.value,ast.Name) and n.func.value.id=="subprocess"]
    need(len(calls)==1 and calls[0].func.attr=="Popen","one process-launch site for the allowlisted lesson")
    preserved=("f20a_lesson.py","f8ca_lesson.py","fresh_bridge.py","rpm_aba_profile.py","run405.py","observer",
       "adc2_profile.py","rpm_profile.py","rpm_aba_config.json","rpm_aba_input_tape.csv",
       "f8ca_material/f8ca_vm_fixed","f20a_material/map_qualified")
    pins={n:H((root/n).read_bytes()) for n in preserved}
    need(all(pins[n]==H((base/n).read_bytes()) for n in pins),"runtime old stock, ADC2, RPM A/B/A, F20A, F8CA remain byte-identical")
    sys.path.insert(0,str(root))
    S=importlib.import_module("serve");F=S.f13a_lesson
    need(Path(S.__file__).resolve()==root/"serve.py" and Path(F.__file__).resolve()==root/"f13a_lesson.py"
       and S.HTML_SHA==a.html_sha and F.ROM_SHA==ROM and F.MASK_SHA==MASK and F.WORKER_SHA==WORKER
       and F.BASE_REQ==REQ and F.RECIPE==RECIPE and F.PROFILE==PROFILE
       and S.F13A_ROUTES==tuple(ROUTE+e for e in ("run","graph","export","release"))
       and len(set(S.FRESH_ROUTES+S.LESSON_ROUTES+S.F8CA_ROUTES+S.F13A_ROUTES))==17,
       "exact loaded merged route and fixed profile")
    ev=[]
    n=F.Lesson(root,a.rom,a.mask)
    l=S.f20a_lesson.Lesson(root,a.rom,a.mask);f=S.f8ca_lesson.Lesson(root,a.rom,a.mask)
    stock_ids=mkid("");f13=mkid("f13a");x20=mkid("f20a");x8=mkid("f8ca")
    rpath=ROOT+"run"
    n0={**REQ,"request_nonce":"3"*32};n1={**REQ,"request_nonce":"4"*32}
    l0={**S.f20a_lesson.BASE_REQ,"request_nonce":"6"*32}
    f0={**S.f8ca_lesson.BASE_REQ,"request_nonce":"7"*32}
    def close_stock():
        if stock.current:ev.append("stock")
        stock.current=None
    def stock_req(kind,b):
        ev.append("stock_"+kind)
        if kind=="run":raise Cutoff()
        need(b==stock_ids,"RUN_IDENTITY")
        return {"old":True}
    stock=SimpleNamespace(current=None,close=close_stock,request=stock_req)
    ctx=SimpleNamespace(host="127.0.0.1:8765",token="x"*43,page=bt.decode(),f13a=n,fresh=stock,lesson=l,f8ca=f)
    def activate():
        for target,i,label in ((n,f13,"f13a"),(l,x20,"f20a"),(f,x8,"f8ca")):
            target.current=SimpleNamespace(ids=i,temp=SimpleNamespace(cleanup=lambda lab=label:ev.append(lab)),
              receipt={**i},graph_bytes=b"{}",export_bytes=b"dummy-not-a-VM")
        stock.current=SimpleNamespace(check=lambda q:need(q==stock_ids,"RUN_IDENTITY"));ev.clear()
    def call(path,d=None,more=None):
        h=S.Handler.__new__(S.Handler);h.server=ctx;h.path=path;h.client_address=("127.0.0.1",11111)
        raw=d if isinstance(d,bytes) else b"" if d is None else json.dumps(d,separators=(",",":")).encode()
        hdr={"Host":ctx.host,"Origin":"http://"+ctx.host,"Content-Type":"application/json","Sec-Fetch-Site":"same-origin",
             "Content-Length":str(len(raw)),"X-Bench-Token":ctx.token,**(more or {})}
        h.headers=Message()
        for k,v in hdr.items():h.headers.add_header(k,v)
        h.rfile=io.BytesIO(raw)
        out=[];h.send_data=lambda st,b,mime=None,csp=None:out.append((st,b,mime,csp))
        if path=="/" and d is None:h.do_GET()
        else:h.do_POST()
        need(len(out)==1,"one exact handler reply")
        return out[0]
    results={};size={};switches={}
    # Create only unused scratch mutation bytes while root is blocked from real Popen.
    with tempfile.TemporaryDirectory(prefix="proof-tape-readonly-",dir=a.test_temp) as t,         patch("socket.socket",side_effect=AssertionError("no real socket")),         patch("subprocess.Popen",side_effect=AssertionError("no actual VM")),         patch("subprocess.run",side_effect=AssertionError("no actual VM")):
        original=n.assets/"input_tape.csv";tape=pin(original,TAPE)
        need(len(tape)==TAPE_BYTES and tape.count(b"\n")==6014,"exact actual known tape, fixed count and length")
        n.ensure_inputs()
        for name,bad in (
             ("short",tape[:-1]),("long",tape+b" "),("same-length wrong digest",bytes([tape[0]^1])+tape[1:])):
            wrong=Path(t)/"input_tape.csv";wrong.write_bytes(bad)
            real=F.sealed;witness=[]
            def simulated(path,cap,sha=None,length=None):
                if Path(path)==original:
                    witness.append((cap,sha,length))
                    return real(wrong,cap,sha,length)
                return real(path,cap,sha,length)
            activate()
            with patch.object(F,"sealed",side_effect=simulated):
                st,d,*_=call(ROUTE+"run",n0)
            need(st==409 and json.loads(d)["error"]=="PIN_OR_SIZE:input_tape.csv" and
                 witness==[(98573,TAPE,98573)] and not ev and not n.used,
                 "wrong tape bytes refused before retire, nonce consumption or spawning: "+name)
            size[name]={"bytes":len(bad),"same_length":len(bad)==98573,"http":st}
        activate();n.rom_path=a.b20
        try:
            st,d,*_=call(ROUTE+"run",n0);need(st==409 and json.loads(d)["error"].startswith("PIN_OR_SIZE:") and not ev,
              "wrong ROM even with same directory dimensions")
        finally:n.rom_path=a.rom
        n.used.add(n0["request_nonce"])
        for label,path,body,status,guard,headers in (
          ("adjacent F13B",ROUTE+"run",{**n1,"column_index":7},409,"F13A_EXACT_RECIPE_REQUIRED",{}),
          ("zero-weight F146",ROUTE+"run",{**n1,"row_index":3},409,"F13A_EXACT_RECIPE_REQUIRED",{}),
          ("zero-weight F147",ROUTE+"run",{**n1,"row_index":3,"column_index":7},409,"F13A_EXACT_RECIPE_REQUIRED",{}),
          ("new edit raw",ROUTE+"run",{**n1,"new_raw":131},409,"F13A_EXACT_RECIPE_REQUIRED",{}),
          ("Boolean column",ROUTE+"run",{**n1,"column_index":True},409,"F13A_EXACT_RECIPE_REQUIRED",{}),
          ("RAW requested address",ROUTE+"run",{**n1,"address":"F13A"},409,"F13A_EXACT_RECIPE_REQUIRED",{}),
          ("override phase and tape",ROUTE+"run",{**n1,"tape":"another","d2":12},409,"F13A_EXACT_RECIPE_REQUIRED",{}),
          ("old request on new route",ROUTE+"run",f0,409,"F13A_EXACT_RECIPE_REQUIRED",{}),
          ("actual nonce replay",ROUTE+"run",n0,409,"F13A_REQUEST_REPLAY",{}),
          ("malformed nonce",ROUTE+"run",{**n1,"request_nonce":"A"*32},409,"F13A_BAD_REQUEST_NONCE",{}),
          ("old F20A on F13A export",ROUTE+"export",x20,409,"F13A_EXACT_RECIPE_IDS_REQUIRED",{}),
          ("old F8CA on F13A release",ROUTE+"release",x8,409,"F13A_EXACT_RECIPE_IDS_REQUIRED",{}),
          ("stock lane on F13A graph",ROUTE+"graph",stock_ids,409,"F13A_EXACT_RECIPE_IDS_REQUIRED",{}),
          ("F13A on old F8CA route",ROOT+"f8ca-lesson/graph",f13,409,"F8CA_EXACT_RECIPE_IDS_REQUIRED",{}),
          ("same typed identity wrong launcher nonce",ROUTE+"graph",{**f13,"launcher_nonce":"5"*48},409,"F13A_STALE_OR_FOREIGN_RUN",{}),
          ("external origin",ROUTE+"run",n1,403,None,{"Origin":"http://example.invalid"}),
          ("wrong host run token",ROUTE+"run",n1,403,None,{"X-Bench-Token":"wrong"}),
          ("unapproved writer resource",ROOT+"write",n1,404,None,{}),
          ("unapproved physical transport","/api/kline/connect",n1,404,None,{}),
        ):
            st,d,*_=call(path,body,headers)
            need(st==status and (guard is None or json.loads(d)["error"]==guard) and not ev and
                 all(v.current is not None for v in (n,l,f,stock)) and len(n.used)==1,
                "credential/exact recipe negative should not retire current version: "+label)
            results[label]=st
        st,d,_,csp=call("/")
        marks=re.findall(rb'<script nonce="([A-Za-z0-9_-]+)"',d)
        need(st==200 and len(marks)==len(re.findall(rb"<script\b",d)) and len(set(marks))==1 and
             "connect-src 'self'" in csp and "frame-ancestors 'none'" in csp,"one existing nonce-scoped app shell")
        need(call(ROUTE+"graph",f13)[0]==200 and call(ROUTE+"release",f13)[0]==200 and
             call(ROUTE+"graph",f13)[0]==409 and ev==["f13a"],"matching release affects only its exact lane")
        with patch("tempfile.TemporaryDirectory",side_effect=Cutoff()):
            for label,path,body in (("new F13A",ROUTE+"run",n1),("stock",rpath,{"schema":"test stop before dispatch"}),
                          ("prior F20A",ROOT+"f20a-lesson/run",l0),("prior F8CA",ROOT+"f8ca-lesson/run",f0)):
                activate()
                try:call(path,body)
                except Cutoff:pass
                else:raise ValueError("valid switch did not reach expected workdir boundary "+label)
                expect={"f13a","f20a","f8ca","stock_run" if label=="stock" else "stock"}
                need(len(ev)==4 and set(ev)==expect and (label!="stock" or ev[-1]=="stock_run"),
                     "valid new target retires only previous modes at workdir boundary")
                switches[label]=list(ev)
    return {"testing":"direct actual handler; no socket, no worker, cutoff before job folder","host_sha256":a.host_sha,"module_sha256":a.module_sha,
           "html_sha256":a.html_sha,"single_loopback_host_routes":17,"valid_exact_tape_bytes":98573,
           "wrong_tape_pins_without_side_effects":size,"no_arbitrary_write_or_transport_route":True,
           "preserved_prior_exact_component_files":pins,"source_restriction_negatives":results,"wrong_B20_rejected":True,
           "legal_switch_cutoffs":switches,"nonce_scoped_served_script_count":len(marks),"actual_worker_spawns":0}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("package","base","rom","mask","b20","test-temp"):p.add_argument("--"+k,type=Path,required=True)
    for k in ("html-sha","host-sha","module-sha"):p.add_argument("--"+k,required=True)
    print(json.dumps(checks(p.parse_args()),indent=2,sort_keys=True))
if __name__=="__main__":main()
