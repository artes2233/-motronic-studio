#!/usr/bin/env python3
"""Test-only HTTP and memory model for lost acknowledgements. No guest/device backend is imported."""
import argparse,ast,copy,hashlib,json,re,secrets,signal,socket,sys,threading
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from socketserver import TCPServer
from types import SimpleNamespace
from zipfile import ZipFile
# Copied from the local candidate's exact pinned receipt and checked against it.
BASE="2299f3d5adf8d5fdf8367fed1ffbf85a61623bf7b1374750011cf424a82c7387"
QA="faa43469feed887677bdad3bd12d8aeda71d8fadbfcb3566635a2f2fc71c23cb"
UI={"START_RU.html":"bb80b968c41268e5e60b626ca8b1a50bad50e4ce6d332cac3a3e2ad2a3bf54b2",
 "editor_ui.js":"431be53559e0c1af161114c7237cd60bcdb31d11db8d52abe2d5a86350266e9d",
 "editor_panel.html":"c83e8b2bbb40bf043dc3bed056b1a70a17fe5c89905484716a9eafdb17a6232f",
 "serve.py":"962b216e120ccf64250187587228155f6e6252de245915a637f049145cce74a1"}
OLD_PAGE="65ab18f33ba95778b8bfda378dfb1c8c258b83321368c04cb45fc4b3d7f194e9"
OLD_HOST="2fb7bf61d28f9b9144d5ab09fe87d55ee75b30d3f5757f0e639e12e9fd3f52e6"
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
CELL={"map":"F20A","cell":"F22C","row0":2,"col0":3,"rom_sha256":ROM,"mask_sha256":MASK}
CASES=("restore_lost","apply_lost_later","no_terminal","foreign_receipt","incomplete_terminal","prefix_changed","switch_delayed")
MODE="APPLICATION_MEMORY_TEST_ONLY"
DROP=object()

def h(b):return hashlib.sha256(b).hexdigest()
def need(a,msg):
    if not a:raise ValueError(msg)
