"""Read-only M18 failed-fence causal localization. Parses two previously sealed archives, never runs a VM."""
import argparse
from collections import Counter, deque
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

M18="e53640c3d28f8d9b67c2934b9bb9d90f0bd226fe033e20094c17fad68ad79459"
M15_OUTER="bfb0558f244c094f47da8044b51724929b9351ac42c4cf6d7603024a35170621"
M15="ddc2aef259c81752ecbb6dbca3162b3f010ea904dfd947113b8e3d5e34000167"
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
INTEL="3abe3a49e7cb3dad94cd16d068c569403a49e5e896bb90dd214a484eaf8e9c57"
CORE_OLD="250272f0a31635f54887f01fc603cd69d5834e2417ac9e29ae9c46e6b820d1ea"
CORE_M18="12fb48a784fe8bc03ec80e83850e9ec392da55cb3e01e0a5642f693320e79adf"
WORKER_M18="4f65aa47dd763d14123f71adbaa208c773cafb5ba127b907738ee1d78f5c71a0"
ROOT="actual/failure_raw/"
ORIGIN=1800000

def sha(b):return sha256(b).hexdigest()

def need(ok,name):
    if not ok:raise ValueError(name)

def bounded(p,maxn):
    with p.open("rb") as f:b=f.read(maxn+1)
    need(len(b)<=maxn,"SOURCE_OVERSIZE")
    return b

def import_exact(failed,reference):
    b=bounded(failed,69036)
    need(sha(b)==M18,"M18_EXTERNAL_SHA")
    t=bounded(reference,177524)
    if sha(t)==M15_OUTER:
        with zipfile.ZipFile(io.BytesIO(t)) as z:t=z.read("capture.zip")
    need(sha(t)==M15,"M15_EXTERNAL_SHA")
    scopes=[]
    for raw,names in [(b,[ROOT+n for n in (
        "native_sensor.csv","sensor_applied.csv","safe_fences.csv","native_opcodes.csv","group_commits.csv",
        "summary.txt","worker.stderr")]+["worker_build_receipt.json"]),
        (t,["observed/speed.csv","observed/trace.csv","observed/live_inputs.csv","effective_tape.csv",
            "fixed_profile.json","manifest.json"])]:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            need(z.testzip() is None,"CRC")
            scopes.append({n:z.read(n) for n in names})
    return scopes

def csvrows(data):
    reader=csv.DictReader(io.StringIO(data.decode("ascii")),delimiter=";")
    return [{**r,"line":reader.line_num} for r in reader]

def ints(r,*names):
    return tuple(int(r[n]) for n in names)

