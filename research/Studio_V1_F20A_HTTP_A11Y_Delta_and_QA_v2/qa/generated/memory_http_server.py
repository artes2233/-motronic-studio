#!/usr/bin/env python3
"""M31 Studio HTTP QA only. No ECU, guest, native library, file writer or device I/O."""
import argparse
import ast
import hashlib
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import secrets
import signal
import socket
from socketserver import TCPServer
import sys
import time
from types import SimpleNamespace
from zipfile import ZipFile

MODE = "APPLICATION_MEMORY_TEST_ONLY"
RUNTIME_ID = "libfile_fde3_f-4d609cc4b9d08191ab259e6de439b47e_95bc02ee52f081919164aa33f980b9a6"
RUNTIME_SHA = "54b3beab4ca57c2d23daedd29a1ac727471cc00d0fa347260d48a890709b490e"
MEMBERS = {
    "START_RU.html": "81f84d2dc95f9729f1ab0e5333d76a8ee7c4e1c1842f2dddc4ab5e35f1d6d7f6",
    "serve.py": "72157e480b3feba0c6bde167309aa8df466f8ceac6efc0edec2b39ff17f8f7dc",
    "fresh_bridge.py": "2a223eec873f9fb393201a05a0449848e49d4cc0b12b6c153367f212ba11fe32",
    "live_f20a.py": "f458d0d98ec6efba12ef78d589443c3662c9b672c324172ff2bc82c7afeeb0d8",
    "f20a_lesson.py": "fd916af8d4adbc3caa8de0d7e602e12ebceb046023e3cd16914220939f193bce",
    "editor_ui.js": "6d6cdc6b9ebbf322864ece2aac6e87ade49b4f5e4a1636cbbb0937546fba62fd",
}
OVERLAY_FILES = {'START_RU.html': '0f633cbdd45cfb3207504b8ca6be7e75087d3cd2161bd43bef127fc33f99fa1f', 'editor_ui.js': '55e50d24afc8b1966090e25a0b04004767ba6ba8598ba8020080f6ba6c72a024', 'serve.py': 'fbc9b95d1d6d3e501c286aa46a0c087f1c646eaae42799eec3bcffe9fec22e65'}
A11Y_FILES = {'START_RU.html': '65ab18f33ba95778b8bfda378dfb1c8c258b83321368c04cb45fc4b3d7f194e9', 'editor_ui.js': '2d434bba9c9f08ffea8e28a6a2f66e529e5678ba59e342e7cfb81eb22db5fe08', 'serve.py': '2fb7bf61d28f9b9144d5ab09fe87d55ee75b30d3f5757f0e639e12e9fd3f52e6'}
ROM_ID = "57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK_ID = "5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
CELL = {"map":"F20A","cell":"F22C","row0":2,"col0":3,"rom_sha256":ROM_ID,"mask_sha256":MASK_ID}
CASES = ("success","drop_apply","drop_restore","expired","foreign","mismatch","incomplete_receipt","info_failure","context_switch")
DROP = object()


def sha(x):
    return hashlib.sha256(x).hexdigest()


def emit(event, **values):
    print(json.dumps({"event":event, **values}, ensure_ascii=False, separators=(",", ":"), allow_nan=False), flush=True)


def need(ok, why):
    if not ok:
        raise ValueError(why)


