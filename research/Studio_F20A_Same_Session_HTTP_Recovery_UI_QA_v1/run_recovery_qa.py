#!/usr/bin/env python3
"""Execute and cross-check the seven real loopback lost-acknowledgement UI scenarios."""
from argparse import ArgumentParser
from hashlib import sha256
from datetime import datetime,timezone
from pathlib import Path
from queue import Queue
import json,os,platform,shutil,subprocess,sys,tempfile,threading
from build_recovery_ui import BASE_SHA,BASE_ID,QA_SHA,pin
from memory_recovery_http import CASES,MODE,UI

HERE=Path(__file__).resolve().parent
def need(x,why):
    if not x:raise RuntimeError(why)
def h(p):return sha256(p.read_bytes()).hexdigest()
def write(p,o):
    with p.open("x",encoding="utf-8") as f:json.dump(o,f,ensure_ascii=False,indent=2,allow_nan=False);f.write("\n")
def clean_env():
    out={k:v for k,v in os.environ.items() if k.lower() not in
        {"all_proxy","http_proxy","https_proxy","node_use_env_proxy","node_options","node_extra_ca_certs",
         "pythonstartup","pythonpath","pythonuserbase","undici_proxy"}}
    out.update(PYTHONDONTWRITEBYTECODE="1",NODE_USE_ENV_PROXY="0",NO_PROXY="127.0.0.1")
    return out

def run_one(case,a,node):
    env=clean_env()
    cmd=[sys.executable,"-B","-I",str(HERE/"memory_recovery_http.py"),
        "--base",str(a.base.resolve()),"--qa",str(a.qa.resolve()),"--candidate",str(a.candidate.resolve()),"--case",case]
    with tempfile.TemporaryFile(mode="w+",encoding="utf-8") as errors:
        with subprocess.Popen(cmd,cwd=HERE,env=env,text=True,stdout=subprocess.PIPE,stderr=errors) as s:
            rows=[];q=Queue()
            def read_all():
                for line in s.stdout:
                    rows.append(line)
                    if len(rows)==1:q.put(line)
                if not rows:q.put(None)
            reader=threading.Thread(target=read_all,daemon=True);reader.start()
            proc=None;failure=None
            try:
                readiness=q.get(timeout=5)
                need(bool(readiness),"TEST_SERVER_NOT_STARTED")
                first=json.loads(readiness)
                need(first['event']=="READY" and first["loopback_only"] and first["source"]==MODE,"WRONG_HTTP_SERVER")
                proc=subprocess.run([node,str(HERE/"test_actual_recovery_ui.cjs"),first["origin"],case],
                                    env=env,cwd=HERE,capture_output=True,text=True,timeout=20)
            except Exception as e:
                failure=e
            finally:
                if s.poll() is None:s.terminate()
                try:s.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    s.kill();s.wait(timeout=3);raise
                reader.join(timeout=3)
                errors.seek(0);err=errors.read()
            if failure:raise RuntimeError(f"{case}: server startup or client failed: {failure}; {err}") from failure
            need(s.returncode==0 and not err,f"{case}: server did not finish normally: {err}")
            need(proc and proc.returncode==0 and not proc.stderr,f"{case}: UI assert failed: {proc.stderr if proc else ''}")
            return json.loads(proc.stdout),[json.loads(x) for x in rows]

