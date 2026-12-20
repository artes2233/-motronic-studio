#!/usr/bin/env python3
"""Defensive gate tests for the actual optional paused host, no socket or native process."""
import argparse,ast,importlib,io,json,sys,zipfile
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from native_adc_same_run import H,need
from pause_input_oracle import tape,HORIZON
from verify_pause_actual import pin
R="/api/mvp03/live-adc/"
HTML="467e226de83f4ae07c9347dd0a59bea53fce3d25db6ab2feeb7d0e2549db8830"
HOST="9a5ba3f9e09f2f4db65337eb037fac4b771ed6b3b8b6af05ebd913f0242e72e6"
WORKER="db7896492b7f4e5bfc1406010757b331cf8a4181e8b28330407b36f51babed29"
PREVIOUS="fd9e0259833da45e8bff2bc029fdba2505c96f37b1653eb207d3ba21bbd2956b"
def audit(a):
    root=a.install.resolve()
    want={"START_RU.html":HTML,"serve.py":HOST,"paused_worker":WORKER,"paused_runtime.py":"4ed9d1a4e4c37722da7d31280a57334eb783fcaf8541984fc8b1b6eae76bda7c",
          "paused_contract.py":"daadde178b094a044cdbba316648fb8f27d91b7b41a55a2b25d8759febfe3195",
          "paused_proof.py":"31b88a08844783d17fea8097c56e8e1f48588a59e80bb608f074c919e44ae941"}
    src={n:pin(root/n,h,6*1024*1024) for n,h in want.items()}
    with zipfile.ZipFile(io.BytesIO(pin(a.base,PREVIOUS,6*1024*1024))) as z:
        keep=("START_RU.html","fresh_bridge.py","engine_plan.py","engine_profile.py","rpm_aba_plan.py","rpm_aba_profile.py",
              "observer","f20a_lesson.py","f13a_lesson.py","f8ca_lesson.py","f13a_material/f13a_observer","run405.py")
        need(all(z.read(n)==(root/n).read_bytes() for n in keep),"prior app/old modes byte-preserved")
    s=ast.parse(src["serve.py"])
    cls=[n for n in ast.walk(s) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=="LocalServer"]
    need(len(cls)==1 and ast.literal_eval(cls[0].args[0].elts[0])=="127.0.0.1","one loopback handler")
    sys.path.insert(0,str(root))
    host=importlib.import_module("serve");C=host.paused_contract;M=host.paused_runtime
    need(Path(host.__file__).resolve()==root/"serve.py" and Path(M.__file__).resolve()==root/"paused_runtime.py" and
         C.WORKER==WORKER and C.PREFIX==R and C.ROUTES==("start","status","advance","stage","seal","export","release"),
         "exact scoped optional route")
    cfg,initial=C.initial();tb,_=tape();need(initial==tb,"independent initial tape, no future values in startup")
    lab=M.Lab.__new__(M.Lab);lab.nonces=set()
    act=M.Active.__new__(M.Active)
    ids=dict(job_id="liveadcjob-"+"1"*32,run_id="liveadcrun-"+"2"*32,launcher_nonce="3"*48)
    act.ids=ids;act.revision_nonce="4"*32;act.started=1_000_000_000;act.last=1_100_000_000;act.child=SimpleNamespace(poll=lambda:None,pid=83)
    state={"status":"PAUSED","revision":1,"pid":83,"horizon":HORIZON,"cycle":1217044,"steps":91131,"pc_hex":"1366",
           "native_seq":9000,"pending":0,"applied_pairs":0,"raw0":433,"raw2":349,"sample_seen":0,"fingerprint":"1"*16}
    act.state=state;act.pairs=[];act.pending=None;act.sealed=None
    forwarded=[];closed=[]
    def stop(op,obj,frame):forwarded.append(frame);raise ValueError("TEST_NO_SEND_TO_CHILD")
    act.command=stop;act.close=lambda:closed.append("child_closed");lab.active=act
    idle=SimpleNamespace(close=lambda:closed.append("legacy_closed"))
    ctx=SimpleNamespace(host="127.0.0.1:8765",token="t"*43,paused_lab=lab,lesson=idle,fresh=idle,f8ca=idle,f13a=idle)
    holder=SimpleNamespace(paused_lab=lab)
    proc_ident={**ids,"revision":1,"pause_nonce":act.revision_nonce}
    start={"schema":C.START,"profile":C.PROFILE,"request_nonce":"b"*32}
    stage={**proc_ident,"target_model_cycle":1753111,"expected_old_adc0":433,"expected_old_adc2":349,"new_adc0":701,"new_adc2":601}
    def req(path,obj,headers=None):
        raw=obj if isinstance(obj,bytes) else json.dumps(obj,separators=(",",":")).encode()
        h=host.Handler.__new__(host.Handler);h.server=ctx;h.path=path;h.client_address=("127.0.0.1",10001)
        h.headers=Message()
        th={"Host":ctx.host,"Origin":"http://"+ctx.host,"X-Bench-Token":ctx.token,"Sec-Fetch-Site":"same-origin",
             "Content-Type":"application/json","Content-Length":str(len(raw)),**(headers or {})}
        for k,v in th.items():h.headers.add_header(k,v)
        h.rfile=io.BytesIO(raw);out=[];h.send_data=lambda status,x,*_:out.append((status,json.loads(x))) or True
        h.do_POST();need(len(out)==1,"one reply");return out[0]
    tests={}
    with patch("subprocess.Popen",side_effect=AssertionError("unexpected native worker")),patch("socket.socket",side_effect=AssertionError("unexpected network")), \
         patch("time.monotonic_ns",return_value=2_000_000_000):
        ctx.paused_lab=None
        need(req(R+"start",start)[0]==404,"sidecar routes absent unless explicit opt-in")
        ctx.paused_lab=lab
        for name,path,body,status,reason,heads in (
          ("stale revision",R+"stage",{**stage,"revision":0},409,"PAUSE_STALE_REVISION",{}),
          ("stale exact job wrong pause nonce",R+"stage",{**stage,"pause_nonce":"0"*32},409,"PAUSE_STALE_REVISION",{}),
          ("old PID session id",R+"advance",{**proc_ident,"run_id":"liveadcrun-"+"5"*32,"target_model_cycle":2731357},
           409,"PAUSE_FOREIGN_OR_STALE_SESSION",{}),
          ("no second start while held",R+"start",start,409,"PAUSE_RELEASE_EXISTING_SESSION_FIRST",{}),
          ("physical ROM address attached",R+"stage",{**stage,"address":"F482"},409,"PAUSE_COMMAND_EXACT_FIELDS",{}),
          ("unsupported channel selector",R+"stage",{**stage,"channel":1},409,"PAUSE_COMMAND_EXACT_FIELDS",{}),
          ("wrong compare old ADC2",R+"stage",{**stage,"expected_old_adc2":300},409,"PAUSE_EXPECTED_OLD_ADC2",{}),
          ("partial paired write",R+"stage",{k:v for k,v in stage.items() if k!="new_adc2"},409,"PAUSE_COMMAND_EXACT_FIELDS",{}),
          ("unchanged first ADC but second different",R+"stage",{**stage,"new_adc0":433},409,"PAUSE_PAIR_BOTH_VALUES_MUST_CHANGE",{}),
          ("RAW overflow",R+"stage",{**stage,"new_adc2":768},409,"PAUSE_ADC2_RAW10_RANGE",{}),
          ("past virtual input",R+"stage",{**stage,"target_model_cycle":1216001},409,"PAUSE_STAGE_FUTURE",{}),
          ("equal paused clock advance",R+"advance",{**proc_ident,"target_model_cycle":state["cycle"]},409,"PAUSE_ADVANCE_FUTURE",{}),
          ("early seal",R+"seal",proc_ident,409,"PAUSE_SEAL_NOT_COMPLETE",{}),
          ("unsealed export",R+"export",proc_ident,409,"PAUSE_EXPORT_REQUIRES_SEAL",{}),
          ("duplicate JSON field",R+"stage",b'{"new_adc0":701,"new_adc0":702}',400,None,{}),
          ("foreign origin",R+"status",proc_ident,403,None,{"Origin":"http://example.invalid"}),
          ("unsupported shell operator",R+"exec",{},404,None,{}),
          ("forced physical transport","/api/kline/connect",{},404,None,{}),
          ("old fixed F425/F13A run while held","/api/mvp03/f13a-lesson/run",{},409,"PAUSE_RELEASE_BEFORE_SWITCHING",{}),
          ("stock run while held","/api/mvp03/run",{},409,"PAUSE_RELEASE_BEFORE_SWITCHING",{}),
        ):
            st,body2=req(path,body,heads)
            need(st==status and (reason is None or body2.get("error")==reason) and not forwarded and not closed and lab.active is act,
                 "reject without forwarding, disposing, or replacement: "+name)
            tests[name]=st
        got,r=req(R+"stage",stage)
        # Stop at dummy transport to prove exact private typed serialization; no bytes to a worker.
        need(got==409 and r["error"]=="TEST_NO_SEND_TO_CHILD" and forwarded==["QUEUE 2 1753111 433 349 701 601\n"]
             and closed==["child_closed"] and lab.active is None,"one exact accepted wire frame; failed pipe kills the currently held worker")
        for kind,at,last_time,sealed in (
          ("idle timeout",act.last+int(M.IDLE_DEADLINE*1e9),act.last,None),
          ("absolute lifetime",act.started+int(M.ACTIVE_DEADLINE*1e9),act.started+int(M.ACTIVE_DEADLINE*1e9)-1,None),
          ("sealed retention",act.last+int(M.SEALED_DEADLINE*1e9),act.last,{"sealed":True})):
            prev=copy_list=list(closed);act.last=last_time;act.sealed=sealed;lab.active=act
            with patch("time.monotonic_ns",return_value=at):host.LocalServer.service_actions(holder)
            need(lab.active is None and closed==prev+["child_closed"],"server idle maintenance handles exact "+kind+" without a new request")
        cap=act.state
        for n,text in (("long frame","x"*2050+"\n"),("two frames","{}\n{}\n"),
            ("PID substitution",json.dumps({**cap,"pid":84})+"\n")):
            try:C.decode_frame(text,83)
            except ValueError:tests[n]=True
            else:raise ValueError("accepted "+n)
        candidate={**cap,"status":"QUEUED","revision":2,"pending":1,"cycle":cap["cycle"]+1}
        try:C.next_state("stage",cap,candidate,None,stage)
        except ValueError as ex:need(str(ex)=="PAUSE_GUEST_CHANGED_WHILE_WAITING","exact rejected advance");tests["false model advancement while queueing"]=True
        else:raise ValueError("accepted false stage advancement")
    return {"install_pins":want,"previous_app_byte_preserved_roles":list(keep),"closed_denials":tests,
       "explicit_sidecar_only":True,"proof_tape_sha256":H(initial),"same_child_command_tested_with_stub":forwarded[0],
       "requestless_expiry_cases":["idle","absolute","already sealed"],"worker_spawns":0,"network":False}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--install",type=Path,required=True)
    p.add_argument("--base",type=Path,required=True)
    print(json.dumps(audit(p.parse_args()),indent=2,sort_keys=True))
if __name__=="__main__":main()
