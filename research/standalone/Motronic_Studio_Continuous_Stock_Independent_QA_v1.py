#!/usr/bin/env python3
"""Independent, offline QA. Reads saved files only; no transport, GUI or VM.

  python -B studio_continuity_qa.py anchors STUDIO_1_2.zip MATRIX_R3.zip
  python -B studio_continuity_qa.py candidate A.jsonl A-proof.json A-pin B.csv B-proof.json B-pin

Candidate inputs are a normalized export and an independently captured proof.
The pin of each proof must come through the acceptance harness, not from
WinForms, its own exporter or the proof itself. The future adapter must derive
each proof event from native/process/observed state evidence, not invent it.
Bytes referenced by a proof are local siblings and opened read-only.

Proof schema studio.continuity.qa/v1:
 profile={rom_sha256,mask_sha256,prg_sha256}, role=CONTROL|PEDAL,
 run_id, worker_instance (PID + bound launch nonce), worker_sha256, application_sha256,
 nonpedal_plan_sha256, clock=GLOBAL_NATIVE_MODEL_TICK,
 files={basename:sha256}, events=[ordered event objects], engine={...}, pedal={...}.
 Each proof event has kind, tick, worker_instance and
 origin={file,first_line,last_line} (inclusive native/capture lines).
 NATIVE_BOOT once; CPU retired/reset_count (actual continuous guest counters);
 EPOCH_OPEN epoch and identity and current_valid=false, fresh_id_proven=true;
 POINT contains point fields below; EPOCH_END epoch and current_valid=false,
 native_close_ack=true; CLOSED last, native_exit_code=0 and current_valid=false.
 Alternative: WIRE_ROLLOVER in one still-open epoch, prior_slot/next_slot
 resolving actual adjacent native points through the same workers/counters.
 Export POINT (CSV row or JSONL nested point) carries run_id, source_kind,
 quality, epoch, global slot, wire sequence, job, request_tick, response_tick,
 raw, raw_encoding, diagnostic_display, diagnostic_unit and native_ref. native_ref binds exact file bytes/row span,
 native process and run. It is not a digest of the rendered UI values.
 Engine windows before/running/stopped={first_tick,last_tick,crank_edges,origin}
 and start_applied/stop_applied={tick,origin}. pedal={applied_tick,held_slot,
 applied_adc2_raw10,origin}. The crank evidence is model-only, not diagnostic
 OPEN/CLOSED or a claimed physical RPM. JSONL lifecycle current_valid is
 observed state, not merely a request to clear. No GUI rendering guarantee.

 Archived source IDs: Windows 1.2 libfile_fde3_f-0c4aebe1a84c8191b8d898f02c7649a0_95bc02ee52f081919164aa33f980b9a6
 Original combined R3 libfile_fde3_f-211968d5fb88819185f7607308b34fc9_95bc02ee52f081919164aa33f980b9a6
"""
import argparse
import csv
from dataclasses import dataclass
import hashlib
import io
import json
from pathlib import Path
import re
import zipfile

ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
PRG="e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b"
WIN="9573ea047c07d525b933b47caa71b93f39d49be33d0b6bf05b40808a09ed9437"
MATRIX="b23f7b7919959330cc9d405a494cbde6deb833bc4cdbed1756d0b7a12882528a"
RECEIPT_12="40b440d2e044d2fc22ca4e5d04ca16eca98c834c1751030d773633821dbce712"
RUN_R3="27c98e7a38160030139f5691b07992d9c9fa51ff39a4f6289b2608d1ea778ab0"
RST_R3="45b90b8b3d30f95f7bf6b4b49768ba5af66a802ea95e70298f88483d56f60793"
FRESH="VIRTUAL_DME31_FRESH"
QUALITY="CONFIRMED_COMPLETE_REPLY"
INTS=("epoch","slot","sequence","request_tick","response_tick","raw")
KEYS=("run_id","source_kind","quality","job","raw_encoding","diagnostic_display","diagnostic_unit","native_ref")+INTS

class Denial(ValueError):
    pass
def need(ok, code):
    if not ok: raise Denial(code)
def sha(b): return hashlib.sha256(b).hexdigest()
def strict_object(pairs):
    d=dict(pairs)
    need(len(d)==len(pairs),"DUPLICATE_JSON_KEY")
    return d
