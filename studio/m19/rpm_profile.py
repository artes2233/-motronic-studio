"""One fixed 2500 nominal speed profile for stock B25 on the existing virtual bench."""
import argparse
from bisect import bisect_right
from collections import Counter
from pathlib import Path
import adc2_profile as A
import fresh_bridge as F

PROFILE="B25_MODEL_RPM2500_FIXED_V1"
SERIES="rpm_word4472_raw"
NEW,OLD=2500,2000
HORIZON=10_123_459
REF=Path(__file__).resolve().parent/"rpm_reference_2000"
REF_ZIP="a465e6430a2e0f63637dcbf03beaaa10f84b03c9d3c7f5f1a303c66a2f97d35d"
REF_REC_FILE="9078a430bd27d32e9b8470d98d2d7335b2de8b97d4ca32e852826200d3d693bd"
SPEED="observed/speed.csv"
TRACE="observed/trace.csv"
SUMMARY="observed/summary.txt"
NAMES=("scenario.json","input_tape.csv",SPEED,TRACE,SUMMARY)
HEADER="cycle;pc;word4472_raw;cd_raw;timer1;timer2"
POST_DELTA=16
PC_LONG="e05b"
STAMP_PCS={"8b83","de84",PC_LONG}
P05_SHA="93472358aa79b7d0c9c37b044f01a31e6e97b1652b3f4fa9faebb4bc6b8396c0"

def bench(rpm=NEW):
    F.need(type(rpm) is int and rpm in (NEW,OLD),"RPM_PROFILE_FIXED_SETTING")
    return {"schema":"motronic405-bench-v1","rpm_nominal":rpm,"adc_raw10":list(A.BASE),
            "phase_enabled":True,"duration_model_cycles":HORIZON,"steps":[]}

def matches(c,rpm=NEW):
    try:return type(c) is dict and F.canonical(c)==F.canonical(bench(rpm))
    except (ValueError,TypeError):return False

