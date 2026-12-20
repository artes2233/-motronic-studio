"""Bounded ADC2 RAW input profile for the existing local stock B25 bridge.

No runner, network, ROM mutation, calibration address input or physical units.
The only new graph points are verified result-register READs from the active stock job.
"""
import argparse
from collections import Counter
from pathlib import Path
import struct
import fresh_bridge as F

PROFILE="B25_ADC2_DIRECT_RAW_ABA_V1"
SERIES="adc2_result_high"
UP=2_923_137
DOWN=6_743_521
HORIZON=10_123_459
BASE=(400,222,333,444,555,666,777,888)
B_MIN,B_MAX=512,767
EXAMPLE=617
LIFE="observed/adc_lifecycle.csv"
READ="observed/adc_result_reads.csv"
SNAP="observed/engine_status.csv"
FIELDS="seq;cycle;pc;kind;address_hex;value;aux"
GRAPH_FIELDS=("seq","cycles","native_kind","stage","address_hex","pc_hex","value_raw","word_le_u16",
              "raw_bytes_le","pair_status","pair_atomicity","partner_seq","source_member",
              "source_member_sha256","source_line","causal_basis","time_basis")

def bench(raw10=EXAMPLE):
    """Return the existing bench-v1 input shape; callers cannot supply guest addresses/events."""
    F.need(type(raw10) is int and B_MIN<=raw10<=B_MAX,"ADC2_PROFILE_B_RANGE_512_767")
    return {"schema":"motronic405-bench-v1","rpm_nominal":2000,"adc_raw10":list(BASE),
            "phase_enabled":True,"duration_model_cycles":HORIZON,
            "steps":[{"cycle":UP,"adc_channel":2,"raw10":raw10},
                     {"cycle":DOWN,"adc_channel":2,"raw10":BASE[2]}]}

def match(c):
    """Exact profile, including other channels, timing and shape; no coercion."""
    try:
        if type(c) is not dict or type(c.get("steps")) is not list or not c["steps"]:
            return None
        if type(c["steps"][0]) is not dict:return None
        v=c["steps"][0].get("raw10")
        match=bench(v)
        return v if F.canonical(c)==F.canonical(match) else None
    except (ValueError,TypeError):
        return None

def original_route(rom):
    rb=F.block(Path(rom),32768,F.ROM_SHA,32768)
    def at(p,n):return rb[p-0x8000:p-0x8000+n]
    slots=[(0x8196+4*i,*struct.unpack("<HH",at(0x8196+4*i,4))) for i in range(10)]
    adc2=[(a,p) for a,c,p in slots if c==0x0a]
    F.need(adc2==[(0x819a,0x463f),(0x81aa,0x463f),(0x81b6,0x463f)] and
           at(0xdabe,3)==bytes.fromhex("b04402") and at(0xdad4,3)==bytes.fromhex("a27144") and
           at(0xdae4,3)==bytes.fromhex("c64403"),"ADC2_ROM_SCAN_ROUTE_MISMATCH")
    return {"level":"ORIGINAL_ROM_STATIC","rom_sha256":F.ROM_SHA,"command_hex":"0A",
            "table_slots_cpu":[f"{a:04X}" for a,p in adc2],"firmware_result_sink_cpu":"463F",
            "program_bytes":[{"pc":"DABE","hex":"b04402"},{"pc":"DAD4","hex":"a27144"},
                             {"pc":"DAE4","hex":"c64403"}]}

def native_rows(files,hi):
    hashes={n:F.sha(files[n]) for n in (LIFE,READ,SNAP)}
    rows={}
    for n,kinds in ((LIFE,"ZASBC"),(READ,"R")):
        prev=0
        for line,r in F.csvrows(files[n],FIELDS):
            s=F.dec(r["seq"],1,F.SEQ_MAX)
            F.need(s>prev and s not in rows and len(r["kind"])==1 and r["kind"] in kinds,"ADC2_NATIVE_ROLE_SEQ")
            prev=s
            rows[s]={"seq":s,"cycles":F.dec(r["cycle"],0,hi),"pc_hex":r["pc"],
                     "native_kind":r["kind"],"address_hex":r["address_hex"],
                     "value_raw":F.dec(r["value"],0,65535),"aux":F.dec(r["aux"],-1,F.HORIZON_MAX),
                     "source_member":n,"source_member_sha256":hashes[n],"source_line":line}
    return rows,hashes

