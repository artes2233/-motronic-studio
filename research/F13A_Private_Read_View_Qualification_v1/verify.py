"""Verify the closed qualification with an out-of-band exact launcher receipt, no VM."""
from pathlib import Path
import argparse,json,re,stat
from launch import HERE,M10_ROLES,PINS,ROLES,CAP,expect,entry,m10_archived_A,read,sha,verify_A
from f13a_native import audit_case,rows,dec,hx,APPLY_TICK,RESTORE_TICK
import copy

DETACHED="9b4ed6ad01dc475a2352cf3d32d7d09ff26be27d5b70261aa3893a8bbf219555"
RECIPE="F0FC_F13A_CD33_D2_97_READ_VIEW_V1"
PROFILE="B25_7951_F0FC_F13A_CALL132_READ_VIEW_VM_ONLY"
def dupfree(items):
    out={}
    for k,v in items:
        expect(k not in out,"DUPLICATE_LAUNCH_RECEIPT_KEY")
        out[k]=v
    return out

def capture_files(root,outer):
    expect(re.fullmatch("[0-9a-f]{64}",outer) is not None,"TRUSTED_DETACHED_SHA_REQUIRED")
    rec=json.loads(read(root/"receipt.json",65536,outer),object_pairs_hook=dupfree)
    expect(rec["schema"]=="motronic405-f13a-private-view-qualification-process.v1" and
      rec["scope"]=="EXACT_B25_SENSOR_ONLY_PRIVATE_DATA_READ_VIEW" and rec["recipe"]==RECIPE and
      rec["original_input_pins"]==PINS and rec["requested_model_tick"]==18470019 and rec["input_events"]==6014
      and rec["fresh_A_gate_checked_before_B"] is True and rec["after_final_source_pin_recheck"] is True
      and rec["m10_summary_original_fields_equal_for_A"] is True and
      set(rec["m10_same_native_members_for_fresh_A"])==M10_ROLES-{"summary.txt"} and
      all(rec[k] is False for k in ("physical_ecu","uart_client","guest_writer","permitted_write")),
      "DETACHED_QUALIFICATION_SCOPE_OR_PINS")
    records=rec["runs"]
    expect([r["case"] for r in records]==["A","B"] and [r["mode"] for r in records]==["stock","f13a_fixed_view"]
        and all(len({r[k] for r in records})==2 for k in ("pid_observed","run_id","launcher_nonce")) and
        {p.name for p in root.iterdir()}=={"A","B","A.stdout","B.stdout","receipt.json"} and
        records[0]["mono_end_ns"]<=records[1]["mono_start_ns"],"BOUNDED_DISTINCT_PROCESS_ROLES")
    ans={}
    for r in records:
        case=r["case"];mode=r["mode"]
        expect(r["exit_code"]==0 and r["mono_start_ns"]<r["mono_end_ns"] and r["pid_observed"]>0 and
               re.fullmatch("[0-9a-f]{48}",r["launcher_nonce"]) is not None and
               r["run_id"]=="f13a-"+case.lower()+"-"+r["launcher_nonce"],"RECEIPT_PROCESS_IDENTITY")
        p=root/case
        expect({f.name for f in p.iterdir()}==set(r["members"])==ROLES,"EXACT_NATIVE_MEMBER_SET")
        files={}
        for n in sorted(ROLES):
            loc=p/n
            expect(stat.S_ISREG(loc.lstat().st_mode),"NATIVE_MEMBER_FILE_TYPE")
            b=read(loc,CAP)
            expect(entry(b)==r["members"][n],"TRUSTED_MEMBER_PIN:"+case+"/"+n)
            files[n]=b
        std=read(root/(case+".stdout"),8192)
        expect(entry(std)==r["stdout"] and std==files["summary.txt"],"NATIVE_TERMINAL_PROCESS_BINDING")
        ans[case]=files
    return rec,ans

