#!/usr/bin/env python3
"""Independent oracle for the M14 bounded pause/stage/resume contract (virtual only)."""
from collections import Counter
from native_adc_same_run import H, need, tape_rows
import json
PREFIX=120000;HALF=2000;HORIZON=4321019
BASE=(433,222,349,444,555,666,777,888)
PAUSES=(1217031,2731357)
TARGET_TICKS=(1753111,2982129)
def transactions(raw0,raw2):
    need(type(raw0) is type(raw2) is int and 680<=raw0<=751 and raw0!=687 and 560<=raw2<=625,
        "bounded novel model-only ADC RAW pair")
    return (((TARGET_TICKS[0],0,raw0),(TARGET_TICKS[0],2,raw2)),
            ((TARGET_TICKS[1],0,433),(TARGET_TICKS[1],2,349)))

def tape(stages=()):
    """Expected starting tape omits staged values; expected effective tape joins actual two staged transactions."""
    if stages:
        need(type(stages) is tuple and len(stages)==2 and len(stages[0])==len(stages[1])==2 and
             stages==transactions(stages[0][0][2],stages[0][1][2]),"exact two bounded staged-pair transactions")
    virtual=[(0,"BOARD",0,32),(0,"P23",0,1),*((0,"ADC",i,x) for i,x in enumerate(BASE))]
    tail=[]
    idx=0
    while PREFIX+HALF*(120*idx+1)<HORIZON:
        origin=PREFIX+HALF*120*idx
        tail.extend((origin+HALF*k,"HSI",1,k&1) for k in range(1,117) if origin+HALF*k<HORIZON)
        if idx%2:
            tail.extend((t,"P23",0,x) for t,x in ((origin+6000,0),(origin+11000,1)) if t<HORIZON)
        idx+=1
    tx=[]
    for phase,g in enumerate(stages):
        tmax=PAUSES[phase+1] if phase+1<len(PAUSES) else HORIZON
        for t,c,v in g:
            need(PAUSES[phase]<t<tmax and c in (0,2) and 256<=v<=767,"staged input strictly beyond accepted pause, no generic selector")
            tail.append((t,"ADC",c,v));tx.append((t,c,v))
    z=virtual+sorted(tail)
    out="".join(f"{t};{k};{c};{v}\n" for t,k,c,v in z).encode("ascii")
    need(all(sum(1 for t,k,c,v in z if (t,k,c,v)==(w,"ADC",a,b))==1 for w,a,b in tx),"exact one scheduled input application per staged target")
    return out,{"shaft_groups_including_partial":idx,"expected_tape_rows":len(z),"input_kinds":dict(Counter(r[1] for r in z)),
        "planned_horizon":HORIZON,"input_sha256":H(out),"staged_input_lines":[{"source_line":i,"target_tick":t,
         "channel":c,"raw10":v} for i,(t,k,c,v) in enumerate(z,1) if k=="ADC" and t>0]}

def same_pause(d,st,keys):
    """Read-only status/stage acknowledgement does not change clock, executed cursor, journal or state digest."""
    need(all(d[k]==st[k] for k in keys),"paused transaction cannot advance native execution or fabricate a view")

def check_clock(epochs):
    """Normalize exact terminal markers from host protocol; captures at native opcode boundaries only."""
    need(len(epochs)==4 and [r["requested_checkpoint"] for r in epochs]==[0,*PAUSES,HORIZON],
         "start, two chosen bounded pauses and final continuation, not independently restarted blocks")
    for x in epochs:
        need(type(x["cycle"]) is type(x["step"]) is type(x["last_native_seq"]) is int and
             0<=x["cycle"]-x["requested_checkpoint"]<=1024 and 0<=x["last_native_seq"] and 0<=x["step"],
             "one model instruction boundary with limited overshoot")
    for a,b in zip(epochs,epochs[1:]):
        need(all(a[k]<b[k] for k in ("cycle","step","last_native_seq")),"monotonic original operation and observer cursor")
    return True

def adc_pair(result,raw0,raw2):
    e=result["per_channel_proven_epochs"]
    for ch,raw,high in (("0",[433,raw0,433],[108,raw0>>2,108]),("2",[349,raw2,349],[87,raw2>>2,87])):
        need([s["input"]["value"] for s in e[ch]]==raw and
             [s["proof"]["observed_consumer"]["value"] for s in e[ch]]==high,
             "the original stock firmware consumed the future staged ADC on its own actual register route")
    return True

def main():
    b,r=tape();example=transactions(701,601);f,p=tape(example)
    need(len(f.splitlines())-len(b.splitlines())==4 and tuple((x["target_tick"],x["channel"],x["raw10"])
         for x in p["staged_input_lines"])==example[0]+example[1],
         "preflight proves the immutable startup tape does not silently include active stimuli")
    print(json.dumps({"initial":r,"synthetic_example_effective":p,"model_only":True,
        "projection_stale_after_revision_mismatches":True,"native_runtime_proven":False},indent=2,sort_keys=True))
if __name__=="__main__":main()
