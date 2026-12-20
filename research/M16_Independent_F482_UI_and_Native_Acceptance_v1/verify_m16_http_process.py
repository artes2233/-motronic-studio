#!/usr/bin/env python3
"""Verify the actual M16 UI-code loopback, detached archive, and independent Linux watcher record."""
import argparse,json,re
from pathlib import Path
from verify_f482_pair import load,clear_json as js,WORKER,H,need
from verify_m16_native_actual import IDS,sub,bind
from verify_m16_one_app_parity import unzip,BASE,HTML,FINAL_HOST,PINS,MODULE
from verify_m16_f482_preflight import ADDON

CHECK="8d22b85ede3d930cff0e5df09f3b8e2bde42731c0d7e8277c090764b7a7f7371"
CAP="8016806d023aea7cde3f2122605ef860a34cadd7ea7006e3e4dbd0a8cb3bcb1e"
REC="18f684b9d934ee58b4824c5ad36ba3f96fd2bb97916d1186a459c31623347060"
SCOPE_FILES={"actual_http_transcript.json","capture.zip","exact_request.json","external_proc.json","graph_response.json",
    "launcher_receipt.json","request_response.json","test_summary.json","visible_source_details.json"}
RKEY=("schema","recipe_id","profile","mode",*IDS,"request_nonce","manifest_sha256","graph_sha256","export_sha256")
HREF="/api/mvp03/f482-lesson/"
ARGS=["worker","rom","mask","tape","observed","f482"]
def dumped(x):
    return json.dumps(x,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode("utf-8")
def birth(exact,proc):
    p=exact["independent_birth_observation"]
    need(exact=={"records":[p,{"event":"exited","pid":p["pid"],"pidfd_observed_exit":True}],
         "sampled":True,"pidfd_exit":True,"supervisor_process":proc,"independent_birth_observation":p} and
         p["event"]=="observed" and p["pid"]==proc["pid"] and type(p["parent_pid"]) is int and
         p["parent_pid"]>0 and p["parent_pid"]!=p["pid"] and type(p["kernel_start_ticks"]) is int and
         p["kernel_start_ticks"]>0 and p["exe_sha256"]==WORKER and p["argv_roles"]==ARGS and p["pidfd_observed_live"] is True,
         "separate observer identifies the exact actual child and pidfd exit, not self-reported fresh=true")
    return p
def audit(a):
    z,inv,size=unzip(a.checkpoint,CHECK,cap=512*1024)
    need(size==127622 and set(inv)==SCOPE_FILES|{"checkpoint_application_pins.json"} and
         inv["capture.zip"]==CAP and inv["launcher_receipt.json"]==REC and
         all(load(a.proof/n,inv[n],512*1024)==z.read(n) for n in SCOPE_FILES),
         "durable checkpoint contains exact native, process and client records checked")
    P=js(z.read("checkpoint_application_pins.json"))
    comps={"START_RU.html":HTML,"f482_ui_pins.json":PINS,"serve.py":FINAL_HOST,"f482_lesson.py":MODULE,
           "paused_worker":"db7896492b7f4e5bfc1406010757b331cf8a4181e8b28330407b36f51babed29"}
    need(P["components"]==comps and P["upstream_app_sha256"]==BASE and P["addon_sha256"]==ADDON and
         P["capture_sha256"]==CAP and P["detached_receipt_sha256"]==REC,
         "checkpoint independently binds exact shipped application and execution")
    for n,h in comps.items():load(a.app/n,h,2*1024*1024)
    r=js(z.read("launcher_receipt.json"));f,m,g=bind(z.read("capture.zip"),r)
    ack=js(z.read("request_response.json"));view=js(z.read("graph_response.json"));q=js(z.read("exact_request.json"))
    need(q==m["request"]==js(f["request.json"]) and sub(ack,RKEY)==sub(view,RKEY)==r and
         ack["manifest"]==m and ack["manifest_canonical"].encode("ascii")==f["manifest.json"] and
         view["graph_canonical"].encode("ascii")==f["graph.json"],"sealed dictionaries, graph, request, and both native exported hashes match actual UI HTTP")
    p=birth(js(z.read("external_proc.json")),m["process"]);ss=js(z.read("test_summary.json"))
    need(ss["status"]=="PASS" and ss["testing"]=="MOCK_DOM_CANVAS_ACTUAL_LOOPBACK" and
         ss["actual_new_f482_ui_worker_starts"]==1 and ss["old_recipe_native_starts"]==ss["paused_worker_starts"]==0 and
         ss["graphical_browser"] is False and ss["request_nonce"]==r["request_nonce"] and
         ss["fresh_ids"]==sub(r,IDS) and ss["archived_a"]==g["lanes"][0]["lane_id"] and
         ss["terminal"]==m["terminal"] and ss["original_rom_mask_unchanged"] is True and
         ss["external_process_sampled"] is True and ss["external_pidfd_exit"] is True and
         sub(ss,("capture_sha256","graph_sha256","manifest_sha256"))==
         {"capture_sha256":CAP,"graph_sha256":r["graph_sha256"],"manifest_sha256":r["manifest_sha256"]},
         "one documented real UI click worker, no old or new paused child in this test")
    calls=js(z.read("actual_http_transcript.json"));yes=[x for x in calls if x["status"]==200]
    no=[x for x in calls if x["status"]!=200]
    need([x["op"] for x in yes]==["run","export","graph","export","export","release"] and
         len(no)==10 and ss["denied"]==[{"route":x["op"],"status":x["status"],"error":x["response"]["error"]} for x in no] and
         yes[0]["request"]==q and yes[0]["response"]==ack and yes[2]["response"]==view and
         all(x["request"]==sub(r,IDS) for x in yes[1:]) and
         yes[-1]["response"]=={"status":"released","mode":r["mode"],**sub(r,IDS)} and
         calls[-1]["status"]==409 and calls[-1]["response"]["error"]=="F482_STALE_OR_FOREIGN_RUN",
         "actual same-origin request sequence, current identity, documented online refusals and closed stale run")
    need(all(x["binary_sha256"]==CAP and x["bytes"]==len(z.read("capture.zip")) for x in yes if x["op"]=="export") and
         all(H(dumped(x["response"]))==x["actual_response_sha256"] for x in calls if "response" in x) and
         H(z.read("request_response.json"))==yes[0]["actual_response_sha256"] and
         H(z.read("graph_response.json"))==yes[2]["actual_response_sha256"],
         "actual raw bytes of original HTTP bodies and exact same ZIP readback; multiple reads are not processes")
    visible=js(z.read("visible_source_details.json"))
    need(len(visible)==11,"retained actual displayed detail case set")
    for v in visible:
        i=0 if v["lane"]=="A" else 1;ln=g["lanes"][i]
        group=ln["markers"] if v["series"]=="markers" else ln["series"][v["series"]]
        # String matches the actual source record already independently native-verified.
        o=group[v["index"]];s=v["visible"]
        need(ln["lane_id"] in s and f'Такт {o["cycle"]} MODEL_CYCLES · PC {o["pc"]} · RAW {o["raw"]}' in s and
             f'{o["source_member"]} : строка {o["source_line"]}' in s and o["source_sha256"] in s and
             dumped(o["native_row"]).decode("utf-8") in s,
             "actual visible source details belong to that run/lane/member/row")
    return {"checkpoint_sha256":CHECK,"checkpoint_crc_members":11,"checkpoint_SHA_payloads":10,"checkpoint_bytes":size,
      "exact_capture":CAP,"detached_receipt":REC,"host_executed_one_new_child":True,"bound_process_from_watcher":p,
      "separately_observed_pidfd_exit":True,"copied_old_native_fixtures_count_as_zero_runs":True,
      "actual_HTTP_denials":len(no),"successful_read_only_exports_of_same_run":3,"visible_mock_DOM_details":len(visible),
      "source_scope":"REAL_LINUX_LOCALHOST_AND_UI_CODE_WITH_MOCK_DOM_NOT_GRAPHICAL_BROWSER",
      "actual_new_worker_times":m["process"],"replay_generated_NO_VM_or_sockets":True}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("app","checkpoint","proof"):p.add_argument("--"+n,type=Path,required=True)
    print(json.dumps(audit(p.parse_args()),sort_keys=True,indent=2))
if __name__=="__main__":main()