def exact_pair(A,B,rom,mask,m10):
    expect(len(rom)==32768 and sha(rom)==PINS["rom"] and len(mask)==8192 and sha(mask)==PINS["mask"],
           "EXACT_ORIGINAL_B25_MASK")
    verified=verify_A(A,m10_archived_A(m10))
    a,b=audit_case(A,rom,False),audit_case(B,rom,True)
    x,y=a["target"],b["target"]
    ua,ub=a["later_stock"],b["later_stock"]
    expect((x["q8_8"],y["q8_8"],x["product_raw_u32"],y["product_raw_u32"],
       x["normalized_raw_u32"],y["normalized_raw_u32"],x["native_9B9A_store_raw_u16"],y["native_9B9A_store_raw_u16"])==
      (32933,33098,1328714818,1335371908,2657429636,2670743816,40549,40752),
      "QUALIFIED_ACTUAL_ARITHMETIC_AND_STORE")
    expect(x["r1e_operand_read"]==y["r1e_operand_read"]==40346 and x["normalization_shift"]==y["normalization_shift"]==1
      and x["native_9B9F_raw"]==y["native_9B9F_raw"]==241 and
      x["subsequent_pair_overwrite_raw_u32"]==y["subsequent_pair_overwrite_raw_u32"]==1144678,
      "CONTROL_OPERANDS_AND_NATIVE_PAIR_REDEFINITION")
    for n in ("axis_publications.csv","adc_applied.csv","next_call_steps.csv"):
        expect(A[n]==B[n],"UNEXPECTED_OUT_OF_SCOPE_NATIVE_DELTA:"+n)
    ca,cb=rows(A["natural_calls.csv"]),rows(B["natural_calls.csv"])
    expect([int(r["call_id"]) for r,t in zip(ca,cb) if r!=t]==[132],"ONLY_SELECTED_NATURAL_PRODUCT_DIFFERS")
    ea,eb=rows(A["native_access.csv"]),rows(B["native_access.csv"])
    ia,ib=rows(A["native_steps.csv"]),rows(B["native_steps.csv"])
    for rr,tt in ((ea,eb),(ia,ib)):
        expect(len(rr)==len(tt),"PAIRED_NATIVE_RECORD_LENGTH")
    def subset(q,t,numeric):
        return [{k:r[k] for k in numeric} for r in q if int(r[t])<APPLY_TICK]
    expect(subset(ea,"tick",ea[0])==subset(eb,"tick",eb[0]) and
           subset(ia,"tick_before",ia[0])==subset(ib,"tick_before",ib[0]),"EXACT_PRE_APPLY_NATIVE_PREFIX")
    meta=("seq","tick","step","call_id","kind","pc","requested_addr","cpu_addr")
    expect(all(tuple(r[k] for k in meta)==tuple(t[k] for k in meta) for r,t in zip(ea,eb)),
           "PAIRED_INSTRUCTION_AND_ACCESS_CURSORS")
    na,nb=rows(A["next_call_access.csv"]),rows(B["next_call_access.csv"])
    changes=[]
    expect(len(na)==len(nb)==923,"LATER_STOCK_ACCESS_COUNT")
    for u,v in zip(na,nb):
        if u==v:continue
        fields={k for k in u if u[k]!=v[k]}
        expect(fields=={"old_raw"} and u["kind"]=="W" and u["pc"]=="9b9a" and u["cpu_addr"] in ("44d4","44d5"),
               "NEXT_STOCK_ONLY_PREVIOUS_NATIVE_STORE_HISTORY")
        changes.append({"stock_A_row":u,"treated_B_row":v})
    expect([int(z["stock_A_row"]["seq"]) for z in changes]==[767,768] and
      (ua["axis_d2"],ub["axis_d2"],ua["q8_8"],ub["q8_8"],ua["product_raw_u32"],ub["product_raw_u32"],
       ua["before_native_9B9A_store_raw_u16"],ub["before_native_9B9A_store_raw_u16"],
       ua["native_9B9A_store_raw_u16"],ub["native_9B9A_store_raw_u16"])==
      (12,12,32768,32768,1240825856,1240825856,40549,40752,37867,37867) and ua["cell_reads"]==ub["cell_reads"],
      "NEXT_STOCK_PATH_OVERWRITES_DIFFERENT_PRIOR_VALUES")
    return {"profile":PROFILE,"recipe_id":RECIPE,"map_id":"F0FC","map_descriptor":"8228",
          "selected":{"cpu_addr_hex":"F13A","row_index":2,"column_index":6,"stock_raw":129,
                       "new_effective_raw":130,"axis_cd":33,"axis_d2":97,"d3_not_used":10,
                       "normal_interpolation_weight":"9/14","zero_row":"CD43; F146/F147 observed, zero contribution"},
          "target_A":x,"target_B":y,"later_stock_A":ua,"later_stock_B":ub,
          "apply_restore":b["view_events"],"effective_reads":b["view_reads"],"terminal_A":a["terminal"],"terminal_B":b["terminal"],
          "same_M10_native_member_count_for_A":len(verified),"same_M10_summary_original_fields_for_A":True,
          "paired_pre_apply_access_rows":sum(int(r["tick"])<APPLY_TICK for r in ea),
          "matched_next_steps":350,"next_access_rows":923,"changed_prev_value_only":changes,
          "target_q8_delta":165,"target_product_delta":6657090,"target_44D4_delta":203,
          "later_same_cell_reread_observed":False,"later_stock_different_axis_publication":True,
          "whole_state_rollback":False,"original_rom_mask_unchanged":True,"permits_general_writer":False,
          "physical_units":"UNKNOWN","catalog_editable":False,"external_transport":False}

