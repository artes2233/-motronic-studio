#!/usr/bin/env python3
"""Host-only observer: compare W44D8 on the 72 exact archived B25 sample clocks."""
from pathlib import Path
import argparse
import hashlib
import importlib.util

H=lambda b:hashlib.sha256(b).hexdigest()
D=Path(__file__).resolve().parent
mod=D/"recovered_passive.py"
if H(mod.read_bytes())!="a28c475a7e339d9dc18f55ac97a600d4126b3374c89c217a297d67bab4440312":
    raise SystemExit("RECOVERED_PASSIVE_HOST_DIGEST_MISMATCH")
spec=importlib.util.spec_from_file_location("accepted_m31_passive_host",mod)
R=importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)

def only(s,a,b):
    R.need(s.count(a)==1,"OBSERVER_TRANSFORM_SOURCE_EXPECTATION")
    return s.replace(a,b,1)
def observer_cpp(base,ticks):
    R.need(len(ticks)==72 and list(sorted(set(ticks)))==ticks and ticks[46]==94_000_002,"B25_CLOCK_ANCHORS")
    src=base.decode("ascii")
    native=f'''static constexpr array<u64,N> shared_ticks={{{",".join(str(t)+"ull" for t in ticks)}}};
static unsigned target_word_byte_stores=0;
static void observe_word_stores(u64,u16,u16 ea,u8,bool write){{
 if(write&&(ea==0x44d8||ea==0x44d9))++target_word_byte_stores;
}}
'''
    src=only(src,"struct Input{",native+"struct Input{")
    src=only(src,"  c.board.configure(32);c.serial_observer=serial_tap;",
             "  c.board.configure(32);c.serial_observer=serial_tap;c.ram_observer=observe_word_stores;")
    src=only(src,"  while(total<MAX_RETIRE&&c.cycles<u64(N)*DT){\n   step(c);++total;c.board.advance(c.cycles);",
'''  unsigned obs_anchor=0;
  while(total<MAX_RETIRE&&c.cycles<u64(N)*DT){
   const auto obs_pre_tick=c.cycles;
   const auto obs_pre_w=word(0x44d8);
   target_word_byte_stores=0;
   step(c);++total;c.board.advance(c.cycles);
   if(obs_anchor<N&&c.cycles>=shared_ticks[obs_anchor]){
    const auto target=shared_ticks[obs_anchor];
    if(obs_pre_tick>target)cerr<<"CLOCK_OBSERVER_INVALID_BRACKET,"<<obs_anchor<<std::endl;
    cerr<<"CLOCK_W44D8,"<<obs_anchor<<','<<target<<','<<obs_pre_tick<<','<<c.cycles
        <<','<<obs_pre_w<<','<<word(0x44d8)<<','<<target_word_byte_stores<<','<<unsigned(c.PPC)<<'\\n';
    ++obs_anchor;
   }''')
    return only(src,'  return end("COMPLETE_SCHEDULE",0);',
                '  cerr<<"CLOCK_OBSERVER_COVERAGE,"<<obs_anchor<<\',\'<<c.cycles<<\'\\n\';\n  return end("COMPLETE_SCHEDULE",0);').encode("ascii")
