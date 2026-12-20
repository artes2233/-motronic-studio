#!/usr/bin/env python3
"""Independent raw-byte/cursor recheck of the fixed private F8CA experiment."""
import argparse, copy, csv, json, re, stat
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from launch import BASE, CAP, EXTRAS, NATIVE, PINS, STOP, expect, inventory, rows, sha, within

ORIGINAL_RECEIPT="671fb3a28b8c78cf5481bab0d455a28e900835eceedb3f5445a81ac2b614d29d"
CELL,NEIGH,OFF = 0xf8ca,0xf8cb,0x78ca
CALL=3
START,USE,RESTORE=571280,571830,578348
PHASES = (("ENTER","9357","935b"),("LOOKUP_CALL","935b","363d"),
          ("PUBLISH_R54","935e","9361"),("FILTER_CALL","9375","bcf7"),
          ("FILTER_LSB_NORMALIZED","bcf7","bcfa"),("FILTER_RETURN",None,"9378"),
          ("PUBLISH_FILTER_LOW","9378","937d"),("PUBLISH_FILTER_HIGH","937d","9382"))
PRELIM_PINS = {
 "f8cb_access.csv":"b015df4fc70e728da0fc57c1ea4ffc645d8c46eb1668960b7e2815f305f0ec24",
 "f8cb_phases.csv":"bd9ad4537f0c4d0b18f7ef496b23434c1490887be795380b14936fb7229aad86",
 "f8cb_view.csv":"4a99c0b8a44acc027b004b9985ed40649cf0706a7808c6a70d4a0f0f0d12e7e1",
 "probe_external.log":"943c9de94ac4bd92246fcf72064fc1dfef70a2d6fdda239fe6a70ea24893f4e0",
}
def unique(pairs):
    d={}
    for k,v in pairs:
        expect(k not in d,"DUPLICATE_RECEIPT_KEY")
        d[k]=v
    return d

def zipfree_read_capture(capture, trusted_receipt_sha):
    expect(re.fullmatch("[0-9a-f]{64}",trusted_receipt_sha) is not None,"DETACHED_RECEIPT_NOT_PINNED")
    receipt=within(capture/"receipt.json",65536,trusted_receipt_sha)
    o=json.loads(receipt,object_pairs_hook=unique)
    expect(o["schema"]=="motronic405-f8ca-process-evidence.v1" and
        o["scope"]=="private-linux-vm-not-hardware" and o["inputs_sha256"]==PINS and
        o["requested_model_tick"]==STOP and o["input_tape_events"]==1346 and
        o["qualified_stock_gate_completed_before_B"] is True and
        o["original_files_rehashed_after_all"] is True and all(o[k] is False for k in
        ("transport","whole_state_rollback","write_hardware")),"DETACHED_SCOPE_OR_PINS")
    runorder=[r["case"] for r in o["runs"]]
    cases=["A","B","Restock","B_repeat"]
    has_passive=runorder==["PassiveReference",*cases]
    expect(runorder==cases or has_passive,"DETACHED_CASE_ORDER")
    expect({x.name for x in capture.iterdir()}=={"receipt.json",*runorder,*(n+".stdout.log" for n in runorder)},
        "CAPTURE_TOP_ROLES")
    expect(all(len({r[k] for r in o["runs"]})==len(runorder) for k in
        ("run_id","launcher_nonce","pid_observed_by_launcher")),"DISTINCT_PROCESS_EVIDENCE")
    prior=0;outputs={}
    for r in o["runs"]:
        case=r["case"];stockref=case=="PassiveReference"
        mode=("accepted_passive_reference" if stockref else ("fixed_view" if case in ("B","B_repeat") else "stock"))
        names=NATIVE if stockref else NATIVE|EXTRAS
        expect(r["mode"]==mode and r["worker_sha256"]==PINS["reference" if stockref else "worker"] and
          r["exit"]==0 and r["physical"] is False and re.fullmatch("[0-9a-f]{48}",r["launcher_nonce"]) is not None and
          r["run_id"]=="m8-"+case.lower()+"-"+r["launcher_nonce"] and
          r["pid_observed_by_launcher"]>0 and r["monotonic_finish_ns"]>r["monotonic_start_ns"]>=prior and
          datetime.fromisoformat(r["finished_utc"])>=datetime.fromisoformat(r["started_utc"]),"PROCESS_RECEIPT_NOT_CONTIGUOUS")
        prior=r["monotonic_finish_ns"]
        members={}
        expect(set(r["members"])==names=={p.name for p in (capture/case).iterdir()},"NATIVE_ROLE_MISMATCH")
        for n in sorted(names):
            path=capture/case/n
            expect(stat.S_ISREG(path.lstat().st_mode),"NATIVE_NONREGULAR")
            blob=within(path)
            expect(inventory(blob)==r["members"][n],"TRUSTED_NATIVE_MEMBER_MISMATCH:"+case+"/"+n)
            members[n]=blob
        stdout=within(capture/(case+".stdout.log"),8192)
        expect(inventory(stdout)==r["stdout"] and stdout==members["summary.txt"],"DETACHED_STDOUT_NOT_BOUND")
        expect(sum(len(b) for b in members.values())<=32*1024*1024,"NATIVE_TOTAL_BOUND")
        outputs[case]=members
    expect(outputs["A"]==outputs["Restock"] and outputs["B"]==outputs["B_repeat"],"NONDETERMINISM")
    if has_passive:expect(outputs["PassiveReference"]=={n:outputs["A"][n] for n in NATIVE},"OBSERVER_PERTURBATION")
    return o,outputs