def json_strict(b):
    return json.loads(b,object_pairs_hook=strict_object,parse_constant=lambda s:need(False,"JSON_NONFINITE"))
def number(v):
    need(type(v) is int or isinstance(v,str) and re.fullmatch(r"0|[1-9][0-9]*",v) is not None,"INTEGER")
    n=int(v)
    need(n>=0,"NEGATIVE_COUNTER")
    return n
def digest(s): return isinstance(s,str) and re.fullmatch(r"[0-9a-f]{64}",s) is not None
def csv_rows(b):
    r=csv.DictReader(io.StringIO(b.decode("utf-8-sig"),newline=""))
    need(r.fieldnames and len(r.fieldnames)==len(set(r.fieldnames)),"CSV_HEADER")
    rows=list(r)
    need(all(all(k is not None and v is not None for k,v in row.items()) for row in rows),"CSV_SHAPE")
    return rows
def jsonl(b):
    need(b.endswith(b"\n"),"PARTIAL_JSONL_TAIL")
    return [json_strict(v) for v in b.splitlines()]
def point(d, bound_ref=None, legacy=False):
    v={k:d[k] for k in KEYS if k!="native_ref"}
    v.update({k:number(v[k]) for k in INTS})
    need(v["source_kind"]==FRESH and v["quality"]==QUALITY,"NOT_FRESH_COMPLETE")
    need(v["job"].startswith("STATUS_") and v["raw_encoding"] in {"RAW8","RAW10"} and
         v["raw"]<2**int(v["raw_encoding"][3:]),"NAMED_RAW")
    need(v["epoch"]>=1 and v["sequence"]<=255 and v["request_tick"]<v["response_tick"],"POINT_TIME_OR_FRAME")
    v["native_ref"]=bound_ref if bound_ref is not None else d.get("native_ref")
    need(legacy or digest(v["native_ref"]),"MISSING_NATIVE_REF")
    return v
def read_points(data,fmt,legacy=False):
    """Same typed representation from CSV or POINT records in JSONL."""
    if fmt=="csv": return [point(x,legacy=legacy) for x in csv_rows(data)]
    need(fmt=="jsonl","EXPORT_FORMAT")
    out=[]
    for e in jsonl(data):
        if e.get("event")!="POINT": continue
        n=e.get("point",{})
        need(all(e[k]==n[k] for k in set(e)&set(n)&set(KEYS)),"CONFLICTING_ENVELOPE")
        out.append(point({**e,**n},legacy=legacy))
    return out
def compare_rows(export,native):
    need(len(export)==len(native),"COUNT")
    proven={}
    for p in native:
        need(p["native_ref"] not in proven,"NATIVE_REF_REUSE")
        proven[p["native_ref"]]=p
    for e in export:
        need(proven.get(e["native_ref"])==e,"NATIVE_JOIN")
    need(export==native,"ORDER_OR_REPLAY")

def frame(rows, seq, final_tick):
    """One saved existing named RAW10 frame; no traffic generation."""
    ix=[i for i,r in enumerate(rows) if int(r["model_tick"])==final_tick]
    need(len(ix)==1 and ix[0]>=5,"ARCHIVE_WIRE_TICK")
    end=ix[0]
    r=rows[end-5:end+1]
    data=bytes(int(x["ecu_byte"]) for x in r)
    need(data[0]==5 and data[1]==seq and data[2]==251 and data[-1]==3,"ARCHIVE_COMPLETE_FRAME")
    client_name=next(k for k in r[0] if k.startswith("client_byte"))
    need(all(int(x[client_name])==255-int(x["ecu_byte"]) for x in r[:-1]),"ARCHIVE_ACKS")
    return int.from_bytes(data[3:5],"big"),(end-3,end+2)
def span_ref(run,instance,name,lines,a,b):
    a,b=number(a),number(b)
    need(1<=a<=b<=len(lines),"NATIVE_SPAN")
    return sha(json.dumps([run,instance,name,a,b,sha(b"".join(lines[a-1:b]))],separators=(",",":")).encode())
def csv_bytes(rows):
    out=io.StringIO(newline="")
    writer=csv.DictWriter(out,fieldnames=KEYS)
    writer.writeheader();writer.writerows(rows)
    return out.getvalue().encode()