def prove(files,cfg,terminal,rom_evidence):
    """Complete profile proof after FreshBridge's general state and receipt checks."""
    raw=match(cfg)
    F.need(raw is not None,"ADC2_PROFILE_MISMATCH")
    hi=terminal["terminal_tick"]
    rows,hashes=native_rows(files,hi)
    # A records label input epochs; associate sample/complete/read via exact
    # ADC model register state, never by nearest time or matching numeric value alone.
    stages=[{"phase":p,"request_tick":t,"raw10":v,"high_raw":v>>2}
            for p,t,v in (("A",0,333),("B",UP,raw),("A_RETURN",DOWN,333))]
    points=[];counts=Counter();apply_i=0;pending=None;done=None;last=-1
    for s in sorted(rows):
        r=rows[s]; k=r["native_kind"]; a=r["address_hex"];t=r["cycles"];v=r["value_raw"]
        F.need(last<=t,"ADC2_CLOCK_REGRESSION");last=t
        if k=="A" and a=="2":
            F.need(apply_i<3,"ADC2_EXTRA_APPLY")
            st=stages[apply_i]
            F.need((r["aux"],v)==(st["request_tick"],st["raw10"]) and
                   0<=t-st["request_tick"]<=F.OVERSHOOT_GUARD,"ADC2_APPLY_MISMATCH")
            st["apply"]=r;apply_i+=1
        elif k=="S":
            F.need(pending is None and done is None,"ADC2_UNREAD_OR_OVERLAPPED")
            if F.hexa(a)&7!=2:continue
            F.need(apply_i and r["pc_hex"]=="dabe" and a=="a","ADC2_SAMPLE_ROUTE")
            st=stages[apply_i-1]
            F.need(v==st["raw10"] and r["cycles"]>=st["apply"]["cycles"],"ADC2_SAMPLE_VALUE_OR_ORDER")
            pending={"sample":r,"phase":st["phase"],"raw10":v}
        elif k=="B" and pending is not None:
            F.need("busy" not in pending and a=="2" and t-pending["sample"]["cycles"]==16,"ADC2_BUSY_ORDER")
            pending["busy"]=r
        elif k=="C":
            if pending is None:continue
            F.need("busy" in pending and a=="2" and v==((pending["raw10"]<<6)|2) and
                   t-pending["sample"]["cycles"] in (182,316),"ADC2_COMPLETE_RESULT")
            pending["complete"]=r;done,pending=pending,None
        elif k=="R" and a=="3" and done is not None:
            F.need(r["pc_hex"]=="dae4" and r["aux"]==0 and pending is None and v==done["raw10"]>>2 and
                   0<t-done["complete"]["cycles"]<=64,"ADC2_HIGH_READ_ROUTE_OR_VALUE")
            phase=done["phase"]
            if counts[phase]==0:
                st=next(x for x in stages if x["phase"]==phase)
                st.update({kk:done[kk] for kk in ("sample","busy","complete")},high_read=r)
            counts[phase]+=1;points.append(r);done=None
    F.need(apply_i==3 and all(counts[x["phase"]]>=2 for x in stages),"ADC2_MISSING_PHASE")
    # 463F in this worker is a periodic peek only. Do not invent a store
    # timestamp/seq or join the snapshot to an individual conversion.
    changes=[];last=-1
    for line,x in F.csvrows(files[SNAP],"cycle;address;raw_value"):
        if x["address"]!="463f":continue
        t=F.dec(x["cycle"],0,hi);v=F.dec(x["raw_value"],0,255)
        F.need(t>last,"ADC2_SNAPSHOT_CLOCK_ORDER")
        last=t
        if not changes or v!=changes[-1]["value_raw"]:
            changes.append({"cycles":t,"value_raw":v,"address_hex":"463f",
                            "source_member":SNAP,"source_member_sha256":hashes[SNAP],"source_line":line})
    F.need([x["value_raw"] for x in changes]==[0,*(s["high_raw"] for s in stages)]
           and changes[0]["cycles"]==0,"ADC2_SNAPSHOT_TRANSITIONS")
    for st,snapshot in zip(stages,changes[1:]):
        F.need(0<=snapshot["cycles"]-st["high_read"]["cycles"]<256_000,"ADC2_SNAPSHOT_EPOCH_OR_LAG")
        st.update(high_read_count=counts[st["phase"]],first_matching_periodic_snapshot=snapshot)
    return {"schema":"motronic405-adc2-native-witness.v1","profile":PROFILE,"time_basis":"MODEL_CYCLES",
            "input_unit":"EXTERNAL_MODEL_RAW10","high_read_unit":"RAW_ONLY","sensor_identity":"UNKNOWN",
            "physical_units":"UNKNOWN","phase_lock":"NOT_QUALIFIED","mux_enabled":False,"transport":"NONE",
            "snapshot_kind":"PERIODIC_PEEK_NOT_STORE_EVENT","per_sample_snapshot_cause":"UNKNOWN",
            "candidate_raw10":raw,"profile_scenario_sha256":F.sha(F.canonical(cfg)),
            "static_route":rom_evidence,"verified_high_reads":len(points),"phases":stages,
            "initial_snapshot":changes[0],"terminal":terminal},points