def negatives(A,B,rom):
    out={}
    for name,label in (
      ("actual_B_without_second_witness","B"),("neighbor_same_raw_as_cell","B"),("next_path_fake_same_cell","B"),
      ("forged_view_restore_time","B"),("duplicate_read_with_same_logical_byte","B"),("old_A_reused_as_B","A"),
      ("zero_weight_row_fabricated_delta","B"),("wrong_sink_same_numeric_value","B")):
        src=copy.deepcopy(A if label=="A" else B)
        if name=="actual_B_without_second_witness":
            src["view_reads.csv"]=b"".join(src["view_reads.csv"].splitlines(keepends=True)[:-1])
        elif name=="neighbor_same_raw_as_cell":
            src["native_access.csv"]=src["native_access.csv"].replace(b"3703;f13a;f13a;130;130",b"3703;f146;f146;130;130",1)
        elif name=="next_path_fake_same_cell":
            src["next_call_access.csv"]=src["next_call_access.csv"].replace(b"36f0;f140;f140;129;129",b"36f0;f13a;f13a;129;129",1)
        elif name=="forged_view_restore_time":
            src["view_events.csv"]=src["view_events.csv"].replace(b";18313792;",b";18314280;",1)
        elif name=="duplicate_read_with_same_logical_byte":
            src["view_reads.csv"]=src["view_reads.csv"]+src["view_reads.csv"].splitlines(keepends=True)[2]
        elif name=="zero_weight_row_fabricated_delta":
            src["native_access.csv"]=src["native_access.csv"].replace(b"3703;f146;f146;129;129",b"3703;f146;f146;130;130",1)
        elif name=="wrong_sink_same_numeric_value":
            src["native_access.csv"]=src["native_access.csv"].replace(b"W;9b9a;44d4;44d4;181;48",b"W;9b9a;44d6;44d6;181;48",1)
        if label=="B":expect(src!=B,"NEGATIVE_FIXTURE_UNCHANGED:"+name)
        try:audit_case(src,rom,True)
        except ValueError as exc:out[name]=str(exc)
        else:raise ValueError("FALSE_F13A_EVIDENCE_ACCEPTED:"+name)
    return out

def result(p):
    rom=read(p.rom,32768,PINS["rom"],32768);mask=read(p.mask,8192,PINS["mask"],8192)
    read(HERE/"input_tape.csv",98573,PINS["tape"],98573)
    read(HERE/"f13a_observer",CAP,PINS["worker"])
    rec,files=capture_files(p.capture,p.trusted)
    e=exact_pair(files["A"],files["B"],rom,mask,p.m10)
    return {"schema":"motronic405-f13a-private-read-view-evidence.v1","status":"PASS_FIXED_MODEL_ONLY_ONE_CELL",
      "this_verification_runs_vm":False,"captured_fresh_model_runs":2,"new_model_runs_on_reopen":0,
      "profile":PROFILE,"recipe_id":RECIPE,"detached_receipt_sha256":p.trusted,"source_pins":PINS,
      "launch_identities":[{k:r[k] for k in ("case","mode","run_id","launcher_nonce","pid_observed")} for r in rec["runs"]],
      "permission_to_write":False,"actual_ecu":False,"whole_state_rollback":False,
      "evidence":e,"mutations_rejected":negatives(files["A"],files["B"],rom)}
def parser():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("rom","mask","m10","capture"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--trusted-receipt-sha",dest="trusted",default=DETACHED)
    return p
if __name__=="__main__":
    print(json.dumps(result(parser().parse_args()),indent=2,sort_keys=True,ensure_ascii=True))
