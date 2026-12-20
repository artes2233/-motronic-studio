#!/usr/bin/env python3
"""Independent M16 preflight of fixed F482 and same-process pause fences; no sockets or process starts."""
import argparse,importlib,io,json,shutil,sys,tempfile,time,zipfile,re
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from native_adc_same_run import H,need,tape_rows
from verify_f482_pair import load,manifest,REC,ZIP,TAPE,WORKER,ROM,MASK,NEW_ROLES,clear_json as parse

ADDON="779fba96280c8ad8b29bcc921188ba6ac08d195f3169cd4c307e27ab48f9556a"
MODULE="2baebabad96e9917afe1e8ce99da69c2d43ab02968951050eb46874aa2bfb4f7"
HOST="a3aa30dfca72504dda7fc17f77746c602a50757f6ad66cdb00f2de4c2fbefa2f"
OLDHTML="276b2b14f8a1c03bd321079755e00ba08cb9d1363b0a3b6f84ae726d32332328"
URI="/api/mvp03/f482-lesson/"
PAUSE="/api/mvp03/live-adc/"
EXPECTED={"schema":"motronic405-f482-lesson-request.v1","recipe_id":"F425_F482_CD66_D2_30_READ_VIEW_V1",
  "profile":"B25_7951_F425_F482_CD66_D2_30_PRIVATE_VIEW_ONLY","map_id":"F425","row_index":5,
  "column_index":1,"expected_old_raw":66,"new_raw":67,"request_nonce":"a"*32}
TAPE_LENGTH=73195
M14_ASSET_KEYS={"input_tape.csv","qualification_receipt.json","qualified_native_checker.py","f482_fixed_observer"}

def setup(a):
    d=a.app.resolve();mod=load(d/"f482_lesson.py",MODULE,128*1024)
    host=load(d/"serve.py",a.host_sha,128*1024)
    html=load(d/"START_RU.html",a.html_sha,2*1024*1024)
    baseline=load(a.backend_host,HOST,128*1024)
    need(host==baseline.replace(OLDHTML.encode(),a.html_sha.encode(),1),"only prepared composed host HTML pin changes")
    addon,inv=manifest(load(a.addon,ADDON,128*1024),11)
    with addon:
        need(addon.read("f482_lesson.py")==mod and
             parse(addon.read("API_CONTRACT.json"))["run_fixed_fields"]=={k:v for k,v in EXPECTED.items() if k!="request_nonce"},
             "exact fixed F482 shape from approved additive source")
    f=d/"f482_material"
    t=load(f/"input_tape.csv",TAPE,TAPE_LENGTH)
    need(len(t)==TAPE_LENGTH and len(tape_rows(t,7200003))==4613 and t.count(b"\n")==4613,
         "exact 73195 B and 4613 board/sensor events")
    q,qi=manifest(load(a.qual,ZIP),30)
    with q:
        rr=q.read("pair_receipt.json");need(H(rr)==REC and (f/"qualification_receipt.json").read_bytes()==rr,
          "same external M14 archive receipt, not runtime B evidence")
        rc=parse(rr);refs=rc["runs"];need(q.read("input_tape.csv")==t and
          load(f/"f482_fixed_observer",WORKER,512*1024)==q.read("f482_fixed_observer"),"exact original qualified tape and worker")
        need(all(q.read("A/native/"+n)==(f/"archived_control"/n).read_bytes() for n in NEW_ROLES) and
             {x.relative_to(f).as_posix() for x in f.rglob("*") if x.is_file()}==M14_ASSET_KEYS|{"archived_control/"+n for n in NEW_ROLES},
             "only archived control A installed; historical B is not a payload asset")
    return d,f,t,refs,len(inv)