def saved_windows(z,basedir,name,receipt,held_slots):
    def read(stem): return z.read(basedir+name+"_"+stem)
    sess=json_strict(read("session.json")); event=read("events.jsonl"); data=read("live.csv")
    e=jsonl(event); slots=[int(r["slot"]) for r in csv_rows(data)]
    proof=next(x for x in receipt["verified"]["runs"] if x["role"]==name)
    need((sess["run_id"],sess["prefix"],sess["worker_pid"],sess["native_close_tick"])==
         (proof["id"],proof["count"],proof["worker_pid"],proof["close_tick"]),"ARCHIVE_SESSION")
    need(e[0]["matrix_sha256"]==MATRIX and e[0]["run_id"]==sess["run_id"] and
         e[-1]["event"]=="CLOSED" and e[-1]["native_exit_code"]==0 and
         e[-1]["native_close_tick"]==proof["close_tick"] and sha(data)==proof["csv_sha"]==e[-1]["csv_sha256"],"ARCHIVE_END")
    log=[x.split(",") for x in read("native.log").decode().splitlines()]
    cpu=[x for x in log if x[0]=="CPU_WINDOW"]
    ticks=[int(x[2]) for x in cpu]
    need(len(cpu)==proof["count"]+1 and all(b>a for a,b in zip(ticks,ticks[1:])) and
         ticks[-1]==proof["close_tick"] and all(int(c[3])>0 and c[-5:]==["0"]*5 for c in cpu) and
         log[-1][0]=="MODEL_END" and log[-1][-2:]==["ROM_UNCHANGED","MASK_UNCHANGED"],"ARCHIVE_CPU_WINDOWS")
    wbytes=read("native-wire.csv"); wires=csv_rows(wbytes)
    plant=csv_rows(read("model_inputs.csv")); csv_points=read_points(data,"csv",True); ev_points=read_points(event,"jsonl",True)
    out=[]
    for sl,tick,raw in held_slots:
        i=slots.index(sl); p=csv_points[i]
        need(p==ev_points[i] and p["job"]=="STATUS_DKP_VOLT" and
             (p["response_tick"],p["raw"])==(tick,raw) and int(plant[i]["applied_ADC2_RAW10"])==raw and
             int(plant[i]["applied_tick"])<tick and int(plant[i]["applied_MUX0_RAW10"])==728 and
             all(p[k]==plant[i][pk] for k,pk in
             (("run_id","run_id"),("job","confirmed_stock_job"))) and int(plant[i]["response_tick"])==tick,
             "ARCHIVE_HELD_PEDAL")
        rv, (a,b)=frame(wires,p["sequence"],tick)
        need(rv==raw,"ARCHIVE_RAW_WIRE")
        p["native_ref"]=span_ref(sess["run_id"],str(sess["worker_pid"]),name+"_native-wire.csv",wbytes.splitlines(keepends=True),a,b)
        out.append(p)
    return out,{"run_id":sess["run_id"],"cpu_windows":len(cpu),"points":len(slots),"close_tick":ticks[-1],
                "last_plant_model_rpm":plant[-1]["model_crank_RPM"]}