def static(rom):
    b=F.block(Path(rom),32768,F.ROM_SHA,32768)
    p={
       "8b83":"c30172441c","de84":"c301724438","e024":"a0403e","e027":"4b0166442a3c",
       "e02d":"ab016a443e","e03c":"a1005a40a1620242","e052":"8c3c40","e05b":"c301724440",
    }
    for a,data in p.items():
        at=int(a,16)-0x8000
        F.need(b[at:at+len(data)//2]==bytes.fromhex(data),"RPM_ORIGINAL_OPCODE:"+a)
    return {"source":"PINNED_ORIGINAL_B25","rom_sha256":F.ROM_SHA,"bytes_by_pc":p,
            "prior_operand_trace":{"archive_sha256":P05_SHA,"members":["v2-constant-b25/speed.csv","v2-variable-b25/speed.csv"],
              "scope":"Other accepted instrumented harness, not operand capture in this run."},
            "firmware_word":"4472","producer_steady":"E05B","timer_counter_post_instruction_offset":POST_DELTA,
            "long_dividend_raw":40_000_000}

def schedule(tape,rpm,hi):
    # Check against independently generated integer-position reference.
    half=4_000_000//rpm
    F.need(half*rpm==4_000_000 and half%16==0,"RPM_CLOCK_NOT_EXACT")
    edges=[]
    rev=0
    while 120_000+(rev*120+1)*half<hi:
        for j in range(1,117):
            q=rev*120+j;t=120_000+q*half
            if t>=hi:break
            edges.append((t,j&1,q))
        rev+=1
    actual=[]
    for line in F.lines(tape):
        t,k,ch,v=line.split(";")
        if k=="HSI":
            F.need(ch=="1","RPM_NOT_HSI1")
            actual.append((int(t),int(v)))
    F.need(actual==[(t,v) for t,v,q in edges],"RPM_FORMATTED_HSI_TIMING_OR_POLARITY")
    counts=Counter(b[0]-a[0] for a,b in zip(edges,edges[1:]))
    F.need(set(counts)=={half,5*half},"RPM_EXPECTED_HSI_GAP_CLASSES")
    return edges,{"channel":1,"input_edge_count":len(edges),"modeled_nominal_positions_per_revolution":120,
       "edges_per_complete_group":116,"first_requested_tick":edges[0][0],"last_requested_tick":edges[-1][0],
       "model_ticks_by_gap":dict(sorted(counts.items())),"regular_half_position_ticks":half,
       "missing_positions":4,"gap_between_edges_ticks":5*half,
       "model_clock_normalization_hz":8_000_000,"measured_hardware_clock":False}

def prove(files,terminal,opcodes,rpm):
    cfg=F.parse(files["scenario.json"])
    F.need(matches(cfg,rpm),"RPM_PROFILE_MISMATCH")
    expected,tape,h=F.render(cfg)
    F.need(expected==files["scenario.json"] and tape==files["input_tape.csv"],"RPM_TAPE_OR_SCENARIO_BYTES")
    edges,stimulus=schedule(tape,rpm,h)
    ts=[e[0] for e in edges]
    source_sha=F.sha(files[SPEED]);raw_rows=[];rows=[];last=-1;startup=[]
    sector_ticks=40*stimulus["regular_half_position_ticks"]
    denominator=sector_ticks//16
    expected_word=opcodes["long_dividend_raw"]//denominator
    terminal_tick=terminal["terminal_tick"]
    for line,r in F.csvrows(files[SPEED],HEADER):
        tick=F.dec(r["cycle"],0,terminal_tick);post=tick+POST_DELTA;pc=r["pc"]
        word=F.dec(r["word4472_raw"],1,65535)
        cd=F.dec(r["cd_raw"],0,255)
        t1=F.dec(r["timer1"],0,65535); t2=F.dec(r["timer2"],0,65535)
        F.need(tick>last and post<=terminal_tick and pc in STAMP_PCS,"RPM_NATIVE_TIME_OR_PC")
        last=tick
        t2_from_tape=bisect_right(ts,post)
        F.need(t2==t2_from_tape and t2>0,"RPM_NATIVE_T2_VS_HSI")
        F.need(t1==((post//16)&65535),"RPM_NATIVE_T1_AFTER_ST")
        row={"source_member":SPEED,"source_member_sha256":source_sha,"source_line":line,
              "source_raw_csv":";".join(r.values()),"cycles":tick,"post_instruction_model_cycle":post,
              "pc_hex":pc,"address_hex":"4472","value_raw":word,"plot_raw":word,"cd_raw":cd,
              "timer1_raw":t1,"timer2_raw":t2,"time_basis":"MODEL_CYCLES","units_status":"RAW_ONLY",
              "stage":"SPEED_POST_INSTRUCTION_SNAPSHOT","source_seq":None,
              "latest_tape_hsi_tick":edges[t2-1][0],"latest_tape_hsi_nominal_position":edges[t2-1][2]}
        raw_rows.append(row)
        if pc==PC_LONG:
            F.need(word==expected_word,"RPM_STEADY_WORD4472_AGAINST_MODEL")
            rows.append(row)
        else:startup.append(row)
    F.need(len(rows)>=16 and raw_rows[-1] is rows[-1],"RPM_NO_STEADY_PATH")
    pairs=Counter();wraps=[]
    for a,b in zip(rows,rows[1:]):
        dt=b["latest_tape_hsi_tick"]-a["latest_tape_hsi_tick"]
        slot=b["latest_tape_hsi_nominal_position"]-a["latest_tape_hsi_nominal_position"]
        d=b["timer2_raw"]-a["timer2_raw"]
        F.need(slot==40 and dt==sector_ticks and d in (36,40),"RPM_40_POSITION_HSI_ALIGNMENT")
        aa=(a["latest_tape_hsi_tick"]//16)&65535
        bb=(b["latest_tape_hsi_tick"]//16)&65535
        F.need(((bb-aa)&65535)==denominator,"RPM_HSI_T1_DENOMINATOR")
        pairs[d]+=1
        if bb<aa:
            wraps.append({"start_source_line":a["source_line"],"end_source_line":b["source_line"],
                          "tape_derived_edge_timer1_start_raw":aa,"tape_derived_edge_timer1_end_raw":bb,
                          "timer1_delta_mod_65536":denominator})
    F.need(set(pairs)=={36,40} and wraps,"RPM_HSI_WRAP_AND_GAP_COVERAGE")
    t=next(reversed(list(F.csvrows(files[TRACE],F.TRACE))))[1]
    F.need(t["cycles"]==str(terminal_tick) and t["4472"]==str(expected_word) and
           t["timer2"]==str(len(edges)) and t["watchdog"]=="0","RPM_TERMINAL_TRACE")
    return {"profile":PROFILE if rpm==NEW else "ARCHIVED_MODEL_RPM2000_READ_ONLY", "rpm_nominal_model_setting":rpm,
            "time_basis":"MODEL_CYCLES","physical_rpm":"UNKNOWN","physical_units":"UNKNOWN","phase_lock":"NOT_QUALIFIED",
            "p23_stimulus_enabled":True,"source_seq_for_speed_rows":"NOT_IN_SOURCE",
            "scenario_sha256":F.sha(expected),"input_tape_sha256":F.sha(tape),"stock_rom_evidence":opcodes,
            "input_hsi1":stimulus,"timer1_live_snapshot_model_ticks_per_increment":16,
            "all_speed_rows_T1_T2_checked":len(raw_rows),"startup_rows":startup,"steady_e05b_rows":len(rows),
            "first_steady":rows[0],"last_steady":rows[-1],"native_steady_word4472_raw":expected_word,
            "terminal_snapshot_timer2_raw":int(t["timer2"]),"terminal_word4472_raw":int(t["4472"]),
            "sector_hypothesis":{"model_positions":40,"interval_model_cycles":sector_ticks,
                "derived_T1_delta":denominator,"derived_word4472_raw":expected_word,
                "consecutive_native_snapshot_HSI_edge_deltas":dict(sorted(pairs.items())),
                "tape_derived_T1_wrap_crossings":len(wraps),"example_wrap":wraps[0],
                "operand_scope":"Exact tape-to-counter alignment; no firmware divisor register directly recorded here."},
            "terminal":terminal},rows

def archive(reference,opcodes):
    path=Path(reference)
    rec=F.parse(F.block(path/"launcher_receipt.json",16384,REF_REC_FILE))
    F.receipt_check(rec)
    F.need(rec["export_sha256"]==REF_ZIP,"RPM_REFERENCE_EXPORT_PIN")
    mb=F.block(path/"manifest.json",131072,rec["manifest_sha256"])
    m=F.parse(mb)
    F.need(all(rec[k]==m[k] for k in F.TOKEN_KEYS) and m["rom_sha256"]==F.ROM_SHA and m["mask_sha256"]==F.MASK_SHA and
           m["worker_sha256"]==F.WORKER_SHA and m["source_mode"]==F.MODE,"RPM_REFERENCE_IDENTITY")
    files={}
    for k in NAMES:
        d=m["files"][k]
        files[k]=F.block(path/k,F.FILE_MAX,d["sha256"],d["bytes"])
    report,_=prove(files,m["terminal"],opcodes,OLD)
    return {"role":"ARCHIVED_2000_NOT_NEW_RUN","source_run_id":rec["run_id"],
        "reference_receipt":rec,"indexed_members_only":True,"fresh_run":False,**report}

def _marker(report,old):
    return {"id":PROFILE,"series":SERIES,"rpm_nominal":NEW,"scenario_sha256":report["scenario_sha256"],
            "first_steady_cycle":report["first_steady"]["cycles"],
            "speed_member_sha256":report["first_steady"]["source_member_sha256"],
            "word4472_raw":report["native_steady_word4472_raw"],
            "reference":{"role":old["role"],"rpm_nominal":OLD,"word4472_raw":old["native_steady_word4472_raw"],
                         "run_id":old["source_run_id"],"export_sha256":old["reference_receipt"]["export_sha256"]}}

class ProfileBridge(A.ProfileBridge):
    """One optional series on one existing active job; no added HTTP/API route."""
    def __init__(self,*parameters):
        super().__init__(*parameters)
        self.rpm_static=static(self.rom)
        self.rpm_control=archive(REF,self.rpm_static)

    def request(self,endpoint,p):
        if endpoint=="run":
            response=super().request(endpoint,p)
            if matches(p):
                current=self.current
                try:
                    files={}
                    for n in NAMES:
                        d=response["manifest"]["files"][n]
                        files[n]=F.block(current.root/n,F.FILE_MAX,d["sha256"],d["bytes"])
                    report,rows=prove(files,current.proof,self.rpm_static,NEW)
                    current.rpm_points=tuple(rows)
                    response["qualified_rpm_profile"]=_marker(report,self.rpm_control)
                except BaseException:
                    self.close()
                    raise
            return response
        if endpoint!="window" or not isinstance(p,dict) or p.get("series")!=SERIES:
            return super().request(endpoint,p)
        F.need(set(p)==set(F.TOKEN_KEYS)|{"start","end","series","limit"},"QUERY_FIELDS")
        cur=self.current
        F.need(cur is not None,"NO_ACTIVE_RUN")
        cur.check({k:p[k] for k in F.TOKEN_KEYS})
        raw=getattr(cur,"rpm_points",None)
        F.need(raw is not None,"RPM_WINDOW_NOT_QUALIFIED")
        a,b,lim=p["start"],p["end"],p["limit"]
        F.need(type(a) is int and type(b) is int and 0<=a<=b<=cur.proof["terminal_tick"] and
               b-a<=5_000_000 and type(lim) is int and 4<=lim<=2000,"WINDOW_DOMAIN")
        points=[r for r in raw if a<=r["cycles"]<=b]
        sample=F.windows.downsample(points,lim)
        return {**cur.receipt,"result":{"schema":"motronic_studio_adc03_window.v1",
            "window":{"start_model_cycle":a,"end_model_cycle":b,"max_points_per_series":lim},
            "source":{k:cur.summary.get(k) for k in (*F.windows.PINS,*F.EXTRA_PINS,"jsonl_sha256","gzip_sha256")},
            "validated_events":cur.summary["events"],"complete_source_verified":True,"interpolation":"NONE",
            "series":{SERIES:{"raw_matching_count":len(points),"returned_count":len(sample),
                "downsampled":len(sample)<len(points),"status":"OBSERVED" if sample else "NO_OBSERVATION_IN_WINDOW","points":sample}}}}

def verify(capture,expected,rom,reference=REF):
    saved=F.verify_bundle(capture,expected)
    f,m=F.read_bundle(capture,expected)
    op=static(rom)
    n,_=prove(f,saved["terminal"],op,NEW)
    old=archive(reference,op)
    F.need(n["native_steady_word4472_raw"]!=old["native_steady_word4472_raw"]
           and n["scenario_sha256"]!=old["scenario_sha256"] and
           n["input_tape_sha256"]!=old["input_tape_sha256"],"RPM_REFERENCE_NOT_DISTINCT")
    return {"schema":"motronic405-fixed-model-rpm-witness.v1","status":"VERIFIED_HOST_ARCHIVE_REOPENED","fresh_run":False,
         "new_capture":{"receipt":expected,"source_mode_at_capture":m["source_mode"],**n},
         "archived_control":old,"same_parameters_except_nominal_rpm":True,"physical_rpm":"UNKNOWN","transport":"NONE"}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    a=ap.add_mutually_exclusive_group(required=True)
    a.add_argument("--emit-bench",action="store_true")
    a.add_argument("--verify",type=Path)
    ap.add_argument("--rom",type=Path);ap.add_argument("--trusted-receipt",type=Path)
    args=ap.parse_args()
    if args.verify:
        if not args.rom or not args.trusted_receipt:ap.error("--verify requires --rom and --trusted-receipt")
        out=verify(args.verify,F.parse(F.block(args.trusted_receipt,16384)),args.rom)
    else:
        out=bench(); F.render(out)
    print(F.canonical(out).decode("ascii"),end="")

if __name__=="__main__":
    try:main()
    except (OSError,ValueError) as e:raise SystemExit(str(e))
