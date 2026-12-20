#!/usr/bin/env python3
"""M18 independent model-RPM schedule/quiet-fence preflight. Pure arithmetic and fixtures; never runs a VM."""
import argparse,json,hashlib,re
from bisect import bisect_right
from collections import Counter
from pathlib import Path

FIRST=120_000
H=5_401_019
H0=2000
HSI=1
P23=0
BASE=(433,222,349,444,555,666,777,888)
HALF={1600:2500,2000:2000,2500:1600}
CHANGE=(7,13)
FIRST_PAUSE=1_553_003
DIVISOR_T1_CYCLE=16
LONG_DIVIDEND=40_000_000
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
OLD_MODEL_CORE="250272f0a31635f54887f01fc603cd69d5834e2417ac9e29ae9c46e6b820d1ea"
HSH=lambda b:hashlib.sha256(b).hexdigest()
class Rejected(ValueError):pass
def require(x,label):
    if not x:raise Rejected(label)
def exact_int(x,min0=0,max0=2**53-1):
    return type(x) is int and min0<=x<=max0

def width(rpm):
    require(exact_int(rpm) and rpm in HALF,"UNQUALIFIED_MODEL_SPEED")
    q,r=divmod(4_000_000,rpm)
    require(r==0 and q==HALF[rpm] and q%2==0,"EXACT_MODEL_HALF_SLOT")
    return q
def speed_for(g,b):
    return b if CHANGE[0]<=g<CHANGE[1] else 2000
def origin(g,b):
    beg=min(g,CHANGE[0]);mid=max(0,min(g,CHANGE[1])-CHANGE[0]);end=max(0,g-CHANGE[1])
    return FIRST+120*(beg*width(2000)+mid*width(b)+end*width(2000))
def grid(b):
    require(type(b) is int and b in (1600,2500),"ONE_ALTERNATE_1600_OR_2500")
    g=0;out=[]
    while origin(g,b)<H:
        t=origin(g,b);h=width(speed_for(g,b))
        out.append({"group":g,"origin_model_cycle":t,"half":h,"model_rpm":speed_for(g,b),
             "complete_before_horizon":t+120*h<=H,"group_first_hsi":t+h,"group_last_hsi_if_complete":t+116*h,
             "inherited_phase_parity":g&1})
        g+=1
    return out

def synth_tape(groups,b0=BASE):
    prefix=[(0,"BOARD",0,32),(0,"P23",0,1),*((0,"ADC",i,v) for i,v in enumerate(b0))]
    tail=[]
    for g in groups:
        i,t,h=(g[k] for k in ("group","origin_model_cycle","half"))
        tail.extend((t+k*h,"HSI",HSI,k&1) for k in range(1,117) if t+k*h<H)
        if i&1:
            for k,v in ((6,0),(11,1)):
                r=t+k*h//2
                if r<H:tail.append((r,"P23",P23,v))
    return prefix+sorted(tail,key=lambda x:(x[0],x[1],x[2],x[3]))
def wire(rows):
    return "".join(";".join(map(str,r))+"\n" for r in rows).encode("ascii")

