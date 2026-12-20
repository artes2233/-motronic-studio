#!/usr/bin/env python3
"""Run exact Studio's front end over real HTTP against the explicit test-only memory backend."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import select
import shutil
import subprocess
import sys
from memory_http_server import CASES, MODE, MEMBERS, OVERLAY_FILES, A11Y_FILES, RUNTIME_ID, RUNTIME_SHA

ROOT=Path(__file__).resolve().parent
CONTRACT="m31.studio.active_f20a.loopback_application_qa.v2"


def need(ok, why):
    if not ok:
        raise RuntimeError(why)


def write(path, data):
    with path.open("x",encoding="utf-8") as fp:
        json.dump(data,fp,ensure_ascii=False,indent=2,allow_nan=False)
        fp.write("\n")


def audit_case(case, ui, trace):
    need(ui["real_http_GET"]==200 and ui["headless_dom_only"] and ui["qa_mode"]==MODE,
         "expected exact local HTML before action requests")
    need(trace[0]["event"]=="READY" and trace[0]["origin"].startswith("http://127.0.0.1:")
         and trace[0]["backend_imports"] is False and trace[0]["production_main"] is False
         and trace[0]["native_executed"] is False,"server preconditions")
    need(trace[-1]["event"]=="STOPPED","verified local process termination")
    need(all(r["event"]!="OTHER_FAMILY_DENIED" for r in trace),"outside F20A")
    dispatch=[r for r in trace if r["event"]=="APP_DISPATCH"]
    need([r["op"] for r in dispatch]==[r["op"] for r in ui["traffic"]],"UI and server route sequence mismatch")
    need([r["run_id"] for r in dispatch]==[r["request_run_id"] for r in ui["traffic"]],"UI and server request identity mismatch")
    wire=[r for r in trace if r["event"] in ("HTTP_RESPONSE","RESPONSE_DROPPED")]
    need(wire[0]["method"]=="GET" and wire[0]["path"]=="/" and wire[0]["status"]==200,"actual root returned")
    for server,client in zip(wire[1:],ui["traffic"],strict=True):
        need(server["path"]=="/api/f20a-edit/"+client["op"] and server["method"]=="POST","wire endpoint mismatch")
        if server["event"]=="RESPONSE_DROPPED":
            need("http_status" not in client and client.get("transport_error")=="UND_ERR_SOCKET"
                 and server["no_http_headers"],"lost response evidence missing")
        else:
            need(server["request_version"]=="HTTP/1.1" and server["status"]==client["http_status"]
                 and server.get("run_id")==client["response_run_id"]
                 and server.get("phase")==client["response_phase"],"actual HTTP response mismatch")
    need(trace[0]["entry_sha"]==ui["entry_verified"] and trace[0]["editor_sha"]==ui["inline_gate_verified"]
         and trace[0]["variant"]==ui["build"],"HTTP entry/provenance disagreement")
    def read_one(reason,raw,rev,occurrences=1):
        a=[(i,x) for i,x in enumerate(trace) if x["event"]=="MEMORY_READ" and x["reason"]==reason]
        need(len(a)==occurrences and all(x["raw"]==raw and x["revision"]==rev and x["origin"]==MODE for _,x in a),reason)
        return a[0][0]
    st=read_one("STAGE_NON_MUTATION",85,0)
    ar=read_one("INDEPENDENT_APPLY_READBACK",86,1)
    writes=[(i,x) for i,x in enumerate(trace) if x["event"]=="MEMORY_WRITE"]
    need(len(writes)>=1 and writes[0][1]["raw"]==86 and writes[0][1]["revision"]==1 and st<writes[0][0]<ar,
         "actual write/readback order")
    expected={"success":85,"drop_apply":86,"drop_restore":85,"expired":85,"foreign":86,"mismatch":84,
              "incomplete_receipt":86,"info_failure":85,"context_switch":85}[case]
    need(trace[-1]["final_raw"]==expected,"unexpected model end value")
    if case in ("success","drop_restore","info_failure","context_switch"):
        independent=read_one("SEPARATE_HTTP_STATUS_GETS_MEMORY",86,1)
        rb=read_one("INDEPENDENT_RESTORE_READBACK",85,2)
        need(ar<independent<writes[1][0]<rb,"apply/status/restore causal order")
        if case in ("success","info_failure"):
            need(rb<read_one("SEPARATE_HTTP_RECEIPT_GETS_MEMORY",85,2,2 if case=="info_failure" else 1),
                 "restore then independent receipt read")
    if case=="mismatch":
        independent=read_one("SEPARATE_HTTP_STATUS_GETS_MEMORY",84,2)
        need(ar<writes[1][0]<independent,"later HTTP status actually re-read divergent storage")
    if case=="expired":
        need(any(x["event"]=="LEASE_EXPIRED" for x in trace),"expiry is actual test server lease")
    first=[r for r in trace if r["event"]=="HTTP_RESPONSE" and r["path"]=="/api/f20a-edit/read"]
    need(len(first)==1 and first[0]["run_id"]==trace[-1]["run_id"],"session identity lost")
    return {"case":case,"status":"DEFECT_REPRODUCED" if ui["findings"] else "PASS",
            "run_id":trace[-1]["run_id"],"ui_final":ui["snapshots"][-1]["phase"],"store_final":expected,
            "test_store_revision":trace[-1]["revision"],
            "actual_post_count":len(dispatch),"dropped_responses":sum(r["event"]=="RESPONSE_DROPPED" for r in wire),
            "http_statuses":[r.get("status") for r in wire],"findings":ui["findings"]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--runtime",type=Path,required=True,help="exact published Linux F20A v1 ZIP")
    p.add_argument("--out",type=Path,required=True,help="new local result directory")
    p.add_argument("--case",choices=CASES)
    p.add_argument("--candidate",type=Path,help="verified UI overlay only")
    p.add_argument("--release",type=Path,help="exact packed UI release, separate from the required legacy ZIP")
    p.add_argument("--release-sha")
    p.add_argument("--strict-aria",action="store_true",help="exit 2 after evidence if stale aria/title is observed")
    p.add_argument("--strict-info",action="store_true",help="exit 1 after writing evidence if F20A-HTTP-01 is observed")
    a=p.parse_args()
    runtime=a.runtime.resolve(strict=True)
    node=shutil.which("node")
    need(bool(node),"Node 22+ is required")
    env=os.environ.copy()
    for k in list(env):
        if k.lower() in {"http_proxy","https_proxy","all_proxy","node_use_env_proxy","node_options","pythonpath",
                         "pythonstartup","pythonuserbase","node_extra_ca_certs","undici_proxy"}:
            env.pop(k)
    env.update(PYTHONDONTWRITEBYTECODE="1",NODE_USE_ENV_PROXY="0",NO_PROXY="127.0.0.1")
    ver=subprocess.check_output([node,"--version"],text=True,timeout=5,env=env).strip()
    need(int(ver.split(".")[0][1:])>=22,"Node 22+ is required")
    a.out.mkdir()
    cases=[]
    need((a.release is None)==(a.release_sha is None) and not (a.release and a.candidate),"CHOOSE_ONE_UI_SOURCE")
    observed_build=None
    for case in (a.case,) if a.case else CASES:
        argv=[sys.executable,"-B","-I",str(ROOT/"memory_http_server.py"),str(runtime),case]
        if a.candidate:argv.extend(["--candidate",str(a.candidate.resolve(strict=True))])
        if a.release:argv.extend(["--release",str(a.release.resolve(strict=True)),"--release-sha",a.release_sha])
        with subprocess.Popen(argv,
             stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=env,cwd=ROOT) as server:
            assert server.stdout is not None
            initial=""
            result=None
            boot_exception=None
            try:
                if not select.select([server.stdout],[],[],5)[0]:
                    raise RuntimeError("no ready record from QA loopback server within five seconds")
                initial=server.stdout.readline()
                need(bool(initial),"QA server could not start")
                ready=json.loads(initial)
                need(ready["event"]=="READY" and ready["bind"]=="127.0.0.1","no exact local endpoint")
                result=subprocess.run([node,str(ROOT/"user_entry_http.cjs"),ready["origin"],case,ready["variant"]],
                                      text=True,capture_output=True,env=env,cwd=ROOT,timeout=20)
            except Exception as err:
                boot_exception=err
            finally:
                if server.poll() is None:
                    server.terminate()
                try:
                    tail,err=server.communicate(timeout=4)
                except subprocess.TimeoutExpired:
                    server.kill()
                    tail,err=server.communicate()
                    raise
            if boot_exception is not None:
                raise RuntimeError(f"{case}: {boot_exception}; server stderr {err!r}") from boot_exception
            need(server.returncode==0 and not err,f"{case} local server failed: {err}")
            if result is None or result.returncode!=0 or result.stderr:
                raise RuntimeError(f"{case} UI failed: {result.stderr if result else 'did not run'}")
            ui=json.loads(result.stdout)
            trace=[json.loads(l) for l in (initial+tail).splitlines()]
            c=audit_case(case,ui,trace)
            need(observed_build in (None,ui["build"]),"cross-suite source identity changed")
            observed_build=ui["build"]
            cases.append(c)
            write(a.out/(case+"_http_client.json"),ui)
            write(a.out/(case+"_test_server.json"),trace)
            print(f"{case}: {c['status']}; local POST {c['actual_post_count']}; UI {c['ui_final']}; application memory RAW {c['store_final']}",flush=True)
    need(len({c["run_id"] for c in cases})==len(cases),"cross-case session identity")
    findings={}
    for case in cases:
        for item in case["findings"]:
            key=item["id"]
            if key not in findings:findings[key]={"id":key,"first":item,"cases":[]}
            findings[key]["cases"].append(case["case"])
    report={
      "schema":CONTRACT,"recorded_utc":datetime.now(timezone.utc).isoformat(timespec="seconds"),
      "known_runtime":{"library_file_id":RUNTIME_ID,"library_version":0,"sha256":RUNTIME_SHA,"bytes":990172,
                       "verified_members_sha256":MEMBERS},
      "tested_variant":{"name":observed_build,"packaged_release_sha256":a.release_sha,
                         "overlay_sha256":OVERLAY_FILES if observed_build=="http01_reference"
                                          else A11Y_FILES if observed_build in ("a11y_candidate","a11y_release") else None},
      "qa_source_sha256":{n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest()
                            for n in ("memory_http_server.py","run_loopback_qa.py","user_entry_http.cjs")},
      "platform":{"os":platform.system(),"arch":platform.machine(),"node":ver,"python":platform.python_version()},
      "scope":{"entry":"real HTTP GET of pinned START_RU, actual unmodified inline JS; DOM/Canvas double",
               "requests":"real local HTTP from exact app's user buttons, with its own automatic status callback",
               "model":MODE,"device_transport":"NOT_RUN","rom_execution":"NOT_RUN","production_backend":"NOT_RUN",
                "graphical_browser":"NOT_RUN (separate ordinary-browser QA not performed; earlier direct cloud loopback was unavailable)",
               "network_bind":"127.0.0.1 only, random port, test processes terminated",
               "temporary_ui_as_browser":False,"source_shas_are_profile_labels_only":True,
               "http_headers_Origin_and_Sec_Fetch_Site":"added explicitly by DOM harness to reproduce browser headers",
               "native_shaped_receipts":"fixture timestamps/results, never native telemetry"},
      "result":{"scenario_count":len(cases),"matches_expectation":sum(c["status"]=="PASS" for c in cases),
                "defect_cases":sum(c["status"]=="DEFECT_REPRODUCED" for c in cases),
                "actual_http_GET":len(cases),"actual_POST_dispatch":sum(c["actual_post_count"] for c in cases),
                "socket_losses":sum(c["dropped_responses"] for c in cases),
                "findings":list(findings.values())},
      "cases":cases}
    write(a.out/"F20A_Real_HTTP_QA_Report.json",report)
    if a.strict_aria:
        checked=[c for c in cases if c["case"]=="drop_restore"]
        need(len(checked)==1 and checked[0]["dropped_responses"]==1 and checked[0]["ui_final"]=="UNKNOWN",
             "active/transport-loss aria scenario not executed")
        if "F20A-HTTP-A11Y-01" in findings:
            print("F20A-HTTP-A11Y-01: RED",flush=True)
            return 2
        print("F20A-HTTP-A11Y-01: GREEN",flush=True)
    if a.strict_info and "F20A-HTTP-01" in findings:
        print("F20A-HTTP-01: RED",flush=True)
        return 1
    if a.strict_info:
        need(any(c["case"]=="info_failure" for c in cases),"strict scenario not executed")
        print("F20A-HTTP-01: GREEN",flush=True)
    return 0


if __name__=="__main__":
    raise SystemExit(main())
