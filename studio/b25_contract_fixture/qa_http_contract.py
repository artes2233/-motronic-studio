"""Executable black-box acceptance of the HTTP application entry point."""
import argparse
from collections import Counter
from copy import deepcopy
from http.client import HTTPConnection
import json
from pathlib import Path
import platform
from threading import Thread
from time import monotonic_ns
import traceback
from named_fixture_contract import (Application, CHANNELS, CLOCK, CLOCK_HZ, Clock,
    FIXTURE_TTL, INITIAL, NamedReaderFixture, P02Fixture, PORT_SOURCE, PREFIX,
    READER_SOURCE, SCOPE, UNOBSERVED, loopback)

# Inputs and expected synthetic raw responses are defined before the test.
# RPM, IAT, ECT triples are not derived from the state being checked.
PLAN = (
    ("load_A1", None, None, 0, 20, ((21,728,212),(21,728,213))),
    ("load_B", "load_pct", 25, 25, 20, ((19,728,213),(20,728,214))),
    ("load_A2", "load_pct", 0, 0, 20, ((21,728,214),(21,728,214))),
    ("air_A1", None, None, 0, 20, ((21,728,215),(21,728,215))),
    ("air_B", "air_c", -10, 0, -10, ((21,924,215),(21,924,216))),
    ("air_A2", "air_c", 20, 0, 20, ((21,728,216),(21,728,217))),
)

def check(ok, label):
    if not ok:
        raise AssertionError(label)


class StudioClient:
    def __init__(self, srv):
        self.srv = srv
        self.log = []
        self.display = {}

    def call(self, route, req, code, status, phase):
        start = monotonic_ns()
        c = HTTPConnection("127.0.0.1", self.srv.server_port, timeout=3)
        try:
            c.request("POST", PREFIX + route, body=json.dumps(req).encode("utf-8"),
                      headers={"X-Studio-Key":self.srv.key, "Content-Type":"application/json"})
            rsp = c.getresponse()
            reply = json.loads(rsp.read())
            http = rsp.status
            nos = rsp.getheader("Cache-Control")
        finally:
            c.close()
        self.log.append({"phase": phase, "route": route, "req": deepcopy(req),
                         "http": http, "reply": reply, "host_start_ns": start,
                         "host_end_ns": monotonic_ns()})
        check((http, reply["status"]) == (code,status),
              (phase, route, (http,reply), (code,status)))
        check(nos == "no-store" and reply["scope"] == SCOPE and
              reply["native_started"] is False and reply["native_ecu"] is False,
              "wrong or unqualified response scope")
        if (route == "open" and http == 201) or route == "close" or status == "STAGED":
            self.display.clear()
        if status == "REQUESTED_FIXTURE":
            self.display.pop(reply["request"]["channel"], None)
        if reply["fresh"]:
            check(status=="FRESH_FIXTURE_REPLY" and reply["sample"] is not None, "synthetic sample status")
            self.display[reply["sample"]["channel"]] = reply["sample"]
        else:
            check(reply["sample"] is None, "unqualified numeric sample leaked")
        return reply


def ctx(o):
    return {k: o[k] for k in ("run_id", "epoch", "revision")}