def audit_tape(tape,groups):
    starts=[x["origin_model_cycle"] for x in groups]
    require(len(tape)>10 and tape[:10]==synth_tape([]),"EXACT_STARTUP_INPUT_WITH_NO_TREATMENT")
    out=[];p=[];actualh={g["group"]:[] for g in groups};actualp={g["group"]:[] for g in groups}
    last=None
    for l,(t,k,c,v) in enumerate(tape[10:],11):
        require(all(exact_int(x) for x in (t,c,v)) and 0<t<H and t%2==0 and (last is None or (
            last[0]<t or (last[0]==t and last[1]=="HSI" and k=="P23" and v==0))),"EXACT_EVEN_TICKS_AND_HSI_BEFORE_P23")
        last=(t,k,c,v)
        gi=bisect_right(starts,t)-1
        require(gi>=0,"NO_SENSOR_EDGE_BEFORE_INITIAL_ORIGIN")
        g=groups[gi];dt=t-g["origin_model_cycle"];h=g["half"]
        if k=="HSI":
            w,r=divmod(dt,h)
            require(c==HSI and 1<=w<=116 and r==0 and v==(w&1) and v==((len(out)+1)&1),
                 "TRUE_HSI1_GLOBAL_POLARITY_POSITION_AND_MISSING_GAP")
            x={"line":l,"edge_ordinal":len(out)+1,"group":gi,"nominal_position":gi*120+w,
               "within_group_k":w,"t":t,"pin":c,"level":v};out.append(x);actualh[gi].append(x)
        elif k=="P23":
            require(c==P23 and gi&1 and (dt,v) in ((3*h,0),(11*h//2,1)) and v==(len(p)&1),
                "EXACT_P23_ANGULAR_PULSE_GLOBAL_PARITY_AND_LEVEL")
            x={"line":l,"group":gi,"twice_nominal_slot":2*dt//h,"t":t,"level":v}
            p.append(x);actualp[gi].append(x)
        else:raise Rejected("NO_ARBITRARY_TIMED_INPUTS_OR_CUSTOM_PINS")
    for g in groups:
        i,t,h=(g[k] for k in ("group","origin_model_cycle","half"))
        require([x["within_group_k"] for x in actualh[i]]==[k for k in range(1,117) if t+k*h<H],
              "ALL_REACHED_HSI_POSITIONS_NO_MISSING_OR_DUPLICATE_EDGE")
        require([(e["t"],e["level"]) for e in actualp[i]]==([(t+k*h//2,v) for k,v in ((6,0),(11,1)) if t+k*h//2<H] if i&1 else []),
              "COMPLETE_EXPECTED_SEPARATE_P23_PIN_PAIR")
    return out,p,actualh,actualp

def pos_summary(b):
    groups=grid(b)
    tape=synth_tape(groups);ed,ph,hs,ps=audit_tape(tape,groups)
    base=synth_tape([{"group":g,"origin_model_cycle":FIRST+g*120*H0,"half":H0} for g in range(24) if FIRST+g*120*H0<H])
    before=[x for x in tape if x[0]<groups[CHANGE[0]]["origin_model_cycle"]]
    require(before==[x for x in base if x[0]<groups[CHANGE[0]]["origin_model_cycle"]],
         "A PREFIX AND ITS COMMITTED NEXT GROUP MUST REMAIN STOCK")
    d={"baseline_reconstructed_sha256":HSH(wire(base)),"baseline_sensor_rows":len(base),"b_model_setting":b,"join":[],
       "source_counts":dict(Counter(x[1] for x in tape)),"horizon":H,"sampled_proof":"NOT_ACTUAL_NATIVE_EVIDENCE",
       "expected_final_tape_rows":len(tape),"expected_final_tape_sha256":HSH(wire(tape)),
       "first_pause_requested_model_cycle":FIRST_PAUSE,
       "first_irrevocable_group_before_stage":6,"return_irrevocable_group_before_stage":12,
       "effective_groups":list(CHANGE),"nominal_final_group":groups[-1],
       "last_external_p23_level":ph[-1]["level"],"warm_model_time":True}
    for g in CHANGE:
        prev=hs[g-1][-1];new=hs[g][0];z=groups[g]["origin_model_cycle"]
        h0=groups[g-1]["half"];h1=groups[g]["half"]
        require((prev["within_group_k"],new["within_group_k"],prev["level"],new["level"],
                  new["nominal_position"]-prev["nominal_position"],new["t"]-prev["t"])==(116,1,0,1,5,4*h0+h1) and
                 z-prev["t"]==4*h0 and new["t"]-z==h1,"MIXED_ORIGIN_GAP_SEGMENTS_FROM_ACTUAL_SCHEDULE")
        # What the immutable scheduler is permitted to commit; no guest capture conclusion.
        q={"commit_bookkeeping_at_previous_k116":prev["t"],"effective_first_group_origin":z,"new_first_edge":new,
           "old_last_edge":prev,"gap_model_ticks":new["t"]-prev["t"],"hsi_dead_window_before_group_origin":4*h0,
           "p23_same_global_parity_event_rows":ps[g],"new_input_ordinal_delta":1,"nominal_delta":5}
        # Candidate mixed 40-position sectors given different unknown actual E05B firing alignments.
        # A live witness or exact tracked E052 operand determines which one happened.
        mixed=[]
        ix=new["edge_ordinal"]-1
        lookup={e["nominal_position"]:e for e in ed}
        for later in ed[ix:ix+44]:
            earlier=lookup.get(later["nominal_position"]-40)
            if earlier is None or earlier["group"]>=g or later["group"]<g:continue
            dt=later["t"]//16-earlier["t"]//16
            require(0<dt<65536,"WELL_BOUNDED_MIXED_PERIOD")
            mixed.append((later["edge_ordinal"],dt,LONG_DIVIDEND//dt))
        require(len(mixed)>=30,"ALLOWED_MIXED_SECTORS_ARE_MULTIPLE_NOT_ONE_GUESSED_VALUE")
        q["mixed_possible_RAW_range_without_native_operand"]= [min(x[2] for x in mixed),max(x[2] for x in mixed)]
        q["valid_mixed_endpoints_in_possible_alignment"]=len(mixed)
        q["earliest_example_mixed_endpoint_not_native"]={"end_HSI_ordinal":mixed[0][0],"t1_denominator":mixed[0][1],"raw":mixed[0][2]}
        d["join"].append(q)
    g11=groups[11]
    d["return_pause_requested_model_cycle"]=g11["origin_model_cycle"]+117*g11["half"]+1
    require(d["last_external_p23_level"]==1,"TERMINAL_CLOSES_P23_PULSE_IN_THIS_BOUNDED_SCENARIO")
    d["steady_values_NOT_MEASURED"]={str(rpm):{"nominal_positions":40,"delta_t1":40*width(rpm)//16,
         "expected_word4472_raw":LONG_DIVIDEND//(40*width(rpm)//16)} for rpm in (2000,b)}
    return tape,groups,d

def quiet(snapshot):
    # Model semantics for the audit, not a proposal to write/clear flags.
    require(snapshot["fifo_count"]==0,"HSI_FIFO_HAS_NONRETIRED_CAPTURE")
    require(snapshot["hold_valid"] is False,"HSI_HOLD_STILL_VALID")
    require(snapshot["extra_hsi"] is False and snapshot["extra_tags"]==0,"HSI_HAS_DEFERRED_EDGE_OR_TAG")
    require(snapshot["hsi_irq_mask_observed"]==0 and snapshot["hsi_threshold_flags"]==0,
            "HSI_IRQ_OR_PENDING_THRESHOLD_STILL_LATCHED")
    require(exact_int(snapshot["hsi_due_raw"]) and snapshot["p23_level"]==1 and snapshot["hsi1_level"]==0,
            "NOT_QUIET_STOCK_EDGE_PHASE")
    require(snapshot["same_clock_adc_pair_pending"] is False,"NO_OVERLAPPING_OTHER_ACTIVE_SENSOR_TRANSACTION")
def transition_fence(f,gs,expected):
    # Fence is at nominal group origin before *any* new HSI1/P23 input can apply.
    k=expected
    old=gs[k-1];new=gs[k]
    require(f["group"]==k and f["group_origin"]==new["origin_model_cycle"] and
       f["model_clock"]==new["origin_model_cycle"] and 
       f["new_first_hsi"]==new["group_first_hsi"] and f["actual_new_edges_delivered"]==0,
       "EFFECTIVE_TRANSITION_NOT_SAFE_EXACT_GROUP_ORIGIN")
    require(f["old_last_applied_position"]==old["group"]*120+116 and
       f["old_last_apply_tick"]==old["group_last_hsi_if_complete"] and f["old_committed_unapplied_edges"]==0,
       "CANNOT_DROP_OR_RERENDER_PREVIOUSLY_COMMITTED_PENDING_EDGES")
    quiet(f)
    return True

def authorize(req,held,groups,phase):
    legal=("job_id","run_id","launcher_nonce","revision","pause_nonce","expected_old_model_rpm","new_model_rpm")
    require(type(req) is dict and set(req)==set(legal),"NO_TARGET_TIME_GROUP_ADDRESS_OR_CALLER_TAPE")
    ident=("job_id","run_id","launcher_nonce","revision","pause_nonce")
    require(all(req[k]==held[k] for k in ident) and type(req["revision"]) is int and
            re.fullmatch("[0-9a-f]{32}",req["pause_nonce"]) is not None,"WRONG_JOB_BIRTH_OR_STALE_REVISION")
    require(held["from_verified_same_process_birth"] is True and held["run_status"]=="PAUSED" and
       held["model_steps"]>0 and held["pending_rpm_intent"] is False,"NOT_HELD_OR_ALREADY_PENDING")
    a,stage=(5,7) if phase==0 else (11,13)
    prior=groups[a];edge=prior["group_last_hsi_if_complete"]
    require(held["current_group"]==a and edge<held["model_clock"]<groups[a+1]["origin_model_cycle"] and
         held["stage_current_schedule_frontier"]==a+1 and held["requested_effective_group_by_worker"]==stage,
         "MID_GROUP_OR_ALREADY_COMMITTED_GROUP_CANNOT_RETIME")
    require(type(req["expected_old_model_rpm"]) is type(req["new_model_rpm"]) is int and
         req["expected_old_model_rpm"]==prior["model_rpm"] and
         req["new_model_rpm"]==groups[stage]["model_rpm"] and req["expected_old_model_rpm"]!=req["new_model_rpm"],
         "MUST_COMPARE_CURRENT_ALLOWED_MODEL_SETTING_BEFORE_QUEUE")
    # This action models only immutable application-level intent, never a guest HSI register action.
    return {"intent_only":True,"first_group_not_already_committed":stage,"model_boundary":groups[stage]["origin_model_cycle"]}

def fixture(b):
    tape,g,summary=pos_summary(b)
    changes={}
    def fail(name,label,run):
        try:run()
        except Rejected as e:require(str(e)==label,"UNRELATED_REFUSAL "+name);changes[name]=str(e)
        else:raise ValueError("incorrect accept "+name)
    prefix={"job_id":"fixture-1","run_id":"fixture-2","launcher_nonce":"f"*48,"revision":4,"pause_nonce":"a"*32}
    h={**prefix,"run_status":"PAUSED","model_clock":FIRST_PAUSE+1,"model_steps":5000,
       "current_group":5,"stage_current_schedule_frontier":6,"from_verified_same_process_birth":True,
       "pending_rpm_intent":False,"requested_effective_group_by_worker":7}
    req={**prefix,"expected_old_model_rpm":2000,"new_model_rpm":b}
    yes=authorize(req,h,g,0)
    h2={**h,"model_clock":summary["return_pause_requested_model_cycle"]+1,"current_group":11,
        "stage_current_schedule_frontier":12,"requested_effective_group_by_worker":13}
    rr={**prefix,"expected_old_model_rpm":b,"new_model_rpm":2000}
    final=authorize(rr,h2,g,1)
    fail("mid group command","MID_GROUP_OR_ALREADY_COMMITTED_GROUP_CANNOT_RETIME",
         lambda:authorize(req,{**h,"model_clock":g[5]["group_first_hsi"]},g,0))
    fail("overwrite committed next group","MID_GROUP_OR_ALREADY_COMMITTED_GROUP_CANNOT_RETIME",
         lambda:authorize(req,{**h,"requested_effective_group_by_worker":6},g,0))
    fail("other job even though chosen model RPM same","WRONG_JOB_BIRTH_OR_STALE_REVISION",
         lambda:authorize({**req,"run_id":"other"},h,g,0))
    fail("same PID, different kernel start or reset epoch","NOT_HELD_OR_ALREADY_PENDING",
         lambda:authorize(req,{**h,"from_verified_same_process_birth":False},g,0))
    fail("old paused revision","WRONG_JOB_BIRTH_OR_STALE_REVISION",lambda:authorize({**req,"revision":3},h,g,0))
    fail("cannot smuggle future full timeline","NO_TARGET_TIME_GROUP_ADDRESS_OR_CALLER_TAPE",
         lambda:authorize({**req,"target_tick":1800000},h,g,0))
    fail("old model setting compare protects stale slider","MUST_COMPARE_CURRENT_ALLOWED_MODEL_SETTING_BEFORE_QUEUE",
         lambda:authorize({**req,"expected_old_model_rpm":2500},h,g,0))
    fail("cannot relabel second queue as applied","NOT_HELD_OR_ALREADY_PENDING",
         lambda:authorize(req,{**h,"pending_rpm_intent":True},g,0))
    k=7;old,new=g[k-1:k+1]
    f={"group":k,"group_origin":new["origin_model_cycle"],"model_clock":new["origin_model_cycle"],
       "new_first_hsi":new["group_first_hsi"],"actual_new_edges_delivered":0,
       "old_last_applied_position":old["group"]*120+116,"old_last_apply_tick":old["group_last_hsi_if_complete"],
       "old_committed_unapplied_edges":0,"fifo_count":0,"hold_valid":False,"extra_hsi":False,"extra_tags":0,
       "hsi_irq_mask_observed":0,"hsi_threshold_flags":0,"hsi_due_raw":new["origin_model_cycle"]+16,
       "p23_level":1,"hsi1_level":0,"same_clock_adc_pair_pending":False}
    require(transition_fence(f,g,k),"EXPECTED_EMPTY_FIFO_ALL_LATCHES_OBSERVED")
    for name,key,v,label in [
     ("one captured-but-not-consumed HSI edge","fifo_count",1,"HSI_FIFO_HAS_NONRETIRED_CAPTURE"),
     ("queue empty but true HSI hold still valid","hold_valid",True,"HSI_HOLD_STILL_VALID"),
     ("latent deferred hardware input","extra_hsi",True,"HSI_HAS_DEFERRED_EDGE_OR_TAG"),
     ("latent deferred tag with misleading raw queue size","extra_tags",4,"HSI_HAS_DEFERRED_EDGE_OR_TAG"),
     ("lost pending IRQ cause hidden by presentation","hsi_irq_mask_observed",4,"HSI_IRQ_OR_PENDING_THRESHOLD_STILL_LATCHED"),
     ("pinned P23 pulse low during attempted transition","p23_level",0,"NOT_QUIET_STOCK_EDGE_PHASE"),
     ("already committed old HSI first edge remains pending","old_committed_unapplied_edges",1,
      "CANNOT_DROP_OR_RERENDER_PREVIOUSLY_COMMITTED_PENDING_EDGES"),
     ("leaving model origin without guarded fence","model_clock",new["origin_model_cycle"]+2,
      "EFFECTIVE_TRANSITION_NOT_SAFE_EXACT_GROUP_ORIGIN"),
     ("edge already delivered before supposedly applying new cadence","actual_new_edges_delivered",1,
      "EFFECTIVE_TRANSITION_NOT_SAFE_EXACT_GROUP_ORIGIN"),
     ("other virtual input queued at same boundary","same_clock_adc_pair_pending",True,"NO_OVERLAPPING_OTHER_ACTIVE_SENSOR_TRANSACTION")]:
        fail(name,label,lambda:transition_fence({**f,key:v},g,k))
    x=list(tape);i=next(i for i in range(11,len(x)) if x[i][1]=="P23" and x[i]==(x[i-1][0],"P23",0,0))
    x[i-1],x[i]=x[i],x[i-1]
    fail("reverse equal-tick HSI/P23 order","EXACT_EVEN_TICKS_AND_HSI_BEFORE_P23",lambda:audit_tape(x,g))
    x=[row for i,row in enumerate(tape) if i!=10]
    fail("drop first scheduled HSI edge","TRUE_HSI1_GLOBAL_POLARITY_POSITION_AND_MISSING_GAP",lambda:audit_tape(x,g))
    summary.update({"hypothetical_first_intent":yes,"hypothetical_return_intent":final,
        "never_count_as_fresh_VM":True,"independent_negative_vectors":changes,
        "stale_due_timer_without_an_edge_is_not_an_edge":True})
    return summary

def source_evidence(rom,core):
    r=rom.read_bytes();s=core.read_bytes()
    require(HSH(r)==ROM and len(r)==32768 and HSH(s)==OLD_MODEL_CORE,"SOURCE_REFERENCE_NOT_THE_ACCEPTED_ORIGINAL_MODEL")
    def code(a,z):return r[a-32768:a-32768+z]
    need={0xe03c:bytes.fromhex("a1005a40a1620242"),0xe052:bytes.fromhex("8c3c40"),0xe05b:bytes.fromhex("c301724440")}
    require(all(code(a,len(b))==b for a,b in need.items()),"ORIGINAL_E052_DIVU_AND_E05B_PUBLICATION")
    tokens=[b"captures.empty()",b"if(inject)inject(*this,context);",b"if(!hsi_valid&&!captures.empty()&&cycles>=hsi_due)hsi_service();",
          b"hsi_valid=false;hsi_due=cycles+16;return t;",b"auto t=hsi_hold.time;",b"bool extra_hsi=",b"pending_irq|=4",b"pending1|=64",b"pending1|=4"]
    require(all(t in s for t in tokens),"EXACT_HSI_MODEL_PENDING_GATE_SOURCE")
    return {"ROM_SHA256":ROM,"accepted_prior_passive_model_core_SHA256":OLD_MODEL_CORE,
        "stock_instructions":{"E03C_R40_R42_immediates":"40000000 unsigned composite 02625A00",
           "E052":"DIVU direct R3C into aligned R40:R42; R40 quotient, R42 remainder",
           "E05B":"stores R40 to RAM word 4472"},
        "effective_fence_pending_facts":"software application before HSI service in half-even scan; capture FIFO/hold/deferred+IRQ are separate from the new schedule; raw due alone can be stale",
        "only_static_proof_for_new_profile":True}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rom",type=Path,required=True);p.add_argument("--core",type=Path,required=True)
    a=p.parse_args();src=source_evidence(a.rom,a.core)
    d=[fixture(1600),fixture(2500)]
    print(json.dumps({"scope":"PREFLIGHT_PURE_FIXTURES_STATIC_MODEL_ONLY_NO_NEW_EXECUTION",
        "source":src,"planned_profiles":d,"cases_per_profile":len(d[0]["independent_negative_vectors"]),
        "acceptance_requires_live_verified_same_process_PID_start_exec_pidfd":True,
        "physical_RPM_or_phase_lock":False,"no_socket_or_VM":True},indent=2,sort_keys=True))
if __name__=="__main__":main()