def observations(lines,ticks,terminal_tick):
    rows=[]
    coverage=[tuple(map(int,q.split(b",")[1:])) for q in lines if q.startswith(b"CLOCK_OBSERVER_COVERAGE,")]
    in_horizon=sum(t<=terminal_tick for t in ticks)
    R.need(coverage==[(in_horizon,terminal_tick)] and not any(q.startswith(b"CLOCK_OBSERVER_INVALID_BRACKET,") for q in lines),"CLOCK_OBSERVER_COVERAGE_AND_NATIVE_END")
    for raw in lines:
        if not raw.startswith(b"CLOCK_W44D8,"):continue
        s,t,pre,post,l,h,n,pc=map(int,raw.split(b",")[1:])
        R.need(s==len(rows) and s<72 and t==ticks[s] and pre<=t<=post and pre<post and 0<=l<=65535 and 0<=h<=65535 and n>=0,"CLOCK_OBSERVER_FORMAT")
        if post==t: status,w="DIRECT_AT_POST_STEP_TICK",h
        elif pre==t:status,w="DIRECT_AT_PRE_STEP_TICK",l
        elif n==0 and l==h:status,w="STABLE_BRACKET_NO_BYTE_STORES",l
        else: status,w="UNKNOWN_WRITE_IN_TARGET_STEP",None
        rows.append({"slot":s,"model_tick":t,"before_tick":pre,"after_tick":post,"before_W44D8_RAW16":l,
          "after_W44D8_RAW16":h,"effective_44D8_or_44D9_writes_in_bracketing_step":n,"pc_hex":f"{pc:04X}",
          "evidence":status,"W44D8_RAW16":w})
    R.need(len(rows)==in_horizon,"CLOCK_OBSERVER_MISSING_INSIDE_NATIVE_HORIZON")
    for i in range(in_horizon,len(ticks)):
        R.need(ticks[i]>terminal_tick,"ONLY_POST_TERMINAL_MAY_BE_UNKNOWN")
        rows.append({"slot":i,"model_tick":ticks[i],"native_terminal_tick":terminal_tick,"before_tick":None,
         "after_tick":None,"before_W44D8_RAW16":None,"after_W44D8_RAW16":None,
         "effective_44D8_or_44D9_writes_in_bracketing_step":None,"pc_hex":None,
         "evidence":"UNKNOWN_AFTER_NATIVE_END","W44D8_RAW16":None})
    return rows
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--workspace",type=Path,required=True)
    p.add_argument("--zero-input-dir",type=Path,required=True)
    arg=p.parse_args()
    src,stock,_accepted,old_b,brec=R.load_stock_gate(arg.workspace)
    ticks=[int(x[1]) for x in old_b["SAMPLE"]]
    patched=observer_cpp(src["research_vm.cpp"],ticks)
    outroot=D/"common_clock_v2_verified"
    outroot.mkdir(mode=0o700)
    R.write(outroot/"attest.py",R.take(D/"attest.py",R.jsonget(D/"stock_gate.json")["attestor_source_sha256"]))
    R.write(outroot/"prepared_clock_observer.cpp",patched)
    R.STAGE=outroot
    comp=R.build_native(src,"clock_",extra_cpp=patched)
    measures={}
    for tag in ("B25","ZERO_CAL_14400","ZERO_CAL_2400"):
        parent=D/tag
        base_rec=R.jsonget(parent/"receipt.json")
        orig=R.take(parent/"stdout.log",base_rec["native_stdout_sha256"])
        R.need(base_rec["classification"]=="COMPLETE_MODEL" and base_rec["rom_sha256"]==R.PROFILES[tag][1] and
               base_rec["native_worker_sha256"]==R.PINS["worker"] and base_rec["mask_sha256"]==R.PINS["mask.bin"] and
               base_rec["input_tape_sha256"]==R.PINS["model_input.csv"],"PARENT_PASSIVE_CONTROL")
        sname,h=R.PROFILES[tag]
        rom=stock if tag=="B25" else R.take(arg.zero_input_dir/sname,h,32768)
        R.need(rom[0x6a00:0x799c]==stock[0x6a00:0x799c],"OBSERVER_STOCK_CALIBRATION")
        out,raw,rows,end,rc,a,lines=R.run_case(src,comp,"OBS_"+tag,rom,h)
        # The ordinary guest log and actual stimulus must be unchanged, not just the 46th value.
        R.need(R.is_complete(rc,end,rows) and raw==orig and rows["APPLIED"]==old_b["APPLIED"],"OBSERVER_GUEST_NONINTERFERENCE:"+tag)
        w=observations(lines,ticks,end["tick"])
        drop=next(q for q in lines if q.startswith(b"CLOCK_W44D8,46,"))
        try: observations([q for q in lines if q!=drop],ticks,end["tick"])
        except ValueError: pass
        else: raise ValueError("MISSING_IN_HORIZON_NEGATIVE_NOT_REJECTED")
        if tag=="B25":
            R.need([z["W44D8_RAW16"] for z in w]==[int(z[12]) for z in old_b["SAMPLE"]] and
                   all(z["evidence"]=="DIRECT_AT_POST_STEP_TICK" for z in w),"OBSERVER_B25_ANCHOR_NOT_EXACT")
        rec=R.emit_run_receipt(out,raw,rows,end,rc,a,{"same_actual_inputs_and_ticks_as_B25":True,
                 "ordinary_stdout_byte_identical_to_parent_passive":True,"parent_passive_run_id":base_rec["run_id"],
                 "observer_stderr_sha256":H(R.take(out/"stderr.log")),"observer_source_sha256":H(patched),
                 "common_clock_target_count":72})
        R.write(out/"clock_w44d8_observations.json",R.jsonstr(w))
        measures[tag]={"parent_passive_run_id":base_rec["run_id"],"observer_run_id":rec["run_id"],"rom_sha256":h,
            "native_stdout_sha256":rec["native_stdout_sha256"],"source_attestation_sha256":rec["isolation_sha256"],
            "observer_stderr_sha256":rec["observer_stderr_sha256"],"observations":w}
    b=measures["B25"]
    out_rows=[]
    summary={}
    for tag in ("ZERO_CAL_14400","ZERO_CAL_2400"):
        z=measures[tag]
        a=[]; unknown=[]; diffs=[]
        for l,r in zip(b["observations"],z["observations"],strict=True):
            R.need(l["slot"]==r["slot"] and l["model_tick"]==r["model_tick"],"CLOCK_JOIN_IDENTITY")
            x,y=l["W44D8_RAW16"],r["W44D8_RAW16"]
            delta=None if x is None or y is None else y-x
            if delta is None:unknown.append(l["slot"])
            elif delta:diffs.append({"slot":l["slot"],"tick":l["model_tick"],"B25":x,"ZERO_CAL":y,"delta":delta})
            a.append({"slot":l["slot"],"shared_model_tick":l["model_tick"],"B25":l,"ZERO_CAL":r,"delta_RAW16":delta})
            out_rows.append([tag,b["observer_run_id"],z["observer_run_id"],l["slot"],l["model_tick"],x,y,delta,
              l["evidence"],r["evidence"],r["before_tick"],r["after_tick"],r["effective_44D8_or_44D9_writes_in_bracketing_step"]])
        summary[tag]={"slot46":a[46],"matched_defined_common_ticks":72-len(unknown),"unknown_slots":unknown,
                      "different_common_tick_slots":len(diffs),"differences":diffs}
    R.write(outroot/"B25_ZeroCal_Common_Model_Ticks.csv",R.csvbytes((
        "profile","b25_observed_run_id","zero_cal_observed_run_id","slot","common_model_tick","B25_W44D8_RAW16","ZERO_W44D8_RAW16",
        "delta_RAW16","B25_evidence","ZERO_CAL_evidence","ZERO_CAL_before_tick","ZERO_CAL_after_tick","ZERO_CAL_byte_writes_in_step"),out_rows))
    receipt={"schema":"motronic405.zero_cal.passive_same_clock.v2","scope":"SIMULATED_NATIVE_RAW16_NOT_PHYSICAL_PULSE_WIDTH",
        "model_clock_hz":8_000_000,"applied_inputs_equal_in_all_three_runs_and_same_actual_ticks":72,
        "observer_source_sha256":H(patched),"observer_worker_sha256":H(comp),
        "passive_observer_ordinary_stdout_byte_identical_for_all_profiles":True,"clock_basis":"ACTUAL_ARCHIVED_AND_FRESH_B25_SAMPLE_TICKS",
        "bracket_policy":"If no exact CPU boundary at target, accept only equal raw before/after with zero effective writes to either byte during that step; no interpolation or nearest-point substitution.",
        "post_terminal_policy":"UNKNOWN_AFTER_NATIVE_END; no native horizon, terminal, or stdout exception",
        "missing_inside_horizon_negative_rejected_for_each_profile":True,"runs":measures,"summary":summary}
    R.write(outroot/"B25_ZeroCal_Common_Model_Tick_Proof.json",R.jsonstr(receipt))
    for k,v in summary.items():
        R.log({"stage":k,"result":"COMMON_TICK_OBSERVER_ACCEPTED",**v})
if __name__=="__main__":main()

