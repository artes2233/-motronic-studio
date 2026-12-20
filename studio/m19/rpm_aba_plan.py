"""Exactly one preplanned B25 nominal RPM A/B/A stimulus; data-only, no worker."""
from bisect import bisect_right
from collections import Counter
from hashlib import sha256
import json

SCHEMA="motronic405-model-rpm-plan.v1"
PROFILE="B25_MODEL_RPM_2000_1600_2000_PREPLANNED_V1"
HORIZON=8_912_345
PHASE="ODD_GLOBAL_GROUP_P23_SLOTS_3_TO_5_5"
FIRST=120_000
LIMITS=(FIRST,2_040_000,4_440_000)
HALF=(2000,2500,2000)
RPM=(2000,1600,2000)
STAGE=("A_INITIAL","B_1600","A_RETURN")
ADC=(400,222,333,444,555,666,777,888)
STARTS=(0,8,16)
PREFIX=[(0,"BOARD",0,32),(0,"P23",0,1),*((0,"ADC",k,v) for k,v in enumerate(ADC))]
P05_SHA="93472358aa79b7d0c9c37b044f01a31e6e97b1652b3f4fa9faebb4bc6b8396c0"

def need(v,why):
    if not v:raise ValueError(why)

def canonical(c):return (json.dumps(c,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)+"\n").encode("ascii")

def config():
    return {"schema":SCHEMA,"profile":PROFILE,"duration_model_cycles":HORIZON,"initial_model_rpm":RPM[0],
            "steps_model_rpm":[{"start_group":8,"model_rpm":RPM[1]},{"start_group":16,"model_rpm":RPM[2]}],
            "phase_policy":PHASE,"first_group_tick":FIRST,"adc_raw10":list(ADC)}

def validate(c):
    need(type(c) is dict and canonical(c)==canonical(config()),"RPM_ABA_EXACT_PREPLANNED_PROFILE")
    return c