def hexpart(b:bytes,addr:int,n:int,base:int)->str:
    return b[addr-base:addr-base+n].hex()
def exact_images(rom,mask):
    expect((len(rom),len(mask),sha(rom),sha(mask))==(32768,8192,PINS["rom"],PINS["mask"]),"ORIGINAL_STOCK_PINS")
    exp={
        0x82ca:"c600",0xf994:"c4f8",0xf8c4:"c9040505708325253535",0x9357:"a1ca821a",
        0x935b:"efdfa2",0x935e:"a04854",0x9375:"ef7f29",0x9378:"c301264550",
        0x937d:"c301284552",0xbcf7:"b18054",0xbd02:"48525458",
    }
    exm={0x3640:"a21b48",0x3657:"a24c4c",0x36a9:"b25051",0x36f0:"b24c49",
         0x36fc:"b34c0149",0x3703:"7a4c49",0x3722:"764c49"}
    expect(all(hexpart(rom,a,len(v)//2,0x8000)==v for a,v in exp.items()),"STOCK_ROM_INSTRUCTIONS_OR_DIRECTORY")
    expect(all(hexpart(mask,a,len(v)//2,0x2000)==v for a,v in exm.items()),"STOCK_MASK_INSTRUCTIONS")
    table=rom[0x78c4:0x78ce];n=table[1]; axes=list(table[2:2+n]);body=list(table[2+n:2+2*n])
    knots=[256-sum(axes[j:]) for j in range(n)]
    expect(knots==[3,8,13,125] and body==[37,37,53,53] and rom[OFF]==rom[OFF+1]==37,
           "EXACT_GEOMETRY_OR_EQUAL_RAW_DECOY")
    return {"knots":knots,"body":body,"CPU_addresses":["F8CA","F8CB","F8CC","F8CD"],
            "code_and_table_rom":{f"{k:04X}":v for k,v in exp.items()},
            "mask_opcode_witnesses":{f"{k:04X}":v for k,v in exm.items()}}
def dec(r,*keys):return tuple(int(r[k]) for k in keys)
def int16(bs):return bs[0]+256*bs[1]
def f8q(data,axis):
    knots=(3,8,13,125)
    if axis<=knots[0]:return data[0]*256
    if axis>=knots[-1]:return data[-1]*256
    i=next(i for i in range(3) if knots[i]<=axis<knots[i+1])
    num=(data[i+1]-data[i])*256*(axis-knots[i])
    d=knots[i+1]-knots[i]
    return data[i]*256+(num//d if num>=0 else -((-num)//d))
def projected(access,kind,pc,lo,n):
    # Reconstruct register/RAM value only from original observed byte accesses of one instruction.
    z=[e for e in access if e["kind"]==kind and e["pc"]==pc and lo<=int(e["cpu_addr"],16)<lo+n]
    expect(len(z)==n and [int(e["cpu_addr"],16) for e in z]==list(range(lo,lo+n)) and
           len({(e["step"],e["cycle"]) for e in z})==1,"NATIVE_BYTE_ACCESS_SHAPE:"+pc)
    return int.from_bytes(bytes(int(e["effective_raw"]) for e in z),"little"),z

def read_run(selfdict):
    return (rows(selfdict["f8c4_phases.csv"]),rows(selfdict["f8c4_access.csv"]),rows(selfdict["f8c4_view.csv"]))

def reconstruct(phase,access,txn,rom,treatment):
    change=[]
    for i,a in enumerate(access,1):
        seq,t,n,lab,stock,val,inside=dec(a,"seq","cycle","step","call_id","stock_raw","effective_raw","active_view")
        addr=int(a["cpu_addr"],16)
        expect(seq==i and a["kind"] in ("R","W") and inside in (0,1) and 0<=stock<=255 and 0<=val<=255,
               "NATIVE_ACCESS_ROW_FIELDS")
        if a["kind"]=="R" and addr>=0x8000:
            expect(stock==rom[addr-0x8000],"NATIVE_SOURCE_ROM_RAW")
        if inside:
            expect(treatment and lab==CALL and START<=t<RESTORE,"PRIVATE_VIEW_SCOPE")
        if val!=stock:change.append(a)
    expect(len(change)==int(treatment),"ONLY_ONE_EFFECTIVE_READ_DELTA")
    if treatment:
        (d,)=change
        expect(d["pc"]=="36f0" and d["cpu_addr"]=="f8ca" and d["kind"]=="R" and
            dec(d,"seq","cycle","step","call_id","stock_raw","effective_raw","active_view")==
            (104,USE,45329,CALL,37,38,1),"ONLY_FIXED_CELL_DELTA")
    desired=[
       ("APPLY_PRIVATE_DATA_READ_VIEW",START,45283,"935b",37,38,1,0),
       ("RESTORE_PRIVATE_DATA_READ_VIEW",RESTORE,45818,"9361",38,37,0,0),
    ] if treatment else []
    expect(all(r["call_id"]=="3" and r["cpu_addr"]=="f8ca" and r["stock_raw"]=="37" for r in txn) and
        [(r["event"],*dec(r,"cycle","step"),r["pc"],*dec(r,"old_effective","new_effective",
          "effective_view_differences","guest_rom_differences")) for r in txn]==desired,"PRIVATE_APPLY_RESTORE_SEQUENCE")
    g=defaultdict(list); byte=defaultdict(list)
    for z in phase:g[int(z["call_id"])].append(z)
    for e in access:byte[int(e["call_id"])].append(e)
    expect(list(g)==list(range(1,17)),"CONTIGUOUS_NATURAL_CALLS")
    expect(all(k in g or k==0 for k in byte),"READ_WITHOUT_NATURAL_CALL")
    result={}
    for run in g:
        entries=g[run]
        expect(len(entries)==len(PHASES),"FULL_NATIVE_PHASE_CHAIN")
        for v,(stage,pc,next_pc) in zip(entries,PHASES):
            expect(v["phase"]==stage and (pc is None or v["pc"]==pc) and v["next_pc"]==next_pc
                   and int(v["tick_before"])<int(v["tick_after"]),"EXACT_NATIVE_PHASE")
        expect(all(int(a["tick_after"])<=int(b["tick_before"]) and int(a["step"])<int(b["step"])
                   for a,b in zip(entries,entries[1:])),"ORDERED_NATIVE_PHASES")
        entry,call,publish,filter_call,norm,ret,wr_low,wr_high=entries
        b=byte[run]
        expect([int(z["cycle"]) for z in b]==sorted(int(z["cycle"]) for z in b),"NATIVE_CHAIN_CYCLE_ORDER")
        descriptor,dr=projected(b,"R","3640",0x82ca,2)
        address,sr=projected(b,"R","3657",0xf994,2)
        axis,xr=projected(b,"R","36a9",0xc9,1)
        expect((descriptor,address,int(call["r1a"]),int(call["rw6e"]))==(0xc6,0xf8c4,0x82ca,0xf8ce)
            and int(call["rw6e"])+(descriptor & 0x1ffe)==0xf994 and
            int(entry["c9"])==int(call["c9"])==axis==int(publish["c9"]),"DESCRIPTOR_SLOT_EXACT_AXIS")
        bodies=[r for r in b if r["kind"]=="R" and CELL<=int(r["cpu_addr"],16)<=0xf8cd]
        expect(axis in (3,11),"NO_UNOBSERVED_STIMULUS_AXIS")
        shape=([("36f0","f8ca")] if axis==3 else [("36fc","f8cc"),("3703","f8cb"),("3722","f8cb")])
        expect([(r["pc"],r["cpu_addr"]) for r in bodies]==shape,"NATIVE_CELL_ADDRESS_AND_PC")
        expect(int(dr[-1]["cycle"])<int(sr[0]["cycle"])<int(xr[0]["cycle"])<int(bodies[0]["cycle"])<
               int(publish["tick_before"]),"NATIVE_POINTER_AXIS_CELL_ORDER")
        actual48, r48=projected(b,"R","935e",0x48,2)
        actual54, w54=projected(b,"W","935e",0x54,2)
        effective=[38 if treatment and run==CALL else 37,37,53,53]
        q=f8q(effective,axis)
        expect(actual48==actual54==q==int(publish["r48"])==int(publish["r54"])==int(filter_call["r54"])
               and int(w54[0]["cycle"])==int(publish["tick_before"]) and
               [int(e["seq"]) for e in r48+w54]==list(range(int(r48[0]["seq"]),int(r48[0]["seq"])+4)),
               "ACTUAL_Q8_R48_R54_CONSUMPTION")
        wlo,_=projected(b,"R","9361",0x4526,2)
        whi,_=projected(b,"R","9366",0x4528,2)
        w=(whi<<16)|wlo
        lsb,_=projected(b,"W","bcf7",0x54,1)
        count,rr57=projected(b,"R","bcfa",0x57,1)
        q_mid=(q&0xff00)|0x80
        gain=int(filter_call["r56"])
        expect(w==int(filter_call["filter_before_or_after"]) and lsb==128 and
               int(norm["r54"])==q_mid and count==int(filter_call["r57"]) and 0<=count<=2,
               "FILTER_INITIAL_ACCUMULATOR_AND_NORMALIZATION")
        iterations=[e for e in b if e["kind"]=="R" and e["pc"]=="bd02" and e["cpu_addr"] in
                    ("52","53","54","55")]
        expect(len(iterations)==count*4,"FILTER_ITERATION_COUNT")
        observed_gain=[int(e["effective_raw"]) for e in b if e["kind"]=="R" and e["pc"]=="bcff" and e["cpu_addr"]=="56"]
        expect(observed_gain==[gain]*count,"FILTER_GAIN_WITNESS")
        predicted=w
        for j in range(0,len(iterations),4):
            it=iterations[j:j+4]
            expect([e["cpu_addr"] for e in it]==["52","53","54","55"] and
                len({(e["step"],e["cycle"]) for e in it})==1,"ACTUAL_FILTER_MULTIPLY_INPUTS")
            hi,supply=(int16([int(e["effective_raw"]) for e in it[0:2]]),
                       int16([int(e["effective_raw"]) for e in it[2:4]]))
            expect((hi,supply)==(predicted>>16,q_mid),"RECONSTRUCTED_FILTER_OPERANDS")
            # Only the observed small-count, unsigned nonsaturating domain.
            expect(0<=predicted<2**31 and 0<=supply-hi<2**15,"OBSERVED_NONSATURATING_FILTER_DOMAIN")
            predicted += gain*(supply-hi)
        actual_lo,wl=projected(b,"W","9378",0x4526,2)
        actual_hi,wh=projected(b,"W","937d",0x4528,2)
        actual=actual_lo|(actual_hi<<16)
        expect(predicted==actual==int(wr_high["filter_before_or_after"]) and
           int(wl[0]["cycle"])==int(wr_low["tick_before"]) and int(wh[0]["cycle"])==int(wr_high["tick_before"]) and
           rr57[0]["cycle"]==norm["tick_after"],"FILTER_FORMULA_AND_EXACT_NATIVE_STORES")
        result[run]={"axis_c9_raw":axis,"read_rows":bodies,"q8_8":q,"r54_bytes":[int(r["effective_raw"]) for r in w54],
            "r54_store_tick":int(w54[0]["cycle"]),"filter_normalized_q8":q_mid,"filter_count_raw":count,
            "filter_gain_raw":gain,"filter_in_raw_u32":w,"filter_out_raw_u32":actual,
            "filter_store_rows":wl+wh,"filter_operand_reads":iterations,"ret_pc":ret["pc"]}
    return result

def prelim_and_semantic(semantic):
    loaded={n:within(BASE/"preflight"/n,CAP,v) for n,v in PRELIM_PINS.items()}
    access=rows(loaded["f8cb_access.csv"]);phase=rows(loaded["f8cb_phases.csv"])
    expect(not rows(loaded["f8cb_view.csv"]),"PRELIMINARY_OBSERVER_WAS_NOT_STOCK")
    hooks=[x for x in access if x["cpu_addr"]=="f8cb" and x["kind"]=="R"]
    expect([(r["pc"],*dec(r,"cycle","call_id","stock_raw","effective_raw","active_view")) for r in hooks]==
        [("3703",290270,1,37,37,0),("3722",291136,1,37,37,0)],"PRELIMINARY_F8CB_NATIVE_READ_WITNESS")
    one=[x for x in phase if x["call_id"]=="1"]
    expect([x["r54"] for x in one if x["phase"]=="PUBLISH_R54"]==["11929"] and
           [(x["r57"],x["filter_before_or_after"]) for x in one if x["phase"]=="FILTER_CALL"]==[("0","0")] and
           [x["filter_before_or_after"] for x in one if x["phase"]=="PUBLISH_FILTER_HIGH"]==["0"],
           "READ_ONLY_F8CB_NO_FILTER_EFFECT")
    if semantic:
        v=json.loads(within(semantic,256*1024,PINS["semantic_delta"]))["variants"]["b25"]
        (m,)=tuple(m for m in v["maps"] if m["header_cpu"]=="F8C4")
        (u,)=m["uses"]
        expect(v["rom_sha256"]==PINS["rom"] and v["mask_sha256"]==PINS["mask"] and
          (m["slot_cpu"],m["body_cpu"],m["editable"],m["meaning_status"])==
          ("F994","F8CA",False,"CONTEXTUAL_RAW_USE") and m["units"]["physical"]=="UNKNOWN" and
          (u["id"],u["caller_pc"],u["sink_pc"],u["descriptor_cpu"],u["axes"][0]["reg"])==
          ("F8C4@935B/82CA","935B","935E","82CA","C9"),"PINNED_SEMANTIC_USE_SITE")
    return {"f8cb_preflight_raw_reads":hooks,"f8cb_edit_applied":False,"initial_axis_c9_raw":11,
            "initial_q8":11929,"initial_r57":0,"filter_word_before_after":[0,0],
            "semantic_v1_file_checked_this_verification":bool(semantic),
            "semantic_v1_pinned_sha256":PINS["semantic_delta"]}

def terminal(files):
    raw=files["summary.txt"].decode("ascii").strip()
    s=dict(e.split("=",1) for e in raw.split())
    expected=dict(status="complete",steps="201459",model_cycles="2654328",events="1346/1346",
        resets="0",watchdog="0",HSI_lost="0",HSO_overwrite="0",overruns="0",collisions="0",ROM_check="PASS",
        final_4472_raw="8639",final_CD_raw="54",board_frames="32",mask="stock_B25",offline_no_uart_client="1")
    expect(s==expected,"MODEL_TERMINAL_EXACT")
    trace=rows(files["trace.csv"]);last=trace[-1]
    expect((last["step"],last["cycles"],len(trace))==("201459","2654328",167),"TRACE_TERMINAL_SHAPE")
    counters={k:len(rows(files[k])) for k in
              ("adc_conversions.csv","adc_lifecycle.csv","adc_ram_access.csv","adc_result_reads.csv",
               "maps.csv","f8c4_access.csv","f8c4_phases.csv","trace.csv")}
    return {"model_tick":2654328,"requested_model_tick":STOP,"overshoot":2654328-STOP,
            "instruction_steps":201459,"input_tape_events_consumed":1346,"native_csv_row_counts":counters,
            "resets":0,"lost_or_overwritten_or_overrun":0,"stock_rom_check":"PASS"}

def rejections(A,B,rom):
    could=[]
    for case in ("same_raw_other_cell","substitute_A_access_in_B","phantom_second_viewed_cell","forged_restore",
                 "forged_filter_payload","forged_rom_source_raw","bad_phase_cursor"):
        src=A if case=="same_raw_other_cell" else B
        ph,obs,tx=copy.deepcopy(src)
        if case=="same_raw_other_cell":
            obs[103]["cpu_addr"]="f8cb"   # equal original RAW37, different exact cell
        elif case=="substitute_A_access_in_B":
            obs=copy.deepcopy(A[1])
        elif case=="phantom_second_viewed_cell":
            e=next(x for x in obs if x["call_id"]=="3" and x["pc"]=="36bc")
            e["effective_raw"]=str(int(e["stock_raw"])+1)
        elif case=="forged_restore":
            tx[1]["effective_view_differences"]="1"
        elif case=="forged_filter_payload":
            e=next(x for x in obs if x["call_id"]=="3" and x["pc"]=="9378" and x["cpu_addr"]=="4526")
            e["stock_raw"]=e["effective_raw"]=str(int(e["effective_raw"])^1)
        elif case=="forged_rom_source_raw":
            obs[103]["stock_raw"]="38"
        else:
            next(x for x in ph if x["call_id"]=="3" and x["phase"]=="PUBLISH_R54")["tick_before"]="578341"
        try:reconstruct(ph,obs,tx,rom,case!="same_raw_other_cell")
        except (ValueError,KeyError) as e:
            could.append({"case":case,"rejected_for":str(e)})
        else:raise ValueError("MUTATION_WRONGLY_ACCEPTED:"+case)
    return could

def verify(root,rom,mask,external,semantic=None):
    geometry=exact_images(rom,mask)
    proof=prelim_and_semantic(semantic)
    receipt,outs=zipfree_read_capture(root,external)
    ta,tb=terminal(outs["A"]),terminal(outs["B"])
    expect(ta==tb,"TERMINAL_GEOMETRY_OR_COUNTER_PARITY")
    A=read_run(outs["A"]); B=read_run(outs["B"])
    a=reconstruct(*A,rom,False)
    b=reconstruct(*B,rom,True)
    expect(a[1]==b[1] and a[2]==b[2],"PREFIX_CONTROL_DRIFT")
    before_a=[x for x in A[1] if int(x["cycle"])<START];before_b=[x for x in B[1] if int(x["cycle"])<START]
    expect(before_a==before_b and len(before_a)==91,"BYTE_ACCESS_PREFIX_NOT_IDENTICAL")
    expect(A[1][:103]==[{**x,"active_view":"0"} for x in B[1][:103]],"CONSUMER_PREFIX_CHANGED_BEFORE_CELL_READ")
    expect(a[3]["filter_in_raw_u32"]==b[3]["filter_in_raw_u32"]==4178842 and
        (a[3]["q8_8"],b[3]["q8_8"],a[3]["filter_out_raw_u32"],b[3]["filter_out_raw_u32"])==
        (9472,9728,6257908,6313716),"EXACT_ONE_CELL_FILTER_CAUSATION")
    expect(a[3]["filter_gain_raw"]==b[3]["filter_gain_raw"]==218 and
        a[3]["filter_count_raw"]==b[3]["filter_count_raw"]==1,"EXACT_FILTER_CONTROL_OPERANDS")
    expect((a[4]["axis_c9_raw"],b[4]["axis_c9_raw"],a[4]["q8_8"],b[4]["q8_8"],
        a[4]["filter_out_raw_u32"],b[4]["filter_out_raw_u32"])==(3,3,9472,9472,10395112,10450702) and
        a[4]["read_rows"]==b[4]["read_rows"] and int(b[4]["read_rows"][0]["cycle"])>RESTORE,
        "AFTER_RESTORE_SAME_AXIS_WITHOUT_STATE_ROLLBACK")
    # Independent read-domain counterfactual: same B starting accumulator/counter/factor,
    # but hypothetical retention of the private reading. Do not execute a second edited cell.
    b4=b[4]
    hypothetical=b4["filter_in_raw_u32"]
    for _ in range(b4["filter_count_raw"]):
        hypothetical += b4["filter_gain_raw"]*(b[3]["filter_normalized_q8"]-(hypothetical>>16))
    expect(hypothetical!=b4["filter_out_raw_u32"],"RESTORE_NOT_DISCRIMINATED_FROM_PERSISTENCE")
    return {"schema":"motronic405-f8ca-private-one-cell-witness.v1","status":"PASS_OFFLINE_VM_ONLY",
      "model_license":"no actual ECU, firmware patch, hardware or external transport",
      "original_rom_sha256":PINS["rom"],"mask_sha256":PINS["mask"],"worker_sha256":PINS["worker"],
      "trusted_detached_receipt_sha256":external,"scenario_sha256":PINS["scenario"],"input_tape_sha256":PINS["tape"],
      "geometry":geometry,"prior_read_only_candidate":proof,"calls_reconstructed_per_A_and_B":len(a),
      "consumed_cell":"F8CA","rom_byte_offset":OFF,"axis_c9_raw":3,"old_new_restore_raw":[37,38,37],
      "original_guest_rom_bytes_changed":0,"kernel_or_guest_writer_implemented":False,
      "whole_state_rollback":False,"physical_units":"UNKNOWN","catalog_editable":False,"native_permissions":False,
      "private_read_only_view_delta_bytes":[0,1,0],"native_A_B_only_file_differences":sorted(
       k for k,v in outs["A"].items() if v!=outs["B"][k]),
      "pre_change_observed_byte_rows_match":len(before_a),
      "A_target":a[3],"B_target":b[3],"next_same_axis_A":a[4],"next_same_axis_B":b[4],
      "digital_filter_delta":b[3]["filter_out_raw_u32"]-a[3]["filter_out_raw_u32"],
      "next_use_hypothetical_retained_view_filter_raw":hypothetical,
      "restart_equal_capture_members":len(outs["Restock"]),"treatment_repeat_equal_capture_members":len(outs["B_repeat"]),
      "passive_nonobserved_reference_equal_native_members":len(outs.get("PassiveReference",{})),
      "terminal":ta,"semantic_mutations_rejected":rejections(A,B,rom)}

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ("capture","rom","mask"):cli.add_argument("--"+name,type=Path,required=True)
    cli.add_argument("--trusted-receipt-sha",default=ORIGINAL_RECEIPT)
    cli.add_argument("--semantic",type=Path)
    a=cli.parse_args()
    tape=within(BASE/"input_tape.csv",65536,PINS["tape"])
    scenario=within(BASE/"scenario.json",8192,PINS["scenario"])
    expect(tape.count(b"\n")==1346 and json.loads(scenario)["duration_model_cycles"]==STOP,"FIXED_BENCH_INPUT_MISMATCH")
    within(BASE/"f8ca_vm_fixed",CAP,PINS["worker"])
    x=verify(a.capture,within(a.rom,32768,PINS["rom"],32768),within(a.mask,8192,PINS["mask"],8192),
             a.trusted_receipt_sha,a.semantic)
    print(json.dumps(x,ensure_ascii=True,sort_keys=True,indent=2))
if __name__=="__main__": main()