def pinned_members(path, candidate=None, release=None, release_sha=None):
    b=path.read_bytes()
    need(len(b)==990172 and sha(b)==RUNTIME_SHA,"EXACT_ZIP_PIN_REQUIRED")
    with ZipFile(path) as z:
        out={name:z.read(name) for name in MEMBERS}
    need(all(sha(out[k])==v for k,v in MEMBERS.items()),"APP_MEMBER_SHA_MISMATCH")
    need((release is None)==(release_sha is None) and not (release and candidate),"CHOOSE_ONE_UI_SOURCE")
    variant="release_v0"
    files=None
    if candidate is not None:
        files={k:(candidate/k).read_bytes() for k in OVERLAY_FILES}
        keys={k:sha(v) for k,v in files.items()}
        need(keys==OVERLAY_FILES or keys==A11Y_FILES,"UNKNOWN_UI_OVERLAY")
        variant="http01_reference" if keys==OVERLAY_FILES else "a11y_candidate"
    if release is not None:
        need(sha(release.read_bytes())==release_sha,"PACKAGED_RELEASE_CHANGED")
        with ZipFile(release) as z:
            f={n:z.read(n) for n in MEMBERS}
        need({k:sha(f[k]) for k in A11Y_FILES}==A11Y_FILES,"PACKAGED_RELEASE_UI_PIN")
        need(all(f[k]==out[k] for k in MEMBERS if k not in A11Y_FILES),"PACKAGED_RELEASE_NON_UI_PIN")
        files={k:f[k] for k in A11Y_FILES}
        variant="a11y_release"
    if files is not None:
        need(files["serve.py"].replace(sha(files["START_RU.html"]).encode(),MEMBERS["START_RU.html"].encode(),1)
             ==out["serve.py"],"NON_UI_TRANSPORT_DIFF")
        need(files["START_RU.html"].replace(files["editor_ui.js"].strip(),out["editor_ui.js"].strip(),1)
             ==out["START_RU.html"],"NON_EDITOR_PAGE_DIFF")
        out.update(files)
    need(out["START_RU.html"].count(out["editor_ui.js"].strip())==1,"INLINE_EDITOR_PIN")
    return out, variant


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


class MemoryCell:
    """Separate state authority. No API request dictionaries are kept here."""
    def __init__(self):
        self._value=85
        self.revision=0

    def read(self, reason):
        emit("MEMORY_READ",reason=reason,raw=self._value,revision=self.revision,origin=MODE)
        return self._value

    def store(self, expected, new, reason):
        need(self._value==expected and type(new) is int and new in (84,85,86),"QA_MEMORY_PRECONDITION")
        self._value=new
        self.revision+=1
        emit("MEMORY_WRITE",reason=reason,raw=self._value,revision=self.revision,origin=MODE)


class DisabledBackend:
    """Actual stock/lesson modules are never imported."""
    def close(self):
        pass

    def request(self, *_):
        emit("OTHER_FAMILY_DENIED")
        raise RuntimeError("QA_MODEL_NO_GUEST_TRANSPORT")