def generate(c):
    """Integrate 120 angular positions per group; all levels are external model events."""
    validate(c)
    t=FIRST;g=0;out=list(PREFIX)
    while t<HORIZON:
        h=HALF[bisect_right(STARTS,g)-1]
        for k in range(1,117):
            q=t+h*k
            if q<HORIZON:out.append((q,"HSI",1,k&1))
        if g&1:
            for q,v in ((t+3*h,0),(t+11*h//2,1)):
                if q<HORIZON:out.append((q,"P23",0,v))
        t+=120*h
        g+=1
    out[len(PREFIX):]=sorted(out[len(PREFIX):])
    return "".join(";".join(map(str,r))+"\n" for r in out).encode("ascii")

def groups_closed_form():
    """Independent inverse layout: closed-form changes, not an advancing phase variable."""
    G=[];g=0
    while True:
        j=bisect_right(STARTS,g)-1; start=LIMITS[j]+(g-STARTS[j])*120*HALF[j]
        if start>=HORIZON:return G
        G.append((g,start,HALF[j],j));g+=1

def audit(tape):
    need(type(tape) is bytes and 0<len(tape)<256*1024 and tape.endswith(b"\n") and b"\r" not in tape,
         "RPM_ABA_TAPE_BYTES")
    raw=tape.decode("ascii").splitlines()
    need(20<len(raw)<=6500,"RPM_ABA_TAPE_LIMITS")
    groups=groups_closed_form();gstarts=[r[1] for r in groups]
    seen={g:[] for g,_,_,_ in groups};p23=[];edges=[];pulses=[];prev=0;prior_kind=None
    for i,line in enumerate(raw,1):
        a=line.split(";")
        need(len(a)==4,"RPM_ABA_EVENT_FIELDS")
        ts,kind,chs,vals=a
        need(all(x.isdecimal() and str(int(x))==x and len(x)<=8 for x in (ts,chs,vals)),"RPM_ABA_CANON_NUMBERS")
        t,ch,v=map(int,(ts,chs,vals))
        if i<=len(PREFIX):
            need((t,kind,ch,v)==PREFIX[i-1],"RPM_ABA_PINNED_START_EVENTS")
            continue
        need(t%2==0 and t<HORIZON and kind in ("HSI","P23") and
             (prev<t or (prev==t and kind=="P23" and prior_kind=="HSI" and v==0)),
             "RPM_ABA_EVENT_ORDER_OR_KIND")
        prev=t;prior_kind=kind
        g,start,h,st=groups[bisect_right(gstarts,t)-1];off=t-start
        if kind=="HSI":
            k,rem=divmod(off,h)
            need(ch==1 and not rem and 1<=k<=116 and v==(k&1) and v==((len(edges)+1)&1),
                 "RPM_ABA_HSI_POSITION_OR_POLARITY")
            seen[g].append(k)
            edges.append({"ordinal":len(edges)+1,"tape_line":i,"requested_tick":t,"kind":"HSI1",
                "group":g,"position_in_group":k,"nominal_slot":g*120+k,"level":v,"phase":STAGE[st]})
        else:
            need(ch==0 and g%2==1 and (off,v) in ((3*h,0),(11*h//2,1)),"RPM_ABA_P23_ANGULAR_ALIGNMENT")
            p23.append((t,v))
            pulses.append({"tape_line":i,"requested_tick":t,"group":g,"level":v,
                           "phase":STAGE[st],"twice_nominal_slot":6 if v==0 else 11})
    need(all(seen[g]==[k for k in range(1,117) if start+k*h<HORIZON]
         for g,start,h,_ in groups),"RPM_ABA_MISSING_OR_DUPLICATE_HSI_POSITION")
    expect=[(start+h*v//2,level) for g,start,h,_ in groups if g%2
            for v,level in ((6,0),(11,1)) if start+h*v//2<HORIZON]
    need(p23==expect and len(p23)%2==0,"RPM_ABA_P23_PULSE_COUNT")
    need(all(b[1]-a[1]==120*a[2] for a,b in zip(groups,groups[1:])),"RPM_ABA_LOST_ANGULAR_ORIGIN")
    transitions=[]
    for g,t in zip(STARTS[1:],LIMITS[1:]):
        j=bisect_right(STARTS,g)-1;a=groups[g-1];b=groups[g]
        first=next(x for x in edges if x["group"]==g)
        last=edges[first["ordinal"]-2]
        ra,rb=first["requested_tick"],last["requested_tick"]
        need(b[1]==t and last["group"]==g-1 and (last["position_in_group"],first["position_in_group"])==(116,1)
             and (last["level"],first["level"])==(0,1) and first["nominal_slot"]-last["nominal_slot"]==5
             and t-rb==4*a[2] and ra-t==b[2] and ra-rb==4*a[2]+b[2],
             "RPM_ABA_BOUNDARY_GAP_OR_EDGE")
        transitions.append({"label":STAGE[j-1]+"→"+STAGE[j],"model_boundary_tick":t,"group":g,
              "old_half_position_model_ticks":a[2],"new_half_position_model_ticks":b[2],
              "gap_model_ticks":ra-rb,"last_prior_edge":last,"first_new_edge":first,
              "gap_segments_model_ticks":[4*a[2],b[2]],"phase_parity_continuous":True})
    gaps=Counter(b["requested_tick"]-a["requested_tick"] for a,b in zip(edges,edges[1:]))
    need(set(gaps)=={2000,2500,10000,12500,10500,12000} and gaps[10500]==gaps[12000]==1,
         "RPM_ABA_UNEXPECTED_HSI_INTERVAL")
    return {
      "schema":"motronic405-model-rpm-tape-audit.v1","tape_sha256":sha256(tape).hexdigest(),
      "horizon":HORIZON,"events":len(raw),"hsi1_edges":len(edges),"p23_events":1+len(p23),
      "p23_pulse_count":len(p23)//2,"p23_pulse_width_model_ticks_by_setting":{"2000":5000,"1600":6250},
      "hsi_interval_counts":dict(sorted(gaps.items())),"phase_starts_model_ticks":list(LIMITS),
      "group_count_total":len(groups),"last_group_partial":HORIZON<groups[-1][1]+120*groups[-1][2],
      "model_ticks_per_t1":16,"model_clock_normalization_hz":8_000_000,"measured_clock":False,
      "phase_policy":PHASE,"physical_phase_lock":"NOT_QUALIFIED","transport":"NONE",
      "prior_separate_model_harness":{"archive_sha256":P05_SHA,"members":["generate.py","v2-variable-b25/speed.csv"],
                    "note":"Earlier group-integrated variable input/capture evidence, not a fresh run of this preset."},
      "transition_boundaries":transitions,"p23_tape_rows":pulses,
    }, edges

def rendered(c):
    tape=generate(c)
    audit(tape)   # fail closed before any original stock VM receives the stimulus
    return canonical(c),tape,HORIZON

if __name__=="__main__":
    print(canonical(audit(generate(config()))[0]).decode("ascii"),end="")