def anchors(win,matrix):
    need(sha(Path(win).read_bytes())==WIN and sha(Path(matrix).read_bytes())==MATRIX,"ARCHIVE_FILE_PIN")
    b="verification/verified_windows/"
    with zipfile.ZipFile(win) as z,zipfile.ZipFile(matrix) as m:
        rec=z.read(b+"Windows_Manual_Receipt.json"); need(sha(rec)==RECEIPT_12,"ARCHIVE_RECEIPT_PIN")
        r=json_strict(rec)
        need(r["epochs_per_run"]==1 and r["limits"]["no_continuous_multi_epoch"] and
             r["rom_sha256"]==ROM and r["mask_sha256"]==MASK and r["prg_sha256"]==PRG and
             sha(z.read("MotronicStudio.exe"))==r["application_sha256"] and
             sha(z.read("runtime-win/MotronicStockR3PacedWorker.exe"))==r["paced_worker_sha256"] and
             sha(z.read("native-source/stock_405_model_host_bounded127.cpp"))==r["paced_worker_source_sha256"],"ARCHIVE_PROFILE")
        man,mp=saved_windows(z,b,"MANUAL",r,[(4,28991016,0),(44,109004762,260),(60,140987444,0)])
        ctl,cp=saved_windows(z,b,"CONTROL",r,[(44,108989324,0)])
        need(mp["run_id"]!=cp["run_id"] and float(mp["last_plant_model_rpm"])>0,"SEPARATE_ARCHIVES")
        p="evidence/r3/phase_control/"
        raw=m.read(p+"run.json"); need(sha(raw)==RUN_R3,"R3_RUN_PIN")
        mr=json_strict(raw); w=m.read(p+"native_wire.csv"); rows=csv_rows(m.read(p+"diagnostic.csv"))
        end=rows[-1]; tick=int(end["response_tick"])
        wins=mr["native_cpu_windows"]; ticks=[q["tick_at_observer_boundary"] for q in wins]
        need(sha(w)==mr["wire_sha256"] and len(rows)==120 and mr["status"]=="PASS" and
             mr["native_close_tick"]==ticks[-1]==260339832 and len(wins)==121 and
             all(y>x for x,y in zip(ticks,ticks[1:])) and all(q["count"]>0 and q["reset"]==q["watchdog"]==0 for q in wins)
             and (end["job"],tick,frame(csv_rows(w),241,tick)[0])==("STATUS_L_SONDE",258982374,366),"R3_HELD_NATIVE")
        bad=m.read("evidence/r3/reference_phase_fixed_from_reset/run.json"); need(sha(bad)==RST_R3,"R3_RST_PIN")
        rst=json_strict(bad)
        need(rst["native_close_tick"] is None and rst["failure"]["quality_after_exit"]=="UNKNOWN" and
             rst["failure"]["model_fault_detail"]["reset"]==1,"R3_RST_NOT_CONTINUOUS")
    correct=[man[0],man[2]]
    compare_rows(read_points(csv_bytes(correct),"csv"),correct)
    jl=b"".join((json.dumps({"event":"POINT","point":p})+"\n").encode() for p in correct)
    compare_rows(read_points(jl,"jsonl"),correct)
    # Same run_id, epoch, named job and zero RAW. Relabel EVERY display field
    # to the accepted later point, retaining the earlier real native frame ref.
    relabeled={**man[2],"native_ref":man[0]["native_ref"]}
    try:
        compare_rows(read_points(csv_bytes([man[0],relabeled]),"csv"),correct)
    except Denial as e:
        need(str(e)=="NATIVE_JOIN","WRONG_DENIAL")
    else: raise Denial("STALE_ACCEPTED")
    return {"archive":"PASS_OFFLINE_HELD_OUT_ONLY","future_continuity":"NOT_RUN",
            "studio_1_2":{"MANUAL":mp,"CONTROL":cp,"DKP_held_raw_treatment_control_return":[man[1]["raw"],ctl[0]["raw"],man[2]["raw"]]},
            "matrix_phase_control":{"run_sha256":RUN_R3,"close_tick":260339832,"held_lambda_raw":366},
            "matrix_RST":{"reset_count":1,"status":"UNKNOWN","native_close":None},
            "same_id_same_raw_earlier_frame":"REJECTED_NATIVE_JOIN","formats":["CSV","JSONL"]}

@dataclass
class Verified:
    proof: dict
    points: list