class MemoryEditor:
    def __init__(self, case):
        self.case=case
        self.cell=MemoryCell()
        self.run_id=None
        self.phase=None
        self.events=[]
        self.deadline=None
        self.infos=0
        self.foreign=None

    def witness(self, label, call, tick, state, as_used):
        r0=self.cell.read(label+"/lookup_A")
        r1=self.cell.read(label+"/lookup_B")
        need(r0==r1,"QA_TWO_READS_DISAGREE")
        # Synthetic numbers satisfy the unchanged app's schema; these are not physical samples.
        need(r0 in (85,86),"QA_FX_RAW_UNDEFINED")
        return {"event":label,"call":call,"cd":45,"cb":35,
                "q8":22456+232*(r0-85),"raw4663":87+(r0-85),"raw44cc":state,"rawR8C":state if as_used else None,
                "q_tick":tick+20,"form_tick":tick+22,"r8c_tick":tick+35 if as_used else 0,
                "native_reads":[{"pc":0x3703,"tick":tick+2,"raw":r0},{"pc":0x3722,"tick":tick+10,"raw":r1}]}

    def reply(self, *, phase=None, events=None, run=None):
        p=self.phase if phase is None else phase
        d={"source":"NATIVE_B25_VM_FIXED_OVERLAY","qa_only":True,"qa_origin":MODE,
           "run_id":self.run_id if run is None else run,"phase":p,
           "events":self.events if events is None else events,"logical_cell":CELL,
           "rom_sha256":ROM_ID,"mask_sha256":MASK_ID,
           "worker_sha256":sha(b"M31-QA-memory-only-no-worker"),
           "tape_sha256":sha(b"M31-QA-synthetic-contract-no-tape"),
           "device_write":False,"image_modified":False,"native_rc":None}
        if p=="RESTORED":
            d.update(native_rc=0,
                     native_journal_sha256=sha(b"M31-QA-synthetic-compatibility-not-a-native-log"),
                     native_summary_sha256=sha(b"M31-QA-synthetic-compatibility-not-a-native-summary"))
        return d

    def check(self, op, args):
        keys={"run_id",*CELL,"original_raw","candidate_raw"} if op=="stage" else {"run_id"}
        need(set(args)==keys and self.run_id is not None and args.get("run_id")==self.run_id,"QA_FOREIGN_SESSION_REQUEST")
        if self.deadline is not None and time.monotonic()>=self.deadline and self.phase=="ACTIVE":
            emit("LEASE_EXPIRED",run_id=self.run_id,reason="test_server_monotonic_deadline_only")
            self.cell.store(86,85,"TEST_MODEL_LEASE_RESTORE")
            self.phase="EXPIRED"
            raise ValueError("QA_SESSION_EXPIRED")

    def request(self, op, args, evict):
        emit("APP_DISPATCH",op=op,run_id=args.get("run_id"),origin=MODE)
        if op=="info":
            need(args=={},"QA_INFO_ARGUMENTS")
            self.infos+=1
            if self.case=="info_failure" and self.infos==2:
                raise RuntimeError("QA_SECOND_MAP_INFO_INTENTIONAL_503")
            return {"logical_cell":CELL,"axis_CD":[12,21,30,43,50,65],"axis_CB":[0,8,16,32,64,96,160],
                    "values":[85 if x==17 else 10+x for x in range(42)],"qa_only":True,"qa_origin":MODE}
        if op=="read":
            need(args==CELL and self.run_id is None,"QA_ONLY_EXACT_F22C_AND_ONE_SESSION")
            evict()
            self.run_id=secrets.token_hex(16)
            self.phase="READY"
            self.events=[self.witness("BASE_NATIVE",31,350,515,True),
                         {"event":"READY","tick":400,"profile_cell_raw":self.cell.read("INITIAL_READY"),"native_paused":True}]
            return self.reply()
        self.check(op,args)
        if op=="stage":
            need(self.phase=="READY" and {k:args[k] for k in CELL}==CELL
                 and args["original_raw"]==85 and args["candidate_raw"]==86,"QA_STAGE_FIXED_CELL_ONLY")
            need(self.cell.read("STAGE_NON_MUTATION")==85,"QA_STAGE_MUST_NOT_CHANGE_STORE")
            self.phase="STAGED"
        elif op=="apply":
            need(self.phase=="STAGED","QA_STAGE_REQUIRED")
            self.cell.store(85,86,"EXPLICIT_APPLY_FIXTURE")
            v=self.cell.read("INDEPENDENT_APPLY_READBACK")
            self.events.extend([{"event":"APPLIED_VIEW_READBACK","tick":400,"effective_raw":v,"underlying_rom_raw":85},
                                self.witness("APPLIED_NATIVE",33,405,519,True)])
            self.phase="ACTIVE"
            if self.case=="expired":
                self.deadline=time.monotonic()+0.75
            if self.case=="drop_apply":
                return DROP
            if self.case=="incomplete_receipt":
                return self.reply(events=self.events[:-1])
        elif op=="status":
            need(self.phase in ("READY","STAGED","ACTIVE"),"QA_STATUS_PHASE")
            if self.case=="mismatch" and self.phase=="ACTIVE":
                self.cell.store(86,84,"CONTROLLED_QA_STORAGE_DRIFT")
            v=self.cell.read("SEPARATE_HTTP_STATUS_GETS_MEMORY")
            if self.case=="foreign" and self.phase=="ACTIVE":
                self.foreign=secrets.token_hex(16)
                need(self.foreign != self.run_id, "QA_RUN_COLLISION")
                emit("FOREIGN_RESPONSE_SUBSTITUTION",requested=self.run_id,returned=self.foreign)
                return self.reply(run=self.foreign)
            if v!=(86 if self.phase=="ACTIVE" else 85):
                return self.reply(phase="UNKNOWN",events=[])
        elif op in ("restore","loss"):
            need(self.phase=="ACTIVE" and (op=="restore" or self.case=="context_switch"),"QA_CANNOT_RESTORE_IN_PHASE")
            why="EXPLICIT_RESTORE" if op=="restore" else "CONTROL_LOST"
            self.cell.store(86,85,"EXPLICIT_RESTORE_FIXTURE" if op=="restore" else "QA_CONTEXT_LOSS_IN_MEMORY_ONLY")
            v=self.cell.read("INDEPENDENT_RESTORE_READBACK")
            self.events.extend([{"event":"RESTORE_VIEW_READBACK","tick":441,"effective_raw":v,"underlying_rom_raw":85,
                                 "why":why},
                                self.witness("RESTORED_NATIVE",35,450,516,False),
                                {"event":"COMPLETE","success":True,"applied":True,"rollback_reason":why,
                                 "tick":520,"input_count":3542,"model_resets":0,"watchdog":0,"native_rom_check":True,
                                 "underlying_rom_immutable":True}])
            self.phase="RESTORED"
            if self.case=="drop_restore":
                return DROP
        elif op=="receipt":
            need(self.phase=="RESTORED","QA_NO_TERMINAL_RECEIPT")
            need(self.cell.read("SEPARATE_HTTP_RECEIPT_GETS_MEMORY")==85,"QA_RECEIPT_STORE_MISMATCH")
        else:
            # There is no device transport, even for the application's loss endpoint.
            raise ValueError("QA_OPERATION_OUTSIDE_HARNESS")
        return self.reply()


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


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("runtime",type=Path)
    p.add_argument("case",choices=CASES)
    p.add_argument("--candidate",type=Path)
    p.add_argument("--release",type=Path)
    p.add_argument("--release-sha")
    a=p.parse_args()
    members,variant=pinned_members(a.runtime,a.candidate,a.release,a.release_sha)
    LocalServer, Handler=app_classes(members)
    class MarkedHandler(Handler):
        def end_headers(self):
            self.send_header("X-M405-QA-Mode",MODE)
            super().end_headers()

        def send_data(self,status,body,mime="application/json; charset=utf-8",csp="default-src 'none'"):
            meta={}
            if mime.startswith("application/json"):
                d=json.loads(body)
                meta={("app_status" if k=="status" else k):d[k] for k in ("run_id","phase","status","qa_only") if k in d}
            emit("HTTP_RESPONSE",method=self.command,path=self.path,status=status,bytes=len(body),request_version=self.request_version,**meta)
            return super().send_data(status,body,mime,csp)

        def json(self,status,obj):
            if obj is DROP:
                emit("RESPONSE_DROPPED",method=self.command,path=self.path,no_http_headers=True,
                     run_id=self.server.editor.run_id)
                self.close_connection=True
                self.connection.shutdown(socket.SHUT_RDWR)
                return
            if isinstance(obj,dict) and "status" in obj and status>=400:
                # Record the reason without reflecting any request, token, or origin string.
                emit("APP_REFUSAL",http_status=status,path=self.path)
            return super().json(status,obj)

    configure_isolation()
    # TCPServer bind avoids HTTPServer's reverse DNS call. The accepted app LocalServer and
    # its get_request() timeout are retained. Host and Origin are still checked by Handler.
    with LocalServer(("127.0.0.1",0),MarkedHandler,bind_and_activate=False) as s:
        TCPServer.server_bind(s)
        s.server_activate()
        bind_ip,s.server_port=s.socket.getsockname()
        need(bind_ip=="127.0.0.1","QA_BOUND_OUTSIDE_LOOPBACK")
        s.host="127.0.0.1:"+str(s.server_port)
        s.server_name="127.0.0.1"
        s.token=secrets.token_urlsafe(32)
        s.page=members["START_RU.html"].decode("utf-8")
        s.fresh=DisabledBackend()
        s.lesson=DisabledBackend()
        s.editor=MemoryEditor(a.case)
        def stop(*_):
            raise KeyboardInterrupt()
        signal.signal(signal.SIGTERM,stop)
        emit("READY",origin="http://"+s.host,case=a.case,source=MODE,bind=bind_ip,backend_imports=False,
             native_executed=False,production_main=False,
             entry_sha=sha(members["START_RU.html"]),editor_sha=sha(members["editor_ui.js"]),
             variant=variant,packaged_release_sha256=a.release_sha)
        try:
            s.serve_forever(poll_interval=0.1)
        except KeyboardInterrupt:
            pass
        final=s.editor.cell.read("FINAL_TEST_STORE_AUDIT")
        emit("STOPPED",final_raw=final,revision=s.editor.cell.revision,origin=MODE,
             run_id=s.editor.run_id,phase=s.editor.phase)

if __name__=="__main__":
    main()
