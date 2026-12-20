"""Data-only rejoin of the saved HTTP/fixture evidence; never starts a server."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys


def need(ok, label):
    if not ok:
        raise ValueError(label)


def jsonl(path):
    return [json.loads(row) for row in path.read_text(encoding="utf-8").splitlines()]


def verify(d):
    report=json.loads((d/"QA.json").read_text(encoding="utf-8"))
    http=jsonl(d/"HTTP.jsonl")
    p02=jsonl(d/"P02_fixture.jsonl")
    reader=jsonl(d/"named_reader_fixture.jsonl")
    primary=jsonl(d/"accepted_main.jsonl")
    need(report["scope"]=="APP_CONTRACT_STUB_ONLY" and report["native_runs"]==0,
         "unqualified evidence scope")
    need(len(http)==report["actual_http_posts"] and len(primary)==36, "record count")
    need(all(x["reply"]["native_started"] is False and x["reply"]["native_ecu"] is False and
             x["host_start_ns"]<=x["host_end_ns"] for x in http),"native flag or host direction")
    need(all(a["host_end_ns"]<=b["host_start_ns"] for a,b in zip(http,http[1:])), "HTTP order")
    qualified_http={}
    requested_http={}
    applied_http={}
    for pos,x in enumerate(http):
        r=x["reply"]
        if r["status"]=="OPENED_FIXTURE":
            a=r["baseline_apply"]; applied_http[a["input_id"]]=(pos,a)
        elif r["status"]=="FIXTURE_APPLIED":
            a=r["receipt"]; applied_http[a["input_id"]]=(pos,a)
        elif r["status"]=="REQUESTED_FIXTURE":
            q=r["request"]; requested_http[q["request_id"]]=(pos,q)
        elif r["status"]=="FRESH_FIXTURE_REPLY":
            sample=r["sample"]; qualified_http[sample["reply_id"]]=(pos,sample)
    ra={(x["request_id"],x["reply_id"]):x for x in reader if x["event"]=="SCRIPTED_NAMED_REPLY"}
    rq={x["request_id"]:x for x in reader if x["event"]=="NAMED_FIXTURE_REQUEST"}
    pp={x["input_id"]:x for x in p02 if x["event"]=="FIXTURE_APPLIED"}
    need(len(pp)==len(applied_http)==5 and set(pp)==set(applied_http), "expect baseline plus four")
    need(len(set(o["reply_id"] for o in primary))==len(primary), "duplicate primary")
    grouped=defaultdict(list)
    for s in primary:
        k=s["channel"]; aa=pp[s["input_id"]]; q=rq[s["request_id"]]; r=ra[(s["request_id"],s["reply_id"])]
        i,a=applied_http[s["input_id"]]; j,hq=requested_http[s["request_id"]]; m,hs=qualified_http[s["reply_id"]]
        need(all(q[name]==value==s[name] for name,value in hq.items()),"request event join")
        need(all(aa[name]==value for name,value in a.items()),"P02 receipt join")
        need(all(hs[name]==value for name,value in s.items() if name not in ("phase","round")),
             "HTTP observation join")
        for name in ("run_id","epoch","revision","input_id","clock_hz"):
            need(aa[name]==q[name]==r[name]==s[name], "id, epoch or clock changed")
        for name in ("raw","source","channel","mux","width","reply_tick","complete"):
            need(r[name]==s[name],"reply value changed")
        need(i<j<m and aa["apply_tick"]==s["apply_tick"] < q["request_lower_tick"]
              <= q["request_upper_tick"] < s["reply_tick"], "apply/request/reply order")
        need(s["run_id"]==report["same_run"] and s["epoch"]==report["epoch"] and
              s["source"]=="NAMED_READER_IN_MEMORY_FIXTURE" and s["native_ecu"] is False and
              s["complete"] is True, "unexpected scope")
        need(s["mux"]=={"RPM":None,"IAT":"MUX0","ECT":"MUX1"}[k], "mux mismatch")
        need(s["controls"]==aa["controls"],"applied controls mismatch")
        grouped[s["phase"]].append(s)
    expected={"load_A1":(0,20),"load_B":(25,20),"load_A2":(0,20),
              "air_A1":(0,20),"air_B":(0,-10),"air_A2":(0,20)}
    need(list(grouped)==list(expected), "wrong phase order")
    for ph,(load,air) in expected.items():
        observations=grouped[ph]
        need(Counter(o["channel"] for o in observations)=={"RPM":2,"IAT":2,"ECT":2}, "channel coverage")
        need(all((o["controls"]["load_pct"],o["controls"]["air_c"],o["controls"]["pedal_pct"],o["controls"]["starter_on"])==(load,air,0,False)
                 for o in observations),"control isolation")
    denied=[row for row in http if row["reply"]["status"]=="REPLY_REJECTED"]
    need(len(denied)==10 and all(x["http"]==409 and x["reply"]["sample"] is None for x in denied),
         "unqualified named replies admitted")
    need({(x["phase"],x["reply"]["reason"]) for x in denied}==
         {(x["test"],x["observed"]) for x in report["negative_replies"]},"negative summary")
    denied_native=[row["reply"] for row in http if row["reply"]["status"]=="BLOCKED_NATIVE_PROFILE"]
    need(len(denied_native)==2 and all(x["run_id"] is None and x["sample"] is None for x in denied_native),
         "unexpected native fallback")
    close=next(i for i,x in enumerate(http) if x["reply"]["status"]=="CLOSED")
    need(http[close+1]["reply"]["status"]=="NO_FRESH"
         and http[close+1]["reply"]["sample"] is None and report["after_close_display"]=={},
         "last values not cleared")
    print("PASS_DATA_ONLY_REJOIN: %d HTTP, %d independently joined synthetic replies, 4 inputs, 10 rejections"
          % (len(http),len(primary)))

if __name__=="__main__":
    verify(Path(sys.argv[1] if len(sys.argv)>1 else "evidence"))