def candidate(export_path,proof_path,expected_pin):
    pp=Path(proof_path); pb=pp.read_bytes()
    need(digest(expected_pin) and sha(pb)==expected_pin,"INDEPENDENT_PROOF_PIN")
    p=json_strict(pb)
    need(p["schema"]=="studio.continuity.qa/v1" and p["clock"]=="GLOBAL_NATIVE_MODEL_TICK" and
         p["profile"]==dict(rom_sha256=ROM,mask_sha256=MASK,prg_sha256=PRG),"CANDIDATE_PROFILE")
    need(p["worker_instance"] and p["run_id"] and digest(p["worker_sha256"]) and
         digest(p["application_sha256"]) and digest(p["nonpedal_plan_sha256"]),"CANDIDATE_ID")
    fs={}
    for name,h in p["files"].items():
        path=pp.parent/name
        need(Path(name).name==name and not path.is_symlink() and digest(h),"SOURCE_NAME")
        b=path.read_bytes(); need(sha(b)==h,"NATIVE_FILE_PIN")
        fs[name]=b.splitlines(keepends=True)
    def native_ref(x):
        o=x["origin"]; file=o["file"]
        need(file in fs,"NATIVE_SOURCE_NOT_PINNED")
        return span_ref(p["run_id"],p["worker_instance"],file,fs[file],o["first_line"],o["last_line"])
    ep=None; ep_open=None; end_count=0; events=p["events"]; cpu=[]; points=[]; fence=[]; wraps=[]; seen=set()
    need(len(events)>2 and events[0]["kind"]=="NATIVE_BOOT" and events[-1]["kind"]=="CLOSED","NATIVE_LIFECYCLE")
    ticks=[number(e["tick"]) for e in events]
    need(all(b>=a for a,b in zip(ticks,ticks[1:])),"NATIVE_TIME")
    for i,e in enumerate(events):
        kind=e["kind"]; t=ticks[i]; ref=native_ref(e)
        need(e["worker_instance"]==p["worker_instance"] and ref not in seen,"WORKER_OR_REUSED_EVIDENCE")
        seen.add(ref)
        if kind=="NATIVE_BOOT":
            need(i==0 and number(e["reset_count"])==0,"SECOND_BOOT")
        elif kind=="CPU":
            q=number(e["retired"])
            need(number(e["reset_count"])==0 and (not cpu or t>cpu[-1][0] and q>cpu[-1][1]),"CPU_RESET_OR_RESTART")
            cpu.append((t,q))
        elif kind=="EPOCH_OPEN":
            need(ep is None and e["epoch"]==end_count+1 and e["identity"]=="5040021620" and
                 e["fresh_id_proven"] is True and e["current_valid"] is False,"EPOCH_OPEN_ID_OR_STALE")
            ep=e["epoch"];ep_open=t
            if end_count: fence.append(t)
        elif kind=="POINT":
            v=point(e["point"],ref)
            need(ep is not None and v["epoch"]==ep and v["run_id"]==p["run_id"] and
                 ep_open<=v["request_tick"]<v["response_tick"]==t,"POINT_EPOCH_OR_TICK")
            need(not points or (v["slot"]==points[-1]["slot"]+1 and t>points[-1]["response_tick"]),"SLOT_OR_TIME")
            points.append(v)
        elif kind=="EPOCH_END":
            need(ep is not None and e["epoch"]==ep and e["native_close_ack"] is True and e["current_valid"] is False and
                 any(v["epoch"]==ep for v in points),"EPOCH_END_ACK_OR_STALE")
            ep=None;end_count+=1
            fence.append(t)
        elif kind=="WIRE_ROLLOVER":
            need(ep is not None and e["epoch"]==ep,"ROLLOVER_EPOCH")
            wraps.append((e["prior_slot"],e["next_slot"],ep,t));fence.append(t)
        elif kind=="CLOSED":
            need(i==len(events)-1 and ep is None and e["native_exit_code"]==0 and e["current_valid"] is False,"NATIVE_CLOSE")
        else: raise Denial("UNKNOWN_EVIDENCE_EVENT")
    need(len(points)>=128 and (end_count>=2 or wraps) and len(cpu)>=2,"BEYOND_1_2_NOT_PROVEN")
    # Exclude only the final diagnostic close from 'CPU continued afterwards';
    # proof still includes a CPU point at/after it as a separate terminal record.
    need(cpu[-1][0]>=fence[-1] and all(cpu[0][0]<t<cpu[-1][0] for t in fence[:-1]),"CPU_CONTINUITY_AT_BOUNDARY")
    actual_wraps=[]
    for x,y in zip(points,points[1:]):
        if x["epoch"]==y["epoch"] and y["sequence"]<=x["sequence"]:
            matches=[w for w in wraps if w[:3]==(x["slot"],y["slot"],x["epoch"]) and x["response_tick"]<=w[3]<=y["response_tick"]]
            need(len(matches)==1 and y["sequence"]<x["sequence"],"UNPROVEN_ROLLOVER_OR_DUPLICATE")
            actual_wraps+=matches
    need(actual_wraps==wraps,"ROLLOVER_NOT_TIED_TO_POINTS")
    ex=Path(export_path); xb=ex.read_bytes(); fmt=ex.suffix[1:].lower()
    if fmt=="jsonl":
        records=jsonl(xb)
        need(records and all(e.get("run_id")==p["run_id"] for e in records),"PUBLISHED_RUN_ENVELOPE")
        need(records[0].get("event")=="STARTING" and records[-1].get("event")=="CLOSED" and
             not any(e.get("event") in {"UNKNOWN","CLOSED","STARTING"} for e in records[1:-1]),"PUBLISHED_NOT_CLOSED")
        published=[(e["event"],e["epoch"],e["current_valid"]) for e in records if e.get("event") in {"EPOCH_OPEN","EPOCH_END"}]
        native=[(e["kind"],e["epoch"],e["current_valid"]) for e in events if e["kind"] in {"EPOCH_OPEN","EPOCH_END"}]
        need(published==native,"PUBLISHED_STALE_OR_WRONG_EPOCH")
    compare_rows(read_points(xb,fmt),points)

    # Stopping the engine model is different from stopping the diagnostic logger.
    g=p["engine"]; before, running, stopped=[g[k] for k in ("before","running","stopped")]
    for window in (before,running,stopped): native_ref(window)
    start,stop=g["start_applied"],g["stop_applied"]
    native_ref(start); native_ref(stop)
    bt,rt,zt=[(number(w["first_tick"]),number(w["last_tick"])) for w in (before,running,stopped)]
    need(ticks[0]<=bt[0]<bt[1]<=number(start["tick"])<=rt[0]<rt[1]<=number(stop["tick"])<=zt[0]<zt[1]<=cpu[-1][0] and
         cpu[0][0]<=number(start["tick"])<number(stop["tick"])<cpu[-1][0] and
         [number(w["crank_edges"])>0 for w in (before,running,stopped)]==[False,True,False],"MODEL_ENGINE_START_STOP")
    native_ref(p["pedal"])
    result=next((j for j in points if j["slot"]==p["pedal"]["held_slot"]),None)
    need(result is not None and result["job"]=="STATUS_DKP_VOLT" and rt[0]<=number(p["pedal"]["applied_tick"])<
         result["request_tick"]<result["response_tick"]<=rt[1] and
         number(p["pedal"]["applied_adc2_raw10"])==result["raw"],"PEDAL_NATIVE_APPLY_TO_FRAME")
    return Verified(p,points)