def cross(case,ui,trace):
    reqs=ui["traffic"];snapshots={s["tag"]:s for s in ui["snapshots"]}
    need(ui["entry_sha256"]==UI["START_RU.html"]==trace[0]["entry_sha256"] and ui["scripts_loaded"]==8,
         "WRONG_USER_ENTRY")
    need(trace[0]["production_backend_started"] is False and trace[-1]["event"]=="STOPPED","NOT_MODEL_OR_NOT_CLOSED")
    fail="silent HTTP loss, not restored"
    v=snapshots[fail]
    need(v["phase"]=="UNKNOWN" and not v["export_enabled"] and v["raw"]==[] and v["write_buttons_enabled"]==[],
         "NOT_FAIL_CLOSED_AFTER_LOST_HTTP")
    dispatch=[r for r in trace if r["event"]=="APP_DISPATCH"]
    need([(r["op"],r["request_run_id"]) for r in dispatch]==[(r["op"],r["request_run_id"]) for r in reqs],"REQUESTS_DIVERGED")
    wire=[x for x in trace if x["event"] in {"HTTP_RESPONSE","SOCKET_CLOSED_NO_HTTP_HEADERS"}]
    need(wire[0]["path"]=="/" and wire[0]["status"]==200 and wire[0]["method"]=="GET","REAL_GET_MISSING")
    for resp,r in zip(wire[1:],reqs,strict=True):
        need(resp["path"].endswith("/"+r["op"]) and resp["method"]=="POST","RESPONSE_NOT_SAME_ENDPOINT")
        if "transport_error" in r:
            need(r["transport_error"]=="UND_ERR_SOCKET" and resp["event"]=="SOCKET_CLOSED_NO_HTTP_HEADERS",
                 "NO_REAL_TRANSPORT_FAILURE")
        else:
            need(resp["body_sha256"]==r["response_sha256"] and resp["status"]==r["http_status"] and
                 resp["body_run"]==r["response_run_id"] and resp["body_phase"]==r["response_phase"],"BODY_DIGEST_MISMATCH")
    drops=[x for x in wire if x["event"]=="SOCKET_CLOSED_NO_HTTP_HEADERS"]
    need(len(drops)==1,"WRONG_COUNT_ACTUAL_LOST_HTTP_RESPONSES")
    need(not any(x["event"]=="UNEXPECTED_SENSITIVE_OPERATION" for x in trace),"UNAPPROVED_AUTOMATIC_OPERATION")
    prior=ui["run"]
    c=trace[-1]["counts"]
    apply_loss=case in ("apply_lost_later","no_terminal")
    need(c==ui["counts"] and c["apply"]==1 and c.get("restore",0)==(0 if apply_loss else 1) and c.get("loss",0)==0,
         "SENSITIVE_OPERATION_COUNT_FAILURE")
    status=[(i,x) for i,x in enumerate(trace) if x["event"]=="STATUS_CACHE_ONLY"]
    need(len(status)==c["status"] and all(x["run_id"]==prior and x["actual_memory_change"] is False for _,x in status),
         "STATUS_MUTATED_MODEL_OR_WRONG_RUN")
    writes=[(i,x) for i,x in enumerate(trace) if x["event"]=="MEMORY_WRITE"]
    terminals=[(i,x) for i,x in enumerate(trace) if x["event"]=="STORED_TERMINAL"]
    created=[x["run_id"] for x in trace if x["event"]=="TEST_RUN_CREATED"]
    need(writes[0][1]["reason"]=="TEST_APPLY_RECEIVED_ONCE" and writes[0][1]["run_id"]==prior,"APPLY_NOT_TEST_STORE")
    expected={
        "restore_lost":"RESTORED","apply_lost_later":"RESTORED","no_terminal":"UNKNOWN",
        "foreign_receipt":"UNKNOWN","incomplete_terminal":"UNKNOWN","prefix_changed":"UNKNOWN","switch_delayed":"READY"}
    end=ui["snapshots"][-1]["phase"]
    need(end==expected[case],"FINAL_UI_MISMATCH")
    if case=="no_terminal":
        need(len(writes)==1 and not terminals and trace[-1]["raw"]==86,"MISSING_TERMINAL_MUST_NOT_ROLL_BACK")
    else:
        need(len(writes)==2 and len(terminals)==1 and writes[1][1]["raw"]==85 and terminals[0][1]["run_id"]==prior,
             "MODEL_RETURN_EVIDENCE_NOT_MATCHED")
    if case=="apply_lost_later":
        timer=[(i,x) for i,x in enumerate(trace) if x["event"]=="INDEPENDENT_TEST_TIMER"]
        need(len(timer)==1 and len(status)==2 and status[0][1]["phase"]=="ACTIVE" and
             status[0][0]<timer[0][0]<writes[1][0]<terminals[0][0]<status[1][0] and status[1][1]["phase"]=="RESTORED",
             "LATER_TERMINAL_WAS_NOT_INDEPENDENT_OF_STATUS")
    if case=="switch_delayed":
        need(created==[prior,ui["switched_to"]] and created[0]!=created[1] and trace[-1]["run_id"]==created[1],
             "NOT_TWO_ACTUAL_APPLICATION_SESSIONS")
    else:need(created==[prior],"UNEXPECTED_RUN_SWITCH")
    return {"case":case,"result":"PASS","final_ui":end,"first_run_id":prior,
            "new_run_id":ui["switched_to"],"real_post":len(reqs),"socket_losses":len(drops),
            "apply":c["apply"],"restore":c.get("restore",0),"loss":c.get("loss",0),"readonly_status":c["status"],
            "actual_model_writes":len(writes),"terminal_reason":terminals[0][1]["reason"] if terminals else None}

def main():
    p=ArgumentParser(description=__doc__)
    for k in ("base","qa","candidate","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--case",choices=CASES);a=p.parse_args()
    pin(a.base,BASE_SHA);pin(a.qa,QA_SHA)
    node=shutil.which("node");need(bool(node),"NODE_REQUIRED")
    version=subprocess.check_output([node,"--version"],env=clean_env(),text=True,timeout=5).strip()
    need(int(version.split(".")[0][1:])>=22,"NODE_22_OR_NEWER")
    a.out.mkdir()
    results=[]
    for case in [a.case] if a.case else CASES:
        ui,trace=run_one(case,a,node)
        r=cross(case,ui,trace);results.append(r)
        write(a.out/(case+"_ui.json"),ui);write(a.out/(case+"_server.json"),trace)
        print(f'{case}: PASS, end {r["final_ui"]}, POST {r["real_post"]}, actual lost HTTP response {r["socket_losses"]}',flush=True)
    sums={k:sum(r[k] for r in results) for k in ("real_post","socket_losses","apply","restore","loss","readonly_status","actual_model_writes")}
    write(a.out/"F20A_Same_Session_Recovery_HTTP_QA.json",
      {"schema":"m31.studio.f20a.same_session_http_recovery.qa.v1","recorded_utc":datetime.now(timezone.utc).isoformat(timespec="seconds"),
       "base":{"library_file_id":BASE_ID,"sha256":BASE_SHA},"candidate_members":UI,"qa_fixture_parents_sha256":QA_SHA,
       "platform":{"os":platform.system(),"arch":platform.machine(),"node":version,"python":platform.python_version()},
       "scope":{"actual_HTTP":"loopback 127.0.0.1 only","actual_ui":"pinned full START_RU, exact controls, DOM double (no real GUI)",
          "fixture":MODE,"production_backend_started":False,"firmware_or_VM_or_ECU_started":False,
          "no_remote_endpoint_or_new_application_protocol":True,"synthetic_proof_fields_not_native":"test-only shape; actual reads/writes are the memory model",
          "status":"only returns current stored receipt; never a new application memory write",
          "timeout_fixture":"separate timer produces terminal; it is not a production outcome or newly triggered by UI"},
       "source_sha256":{n:h(HERE/n) for n in ("memory_recovery_http.py","test_actual_recovery_ui.cjs","build_recovery_ui.py",
                                              "pinned_dom_support.js","run_recovery_qa.py")},
       "totals":{"passed":len(results),"GET":len(results),**sums},"cases":results})
if __name__=="__main__":
    main()
