#!/usr/bin/env python3
"""Defensive exact engine plan validation/ownership checks, no socket or worker."""
import argparse,ast,copy,importlib,io,json,re,sys,zipfile
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from engine_plan_oracle import rendered,validate
from native_adc_same_run import H,need
from verify_f425_native import pin
R0="/api/mvp03/"
WORKER="ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416"
PLAN="a1286db8d419191f34dfa198f4bf59a0df250348dad929087b35d011cdcd2cde"
WIT="746fbcc785569047afa1d488556c92a9626fd97752caa123f004c5644a504fd7"
class Cutoff(BaseException):pass
def test_c():
    return {"schema":"motronic405-engine-abaplan.v1","request_nonce":"00"*16,
        "rpm":{"initial":2000,"middle":2500,"middle_group":9,"return_group":18},
        "adc0":{"initial_raw10":421,"middle_raw10":687,"middle_group":11,"return_group":27},
        "adc2":{"initial_raw10":337,"middle_raw10":629,"middle_group":13,"return_group":30}}
def test(a):
    p=a.app.resolve();b=a.base.resolve()
    pins={"START_RU.html":a.html_sha,"serve.py":a.host_sha,"fresh_bridge.py":a.bridge_sha,
          "engine_plan.py":PLAN,"engine_profile.py":WIT,"observer":WORKER}
    data={n:pin(p/n,h) for n,h in pins.items()}
    keep=("run405.py","rpm_aba_profile.py","rpm_aba_plan.py","rpm_profile.py","adc2_profile.py","observer",
          "f20a_lesson.py","f8ca_lesson.py","f13a_lesson.py","f8ca_material/f8ca_vm_fixed",
          "f20a_material/map_qualified","f13a_material/f13a_observer","f13a_material/qualification_receipt.json")
    prior=pin(b,"34703cde2923cf577fffdf3fbb809e74bcaadc10edff05d9f549ed1355eeb773")
    active={n:H((p/n).read_bytes()) for n in keep}
    with zipfile.ZipFile(io.BytesIO(prior)) as bz: keep_old={n:H(bz.read(n)) for n in keep}
    need(active==keep_old,"original legacy worker, map lessons, ADC2 and RPM code remain exact")
    s=ast.parse(data["serve.py"]); ls=[x for x in ast.walk(s) if isinstance(x,ast.Call) and isinstance(x.func,ast.Name)
                                     and x.func.id=="LocalServer"]
    need(len(ls)==1 and ast.literal_eval(ls[0].args[0].elts[0])=="127.0.0.1","same single loopback service")
    sys.path.insert(0,str(p));S=importlib.import_module("serve");F=S.fresh_bridge
    need(Path(S.__file__).resolve()==p/"serve.py" and Path(F.__file__).resolve()==p/"fresh_bridge.py" and
      S.HTML_SHA==a.html_sha and all(len(x)==n for x,n in ((S.FRESH_ROUTES,5),(S.F13A_ROUTES,4),(S.LESSON_ROUTES,4),(S.F8CA_ROUTES,4))) and
      sum(map(len,(S.FRESH_ROUTES,S.F13A_ROUTES,S.LESSON_ROUTES,S.F8CA_ROUTES)))==17 and
      list(S.FRESH_ROUTES)==[R0+k for k in ("run","window","event","export","release")],"no added setter/transport route")
    baseline=test_c();best=rendered(baseline)
    same_plan=copy.deepcopy(baseline);same_plan["request_nonce"]="1a"*16
    variants=[baseline,same_plan]
    for t in (
      {"rpm":{"initial":2500,"middle":1600,"middle_group":8,"return_group":16},
       "adc0":{"initial_raw10":256,"middle_raw10":512,"middle_group":9,"return_group":17},
       "adc2":{"initial_raw10":511,"middle_raw10":767,"middle_group":14,"return_group":33}},
      {"rpm":{"initial":1600,"middle":2500,"middle_group":10,"return_group":22},
       "adc0":{"initial_raw10":511,"middle_raw10":767,"middle_group":11,"return_group":24},
       "adc2":{"initial_raw10":256,"middle_raw10":512,"middle_group":20,"return_group":32}}):
        variants.append({**baseline,**t})
    vv=[]
    for x in variants:
        cfg,tape,h=F.render(x);t,_,meta=rendered(x)
        need(tape==t and h==meta["horizon"] and json.loads(cfg)==x and tape.count(b"\n")==4226,
             "actual production renderer byte-for-byte equals independently integrated 36 groups")
        vv.append({"scenario_sha256":H(cfg),"tape_sha256":H(tape),"horizon":h})
    need(vv[0]["tape_sha256"]==vv[1]["tape_sha256"]=="99adfe082fa8c76d7d944a0bf57caae63e10edf4eee37869e8d8bd9a30e09ad8"
      and vv[0]["scenario_sha256"]!=vv[1]["scenario_sha256"],"nonce binds exact request/capture identity, not an analog value")

    ids={"job_id":"job-"+"1"*32,"run_id":"run-"+"2"*32,"launcher_nonce":"3"*48}
    old={**ids,"run_id":"run-"+"0"*32}
    records=[];seq=[]
    view=F.Capture.__new__(F.Capture)
    view.ids=ids;view.receipt={**ids};view.proof={"terminal_tick":8328017}
    view.engine_projection=b'{"ident":"same-accepted-test-capture"}\n'
    view.job=SimpleNamespace(cleanup=lambda:records.append("stock_close"))
    active=S.rpm_aba_profile.ProfileBridge.__new__(S.rpm_aba_profile.ProfileBridge)
    active.current=view;active.private=p;active.engine_nonces={baseline["request_nonce"]}
    holder={}
    for k in ("lesson","f8ca","f13a"):
        holder[k]=SimpleNamespace(close=lambda k=k:records.append(k+"_close"))
    ctx=SimpleNamespace(host="127.0.0.1:8765",token="t"*43,page=data["START_RU.html"].decode(),fresh=active,**holder)
    def call(path,body,headers=None):
        raw=body if isinstance(body,bytes) else json.dumps(body,separators=(",",":")).encode()
        h=S.Handler.__new__(S.Handler);h.server=ctx;h.path=path;h.client_address=("127.0.0.1",54321)
        h.headers=Message()
        for k,v in {**{"Host":ctx.host,"Origin":"http://"+ctx.host,"X-Bench-Token":ctx.token,
                      "Sec-Fetch-Site":"same-origin","Content-Type":"application/json","Content-Length":str(len(raw))},
                    **(headers or {})}.items():h.headers.add_header(k,v)
        h.rfile=io.BytesIO(raw)
        out=[];h.send_data=lambda status,buf,*other:out.append((status,json.loads(buf)))
        h.do_POST()
        need(len(out)==1,"one defensive handler response");return out[0]
    def d(c,where,k,v):
        z=copy.deepcopy(c); z[where][k]=v;return z
    e=same_plan
    variants_bad=[
      ("unsupported live setter",R0+"live",{**e,"live_rpm":2100},404,None,{}),
      ("unsupported K-line", "/api/kline/connect",e,404,None,{}),
      ("unsupported ADC1 object",R0+"run",{**e,"adc1":e["adc0"]},409,"ENGINE_PLAN_KEYS",{}),
      ("unsupported tape file",R0+"run",{**e,"tape_path":"alternate"},409,"ENGINE_PLAN_KEYS",{}),
      ("unsupported manual phase",R0+"run",{**e,"phase_enabled":False},409,"ENGINE_PLAN_KEYS",{}),
      ("replay exact accepted engine nonce",R0+"run",baseline,409,"ENGINE_REQUEST_NONCE_ALREADY_USED",{}),
      ("foreign origin",R0+"run",e,403,None,{"Origin":"http://example.invalid"}),
      ("invalid session token",R0+"run",e,403,None,{"X-Bench-Token":"wrong"}),
      ("off-list RPM",R0+"run",d(e,"rpm","middle",1800),409,"ENGINE_RPM_SETTING",{}),
      ("short middle RPM band",R0+"run",d(e,"rpm","return_group",16),409,"ENGINE_RPM_B_TOO_SHORT",{}),
      ("raw uint10 above requested band",R0+"run",d(e,"adc0","middle_raw10",768),409,"ENGINE_ADC_B_RANGE",{}),
      ("same group collision between ADC0 and ADC2",R0+"run",d(e,"adc2","middle_group",11),409,"ENGINE_ADC_GROUP_COLLISION",{}),
      ("true instead of actual numeric control",R0+"run",d(e,"adc0","middle_group",True),409,"ENGINE_ADC_B_GROUP",{}),
      ("ADC2 return before RPM return",R0+"run",d(e,"adc2","return_group",18),409,"ENGINE_ADC_RETURN_GROUP",{}),
      ("snapshot request with previous receipts",R0+"window",{**old,"start":0,"end":8328017,"limit":2000,"series":"engine_multi"},
       409,"STALE_OR_FOREIGN_RUN",{}),
      ("projection wrong start",R0+"window",{**ids,"start":1,"end":8328017,"limit":2000,"series":"engine_multi"},
       409,"ENGINE_PROJECTION_EXACT_BOUNDARY",{}),
      ("secondary AJAX route cannot change real phase",R0+"window",{**ids,"start":0,"end":8328017,"limit":2000,"series":"engine_multi","set_phase":True},
       409,"QUERY_FIELDS",{}),
      ("projection wrong limit",R0+"window",{**ids,"start":0,"end":8328017,"limit":2001,"series":"engine_multi"},
       409,"ENGINE_PROJECTION_EXACT_BOUNDARY",{}),
      ("foreign stock export id",R0+"export",old,409,"STALE_OR_FOREIGN_RUN",{}),
    ]
    failures={}
    with patch("socket.socket",side_effect=AssertionError("never open a socket")),patch("subprocess.Popen",side_effect=AssertionError("never launch a worker")):
        for name,path,body,st,err,headers in variants_bad:
            z,r=call(path,body,headers)
            need(z==st and (err is None or r["error"]==err) and records==[] and active.current is view and
                 active.engine_nonces=={baseline["request_nonce"]},
                 "denial must not close stock/lessons nor accept stale identity: "+name)
            failures[name]=z
        z,obj=call(R0+"window",{**ids,"start":0,"end":8328017,"limit":2000,"series":"engine_multi"})
        need(z==200 and obj["projection_sha256"]==H(view.engine_projection),"old authorized active graph is still accessible after denials")
        with patch("tempfile.TemporaryDirectory",side_effect=Cutoff()):
            try:call(R0+"run",e)
            except Cutoff:pass
            else:raise ValueError("valid allowed new engine attempt never reached the guarded launch boundary")
        need(records==["lesson_close","f8ca_close","f13a_close","stock_close"] and active.current is None and
             active.engine_nonces=={baseline["request_nonce"],e["request_nonce"]},"valid new engine attempt retires siblings only after gate")
    return {"pins":pins,"byte_identical_prior_components":keep,"prior_component_sha256":{n:H((p/n).read_bytes()) for n in keep},
      "independent_valid_closed_form_cases":vv,"denials_without_eviction_or_spawn":failures,
      "valid_transition_pre_worker_sequence":records,"preflight_no_process_or_socket":True,"one_loopback_host":True,"routes":17}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("app","base"):p.add_argument("--"+k,type=Path,required=True)
    for k in ("html-sha","host-sha","bridge-sha"):p.add_argument("--"+k,required=True)
    print(json.dumps(test(p.parse_args()),indent=2,sort_keys=True))
if __name__=="__main__":main()
