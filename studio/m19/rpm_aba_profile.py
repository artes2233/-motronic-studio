"""Qualified view for one precomputed dynamic-RPM tape in the stock B25 observer."""
import argparse
from bisect import bisect_right
from collections import Counter
from pathlib import Path
import fresh_bridge as F
import rpm_profile as R
import rpm_aba_plan as P

SERIES="rpm_aba_word4472_raw"
MEMBERS=("scenario.json","input_tape.csv",R.SPEED,R.TRACE)
STORES={"8b83","de84","e05b"}

def prove(files,terminal,opcodes):
    c=F.parse(files["scenario.json"])
    cfg,tape,h=P.rendered(c)
    F.need(cfg==files["scenario.json"] and tape==files["input_tape.csv"],"RPM_ABA_SCENARIO_TAPE_BINDING")
    plan,e=P.audit(tape)
    times=[x["requested_tick"] for x in e]
    d=F.sha(files[R.SPEED]);tape_digest=plan["tape_sha256"]
    end=terminal["terminal_tick"]
    startup=[];out=[];before=None;last=-1;checked=0
    steady={p:[] for p in P.STAGE};transient=[]
    for line,row in F.csvrows(files[R.SPEED],R.HEADER):
        t=F.dec(row["cycle"],0,end); post=t+R.POST_DELTA;pc=row["pc"]
        F.need(t>last and post<=end and pc in STORES,"RPM_ABA_SPEED_SOURCE_TIME_OR_PC")
        last=t
        word=F.dec(row["word4472_raw"],1,65535);cd=F.dec(row["cd_raw"],0,255)
        t1=F.dec(row["timer1"],0,65535);t2=F.dec(row["timer2"],1,len(e));checked+=1
        F.need(t2==bisect_right(times,post),"RPM_ABA_OBSERVED_T2_VS_TAPE")
        F.need(t1==((post//16)&65535),"RPM_ABA_OBSERVED_T1_AFTER_PC")
        edge=e[t2-1]
        p={"source_member":R.SPEED,"source_member_sha256":d,"source_line":line,
           "source_raw_csv":";".join(row.values()),"cycles":t,"post_instruction_model_cycle":post,
           "pc_hex":pc,"address_hex":"4472","raw":word,"value_raw":word,"plot_raw":word,
           "cd_raw":cd,"timer1_raw":t1,"timer2_raw":t2,"time_basis":"MODEL_CYCLES","units_status":"RAW_ONLY",
           "stage":"SPEED_POST_INSTRUCTION_SNAPSHOT","source_seq":None,
           "latest_hsi":edge,"input_tape_sha256":tape_digest}
        if pc!="e05b":
            p["classification"]="STARTUP_SHORT_PRODUCER";startup.append(p);continue
        p.update(classification="INITIAL_UNPAIRED",interval=None)
        if before is not None:
            a,b=before["latest_hsi"],edge
            span=b["nominal_slot"]-a["nominal_slot"]
            dt=b["requested_tick"]-a["requested_tick"];edges=b["ordinal"]-a["ordinal"]
            ext_a,ext_b=(q["requested_tick"]//16 for q in (a,b))
            d1=ext_b-ext_a
            F.need(span==40 and edges in (36,40) and d1>0,"RPM_ABA_E05B_40_SLOT_ALIGNMENT")
            expected=opcodes["long_dividend_raw"]//d1
            inter={"previous_speed_source_line":before["source_line"],"previous_speed_tick":before["cycles"],
                    "previous_hsi":a,"elapsed_model_ticks":dt,"nominal_positions":span,
                    "actual_hsi_edges":edges,"derived_t1_delta":d1,"t1_low_wrap":(ext_b&65535)<(ext_a&65535),
                    "expected_raw_from_tape_period":expected,"raw_equals_period_prediction":word==expected}
            p["interval"]=inter
            if a["phase"]==b["phase"]:
                j=P.STAGE.index(b["phase"])
                F.need(dt==40*P.HALF[j] and d1==dt//16 and expected==word,
                       "RPM_ABA_STEADY_E05B_PERIOD_OR_RAW")
                p["classification"]="STEADY_"+b["phase"]
                steady[b["phase"]].append(p)
            else:
                F.need(P.STAGE.index(b["phase"])==1+P.STAGE.index(a["phase"]),"RPM_ABA_MIXED_ORDER")
                p["classification"]="MIXED_"+a["phase"]+"_TO_"+b["phase"]
                transient.append(p)
        out.append(p);before=p
    F.need(len(out)>30 and len(transient)==2 and [x["latest_hsi"]["phase"] for x in transient]==list(P.STAGE[1:])
           and all(len(steady[k])>=8 for k in P.STAGE),"RPM_ABA_NATIVE_THREE_PLATEAUS_AND_MIXED")
    phases=[]
    for i,ph in enumerate(P.STAGE):
        a=steady[ph];h=P.HALF[i]
        phases.append({"label":ph,"model_rpm":P.RPM[i],"start_model_tick":P.LIMITS[i],
                       "end_model_tick_exclusive":P.LIMITS[i+1] if i<2 else P.HORIZON,
                       "hsi_half_position_model_ticks":h,"nominal_positions_per_speed_period":40,
                       "period_model_ticks":40*h,"derived_t1_period":(40*h)//16,
                       "native_raw_values":sorted(set(x["raw"] for x in a)),"native_e05b_rows":len(a),
                       "period_hsi_edge_deltas":dict(sorted(Counter(x["interval"]["actual_hsi_edges"] for x in a).items())),
                       "tape_period_t1_wraps":sum(x["interval"]["t1_low_wrap"] for x in a),
                       "first_native":a[0],"last_native":a[-1]})
    final=next(reversed(list(F.csvrows(files[R.TRACE],F.TRACE))))[1]
    F.need(final["cycles"]==str(end) and final["4472"]=="8000" and final["timer2"]==str(len(e)) and
           terminal["input_events_consumed"]==plan["events"] and terminal["input_tape_rows"]==plan["events"],
           "RPM_ABA_TERMINAL_SPEED_OR_INPUT_COUNT")
    return {"schema":"motronic405-rpm-aba-native-proof.v1","profile":P.PROFILE,
            "scenario_sha256":F.sha(cfg),"input_tape_sha256":tape_digest,"time_basis":"MODEL_CYCLES",
            "plan":plan,"speed_member_sha256":d,"native_t1_t2_checked_rows":checked,"total_e05b_rows":len(out),
            "first_unpaired_e05b":out[0],"startup_short_producers":startup,"plateaus":phases,
            "transition_native_rows_not_plateau":transient,"original_rom_evidence":opcodes,
            "firmware_capture_operand_scope":"T1 per-speed snapshot directly observed; sector operand derived via consecutive T2-to-tape alignment. Not a direct register capture.",
            "runtime_live_input_supported":False,"physical_units":"UNKNOWN","physical_speed":"UNKNOWN",
            "phase_lock":"NOT_QUALIFIED","transport":"NONE","terminal":terminal}, out

class ProfileBridge(R.ProfileBridge):
    def request(self,endpoint,p):
        if endpoint=="run":
            result=super().request(endpoint,p)
            if type(p) is dict and p.get("schema")==P.SCHEMA:
                cur=self.current
                try:
                    files={}
                    for k in MEMBERS:
                        d=result["manifest"]["files"][k]
                        files[k]=F.block(cur.root/k,F.FILE_MAX,d["sha256"],d["bytes"])
                    witness,pts=prove(files,cur.proof,self.rpm_static)
                    cur.rpm_aba_points=tuple(pts)
                    result["qualified_rpm_aba_profile"]={"id":P.PROFILE,"series":SERIES,
                        "scenario_sha256":witness["scenario_sha256"],"input_tape_sha256":witness["input_tape_sha256"],
                        "speed_member_sha256":witness["speed_member_sha256"],"boundary_model_ticks":list(P.LIMITS[1:]),
                        "nominal_model_settings":list(P.RPM),
                        "steady_raw_codes":[x["native_raw_values"][0] for x in witness["plateaus"]],
                        "first_steady_cycle":witness["plateaus"][0]["first_native"]["cycles"],
                        "last_steady_cycle":witness["plateaus"][-1]["first_native"]["cycles"],
                        "graph_scope":"MODEL_ONLY; KEEP_MIXED_SECTORS_SEPARATE"}
                except BaseException:
                    self.close()
                    raise
            return result
        if endpoint!="window" or not isinstance(p,dict) or p.get("series")!=SERIES:
            return super().request(endpoint,p)
        cur=self.current
        F.need(set(p)==set(F.TOKEN_KEYS)|{"start","end","series","limit"},"QUERY_FIELDS")
        F.need(cur is not None,"NO_ACTIVE_RUN")
        cur.check({k:p[k] for k in F.TOKEN_KEYS})
        points=getattr(cur,"rpm_aba_points",None)
        F.need(points is not None,"RPM_ABA_WINDOW_NOT_QUALIFIED")
        a,b,lim=p["start"],p["end"],p["limit"]
        F.need(type(a) is int and type(b) is int and 0<=a<=b<=cur.proof["terminal_tick"] and b-a<=5_000_000 and
               type(lim) is int and 4<=lim<=2000,"WINDOW_DOMAIN")
        rows=[r for r in points if a<=r["cycles"]<=b]
        # At this preset <=79 points/window; if the client asks smaller limits,
        # retain first and last per class plus both transitions, never interpolate.
        if len(rows)<=lim:sel=rows
        else:
            keep={}
            for r in rows:
                k=r["classification"]
                if k not in keep:keep[k]=[r,r]
                else:keep[k][1]=r
            pins={r["source_line"] for pair in keep.values() for r in pair}
            F.need(len(pins)<=lim,"RPM_ABA_POINT_BUDGET")
            extras=[r for r in rows if r["source_line"] not in pins]
            n=lim-len(pins)
            if n:pins.update(extras[i*len(extras)//n]["source_line"] for i in range(n))
            sel=[r for r in rows if r["source_line"] in pins]
        keys=(*F.windows.PINS,*F.EXTRA_PINS,"jsonl_sha256","gzip_sha256")
        return {**cur.receipt,"result":{"schema":"motronic_studio_adc03_window.v1",
           "window":{"start_model_cycle":a,"end_model_cycle":b,"max_points_per_series":lim},
           "source":{k:cur.summary.get(k) for k in keys},"validated_events":cur.summary["events"],
           "complete_source_verified":True,"interpolation":"NONE",
           "series":{SERIES:{"raw_matching_count":len(rows),"returned_count":len(sel),"downsampled":len(sel)<len(rows),
             "status":"OBSERVED" if rows else "NO_OBSERVATION_IN_WINDOW","points":sel}}}}

def verify(capture,receipt,rom):
    s=F.verify_bundle(capture,receipt)
    files,m=F.read_bundle(capture,receipt)
    v,_=prove(files,s["terminal"],R.static(rom))
    return {**v,"status":"VERIFIED_HOST_ARCHIVE_REOPENED","fresh_run":False,"receipt":receipt,
            "worker_sha256":m["worker_sha256"],"mask_sha256":m["mask_sha256"]}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    a=p.add_mutually_exclusive_group(required=True)
    a.add_argument("--emit-config",action="store_true");a.add_argument("--emit-tape",action="store_true")
    a.add_argument("--verify",type=Path)
    p.add_argument("--rom",type=Path);p.add_argument("--trusted-receipt",type=Path)
    o=p.parse_args()
    if o.emit_tape:r=P.rendered(P.config())[1]
    elif o.emit_config:r=P.canonical(P.config())
    elif not o.rom or not o.trusted_receipt:p.error("--verify needs --rom and --trusted-receipt")
    else:r=P.canonical(verify(o.verify,F.parse(F.block(o.trusted_receipt,16384)),o.rom))
    print(r.decode("ascii"),end="")

if __name__=="__main__":
    try:main()
    except (OSError,ValueError) as x:raise SystemExit(str(x))
