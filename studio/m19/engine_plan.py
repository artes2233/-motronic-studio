"""Bounded model-input preflight for one pinned B25 worker. Pure data, no I/O."""
from bisect import bisect_right
from collections import Counter
from hashlib import sha256
import json,re

SCHEMA="motronic405-engine-abaplan.v1"
PROFILE="B25_ADC0_ADC2_RPM_BOUNDED_PRELAUNCH_V1"
MEMBER="engine_projection.json"
SERIES="engine_multi"
PHASE="ODD_GLOBAL_GROUP_P23_3_TO_5_5"
FIRST=120_000
GROUPS=36
MODES=(1600,2000,2500)
BASE=(None,222,None,444,555,666,777,888)
CHANNELS=(0,2)
OFFSET=113
LABELS=("A_INITIAL","B_MIDDLE","A_RETURN")
PRIORITY={"ADC":0,"HSI":1,"P23":2}
TAPE_ROWS=4226

def need(ok,msg):
    if not ok:raise ValueError(msg)

def canonical(x):
    return (json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)+"\n").encode("ascii")

def strict(x,keys,msg):need(type(x) is dict and set(x)==set(keys.split()),msg)

def integer(x,l,u,msg):
    need(type(x) is int and l<=x<=u,msg)
    return x

def validate(c):
    strict(c,"schema request_nonce rpm adc0 adc2","ENGINE_PLAN_KEYS")
    need(c["schema"]==SCHEMA,"ENGINE_PLAN_SCHEMA")
    n=c["request_nonce"]
    need(type(n) is str and re.fullmatch("[0-9a-f]{32}",n),"ENGINE_REQUEST_NONCE")
    r=c["rpm"];strict(r,"initial middle middle_group return_group","ENGINE_RPM_KEYS")
    need(all(type(r[k]) is int and r[k] in MODES for k in ("initial","middle")),"ENGINE_RPM_SETTING")
    need(r["initial"]!=r["middle"],"ENGINE_RPM_NOT_DISTINCT")
    b=integer(r["middle_group"],8,10,"ENGINE_RPM_B_GROUP")
    ret=integer(r["return_group"],16,22,"ENGINE_RPM_RETURN_GROUP")
    need(ret-b>=8,"ENGINE_RPM_B_TOO_SHORT")
    g=[]
    for ch in CHANNELS:
        x=c[f"adc{ch}"];strict(x,"initial_raw10 middle_raw10 middle_group return_group","ENGINE_ADC_KEYS")
        integer(x["initial_raw10"],256,511,"ENGINE_ADC_A_RANGE")
        integer(x["middle_raw10"],512,767,"ENGINE_ADC_B_RANGE")
        g.append(integer(x["middle_group"],b+1,ret-2,"ENGINE_ADC_B_GROUP"))
        g.append(integer(x["return_group"],ret+1,33,"ENGINE_ADC_RETURN_GROUP"))
    need(len(set(g))==4,"ENGINE_ADC_GROUP_COLLISION")
    return c

