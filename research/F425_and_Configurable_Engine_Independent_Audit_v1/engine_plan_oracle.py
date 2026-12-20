#!/usr/bin/env python3
"""Closed-form independent plan renderer and original speed/RPM snapshot verification."""
import json,re
from bisect import bisect_right
from collections import Counter
from native_adc_same_run import H,need,number,native_csv,tape_rows
SCHEMA="motronic405-engine-abaplan.v1"
SPEED="observed/speed.csv"
FIELDS=("cycle","pc","word4472_raw","cd_raw","timer1","timer2")
STAGES=("A_INITIAL","B_MIDDLE","A_RETURN")
RATES={1600,2000,2500}
def canonical(x):
    return (json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode("ascii")
def validate(c):
    need(type(c) is dict and set(c)=={"schema","request_nonce","rpm","adc0","adc2"} and c["schema"]==SCHEMA,
         "closed schema and allowed plans only")
    need(type(c["request_nonce"]) is str and re.fullmatch(r"[0-9a-f]{32}",c["request_nonce"]),"exact local request nonce")
    r=c["rpm"];need(type(r) is dict and set(r)=={"initial","middle","middle_group","return_group"} and
                    all(type(i) is int for i in r.values()),"integer modeled rate and groups, not coercion")
    a,b,g,h=(r[k] for k in ("initial","middle","middle_group","return_group"))
    need(a in RATES and b in RATES and a!=b and 8<=g<=10 and 16<=h<=22 and h-g>=8,"bounded allowed rates and timeline")
    ac=[]
    for key in ("adc0","adc2"):
        z=c[key];need(type(z) is dict and set(z)=={"initial_raw10","middle_raw10","middle_group","return_group"} and
            all(type(i) is int for i in z.values()),"only exact RAW10 fields")
        p,q,m,n=(z[k] for k in ("initial_raw10","middle_raw10","middle_group","return_group"))
        need(256<=p<=511 and 512<=q<=767 and g+1<=m<=h-2 and h+1<=n<=33,"allowed ADC voltage model RAW and schedule range")
        ac.extend([m,n])
    need(len(set(ac))==4,"ADC changes must never share group or coincide with phase")
    return a,b,g,h
def rendered(cfg):
    a,b,g,h=validate(cfg);half0=4000000//a;half1=4000000//b
    seq=lambda i:120000+120*(min(i,g)*half0+max(0,min(i,h)-g)*half1+max(0,i-h)*half0)
    horizon=seq(36);borders=[seq(g),seq(h)]
    adc=[cfg["adc0"]["initial_raw10"],222,cfg["adc2"]["initial_raw10"],444,555,666,777,888]
    pre=[(0,"BOARD",0,32),(0,"P23",0,1),*((0,"ADC",i,v) for i,v in enumerate(adc))]
    tail=[];table={}
    for j in range(36):
        u=seq(j);half=half1 if g<=j<h else half0
        for k in range(1,117):
            t=u+k*half;table[t]=j,k;tail.append((t,"HSI",1,k&1))
        if j%2:tail.extend(((u+3*half,"P23",0,0),(u+11*half//2,"P23",0,1)))
    steps=[]
    for c in (0,2):
        x=cfg["adc"+str(c)]
        for stage,j,z in (("B_MIDDLE",x["middle_group"],x["middle_raw10"]),("A_RETURN",x["return_group"],adc[c])):
            t=seq(j)+113;tail.append((t,"ADC",c,z))
            steps.append({"adc":c,"group":j,"stage":stage,"requested_tick":t,"raw10":z})
    timeline=pre+sorted(tail);listeners=Counter();edge=[];phase=[];ties=[];prior=None
    for i,(t,k,c,v) in enumerate(timeline,1):
        listeners[k]+=1;label=STAGES[bisect_right(borders,t)]
        if k=="HSI":
            j,n=table[t];edge.append({"tape_line":i,"ordinal":len(edge)+1,"requested_tick":t,
                 "group":j,"slot":n,"nominal_position":120*j+n,"phase":label,"level":v})
        if k=="P23":
            phase.append({"tape_line":i,"requested_tick":t,"level":v,"phase":label})
            if t in table:
                need(prior==(t,"HSI",1,1) and table[t][1]==3 and v==0,"ties HSI first, P23 fall second")
                ties.append(i)
        if k=="ADC" and t:
            [s]=[x for x in steps if (x["requested_tick"],x["adc"])==(t,c)];s["input_tape_line"]=i
        prior=t,k,c,v
    need(listeners=={"HSI":4176,"P23":37,"ADC":12,"BOARD":1} and len(timeline)==4226 and len(ties)==18 and
         all(x["level"]==x["ordinal"]%2 for x in edge) and
         all(x["requested_tick"] not in table for x in steps),"complete 36 groups with separate timed phases and channel steps")
    bounds=[]
    for j,t in zip((g,h),borders):
        pre=half0 if j==g else half1;post=half1 if j==g else half0
        x=edge[j*116-1];y=edge[j*116]
        delta=y["requested_tick"]-x["requested_tick"]
        need(x["slot"]==116 and y["slot"]==1 and delta==4*pre+post,"exact unwrapped transition gaps")
        bounds.append({"group":j,"boundary_tick":t,"gap_ticks":delta,"previous_edge":x,"next_edge":y})
    s="".join(f"{tick};{k};{c};{v}\n" for tick,k,c,v in timeline).encode("ascii")
    return s,edge,{"horizon":horizon,"complete_groups":36,"tape_rows":4226,"tape_sha256":H(s),
      "model_rpm":[a,b,a],"half_ticks":[half0,half1,half0],"counts":dict(listeners),
      "rpm_boundaries":bounds,"p23_ties_after_HSI":ties,"p23_phase_rows":phase,"adc_steps":steps,
      "phase_lock_measured":False,"model_clock_measured":False}
def qualify_speed(b,tape,plan,hs,terminal):
    need(len(tape_rows(tape,plan["horizon"]))==plan["tape_rows"]==terminal["input_events_consumed"] and
         terminal["requested_horizon"]==plan["horizon"],"same full tape/horizon as native speed evidence")
    ht=[x["requested_tick"] for x in hs];ll=b.decode("ascii").splitlines();s=[];long=[]
    border=[x["boundary_tick"] for x in plan["rpm_boundaries"]]
    raw_expected=[4*x for x in plan["model_rpm"]];sha=H(b)
    for i,r in native_csv(b,FIELDS):
        t=number(r["cycle"]);post=t+16;ix=bisect_right(ht,post)-1;word=number(r["word4472_raw"],0,65535)
        need(ix>=0 and post<=terminal["terminal_tick"] and (not s or t>s[-1]["cycle"]) and
             r["pc"] in ("8b83","de84","e05b"),"qualified stock snapshot domain")
        t1=number(r["timer1"],0,65535);t2=number(r["timer2"],0,65535)
        need((t1,t2)==((post//16)&65535,ix+1),"exact post-instruction T1 and delivered HSI count in T2")
        x={"cycle":t,"post_cycle":post,"word":word,"t1":t1,"t2":t2,"cd":number(r["cd_raw"],0,255),"pc":r["pc"],
           "source_member":SPEED,"source_line":i,"source_sha256":sha,"source_raw_csv":ll[i-1],
           "tape_edge":hs[ix],"source_seq":None}
        s.append(x)
        if r["pc"]=="e05b":long.append(x)
    need(len(long)>8 and len(s)-len(long)==2,"sustained E05B data and two original startup snapshot PCs")
    q={long[0]["source_line"]:{**long[0],"classification":"INITIAL_UNPAIRED","previous_source_line":None}}
    counts=Counter();mixed=[];wrap=0
    for x,y in zip(long,long[1:]):
        lo,hi=(u["tape_edge"] for u in (x,y));a,b=lo["requested_tick"],hi["requested_tick"]
        div=(b//16-a//16)&65535
        need(hi["nominal_position"]-lo["nominal_position"]==40 and
             hi["ordinal"]-lo["ordinal"] in (36,40) and div>0,"measured native alignment of nominal sector, not reported by config")
        cr=[i for i,t in enumerate(border) if a<t<b]
        if cr:
            [k]=cr;kind=("MIXED_A_TO_B","MIXED_B_TO_A")[k]
        else:
            k=bisect_right(border,b);kind=("STEADY_A_INITIAL","STEADY_B_MIDDLE","STEADY_A_RETURN")[k]
            need(y["word"]==raw_expected[k],"actually observed plateau architecture")
        need(y["word"]==40000000//div,"exact original E05B arithmetic from interval-derived T1, not a captured operand")
        wrapped=(b//16&65535)<(a//16&65535);wrap+=int(wrapped)
        note={**y,"classification":kind,"previous_source_line":x["source_line"],"native_period_derived_divisor":div,
          "elapsed_model_ticks":b-a,"from_tape":lo,"to_tape":hi,"actual_hsi_edges":hi["ordinal"]-lo["ordinal"],"t1_wrap":wrapped}
        q[y["source_line"]]=note;counts[kind]+=1
        if cr:mixed.append(note)
    need(len(mixed)==2 and all(counts[k]>=4 for k in ("STEADY_A_INITIAL","STEADY_B_MIDDLE","STEADY_A_RETURN")) and
         counts["MIXED_A_TO_B"]==counts["MIXED_B_TO_A"]==1,"all observed plateaus and both true mixed anchors")
    return {"native_member_sha256":sha,"speed_rows":len(s),"E05B_rows":len(long),"raw_plateaus":raw_expected,
       "actual_interval_epoch_counts":dict(counts),"T1_wraps":wrap,"mixed":mixed,"source_seq_never_claimed":True,
       "timer_divisor_inferred_from_HSI_not_direct_register_probe":True},q
