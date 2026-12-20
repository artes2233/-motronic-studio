"""Native B25 evidence for the bounded ADC0 + ADC2 + RPM prelaunch plan."""
import argparse
from bisect import bisect_right
from collections import Counter
from pathlib import Path
import adc2_profile as A
import engine_plan as P
import fresh_bridge as F
import rpm_profile as R

MEMBER=P.MEMBER
SERIES=P.SERIES
PROJECTION_SCHEMA="motronic405-engine-native-projection.v1"
PROOF_SCHEMA="motronic405-engine-native-engine-witness.v1"
POINT_KEYS=("adc0_sample_raw10","adc2_sample_raw10","rpm_4472_word_raw")
PROJECTION_MAX=3*1024*1024
ROWS_MAX=2000
need=F.need

def native_static(rom):
    rb=F.block(Path(rom),32768,F.ROM_SHA,32768)
    expect={"da4e":"b10802","dabb":"ac0346"}
    for addr,b in expect.items():
        at=int(addr,16)-0x8000
        need(rb[at:at+len(b)//2]==bytes.fromhex(b),"ENGINE_ADC0_ORIGINAL_ROM_STATIC")
    return {"adc0_program_bytes":expect,"adc2":A.original_route(rom),"rpm":R.static(rom),"rom_sha256":F.ROM_SHA}

def adc_proof(files,terminal,plan):
    rows,_=A.native_rows(files,terminal["terminal_tick"])
    selected={c:{} for c in P.CHANNELS}
    for d in plan["adc_input_rows"]:
        ch=d["channel"]
        if ch in selected:selected[ch][d["requested_tick"]]={"input":d,"apply":None,"read_count":0,"first_read":None}
    by_key={ch:[] for ch in P.CHANNELS}
    pending=done=None;clock=-1;active={}
    for seq,row in sorted(rows.items()):
        t,pc,k,a,v,aux=(row[x] for x in ("cycles","pc_hex","native_kind","address_hex","value_raw","aux"))
        need(clock<=t,"ENGINE_ADC_CLOCK");clock=t
        if k=="A" and a in ("0","2"):
            ch=int(a);st=selected[ch].get(aux)
            need(st is not None and st["apply"] is None and st["input"]["raw10"]==v and 0<=t-aux<=F.OVERSHOOT_GUARD,
                 "ENGINE_ADC_APPLY_TAPE_JOIN")
            st["apply"]=row;active[ch]=st
        elif k=="S":
            need(pending is None and done is None,"ENGINE_ADC_UNREAD_OR_PENDING")
            ch=F.hexa(a)&7
            if ch not in P.CHANNELS:continue
            need((pc,a)==(("da4e","8") if ch==0 else ("dabe","a")),"ENGINE_ADC_SAMPLE_ORIGINAL_ROUTE")
            st=active.get(ch)
            need(st is not None and v==st["input"]["raw10"] and st["apply"]["seq"]<seq,"ENGINE_ADC_SAMPLE_INPUT_EPOCH")
            pending={"channel":ch,"stage":st,"sample":row}
        elif k=="B" and pending is not None:
            need(a=="2" and t-pending["sample"]["cycles"]==16 and "busy" not in pending,"ENGINE_ADC_BUSY")
            pending["busy"]=row
        elif k=="C" and pending is not None:
            need(a=="2" and "busy" in pending and t-pending["sample"]["cycles"] in (182,316) and
                 v==((pending["sample"]["value_raw"]<<6)|pending["channel"]),"ENGINE_ADC_COMPLETE_WORD")
            pending["complete"]=row;done,pending=pending,None
        elif k=="R" and a=="3" and done is not None:
            ch=done["channel"];sample=done["sample"];st=done["stage"]
            need(pc==("dabb" if ch==0 else "dae4") and aux==0 and v==sample["value_raw"]>>2 and
                 0<t-done["complete"]["cycles"]<=64,"ENGINE_ADC_COMPLETED_HIGH_BYTE")
            ap,bu,co=st["apply"],done["busy"],done["complete"]
            need(ap["seq"]<sample["seq"]<bu["seq"]<co["seq"]<seq,"ENGINE_ADC_STAGE_ORDER")
            point={**sample,"plot_raw":sample["value_raw"],"channel":ch,"classification":st["input"]["phase"],
                   "input_tape_line":st["input"]["tape_line"],"input_requested_tick":st["input"]["requested_tick"],
                   "apply":ap,"busy":bu,"complete":co,"high_read":row}
            by_key[ch].append(point);st["read_count"]+=1
            if st["first_read"] is None:
                need(sample["cycles"]-ap["cycles"]<=256_000,"ENGINE_ADC_FIRST_SAMPLE_TOO_LATE")
                st["first_read"]=point
            done=None
    for ch,m in selected.items():
        need(len(m)==3 and 12<=len(by_key[ch])<=ROWS_MAX and
             all(s["apply"] is not None and s["read_count"]>=2 and s["first_read"] is not None for s in m.values()),
             "ENGINE_ADC_UNQUALIFIED_PHASE")
    tail=None
    if pending or done:
        x=pending or done
        tail={"channel":x["channel"],"sample":x["sample"],"omitted_because":"TERMINAL_NO_COMPLETED_ROUTED_READ"}
    return {f"adc{c}":[selected[c][t] for t in sorted(selected[c])] for c in P.CHANNELS},by_key,tail

def speed_proof(files,terminal,plan,edges,prog):
    t_end=terminal["terminal_tick"];sha=F.sha(files[R.SPEED])
    tape_ticks=[e["requested_tick"] for e in edges]
    before=None;last=-1;rows=[];counts=Counter();startup=0;wraps=0;t_rows=0;mixed=[]
    for line,r in F.csvrows(files[R.SPEED],R.HEADER):
        t=F.dec(r["cycle"],0,t_end);post=t+R.POST_DELTA;pc=r["pc"]
        need(last<t and post<=t_end and pc in R.STAMP_PCS,"ENGINE_RPM_SPEED_PC_OR_ORDER")
        last=t;t_rows+=1;word=F.dec(r["word4472_raw"],1,65535);cd=F.dec(r["cd_raw"],0,255)
        t1=F.dec(r["timer1"],0,65535);t2=F.dec(r["timer2"],1,len(edges))
        need(t1==((post//16)&65535) and t2==bisect_right(tape_ticks,post),"ENGINE_RPM_TIMER_TAPE")
        if pc!="e05b":
            startup+=1;continue
        nxt=edges[t2-1];i=P.LABELS.index(nxt["phase"]);half=plan["half_periods"][i]
        x={"cycles":t,"post_instruction_tick":post,"pc_hex":pc,"address_hex":"4472","source_seq":None,
           "plot_raw":word,"value_raw":word,"cd_raw":cd,"timer1_raw":t1,"timer2_raw":t2,
           "source_member":R.SPEED,"source_member_sha256":sha,"source_line":line,
           "source_raw_csv":";".join(r.values()),"latest_hsi":nxt,"classification":"INITIAL_UNPAIRED","interval":None}
        if before is not None:
            prev=before["latest_hsi"];first,second=prev["requested_tick"],nxt["requested_tick"]
            span=nxt["nominal_position"]-prev["nominal_position"];edge_delta=nxt["ordinal"]-prev["ordinal"]
            d1=second//16-first//16
            need(span==40 and edge_delta in (36,40) and d1>0,"ENGINE_RPM_NATIVE_SECTOR_ALIGNMENT")
            raw=prog["long_dividend_raw"]//d1
            need(word==raw,"ENGINE_RPM_NATIVE_PERIOD_WORD")
            wrap=(second//16&65535)<(first//16&65535);wraps+=int(wrap)
            x["interval"]={"previous_speed_source_line":before["source_line"],"previous_speed_cycle":before["cycles"],
                "previous_hsi":prev,"duration_model_ticks":second-first,"nominal_positions":span,
                "real_hsi_edges":edge_delta,"derived_t1_ticks":d1,"t1_low_wrap":wrap,"expected_4472_raw":raw}
            if prev["phase"]==nxt["phase"]:
                need(second-first==40*half and d1==40*half//16,"ENGINE_RPM_STEADY_NOT_STEADY")
                x["classification"]="STEADY_"+nxt["phase"];counts[nxt["phase"]]+=1
            else:
                need(i==P.LABELS.index(prev["phase"])+1,"ENGINE_RPM_MIXED_SECTOR_ORDER")
                x["classification"]="MIXED_"+prev["phase"]+"_TO_"+nxt["phase"];mixed.append(x)
        rows.append(x);before=x
    need(25<len(rows)<=ROWS_MAX and all(counts[x]>=8 for x in P.LABELS) and len(mixed)==2 and
         [x["latest_hsi"]["phase"] for x in mixed]==list(P.LABELS[1:]),"ENGINE_RPM_UNQUALIFIED_PLATEAUS")
    plateaus=[]
    for i,k in enumerate(P.LABELS):
        steady=[x for x in rows if x["classification"]=="STEADY_"+k];raw={p["value_raw"] for p in steady}
        need(len(raw)==1,"ENGINE_RPM_NONUNIQUE_PLATEAU")
        plateaus.append({"label":k,"model_setting":plan["rpm_model_values"][i],"raw4472":next(iter(raw)),
            "first_native":steady[0],"last_native":steady[-1],"native_rows":len(steady),
            "period_model_ticks":plan["half_periods"][i]*40,"period_derived_t1_ticks":plan["half_periods"][i]*40//16})
    last_trace=None
    for _,r in F.csvrows(files[R.TRACE],F.TRACE):last_trace=r
    need(last_trace is not None and last_trace["cycles"]==str(t_end) and
         last_trace["timer2"]==str(len(tape_ticks)) and last_trace["4472"]==str(plateaus[-1]["raw4472"]),
         "ENGINE_RPM_TERMINAL_TRACE")
    return {"speed_csv_sha256":sha,"checked_speed_rows":t_rows,"startup_short_producer_rows":startup,
            "e05b_rows":len(rows),"period_t1_low_wraps":wraps,"plateaus":plateaus,"mixed_sectors":mixed,
            "period_operand_scope":"DERIVED_FROM_T1_CLOCK_AND_HSI_TAPE; NOT DIRECT FIRMWARE REGISTER CAPTURE"},rows

def qualify(files,cfg,terminal,ids,rom):
    if rom is None:raise ValueError("ENGINE_REOPEN_REQUIRES_ORIGINAL_B25_ROM")
    F.id_check(ids);orig=native_static(rom)
    h=F.sha(files["scenario.json"]);tape=files["input_tape.csv"]
    plan,edges=P.audit(cfg,tape)
    need(terminal["requested_horizon"]==plan["horizon"] and terminal["input_events_consumed"]==plan["tape_rows"],
           "ENGINE_TERMINAL_INPUT_COUNT")
    adc,points,tail=adc_proof(files,terminal,plan);speed,rpm=speed_proof(files,terminal,plan,edges,orig["rpm"])
    joint=[]
    for i,p in enumerate(P.LABELS):
        a=max(plan["stage_model_ticks"][i],*(s[i]["apply"]["cycles"] for s in adc.values()))
        b=min(plan["stage_model_ticks"][i+1],*(s[i+1]["apply"]["cycles"] for s in adc.values())) if i<2 else plan["horizon"]
        c0=sum(a<=x["cycles"]<b and x["classification"]==p for x in points[0])
        c2=sum(a<=x["cycles"]<b and x["classification"]==p for x in points[2])
        r=sum(a<=x["cycles"]<b and x["classification"]=="STEADY_"+p for x in rpm)
        need(a<b and min(c0,c2,r)>=2,"ENGINE_THREE_SOURCE_SAME_CLOCK_COVERAGE")
        joint.append({"phase":p,"start_tick":a,"end_tick_exclusive":b,"adc0_samples":c0,"adc2_samples":c2,"rpm_steady_4472":r})
    series=dict(zip(POINT_KEYS,(points[0],points[2],rpm)))
    identity={**ids,"profile":P.PROFILE,"request_nonce":cfg["request_nonce"],"scenario_sha256":h,
            "input_tape_sha256":plan["input_tape_sha256"],"rom_sha256":F.ROM_SHA,"mask_sha256":F.MASK_SHA,
            "worker_sha256":F.WORKER_SHA,"terminal_tick":terminal["terminal_tick"],"time_basis":"MODEL_CYCLES",
            "physical_measurement":False,"physical_units":"UNKNOWN","transport":"NONE"}
    projected=F.canonical({"schema":PROJECTION_SCHEMA,**identity,"row_counts":{k:len(x) for k,x in series.items()},
                           "interpolation":"NONE","series":series})
    need(len(projected)<=PROJECTION_MAX,"ENGINE_PROJECTION_SIZE")
    result={"schema":PROOF_SCHEMA,**identity,"projection":{"member":MEMBER,"sha256":F.sha(projected),"bytes":len(projected)},
            "plan":plan,"adc_stages":adc,"rpm":speed,"joint":joint,"original_rom_static":orig,
            "sample_partial_terminal":tail,"runtime_input_updates":False,"arbitrary_device_io":False,
            "phase_lock":"NOT_QUALIFIED","no_forced_guest_ram":True}
    return result,projected

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verify",type=Path,required=True);p.add_argument("--trusted-receipt",type=Path,required=True)
    p.add_argument("--rom",type=Path,required=True)
    x=p.parse_args()
    result=F.verify_bundle(x.verify,F.parse(F.block(x.trusted_receipt,16384)),rom=x.rom)
    need("engine" in result,"ENGINE_EXPECTED_CAPTURE")
    print(F.canonical(result).decode("ascii"),end="")

if __name__=="__main__":
    try:main()
    except (ValueError,OSError,OverflowError) as e:raise SystemExit(str(e))