class ProfileBridge(F.FreshBridge):
    """Add one receipt-bound view to the one existing foreground launcher."""
    def __init__(self,*parameters):
        super().__init__(*parameters)
        self.adc2_static=original_route(self.rom)

    def request(self,endpoint,p):
        if endpoint=="run":
            response=super().request(endpoint,p)
            if match(p) is not None:
                current=self.current
                try:
                    files={}
                    for n in (LIFE,READ,SNAP):
                        desc=response["manifest"]["files"][n]
                        files[n]=F.block(current.root/n,F.FILE_MAX,desc["sha256"],desc["bytes"])
                    witness,reads=prove(files,p,current.proof,self.adc2_static)
                    points=[]
                    for read in reads:
                        native=current.raw[read["seq"]]
                        F.need(all(native[k]==read[k] for k in ("cycles","pc_hex","address_hex","value_raw","native_kind",
                               "source_member","source_member_sha256","source_line")),"ADC2_NORMALIZED_SOURCE_MISMATCH")
                        points.append({k:native.get(k) for k in GRAPH_FIELDS}|{"adc_channel":2,"units_status":"RAW_ONLY",
                                      "plot_raw":read["value_raw"],"is_new_sample":False})
                    # Lives only on this exact Capture. All release/switch paths drop it.
                    current.adc2_points=tuple(points)
                    response["qualified_input_profile"]={"id":PROFILE,"series":SERIES,
                        "candidate_raw10":witness["candidate_raw10"],"scenario_sha256":witness["profile_scenario_sha256"],
                        "first_step_requested_tick":UP,
                        "first_step_applied_tick":witness["phases"][1]["apply"]["cycles"],
                        "read_member_sha256":F.sha(files[READ])}
                except BaseException:
                    self.close()
                    raise
            return response
        if endpoint!="window" or not isinstance(p,dict) or p.get("series")!=SERIES:
            return super().request(endpoint,p)
        F.need(set(p)==set(F.TOKEN_KEYS)|{"start","end","series","limit"},"QUERY_FIELDS")
        current=self.current
        F.need(current is not None,"NO_ACTIVE_RUN")
        current.check({k:p[k] for k in F.TOKEN_KEYS})
        points=getattr(current,"adc2_points",None)
        F.need(points is not None,"ADC2_WINDOW_NOT_QUALIFIED")
        a,b,lim=p["start"],p["end"],p["limit"]
        F.need(type(a) is int and type(b) is int and 0<=a<=b<=current.proof["terminal_tick"] and
               b-a<=5_000_000 and type(lim) is int and 4<=lim<=2000,"WINDOW_DOMAIN")
        # Preserve the existing response shape. Regular (including ADC0) windows
        # still use the original, pin-checked native UI window adapter unchanged.
        rows=[r for r in points if a<=r["cycles"]<=b]
        selected=F.windows.downsample(rows,lim)
        s=current.summary
        return {**current.receipt,"result":{"schema":"motronic_studio_adc03_window.v1",
            "window":{"start_model_cycle":a,"end_model_cycle":b,"max_points_per_series":lim},
            "source":{k:s.get(k) for k in (*F.windows.PINS,*F.EXTRA_PINS,"jsonl_sha256","gzip_sha256")},
            "validated_events":s["events"],"complete_source_verified":True,"interpolation":"NONE",
            "series":{SERIES:{"raw_matching_count":len(rows),"returned_count":len(selected),
               "downsampled":len(selected)<len(rows),"status":"OBSERVED" if rows else "NO_OBSERVATION_IN_WINDOW",
               "points":selected}}}}

def verify(capture,receipt,rom):
    verified=F.verify_bundle(capture,receipt)
    files,m=F.read_bundle(capture,receipt)
    witness,_=prove(files,F.parse(files["scenario.json"]),verified["terminal"],original_route(rom))
    return {**witness, "status":"VERIFIED_HOST_ARCHIVE_REOPENED","fresh_run":False,
            "receipt":receipt,"source_mode_at_capture":m["source_mode"],"mask_sha256":m["mask_sha256"],
            "worker_sha256":m["worker_sha256"],"input_tape_sha256":m["input_tape_sha256"],
            "source_manifest_sha256":m["source_manifest_sha256"]}

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    actions=cli.add_mutually_exclusive_group(required=True)
    actions.add_argument("--emit-bench",type=int,metavar="RAW_B")
    actions.add_argument("--verify",type=Path,metavar="EXPORTED_CAPTURE")
    cli.add_argument("--trusted-receipt",type=Path)
    cli.add_argument("--rom",type=Path)
    a=cli.parse_args()
    if a.verify:
        if not a.trusted_receipt or not a.rom:cli.error("--verify requires --trusted-receipt and --rom")
        out=verify(a.verify,F.parse(F.block(a.trusted_receipt,16384)),a.rom)
    else:
        out=bench(a.emit_bench)
        F.render(out)
    print(F.canonical(out).decode("ascii"),end="")

if __name__=="__main__":
    try:main()
    except (ValueError,OSError) as exc:raise SystemExit(str(exc))