def dump(path, rows):
    with path.open("w",encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True)+"\n")


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    clk=Clock();p=P02Fixture(clk);reader=NamedReaderFixture(clk)
    app=Application(p,reader,clk); srv=loopback(app); c=StudioClient(srv)
    t=Thread(target=srv.serve_forever, daemon=True); t.start()
    phases=[]; checks=[]; neg=[]; verified=[]
    try:
        b=c.call("open", {"profile":"native"},409,"BLOCKED_NATIVE_PROFILE","blocked")
        check(b["run_id"] is None and b["availability"]==UNOBSERVED, "native fallback")
        checks.append("01_native_only_blocked")
        opened=c.call("open",{"profile":"contract_stub"},201,"OPENED_FIXTURE","load_A1")
        active=ctx(opened)
        base_identity=(active["run_id"],active["epoch"])
        applied=opened["baseline_apply"]
        ids=set()
        for index,(phase,field,value,load,air,rounds) in enumerate(PLAN):
            if field:
                old=dict(p.controls)
                staged=c.call("input",{**active,"field":field,"value":value},202,"STAGED",phase)
                check(not staged["applied"] and p.controls==old and not c.display, "request must not change applied state")
                c.call("applied",ctx(staged),202,"WAITING_FOR_APPLIED",phase)
                c.call("request",{**active,"channel":"RPM"},409,"WAITING_FOR_APPLIED",phase)
                proof=p.advance_fixture()
                expect={**old,field:value}
                check(p.controls==expect and proof["controls"]==expect and proof["source"]==PORT_SOURCE, "P02 actual fixture state")
                confirmed=c.call("applied",ctx(staged),200,"FIXTURE_APPLIED",phase)
                check(confirmed["receipt"]==proof and not c.display, "apply is separate from a reading")
                active=ctx(confirmed);applied=proof
            check((active["run_id"],active["epoch"])==base_identity, "split phases")
            check(p.controls=={**INITIAL,"load_pct":load,"air_c":air}, "unexpected parallel input")
            samples=[]
            for rep, triple in enumerate(rounds):
                for channel,raw in zip(CHANNELS,triple):
                    q=c.call("request",{**active,"channel":channel},202,"REQUESTED_FIXTURE",phase)["request"]
                    req=q["request_id"]
                    check(req not in ids and q["apply_tick"]==applied["apply_tick"],"request binding/reuse")
                    ids.add(req)
                    raw_observed=reader.emit_scripted(req,raw)
                    r=c.call("next",{**active,"request_id":req},200,"FRESH_FIXTURE_REPLY",phase)["sample"]
                    check(r["source"]==READER_SOURCE and r["raw"]==raw and r["mux"]==q["mux"], "RAW/source/mux changed")
                    check(r["name"]==CHANNELS[channel][0] and r["reply_id"]==raw_observed["reply_id"],"wrong fixture reply")
                    check({k:r[k] for k in q}==q and
                          r["apply_tick"] < r["request_lower_tick"] <= r["request_upper_tick"] < r["reply_tick"],
                          "causal ticks")
                    check(r["controls"] == p.controls and r["complete"] is True and
                          c.display[channel]["reply_id"]==r["reply_id"], "projection lost qualified reading")
                    if index==0 and rep==0 and channel=="RPM":
                        c.call("next",{**active,"request_id":req},200,"NO_FRESH","one-shot")
                    samples.append(r)
                    verified.append({"phase":phase,"round":rep+1,**r})
            by={name:[r["raw"] for r in samples if r["channel"]==name] for name in CHANNELS}
            phases.append({"phase":phase,**active,"controls":dict(p.controls),
                           "apply_tick":applied["apply_tick"],"input_id":applied["input_id"],
                           "raw_by_channel":by})
        for a0, a1, a2 in ((0,1,2),(3,4,5)):
            h,j,k=[phases[i] for i in (a0,a1,a2)]
            check(h["controls"]==k["controls"] and h["controls"]!=j["controls"], "not A/B/A")
            fixed=[x for x in INITIAL if x!=("load_pct" if a0==0 else "air_c")]
            check(all(h["controls"][x]==j["controls"][x] for x in fixed), "A/B covariates")
        check(len(verified)==36 and len({r["reply_id"] for r in verified})==36 and
              {r["run_id"] for r in verified}=={base_identity[0]}, "fixture observation count/identity")
        checks+=["02_staging_has_no_effect","03_one_run_load_ABA","04_one_run_IAT_ABA",
                 "05_apply_request_reply_visible_one_time","06_RPM_IAT_ECT_separate"]

        def reject(label, reason, **bad):
            q=c.call("request",{**active,"channel":"IAT"},202,"REQUESTED_FIXTURE",label)["request"]
            req=q["request_id"]
            reader.emit_scripted(req,728,**bad)
            r=c.call("next",{**active,"request_id":req},409,"REPLY_REJECTED",label)
            check(r["reason"]==reason,(label,r["reason"],reason))
            check("IAT" not in c.display, "unqualified reply re-exposed the previous IAT")
            neg.append({"test":label,"expected":reason,"observed":r["reason"]})
            # Same named request can receive a subsequent qualified fixture reply.
            reader.emit_scripted(req,728)
            c.call("next",{**active,"request_id":req},200,"FRESH_FIXTURE_REPLY",label+"-control")

        reject("model_as_named", "SOURCE_NOT_NAMED_FIXTURE", source="HOST_PLANT_MODEL_ONLY")
        reject("foreign_run_reply", "FOREIGN_RUN_ID", run_id="foreign-run")
        reject("foreign_epoch_reply", "FOREIGN_EPOCH", epoch=active["epoch"]+1)
        reject("before_applied", "UNPROVEN_ORDER", reply_tick=applied["apply_tick"])
        reject("old_request", "FOREIGN_REQUEST_ID", request_id=verified[0]["request_id"])
        reject("partial_reply", "INCOMPLETE_REPLY", complete=False)
        reject("mixed_mux", "CHANNEL_MISMATCH", mux="MUX1")
        reject("mixed_channel", "CHANNEL_MISMATCH", channel="ECT", name=CHANNELS["ECT"][0])
        reject("replayed_reply", "REPLAYED_REPLY", reply_id=verified[-1]["reply_id"])

        q=c.call("request",{**active,"channel":"ECT"},202,"REQUESTED_FIXTURE","expired")["request"]
        reader.emit_scripted(q["request_id"],212)
        clk.advance(FIXTURE_TTL+1)
        v=c.call("next",{**active,"request_id":q["request_id"]},409,"REPLY_REJECTED","expired")
        check(v["reason"]=="EXPIRED_REPLY" and "ECT" not in c.display,"expired sample")
        neg.append({"test":"expired","expected":"EXPIRED_REPLY","observed":v["reason"]})
        c.call("request",{**active,"channel":"RPM","run_id":"foreign-run"},409,"FOREIGN_RUN","wrong_http_run")
        for unavailable in ("ecu_target_rpm","injector_pulse","coil_dwell_and_spark"):
            v=c.call("request",{**active,"channel":unavailable},404,"UNAVAILABLE","unavailable")
            check(v["availability"][unavailable]==UNOBSERVED[unavailable],"unsupported feature fabricated")
        checks+=["07_wrong_source_run_epoch_and_tick","08_partial_cross_channel_and_replay",
                 "09_expired_and_unsupported"]

        queued=c.call("request",{**active,"channel":"RPM"},202,"REQUESTED_FIXTURE","close_pending")["request"]
        reader.emit_scripted(queued["request_id"],21)
        v=c.call("close",active,200,"CLOSED","close")
        check(not c.display and not reader.issued and not p.staged and v["availability"]==UNOBSERVED,"close left data")
        c.call("next",{**active,"request_id":queued["request_id"]},200,"NO_FRESH","after_close")
        check(not c.display, "late data redisplayed")
        blocked=c.call("open",{"profile":"native"},409,"BLOCKED_NATIVE_PROFILE","after_close")
        check(blocked["run_id"] is None,"closing led to native fallback")
        checks.append("10_close_discards_pending_and_clears_current")
        report={"status":"PASS_APP_CONTRACT_STUB_ONLY","scope":SCOPE,
                "runtime":"%s Python %s" % (platform.system(),platform.python_version()),
                "bind_host":"127.0.0.1","actual_http_posts":len(c.log),
                "confirmed_mock_applies":sum(x["reply"]["status"]=="FIXTURE_APPLIED" for x in c.log),
                "same_run":base_identity[0],"epoch":base_identity[1],"clock":CLOCK,
                "clock_hz":CLOCK_HZ,"native_profile":"BLOCKED_NATIVE_PROFILE",
                "native_runs":0,"physical_runs":0,"gui":"NOT_RUN",
                "main_fixture_replies": len(verified),
                "per_channel":dict(Counter(r["channel"] for r in verified)),
                "negative_replies":neg,"checks":checks,"phases":phases,
                "availability":UNOBSERVED,"after_close_display":dict(c.display)}
        dump(out/"HTTP.jsonl",c.log)
        dump(out/"P02_fixture.jsonl",p.events)
        dump(out/"named_reader_fixture.jsonl",reader.events)
        with (out/"accepted_main.jsonl").open("w",encoding="utf-8") as f:
            for row in verified:
                f.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+"\n")
        (out/"QA.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n","utf-8")
        print("%s: %d groups, %d HTTP POST, four inputs, %d synthetic replies in two A/B/A, close NO_FRESH"
              % (report["status"],len(checks),len(c.log),len(verified)))
        print("Native: BLOCKED_NATIVE_PROFILE (0 starts); 10 rejected reply fixtures; GUI NOT_RUN")
    except Exception:
        dump(out/"HTTP_FAILED.jsonl",c.log)
        (out/"FAIL.txt").write_text(traceback.format_exc(),"utf-8")
        raise
    finally:
        srv.shutdown(); t.join(3);srv.server_close()

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",required=True,type=Path)
    cfg=parser.parse_args()
    run(cfg.out)