def data(x):return json.dumps(x,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
def emit(event,**kw):
    print(data({"event":event,**kw}).decode(),flush=True)

def approved_http_support(qa):
    need(h(qa.read_bytes())==QA,"EXACT_QA_INPUT")
    with ZipFile(qa) as z:
        src=z.read("qa/generated/memory_http_server.py")
    tree=ast.parse(src,filename="old_QA_support.py")
    chosen={q.name:q for q in tree.body if isinstance(q,ast.FunctionDef) and q.name in {"app_classes","configure_isolation","sha","need"}}
    need(set(chosen)=={"app_classes","configure_isolation","sha","need"},"QUALIFIED_HTTP_HELPER_FUNCTIONS")
    ns={"ast":ast,"socket":socket,"sys":sys,"json":json,"secrets":secrets,"compare_digest":compare_digest,
        "BaseHTTPRequestHandler":BaseHTTPRequestHandler,"HTTPServer":HTTPServer,"hashlib":hashlib,"SimpleNamespace":SimpleNamespace}
    exec(compile(ast.Module(body=list(chosen.values()),type_ignores=[]),"approved QA support (pure functions)","exec"),ns)
    return ns["app_classes"],ns["configure_isolation"]

def planned_parts(base,candidate):
    need(h(base.read_bytes())==BASE,"CANDIDATE_BASE_SHA")
    new={n:(candidate/n).read_bytes() for n in UI}
    need({n:h(b) for n,b in new.items()}==UI,"EXACT_CANDIDATE_MEMBER_SHAS")
    rec=json.loads((candidate/"Candidate_Receipt.json").read_bytes())
    need(rec["candidate_members"]==UI and rec["base_zip_sha256"]==BASE,"EXACT_CANDIDATE_RECEIPT")
    with ZipFile(base) as z:
        old={n:z.read(n) for n in UI}
        old_files={k:z.read(k) for k in ("fresh_bridge.py","live_f20a.py","f20a_lesson.py")}
    need(h(old["START_RU.html"])==OLD_PAGE and h(old["serve.py"])==OLD_HOST,"EXACT_OLD_INPUTS")
    need(new["serve.py"].replace(UI["START_RU.html"].encode(),OLD_PAGE.encode(),1)==old["serve.py"],"SERVE_METADATA_ONLY")
    htm=new["START_RU.html"].replace(new["editor_ui.js"].strip(),old["editor_ui.js"].strip(),1)
    htm=htm.replace(new["editor_panel.html"].strip(),old["editor_panel.html"].strip(),1)
    need(htm==old["START_RU.html"],"OUTSIDE_UI_CHANGED")
    return {**old_files,**new}

class Disabled:
    def close(self):pass
    def request(self,*_):raise ValueError("UNAVAILABLE_OUTSIDE_MEMORY_EDITOR")

class Model:
    def __init__(self,case):
        self.case=case;self.lock=threading.RLock()
        self.run=None;self.phase=None;self.events=[];self.raw=85;self.rev=0;self.timer=None
        self.generation=0;self.foreign=None
        self.counts={}
    def read_value(self,why):
        emit("MEMORY_READ",run_id=self.run,revision=self.rev,raw=self.raw,reason=why)
        return self.raw
    def modify(self,old,new,why):
        need(self.raw==old,"MODEL_EXPECTED_PREVIOUS_VALUE")
        self.raw=new;self.rev+=1
        emit("MEMORY_WRITE",run_id=self.run,revision=self.rev,raw=self.raw,reason=why)
    def observe(self,label,call,at,cc,used):
        x=self.read_value(label+" lookup A");y=self.read_value(label+" lookup B")
        need(x==y and x in (85,86),"TEST_MEMORY_WITNESS")
        return {"event":label,"call":call,"cd":45,"cb":35,"q8":22456+232*(x-85),
                "raw4663":87+(x-85),"raw44cc":cc,"rawR8C":cc if used else None,
                "q_tick":at+20,"form_tick":at+22,"r8c_tick":at+35 if used else 0,
                "native_reads":[{"pc":0x3703,"tick":at+2,"raw":x},{"pc":0x3722,"tick":at+10,"raw":y}]}
    def snapshot(self):
        # Contract-shaped test receipt. These are not firmware/production observations.
        e=copy.deepcopy(self.events)
        r={"source":"NATIVE_B25_VM_FIXED_OVERLAY","qa_only":True,"qa_origin":MODE,
           "run_id":self.run,"phase":self.phase,"events":e,"rom_sha256":ROM,"mask_sha256":MASK,
           "worker_sha256":h(b"test-memory-worker-shape-not-a-real-actor"),
           "tape_sha256":h(b"test-memory-tape-shape-no-guest-inputs"),
           "logical_cell":CELL,"native_rc":0 if self.phase=="RESTORED" else None,
           "device_write":False,"image_modified":False}
        if self.phase=="RESTORED":
            r.update(native_journal_sha256=h(data(e)),native_summary_sha256=h(b"test local application memory terminal"))
        return r
    def finish(self,why):
        self.modify(86,85,"MODELED_RETURN_FROM_"+why)
        view=self.read_value("INDEPENDENT_MEMORY_TEST_RESTORE_READ")
        self.events += [{"event":"RESTORE_VIEW_READBACK","tick":441,"effective_raw":view,"underlying_rom_raw":85,"why":why},
                        self.observe("RESTORED_NATIVE",35,450,516,False),
                        {"event":"COMPLETE","tick":520,"success":True,"applied":True,"rollback_reason":why,"input_count":3542,
                        "model_resets":0,"watchdog":0,"native_rom_check":True,"underlying_rom_immutable":True}]
        self.phase="RESTORED"
        emit("STORED_TERMINAL",run_id=self.run,reason=why,revision=self.rev)
    def later(self,run_id):
        with self.lock:
            if self.run==run_id and self.phase=="ACTIVE":
                emit("INDEPENDENT_TEST_TIMER",run_id=run_id,not_a_status_request=True)
                self.finish("LEASE_TIMEOUT")
    def request(self,op,args,evict):
        with self.lock:
            self.counts[op]=self.counts.get(op,0)+1
            emit("APP_DISPATCH",op=op,request_run_id=args.get("run_id"),actor_before=self.run,phase_before=self.phase)
            if op=="info":
                need(args=={},"TEST_INFO_ARGUMENT")
                return {"logical_cell":CELL,"axis_CD":[20,30,45,65,90,125],"axis_CB":[0,8,16,32,64,96,160],
                        "values":[85 if i==17 else i+20 for i in range(42)],"qa_only":True,"qa_origin":MODE}
            if op=="read":
                need(args==CELL and self.phase in (None,"RESTORED"),"NO_PARALLEL_TEST_ACTOR")
                evict()
                self.raw=85
                self.generation+=1
                self.run=secrets.token_hex(16);self.phase="READY";self.rev=0
                self.events=[self.observe("BASE_NATIVE",31,350,515,True),
                             {"event":"READY","tick":400,"profile_cell_raw":self.read_value("READY_TEST_STORE"),"native_paused":True}]
                emit("TEST_RUN_CREATED",run_id=self.run,index=self.generation)
                return self.snapshot()
            keys={"run_id",*CELL,"original_raw","candidate_raw"} if op=="stage" else {"run_id"}
            need(set(args)==keys and self.run is not None and args["run_id"]==self.run,"TEST_SESSION_NOT_CURRENT")
            if op=="stage":
                need(self.phase=="READY" and {k:args[k] for k in CELL}==CELL and args["original_raw"]==85 and args["candidate_raw"]==86,
                     "TEST_ONE_FIXED_CELL")
                self.phase="STAGED"
            elif op=="apply":
                need(self.phase=="STAGED","TEST_NO_DUPLICATE_APPLY")
                self.modify(85,86,"TEST_APPLY_RECEIVED_ONCE")
                rb=self.read_value("INDEPENDENT_MEMORY_TEST_APPLY_READ")
                self.events += [{"event":"APPLIED_VIEW_READBACK","tick":400,"effective_raw":rb,"underlying_rom_raw":85},
                                self.observe("APPLIED_NATIVE",33,405,519,True)]
                self.phase="ACTIVE"
                if self.case=="apply_lost_later":
                    self.timer=threading.Timer(2.5,self.later,(self.run,))
                    self.timer.daemon=True;self.timer.start()
                if self.case in ("apply_lost_later","no_terminal"):
                    return DROP
            elif op=="restore":
                need(self.phase=="ACTIVE","TEST_NO_DUPLICATE_RESTORE")
                self.finish("EXPLICIT_RESTORE")
                return DROP
            elif op=="status":
                # Existing production route is consumed read-only; this fixture does not enact timeout in status.
                reply=self.snapshot()
                emit("STATUS_CACHE_ONLY",run_id=self.run,revision=self.rev,phase=self.phase,actual_memory_change=False)
                if self.case=="foreign_receipt":
                    self.foreign=secrets.token_hex(16)
                    need(self.foreign!=self.run,"RUN_ID_COLLISION")
                    emit("NEGATIVE_FOREIGN_RESPONSE",requested=self.run,returned=self.foreign)
                    reply["run_id"]=self.foreign
                if self.case=="incomplete_terminal":
                    reply["events"]=reply["events"][:-1]
                if self.case=="prefix_changed":
                    reply["events"][0]["native_reads"][0]["tick"]+=1
                return reply
            elif op=="receipt":
                need(self.phase=="RESTORED","TEST_RECEIPT_REQUIRES_TERMINAL")
            else:
                emit("UNEXPECTED_SENSITIVE_OPERATION",op=op,actor=self.run)
                raise ValueError("TEST_NO_LOSS_RETRY_OR_UNKNOWN_OPERATION")
            return self.snapshot()
    def done(self):
        with self.lock:
            if self.timer is not None:self.timer.cancel()
            emit("STOPPED",run_id=self.run,raw=self.raw,revision=self.rev,phase=self.phase,counts=self.counts)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("base","qa","candidate"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--case",choices=CASES,required=True);a=p.parse_args()
    select_source,guard=approved_http_support(a.qa)
    members=planned_parts(a.base,a.candidate)
    Local,Handler=select_source(members)

    class FixtureHandler(Handler):
        def end_headers(self):
            self.send_header("X-M405-QA-Mode",MODE)
            super().end_headers()
        def send_data(self,status,body,mime="application/json; charset=utf-8",csp="default-src 'none'"):
            meta=json.loads(body) if mime.startswith("application/json") else {}
            emit("HTTP_RESPONSE",method=self.command,path=self.path,status=status,body_sha256=h(body),
                 body_phase=meta.get("phase"),body_run=meta.get("run_id"),request_version=self.request_version)
            return super().send_data(status,body,mime,csp)
        def json(self,status,obj):
            if obj is DROP:
                self.close_connection=True
                emit("SOCKET_CLOSED_NO_HTTP_HEADERS",method=self.command,path=self.path,run_id=self.server.editor.run)
                self.connection.shutdown(socket.SHUT_RDWR)
                return
            return super().json(status,obj)

    def stop(*_):raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM,stop)
    model=Model(a.case)
    guard()  # Previous approved test guard; only AF_INET stream bind('127.0.0.1',0), no outbound/device/child.
    with Local(("127.0.0.1",0),FixtureHandler,bind_and_activate=False) as server:
        TCPServer.server_bind(server);server.server_activate()
        ip,server.server_port=server.socket.getsockname()
        need(ip=="127.0.0.1","LOCAL_BIND")
        server.host=ip+":"+str(server.server_port);server.server_name=ip
        server.token=secrets.token_urlsafe(32);server.page=members["START_RU.html"].decode()
        server.fresh=Disabled();server.lesson=Disabled();server.editor=model
        emit("READY",origin="http://"+server.host,source=MODE,case=a.case,loopback_only=True,
             entry_sha256=UI["START_RU.html"],production_backend_started=False)
        try:
            server.serve_forever(poll_interval=0.1)
        except KeyboardInterrupt:
            pass
    model.done()
if __name__=="__main__":
    main()