def shape(c):
    validate(c);r=c["rpm"];q=(r["initial"],r["middle"],r["initial"])
    h=tuple(4_000_000//x for x in q)
    g=(0,r["middle_group"],r["return_group"],GROUPS);t=[FIRST]
    for i in range(3):t.append(t[-1]+(g[i+1]-g[i])*120*h[i])
    need(7_000_000<=t[-1]<12_000_000 and all(x%4==0 for x in h),"ENGINE_PHASE_INTEGRALITY")
    return q,h,g,t

def prefix(c):
    vals=[c[f"adc{i}"]["initial_raw10"] if i in CHANNELS else BASE[i] for i in range(len(BASE))]
    return [(0,"BOARD",0,32),(0,"P23",0,1),*((0,"ADC",i,v) for i,v in enumerate(vals))]

def generate(c):
    _,h,g,t=shape(c);step={}
    for ch in CHANNELS:
        a=c[f"adc{ch}"]
        step[a["middle_group"]]=(ch,a["middle_raw10"])
        step[a["return_group"]]=(ch,a["initial_raw10"])
    out=prefix(c);at=FIRST
    for k in range(GROUPS):
        half=h[0 if k<g[1] else 1 if k<g[2] else 2]
        if k in step:
            ch,v=step[k];out.append((at+OFFSET,"ADC",ch,v))
        e=[(at+pos*half,"HSI",1,pos&1) for pos in range(1,117)]
        if k&1:e.extend(((at+3*half,"P23",0,0),(at+11*half//2,"P23",0,1)))
        out.extend(sorted(e,key=lambda r:(r[0],PRIORITY[r[1]],r[2])))
        at+=120*half
    need(at==t[-1] and len(out)==TAPE_ROWS,"ENGINE_GENERATED_GROUPS")
    return "".join(";".join(map(str,row))+"\n" for row in out).encode("ascii")

def audit(c,tape):
    """Check all tape rows with closed-form group origin, not emitter accumulator."""
    q,h,starts,t=shape(c)
    need(type(tape) is bytes and len(tape)<256*1024 and tape.endswith(b"\n"),"ENGINE_TAPE_BYTES")
    ordered=tape.decode("ascii").split("\n")[:-1]
    need(len(ordered)==TAPE_ROWS,"ENGINE_TAPE_COUNT")
    group_starts=[t[(s:=bisect_right(starts,k)-1)]+(k-starts[s])*120*h[s] for k in range(GROUPS)]
    edges=[];p23=[];inputs=[];counts=Counter();previous=(-1,-1,-1);p=prefix(c);select={}
    for ch in CHANNELS:
        x=c[f"adc{ch}"]
        select[x["middle_group"]]=(ch,x["middle_raw10"],"B_MIDDLE")
        select[x["return_group"]]=(ch,x["initial_raw10"],"A_RETURN")
    for line,raw in enumerate(ordered,1):
        cells=raw.split(";")
        need(len(cells)==4 and all(re.fullmatch("0|[1-9][0-9]{0,7}",cells[i]) for i in (0,2,3)),"ENGINE_TAPE_ROW")
        ts,kind,cs,vs=cells;ck,ch,v=int(ts),int(cs),int(vs)
        if line<=len(p):
            need(p[line-1]==(ck,kind,ch,v),"ENGINE_TAPE_PINNED_PREFIX")
            if kind=="ADC":inputs.append({"tape_line":line,"requested_tick":0,"channel":ch,"raw10":v,"phase":"A_INITIAL","group":None})
            continue
        need(kind in PRIORITY and FIRST<ck<t[-1] and (ck,PRIORITY[kind],ch)>previous,"ENGINE_TAPE_ORDER_OR_KIND")
        previous=(ck,PRIORITY[kind],ch)
        g=bisect_right(group_starts,ck)-1;idx=bisect_right(starts,g)-1;off=ck-group_starts[g];half=h[idx]
        if kind=="HSI":
            slot,rem=divmod(off,half)
            need(ch==1 and not rem and 1<=slot<=116 and v==(slot&1) and slot==counts[g]+1 and v==((len(edges)+1)&1),
                 "ENGINE_HSI_POSITION_OR_PHASE")
            counts[g]+=1
            edges.append({"ordinal":len(edges)+1,"tape_line":line,"requested_tick":ck,"kind":"HSI1",
                "group":g,"slot":slot,"nominal_position":g*120+slot,"level":v,"phase":LABELS[idx]})
        elif kind=="ADC":
            expected=select.pop(g,None)
            need(expected is not None and off==OFFSET and (ch,v)==expected[:2],"ENGINE_ADC_TAPE_STEP")
            inputs.append({"tape_line":line,"requested_tick":ck,"channel":ch,"raw10":v,"phase":expected[2],"group":g})
        else:
            need(g&1 and ch==0 and (off,v) in ((3*half,0),(11*half//2,1)),"ENGINE_P23_TAPE_POSITION")
            p23.append({"tape_line":line,"requested_tick":ck,"group":g,"level":v,"phase":LABELS[idx]})
    need(not select and len(inputs)==12 and len(edges)==GROUPS*116 and all(counts[g]==116 for g in range(GROUPS)),
         "ENGINE_TAPE_COVERAGE")
    expected=[(g,group_starts[g]+h[bisect_right(starts,g)-1]*twice//2,v)
              for g in range(1,GROUPS,2) for twice,v in ((6,0),(11,1))]
    need([(p["group"],p["requested_tick"],p["level"]) for p in p23]==expected,"ENGINE_P23_PULSE_COUNT")
    boundaries=[]
    for j in (1,2):
        g=starts[j];left,right=edges[g*116-1:g*116+1]
        need(t[j]-left["requested_tick"]==4*h[j-1] and right["requested_tick"]-t[j]==h[j]
             and (left["slot"],right["slot"],left["level"],right["level"])==(116,1,0,1)
             and right["nominal_position"]-left["nominal_position"]==5,"ENGINE_TRANSITION_EDGE_GAP")
        boundaries.append({"group":g,"model_boundary_tick":t[j],"old_half_ticks":h[j-1],"new_half_ticks":h[j],
            "gap_model_ticks":4*h[j-1]+h[j],"last_prior_edge":left,"first_new_edge":right,"phase_parity_continuous":True})
    desc={"profile":PROFILE,"input_tape_sha256":sha256(tape).hexdigest(),"time_basis":"MODEL_CYCLES",
          "rpm_model_values":list(q),"stage_group_starts":list(starts),"stage_model_ticks":t,"half_periods":list(h),
          "phases":list(LABELS),"horizon":t[-1],"tape_rows":len(ordered),"hsi_events":len(edges),
          "p23_events":len(p23)+1,"adc_events":len(inputs),"group_count":GROUPS,
          "phase_schedule":PHASE,"phase_lock":"NOT_QUALIFIED","physical_measurement":False,"transport":"NONE",
          "p23_pulse_rows":p23,"adc_input_rows":inputs,"boundaries":boundaries}
    return desc,edges

def rendered(c):
    cfg=canonical(validate(c));tape=generate(c);v,_=audit(c,tape)
    return cfg,tape,v["horizon"]