def pure_compare(f,ref):
    op=csvrows(f[ROOT+"native_opcodes.csv"]); io_rows=csvrows(f[ROOT+"sensor_applied.csv"])
    sensor=csvrows(f[ROOT+"native_sensor.csv"]); commits=csvrows(f[ROOT+"group_commits.csv"])
    fences=csvrows(f[ROOT+"safe_fences.csv"])
    build=json.loads(f["worker_build_receipt.json"])
    need(build["sha256"]["core58.inc"]==CORE_M18 and build["preimages"]["core58.inc"]==CORE_OLD and
         build["sha256"]["paused_rpm_worker"]==WORKER_M18,"BUILD_PINS")
    need(f[ROOT+"summary.txt"]==b"" and f[ROOT+"worker.stderr"]==b"RPM_FENCE_NATIVE_PENDING_OR_PIN\n","FAILED_NOT_SEALED")
    need(len(fences)==1 and len(commits)==8,"FIXED_FENCE_SCOPE")
    fence=fences[0]
    need(ints(fence,"group","origin","observed","old_rpm","new_rpm","last_ordinal","first_ordinal","last_tick","first_tick","quiet")
         ==(7,ORIGIN,ORIGIN,2000,2500,818,819,1792000,1801600,0),"NO_B_BOUNDARY")
    need(ints(commits[7],"origin","half_period","model_rpm","commit_cycle","queued_revision","first_ordinal")
         ==(ORIGIN,1600,2500,1792000,2,819),"PLANNED_NOT_APPLIED")
    need(len(io_rows)==818 and all(int(r["ordinal"])==i and int(r["due"])==int(r["actual"])<ORIGIN
         for i,r in enumerate(io_rows,1)),"COMMITTED_INPUT_NO_LOSS_OR_EARLY_B")
    need(Counter(r["kind"] for r in io_rows)=={"HSI1":812,"P23":6},"APPLIED_ROLE_COUNTS")
    io_by_id={int(x["ordinal"]):x for x in io_rows}
    need(ints(io_rows[-1],"ordinal","group","twice_position","level","actual","t1","t2_post")==(
        818,6,232,0,1792000,46464,812),"LAST_DELIVERY")

    # Independently reconstruct ordered hardware-model ownership, not only counts.
    # 'R' is emitted in the existing HSI operand read *before* it clears hold.
    q=deque(); hold=None; q_rows={}; h_rows={}; r_rows={}
    last=0
    for i,r in enumerate(sensor,1):
        seq,cycle,raw,tags,token,src=ints(r,"seq","cycle","raw","tags","token","source_ordinal")
        kind=r["kind"]
        need(seq==i and last<=cycle<ORIGIN,"PASSIVE_SENSOR_SEQUENCE")
        last=cycle
        item=(token,src,raw,tags)
        if kind=="Q":
            need(token==len(q_rows)+1 and src in io_by_id,"CAPTURE_SOURCE")
            origin=io_by_id[src]
            need(origin["kind"]=="HSI1" and ints(origin,"actual","level","t1")==(cycle,0,raw)
                 and raw==(cycle//16)&65535 and tags==4 and int(r["inflight"])==src,"CAPTURE_PIN_VALUE")
            q.append(item);q_rows[token]=r
        elif kind=="H":
            need(hold is None and q and q.popleft()==item and cycle>=int(r["due"]),"PROMOTE_OLDEST")
            need(token not in h_rows,"REPEATED_PROMOTION")
            hold=item;h_rows[token]=r
        elif kind=="R":
            need(hold==item and token not in r_rows and ints(r,"aux","wsr")== (4,0),
                 "GUEST_POP_MUST_CONSUME_OLDEST")
        else:
            need(kind in ("I","P","Z") and token==0 and (kind!="Z" or hold is None),"LOSS_MERGE_OR_EXTRA_UNKNOWN")
        need(ints(r,"depth","hold","extra")== (len(q),int(hold is not None),0),"MODEL_FIFO_CONTROL_STATE")
        if kind=="R":r_rows[token]=r;hold=None
    need(Counter(r["kind"] for r in sensor)=={"Q":406,"H":405,"R":404,"I":78,"P":16,"Z":2},
         "NATIVE_KIND_COUNTS")
    need(hold==(405,816,46214,4) and list(q)==[(406,818,46464,4)],"FAILED_CAPTURE_IDENTITY")
    need(ints(fence,"fifo_depth","hold_valid","hold_tags","extra","pending_irq","pending1","hsi_due","hsi1","p23","t1","t2")
         ==(1,1,4,0,2,68,1788016,0,1,46964,812) and fence["ppc"]=="dae1","FAILED_FENCE_DETAILS")
    need(ints(q_rows[405],"seq","cycle")== (1309,1788000) and ints(h_rows[405],"seq","cycle")== (1310,1788016)
         and ints(q_rows[406],"seq","cycle")== (1311,1792000) and 405 not in r_rows and 406 not in r_rows,"NO_POP_405_406")

    # Previous natural A→A group boundaries in the SAME persisted prefix.
    by_input={int(r["source_ordinal"]):t for t,r in q_rows.items()}
    by_pop={int(r["pop_seq"]):r for r in op if int(r["pop_seq"])}
    repetitive=[]
    for group in range(1,6):
        g_origin=int(commits[group+1]["origin"])
        tails=[r for r in io_rows if ints(r,"group","twice_position") in ((group,228),(group,232)) and r["kind"]=="HSI1"]
        mapped=[]
        for v,addr in zip(tails,("2c","2e"),strict=True):
            tid=by_input[int(v["ordinal"])]
            a,h,r=q_rows[tid],h_rows[tid],r_rows[tid]
            native=by_pop[int(r["seq"])]
            need(v["level"]=="0" and int(a["cycle"])<g_origin<int(r["cycle"]) and
                 r["ppc"]==native["pc"]=="dfcf" and native["next_pc"]=="dfd2" and
                 native["ring_addr_hex"]==addr and ints(native,"ring_token","ring_raw")== (tid,int(a["raw"])) and
                 native["cycle"]==r["cycle"],"NATIVE_RING_TYPED_CONSUMER")
            mapped.append({"token":tid,"source_ordinal":v["ordinal"],"tag_hex":"04","raw_T1":int(a["raw"]),
                           "capture_seq":int(a["seq"]),"promote_seq":int(h["seq"]),"read_seq":int(r["seq"]),
                           "capture_tick":int(a["cycle"]),"read_tick":int(r["cycle"]),
                           "guest_pc":r["ppc"],"ring_hex":addr,"opcode_seq":int(native["seq"])})
        need(mapped[0]["read_seq"]<mapped[1]["read_seq"],"FIFO_CARRY_ORDER")
        after=[r for r in io_rows if r["kind"]=="HSI1" and g_origin<=int(r["actual"])<mapped[0]["read_tick"]]
        need(len(after)==4 and int(after[0]["actual"])==g_origin+2000,"NORMAL_R_DID_NOT_REQUIRE_QUIET_ORIGIN")
        repetitive.append({"old_group":group,"next_group":group+1,"origin":g_origin,
                           "real_HSI_edges_already_applied_in_next_group_before_first_old_pop":len(after),
                           "first_next_same_A_HSI_tick":int(after[0]["actual"]),"tokens":mapped})

    site={int(r["seq"]):r for r in op}
    need((site[253]["pc"],site[255]["pc"],site[260]["pc"],site[261]["pc"])==("dfe1","dff2","e052","e05b")
         and ints(site[253],"ring_token","ring_raw","r28_post")== (292,17464,17464)
         and ints(site[255],"r2a_post")== (17464,)
         and ints(site[260],"r3c_pre","r40_pre","r42_pre","r40_post")== (5000,23040,610,8000)
         and ints(site[261],"w4472_post")== (8000,),"PREVIOUS_PHASE_RING_VS_SELECTED_DIVISOR")

    # Independent stock VM continuation: match true old applied stream to its fixed input tape, and actual E05B outputs.
    mf=json.loads(ref["manifest.json"]); cfg=json.loads(ref["fixed_profile.json"])
    need(mf["rom_sha256"]==ROM and mf["mask_sha256"]==MASK and not mf["rpm_live_change"] and
         cfg["adc_raw10"]==[433,222,349,444,555,666,777,888] and cfg["rpm_nominal"]==2000 and cfg["phase_enabled"],
         "M15_FIXED_CONTROL")
    need(min(int(r["actual_tick"]) for r in csvrows(ref["observed/live_inputs.csv"]) if r["event"]=="APPLIED")==1917204,
         "M15_ANALOG_CONTROL_WINDOW")
    tape=[l.split(";") for l in ref["effective_tape.csv"].decode("ascii").splitlines()]
    inp=[(t,"HSI1" if k=="HSI" else k,v) for t,k,h,v in tape if 0<int(t)<ORIGIN and k in ("HSI","P23")]
    need(inp==[(q["actual"],q["kind"],q["level"]) for q in io_rows],"CONTROL_INPUT_PREFIX")
    speed=csvrows(ref["observed/speed.csv"])
    actual=[(r["cycle"],r["pc"],r["w4472_post"],r["t1"],r["t2"]) for r in op if r["pc"]=="e05b"]
    archived=[(r["cycle"],r["pc"],r["word4472_raw"],r["timer1"],r["timer2"]) for r in speed
              if r["pc"]=="e05b" and int(r["cycle"])<ORIGIN]
    need(len(actual)==17 and actual==archived,"CONTROL_E05B_PREFIX")
    future=next(r for r in speed if int(r["cycle"])>=ORIGIN)
    cont=next(r for r in csvrows(ref["observed/trace.csv"]) if int(r["cycles"])>=ORIGIN)
    next_A=next(t for t,k,_,v in tape if int(t)>ORIGIN and k=="HSI")
    need(next_A=="1802000" and future["line"]==21 and ints(future,"cycle","word4472_raw","timer2")== (1809232,8000,816)
         and future["pc"]=="e05b" and cont["line"]==115 and cont["pc_hex"]=="dfe6" and cont["cycles"]=="1808932",
         "CONTROL_NATURAL_A_CONTINUATION")
    return {
        "schema":"motronic405-m18-failed-hsi-tail-localization.v1",
        "classification":"OBSERVED_UNCONSUMED_NATIVE_A_CAPTURE_NOT_SAFE_B_TRANSITION",
        "m18_failed_checkpoint_sha256":M18,"m15_stock_control_capture_sha256":M15,
        "rom_sha256":ROM,"mask_sha256":MASK,"new_VM_runs":0,"physical_sessions":0,"authorizes_B":False,
        "model_capture_counts":{"accepted_FIFO_Q":len(q_rows),"accepted_promotions_H":len(h_rows),
                                "guest_successful_reads_R":len(r_rows),"terminal_hold":1,"terminal_fifo":1},
        "failed_boundary":fence,
        "holding": {"observed_record":h_rows[405],"source_applied":io_by_id[816],"source_enqueue":q_rows[405],
                    "guest_consumed_in_prefix":False},
        "queued": {"observed_record":q_rows[406],"source_applied":io_by_id[818],"promoted_in_prefix":False},
        "prior_A_to_A_boundaries":repetitive,
        "g4_to_g5_direct_selected_divisor": {"old_tokens_written_to_ring":[289,290],
             "later_direct_selected_token":292,"dfe1_R28":17464,"dff2_R2A":17464,
             "E052_divisor":5000,"E05B_4472_raw":8000},
        "independent_M15_A_control":{"input_prefix_rows":len(inp),"matched_full_E05B_rows":len(archived),
             "matched_E05B_fields":["cycle","pc","word4472_raw","timer1","timer2"],
             "first_actual_ADC_change":1917204,"next_A_HSI_tick":int(next_A),
             "subsequent_E05B":future,"subsequent_trace":{"line":cont["line"],"pc":cont["pc_hex"],"cycle":int(cont["cycles"])},
             "control_tape_sha256":sha(ref["effective_tape.csv"]),"control_speed_sha256":sha(ref["observed/speed.csv"]),
             "does_not_identify_M18_token_pop":True},
        "fault_localization":{"hsi_due_is_promote_eligibility_not_consume":True,
             "pending_irq_02_is_ADC_source_not_HSI_IRQ_04":True,"pending1_44_is_model_FIFO_threshold_history_not_occupancy":True,
             "ADC_stimulus_before_B_untouched":True,"actual_target_B_and_subsequent_guest_dependency":"UNOBSERVED"},
    }

def static_check(rom,mask,intel=None):
    b=bounded(rom,32768);k=bounded(mask,8192)
    need(sha(b)==ROM and sha(k)==MASK,"STOCK_STATIC_PINS")
    wanted={0xD905:"a0045c",0xDD9A:"c27504",0xDFCF:"c27504",0xDFE1:"a375feff28",0xDFF2:"a0322a",
            0xE052:"8c3c40",0xE05B:"c301724440",0xDAE1:"3b02fd"}
    for pc,h in wanted.items():
        x=bytes.fromhex(h);p=pc-0x8000
        need(b[p:p+len(x)]==x,"ORIGINAL_OPCODE")
    need(k[0x2004-0x2000:0x2006-0x2000].hex()=="0880","STATIC_HSI_IRQ2_VECTOR")
    doc=False
    if intel:
        with intel.open("rb") as stream:
            h=sha256()
            for chunk in iter(lambda:stream.read(1<<18),b""):h.update(chunk)
        need(h.hexdigest()==INTEL,"INTEL_270646_PRIMARY_SHA")
        doc=True
    return {"native_opcode_bytes":{f"{i:04x}":h for i,h in wanted.items()},
            "mask_IRQ2_2004_word_hex":"8008",
            "Intel_270646_local_PDF_SHA256":INTEL,"Intel_file_verified_this_invocation":doc,
            "Intel_PDF_pages":[106,113,114,135],"scope":"family documentation, not 405 timing or wiring measurement"}

def adversarial(f,ref):
    refusals={}
    def neg(name,key,a,b,str_reason):
        mutant=f.copy()
        need(mutant[key].count(a)==1,"NEGATIVE_NEEDLE")
        mutant[key]=mutant[key].replace(a,b)
        try:pure_compare(mutant,ref)
        except ValueError as e:
            need(str(e)==str_reason,"NEGATIVE_REASON_"+name+"_"+str(e));refusals[name]=str(e)
        else:raise ValueError("ACCEPTED_INVALID_"+name)
    neg("late_hold_same_tag_wrong_token",ROOT+"native_sensor.csv",
        b"1310;1788016;134853;371f;3722;H;46214;4;0;0;0;1;0;1788016;46215;810;405;816;0;816;591",
        b"1310;1788016;134853;371f;3722;H;46214;4;0;0;0;1;0;1788016;46215;810;406;816;0;816;591","PROMOTE_OLDEST")
    neg("same_capture_value_wrong_input_time",ROOT+"sensor_applied.csv",
        b"816;6;228;HSI1;0;1788000;1788000;",b"816;6;228;HSI1;0;1788000;1788002;","COMMITTED_INPUT_NO_LOSS_OR_EARLY_B")
    neg("earlier_ring_same_RAW_wrong_token",ROOT+"native_opcodes.csv",
        b";955;0;2c;16214;289\n",b";955;0;2c;16214;290\n","NATIVE_RING_TYPED_CONSUMER")
    neg("due_already_elapsed_not_a_pop",ROOT+"safe_fences.csv",
        b";1792000;1801600;1;1;4;0;0;2;68;1788016;",b";1792000;1801600;0;0;4;0;0;2;68;1788016;","FAILED_FENCE_DETAILS")
    return refusals

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("m18","m15","rom","mask"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--intel",type=Path)
    a=p.parse_args()
    f,ref=import_exact(a.m18,a.m15)
    out=pure_compare(f,ref)
    out["static"]=static_check(a.rom,a.mask,a.intel)
    out["adversarial_denials"]=adversarial(f,ref)
    print(json.dumps(out,indent=2,sort_keys=True))
if __name__=="__main__":
    main()
