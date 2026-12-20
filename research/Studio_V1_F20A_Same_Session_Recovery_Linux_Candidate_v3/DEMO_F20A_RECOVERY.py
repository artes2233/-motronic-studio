#!/usr/bin/env python3
"""Motronic Studio: F20A lost HTTP reply demo. Application memory only; no ROM or worker."""
import argparse, ast, copy, hashlib, json, secrets, signal, socket, sys, threading
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from socketserver import TCPServer
from types import SimpleNamespace

PINNED = {'START_RU.html': '7f4d42286dd76ecaa1139a2d432f56a7779de737b66c8a522da9b3a7025cbc4a', 'editor_ui.js': '73b36403d2a36734a490d5cf8891098023989a738a00ef557ec14a425ae7e2ec', 'editor_panel.html': 'c83e8b2bbb40bf043dc3bed056b1a70a17fe5c89905484716a9eafdb17a6232f', 'serve.py': '360c180a8f6ab759d734da41665f5151ef05f0c8fe5956baabf40a67e5e5ebe4', 'fresh_bridge.py': '2a223eec873f9fb393201a05a0449848e49d4cc0b12b6c153367f212ba11fe32', 'live_f20a.py': 'f458d0d98ec6efba12ef78d589443c3662c9b672c324172ff2bc82c7afeeb0d8', 'f20a_lesson.py': 'fd916af8d4adbc3caa8de0d7e602e12ebceb046023e3cd16914220939f193bce'}

def sha(x):
    return hashlib.sha256(x).hexdigest()

def need(ok, why):
    if not ok:
        raise ValueError(why)

def app_classes(files):
    def tree(name):
        return ast.parse(files[name],filename=name)
    def select(t, typ, names):
        found=[n for n in t.body if isinstance(n,typ) and n.name in names]
        need(len(found)==len(names) and {n.name for n in found}==set(names),"EXACT_AST_SELECTION")
        return ast.Module(body=found,type_ignores=[])
    def fields(t, names):
        found={}
        for n in t.body:
            if not isinstance(n,ast.Assign) or len(n.targets)!=1 or not isinstance(n.targets[0],ast.Name) or n.targets[0].id not in names:
                continue
            v=n.value
            if isinstance(v,ast.BinOp):
                need(n.targets[0].id=="REP_MAX" and ast.unparse(v)=="6 * 1024 * 1024","REP_LIMIT_EXACT")
                found[n.targets[0].id]=6*1024*1024
            else:
                found[n.targets[0].id]=ast.literal_eval(v)
        need(set(found)==set(names),"AST_CONSTANTS_EXACT")
        return found
    pure={"json":json,"__name__":"qa_exact_json_parser"}
    t=select(tree("fresh_bridge.py"),ast.FunctionDef,{"need","unambiguous","parse"})
    exec(compile(t,"fresh_bridge.py (pinned pure parser only)","exec"),pure)
    edit=fields(tree("live_f20a.py"),{"PREFIX","ROUTES"})
    lesson=fields(tree("f20a_lesson.py"),{"URI_PREFIX","ROUTES"})
    serving=tree("serve.py")
    values=fields(serving,{"HTML_SHA","REQ_MAX","REP_MAX","FRESH_ROUTES"})
    need(values["HTML_SHA"]==sha(files["START_RU.html"]),"ORIGINAL_HANDLER_REQUIRES_EXACT_PAGE")
    ns={"BaseHTTPRequestHandler":BaseHTTPRequestHandler,"HTTPServer":HTTPServer,"json":json,
        "secrets":secrets,"compare_digest":compare_digest,
        "fresh_bridge":SimpleNamespace(parse=pure["parse"]),
        "subprocess":SimpleNamespace(SubprocessError=RuntimeError,TimeoutExpired=TimeoutError),
        "EDIT_ROUTES":tuple(edit["PREFIX"]+x for x in edit["ROUTES"]),
        "LESSON_ROUTES":tuple(lesson["URI_PREFIX"]+x for x in lesson["ROUTES"]),
        "__name__":"qa_exact_application_serving", **values}
    classes=select(serving,ast.ClassDef,{"Handler","LocalServer"})
    exec(compile(classes,"serve.py (pinned LocalServer and Handler only)","exec"),ns)
    return ns["LocalServer"],ns["Handler"]

def configure_isolation():
    """Reject non-loopback I/O in this server process; no namespaces or external routes."""
    def limit(event, args):
        if event=="socket.__new__":
            _,family,kind,_=args
            if family==socket.AF_INET and kind==socket.SOCK_STREAM:
                return
            raise RuntimeError("QA_ONLY_IPV4_TCP")
        if event=="socket.bind":
            _, endpoint=args
            if type(endpoint) is tuple and endpoint==("127.0.0.1",0):
                return
            raise RuntimeError("QA_ONLY_EPHEMERAL_LOOPBACK")
        if event.startswith("socket.") or event.startswith("subprocess.") or (
            event in {"os.exec","os.fork","os.forkpty","os.posix_spawn","os.system","ctypes.dlopen"}):
            raise RuntimeError("QA_SOCKET_OR_PROCESS_DENIED")
        if event=="open":
            path,_,flags=args
            if ((isinstance(path,(str,bytes)) and
              (str(path).lstrip("b'").startswith(("/dev/","/sys/")))) or
               (isinstance(flags,int) and flags & 3)):
                raise RuntimeError("QA_DEVICE_OR_FILE_WRITE_DENIED")
    sys.addaudithook(limit)

ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"

MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"

CELL={"map":"F20A","cell":"F22C","row0":2,"col0":3,"rom_sha256":ROM,"mask_sha256":MASK}

MODE="APPLICATION_MEMORY_TEST_ONLY"

DROP=object()

def h(b):return hashlib.sha256(b).hexdigest()

def data(x):return json.dumps(x,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()

def emit(event,**kw):
    print(data({"event":event,**kw}).decode(),flush=True)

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

ALLOWED = frozenset("/api/f20a-edit/"+op for op in ("info","read","stage","apply","restore","status","receipt"))
ANCHOR = '<section id="oneCellEditor" aria-labelledby="oneCellTitle">'
NOTICE = ('<p id="m31MemoryPreview" class="notice"><strong>Тестовая память приложения. ЭБУ и VM не запущены.</strong> '
          'Числа, такты и упоминания гостя в этой вкладке относятся к тестовой модели. '
          'Экспорт содержит пометку qa_only; не используйте его как нативную квитанцию.</p>')
LOSS_BUTTON = '<button id="oneLoss" disabled>'

def verify(root):
    files = {}
    for name, expected in PINNED.items():
        p = root / name
        need(p.is_file() and not p.is_symlink() and p.stat().st_size < 2_000_000, "PACKAGED_MEMBER_INVALID: "+name)
        b = p.read_bytes()
        need(h(b) == expected, "PACKAGED_MEMBER_SHA_MISMATCH: "+name)
        files[name] = b
    page = files["START_RU.html"].decode("utf-8")
    need(page.count(ANCHOR) == page.count(LOSS_BUTTON) == 1 and 'id="m31MemoryPreview"' not in page,
         "DEMO_LABEL_ANCHOR")
    return files, page

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--verify",action="store_true",help="check packaged bytes, no HTTP server")
    ap.add_argument("--case",choices=("restore_lost","no_terminal"),default="restore_lost")
    a = ap.parse_args()
    try:
        files,page = verify(Path(__file__).resolve().parent)
        Local,Handler = app_classes(files)
    except (ValueError, OSError, SyntaxError) as exc:
        print("PREFLIGHT_REFUSED: "+str(exc),file=sys.stderr)
        return 2
    if a.verify:
        emit("STATIC_OK",source=MODE,entry_sha256=PINNED["START_RU.html"],
             qualified_members=sorted(files),server_started=False,worker_started=False)
        return 0

    class PreviewHandler(Handler):
        def end_headers(self):
            self.send_header("X-M405-QA-Mode",MODE)
            super().end_headers()
        def do_POST(self):
            if self.path not in ALLOWED:
                if self.local():
                    emit("MODEL_ROUTE_DENIED",method="POST",path=self.path)
                    self.fail(404,"В этом режиме доступна только тестовая модель F20A.")
                return
            return super().do_POST()
        def send_data(self,status,body,mime="application/json; charset=utf-8",csp="default-src 'none'"):
            meta=json.loads(body) if mime.startswith("application/json") else {}
            emit("HTTP_RESPONSE",method=self.command,path=self.path,status=status,body_sha256=h(body),
                 body_phase=meta.get("phase"),body_run=meta.get("run_id"))
            return super().send_data(status,body,mime,csp)
        def json(self,status,obj):
            if obj is DROP:
                self.close_connection=True
                emit("SOCKET_CLOSED_NO_HTTP_HEADERS",method=self.command,path=self.path,run_id=self.server.editor.run)
                self.connection.shutdown(socket.SHUT_RDWR)
                return
            return super().json(status,obj)

    def stop(*_): raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM,stop)
    model=Model(a.case)
    configure_isolation()
    with Local(("127.0.0.1",0),PreviewHandler,bind_and_activate=False) as server:
        TCPServer.server_bind(server)
        server.server_activate()
        ip,server.server_port=server.socket.getsockname()
        need(ip=="127.0.0.1","LOCAL_BIND")
        server.host=ip+":"+str(server.server_port)
        server.server_name=ip
        server.token=secrets.token_urlsafe(32)
        server.page=page.replace(ANCHOR,ANCHOR+NOTICE,1).replace(LOSS_BUTTON,'<button id="oneLoss" hidden disabled>',1)
        server.fresh=Disabled()
        server.lesson=Disabled()
        server.editor=model
        emit("READY",origin="http://"+server.host,source=MODE,case=a.case,loopback_only=True,
             entry_sha256=PINNED["START_RU.html"],production_backend_started=False,app_controls_are_exact=True)
        try:
            server.serve_forever(poll_interval=.1)
        except KeyboardInterrupt:
            pass
    model.done()
    return 0

if __name__=="__main__":
    raise SystemExit(main())