def audit(a):
    d,asset,t,refs,inv=setup(a)
    sys.path.insert(0,str(d))
    M=importlib.import_module("serve");L=M.f482_lesson;C=M.paused_contract;P=M.paused_runtime
    need(Path(M.__file__).resolve()==d/"serve.py" and Path(L.__file__).resolve()==d/"f482_lesson.py" and
         L.URI_PREFIX==URI and L.ORIG_TAPE_SIZE==TAPE_LENGTH and L.TAPE_SHA==TAPE and
         L.WORKER_SHA==WORKER and L.validate_request(EXPECTED)==EXPECTED,"verified actual module and closed recipe")
    exact={"job_id":"f482job-"+"1"*32,"run_id":"f482lessonrun-"+"2"*32,"launcher_nonce":"3"*48}
    closed=[];posted=[]
    class Old:
        def __init__(self,n):self.n=n
        def close(self):closed.append(self.n)
    # Use the actual Lab state/authorization logic around an inert fixture. There is no OS child for this test.
    live=P.Active.__new__(P.Active);live.started=time.monotonic_ns();live.last=live.started
    live.ids={"job_id":"liveadcjob-"+"4"*32,"run_id":"liveadcrun-"+"5"*32,"launcher_nonce":"6"*48}
    live.child=SimpleNamespace(poll=lambda:None);live.sealed=None
    live.state={"status":"PAUSED","revision":6,"cycle":1381010,"steps":104784,"native_seq":5395,
                "pending":0,"raw0":433,"raw2":349,"fingerprint":"8"*16}
    live.revision_nonce="9"*32;live.close=lambda:closed.append("paused-live-holder")
    lab=P.Lab.__new__(P.Lab);lab.active=None;lab.nonces=set();lab.check_pins=lambda:None
    holder=SimpleNamespace(host="127.0.0.1:8765",token="t"*43,paused_lab=lab,fresh=Old("stock"),lesson=Old("F20A"),
        f8ca=Old("F8CA"),f13a=Old("F13A"),f482=None)
    def call(path,obj,headers=None):
        i=M.Handler.__new__(M.Handler);i.server=holder;i.path=path;i.client_address=("127.0.0.1",1234)
        v=obj if isinstance(obj,bytes) else json.dumps(obj,separators=(",",":")).encode()
        h={"Content-Type":"application/json","Content-Length":str(len(v)),"Host":holder.host,
           "Origin":"http://"+holder.host,"X-Bench-Token":holder.token,"Sec-Fetch-Site":"same-origin",**(headers or {})}
        i.headers=Message()
        for k,x in h.items():i.headers[k]=x
        i.rfile=io.BytesIO(v)
        res=[];i.fail=lambda st,err:res.append((st,err));i.send_data=lambda s,b,m:res.append((s,b)) or True
        i.json=lambda s,o:res.append((s,o)) or True
        i.do_POST();need(len(res)==1,"exactly one local Handler response")
        posted.append((path,res[0][0]));return res[0]
    tests={}
    def refuse(name,path,obj,frag,status=409,headers=None):
        s,m=call(path,obj,headers)
        need(s==status and frag in m,name+" unexpected response "+str((s,m)))
        tests[name]=m
    with tempfile.TemporaryDirectory(prefix="m16-audit-offline-") as w,patch("socket.socket",side_effect=AssertionError("no sockets")),patch(
         "subprocess.Popen",side_effect=AssertionError("no subprocess")) as spawn:
        f=Path(w)/"pinned_material"
        shutil.copytree(asset,f);root=Path(w)/"jobs";root.mkdir()
        x=L.Lesson(root,a.rom,a.mask,assets=f);holder.f482=x
        old=SimpleNamespace(ids=exact,graph_bytes=b"fixture-graph\n",export_bytes=b"fixture-export",receipt={"mode":"fixture"},
                            temp=SimpleNamespace(cleanup=lambda:closed.append("F482-current")))
        x.current=old
        for n,v in (("cpu_addr","F482"),("new_raw",68),("row_index",True),("column_index",2),
                    ("map_id","F838"),("input_tape",[0]),("path","elsewhere"),("request_nonce","A"*32)):
            refuse("exact recipe rejects "+n+"="+str(v),URI+"run",{**EXPECTED,n:v},"F482_")
        refuse("unrouted physical method stays closed",URI+"write",{},"Нет такого ресурса",404)
        refuse("untrusted origin cannot reach fixed recipe",URI+"run",EXPECTED,"локальной",403,{"Origin":"http://example.invalid"})
        refuse("duplicate JSON nonce not parsed into a request",URI+"run",
               json.dumps(EXPECTED).encode()[:-1]+b',"request_nonce":"a"}',"Некорректный",400)
        need(x.current is old and not x.used and not closed,"not even a valid legacy slot is touched by wrong F482 input")
        # Same-value-length mutation, short tape, extra newline and ROM retarget all before slot/nonce changes.
        orig=(f/"input_tape.csv").read_bytes()
        for label,b in (("tape owns a different byte with same size and event count",orig.replace(b";ADC;0;111",b";ADC;0;112",1)),
                        ("short tape missing final byte",orig[:-1]),("longer tape with added newline",orig+b"\n")):
            need(b!=orig,"negative changes source data")
            (f/"input_tape.csv").write_bytes(b)
            refuse(label,URI+"run",EXPECTED,"F482_" if len(b)>len(orig) else "F482_PIN_OR_SIZE:input_tape.csv")
            need(x.current is old and not x.used and not closed and list(root.iterdir())==[],
                 "invalid fixed tape never clears an old result, does not consume nonce and does not stage")
        (f/"input_tape.csv").write_bytes(orig)
        x.ensure_inputs()
        x.used.add(EXPECTED["request_nonce"])
        refuse("already seen nonce cannot retire existing result",URI+"run",EXPECTED,"F482_REQUEST_REPLAY")
        x.used.clear()
        cross={"job_id":"f13ajob-"+"1"*32,"run_id":"f13arun-"+"2"*32,"launcher_nonce":"3"*48}
        refuse("F13A identity used on F482 release",URI+"release",cross,"F482_EXACT_RECIPE_IDS_REQUIRED")
        refuse("wrong exact prefix ID may not release",URI+"release",{**exact,"launcher_nonce":"8"*48},"F482_STALE_OR_FOREIGN_RUN")
        need(not closed and x.current is old,"wrong identities must not clear current F482 lane")
        # Production check of active pause before any F482 request dispatch, plus stale release leaves active same object.
        lab.active=live;trace=[]
        orig_request=x.request
        def called(*z):trace.append(z);return orig_request(*z)
        x.request=called
        for route in (URI+"run","/api/mvp03/run",*tuple(f"{p}run" for p in (
            M.f20a_lesson.URI_PREFIX,M.f8ca_lesson.URI_PREFIX,M.f13a_lesson.URI_PREFIX))):
            refuse("held native pause blocks "+route,route,EXPECTED,"PAUSE_RELEASE_BEFORE_SWITCHING")
        need(not trace and lab.active is live,"no F482 logic reachable while exact paused holder is active")
        good={**live.ids,"revision":6,"pause_nonce":live.revision_nonce}
        refuse("stale paused release cannot clear active same session",PAUSE+"release",{**good,"revision":5},"PAUSE_STALE_REVISION")
        need(lab.active is live and live.state["cycle"]==1381010 and x.current is old and not closed,
             "invalid release and cross-mode attempts preserve same paused state and F482 proof")
        s,m=call(PAUSE+"release",good);need(s==200 and m=={"status":"released",**live.ids} and lab.active is None and
                                           closed==["paused-live-holder"] and x.current is old,"exact paused release only retires its own mode")
        closed.clear();x.request=orig_request
        # Transactional fence also survives a newly held pause inserted during checked prelaunch staging (fixture only).
        orig_ensure=x.ensure_inputs;calls=[]
        def at_fence():
            orig_ensure();calls.append(True)
            if len(calls)==2:lab.active=live
        x.ensure_inputs=at_fence
        refuse("late pause before ownership transfer refuses F482",URI+"run",EXPECTED,"PAUSE_RELEASE_BEFORE_SWITCHING")
        need(len(calls)==2 and x.current is old and not x.used and not closed and lab.active is live and list(root.iterdir())==[],
             "retire callback independently rechecks holder after staging, no nonce consumption, temporary files cleaned")
        x.ensure_inputs=orig_ensure;lab.active=None
        start={"schema":C.START,"profile":C.PROFILE,"request_nonce":"f"*32}
        refuse("mis-shaped paused start cannot retire accepted F482",PAUSE+"start",{**start,"address":"F482"},"PAUSE_START_EXACT_FIELDS")
        need(x.current is old and not closed and not lab.nonces,"pause validation before legacy retire")
        # Exercise only the authorized transition ordering through the actual manager, never spawn a model.
        new=SimpleNamespace(report=lambda:{"status":"inert-ticket"})
        with patch.object(P,"Active",return_value=new) as blocked_native:
            s,m=call(PAUSE+"start",start);need(s==200 and m=={"status":"inert-ticket"} and blocked_native.call_count==1,
                                           "allowed paused ownership after complete validation (inert fixture)")
        need(lab.active is new and x.current is None and closed==["stock","F20A","F8CA","F13A","F482-current"] and
             lab.nonces=={start["request_nonce"]},"only validated new paused start can revoke old F482")
        need(not spawn.called,"no actual worker or other subprocess used")
    return {"backend_addon_SHA256":ADDON,"addon_SHA_inventory":inv,"qualified_tape_sha256":TAPE,"qualified_tape_bytes":TAPE_LENGTH,
        "qualified_tape_inputs":4613,"old_archived_run_A":refs[0]["run_id"],"historical_run_B_not_installed":refs[1]["run_id"],
        "exact_shipped_module_SHA256":MODULE,"tested_host_sha256":a.host_sha,"tested_html_sha256":a.html_sha,
        "real_handler_denial_count":len(tests),"rejection_details":tests,
        "no_OS_process_launches_or_sockets":True,"only_fixture_transitions_no_actual_VM":True}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("app","addon","backend-host","qual","rom","mask"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--host-sha",default=HOST);p.add_argument("--html-sha",default=OLDHTML)
    print(json.dumps(audit(p.parse_args()),sort_keys=True,indent=2))
if __name__=="__main__":main()