def pair(a,b):
    pa,pb=a.proof,b.proof
    need(pa["role"]=="CONTROL" and pb["role"]=="PEDAL" and pa["run_id"]!=pb["run_id"] and
         pa["worker_instance"]!=pb["worker_instance"] and pa["worker_sha256"]==pb["worker_sha256"] and
         pa["application_sha256"]==pb["application_sha256"] and
         pa["nonpedal_plan_sha256"]==pb["nonpedal_plan_sha256"],"AB_SCOPE")
    x,y=pa["pedal"],pb["pedal"]
    need(x["held_slot"]==y["held_slot"] and number(x["applied_adc2_raw10"])==0<number(y["applied_adc2_raw10"]),
         "AB_PEDAL_DIFFERENCE")
    return {"scope":"OFFLINE_CONTINUITY_EVIDENCE_ONLY_NO_GUI_OR_HARDWARE",
            "candidate":"PASS_CONTINUITY_PROOF","run_ids":[pa["run_id"],pb["run_id"]],
            "accepted_native_points":[len(a.points),len(b.points)]}

def main():
    ap=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    sub=ap.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("anchors");a.add_argument("studio");a.add_argument("matrix")
    c=sub.add_parser("candidate")
    for k in ("a_export","a_proof","a_pin","b_export","b_proof","b_pin"): c.add_argument(k)
    t=ap.parse_args()
    try:
        if t.cmd=="anchors": out=anchors(t.studio,t.matrix)
        else: out=pair(candidate(t.a_export,t.a_proof,t.a_pin),candidate(t.b_export,t.b_proof,t.b_pin))
        print(json.dumps(out,ensure_ascii=False,sort_keys=True));return 0
    except (Denial,OSError,ValueError,TypeError,KeyError,IndexError,AttributeError,StopIteration,zipfile.BadZipFile) as e:
        print(json.dumps({"status":"REJECTED_OR_NOT_PROVEN","reason":str(e)},ensure_ascii=False));return 2
if __name__=="__main__": raise SystemExit(main())
