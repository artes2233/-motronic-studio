"""Offline preflight for all allowed RPM pairs and strict no-transport tape."""
import argparse,copy,hashlib,json
from pathlib import Path
import engine_plan as P

def candidate():
    return {"schema":P.SCHEMA,"request_nonce":"0123456789abcdef"*2,
            "rpm":{"initial":2000,"middle":2500,"middle_group":9,"return_group":18},
            "adc0":{"initial_raw10":421,"middle_raw10":687,"middle_group":11,"return_group":27},
            "adc2":{"initial_raw10":337,"middle_raw10":629,"middle_group":13,"return_group":30}}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--emit-request",type=Path)
    p.add_argument("--emit-tape",type=Path);o=p.parse_args();base=candidate()
    c,t,end=P.rendered(base);stats,_=P.audit(base,t)
    assert end==8328000 and stats['hsi_events']==4176 and stats['p23_events']==37 and stats['adc_events']==12
    assert stats['input_tape_sha256']=="99adfe082fa8c76d7d944a0bf57caae63e10edf4eee37869e8d8bd9a30e09ad8"
    assert [r['gap_model_ticks'] for r in stats['boundaries']]==[9600,8400]
    assert [(x['requested_tick'],x['tape_line']) for x in stats['adc_input_rows'][8:]]==[(2664113,1297),(3048113,1532),(6168113,3171),(6888113,3524)]
    x=copy.deepcopy(base);x["request_nonce"]="f"*32;n,t2,_=P.rendered(x);assert n!=c and t2==t
    accepted=0
    for a in P.MODES:
        for b in P.MODES:
            if a==b:continue
            for mid in range(8,11):
                for ret in range(mid+8,23):
                    x=copy.deepcopy(base)
                    x["rpm"]={"initial":a,"middle":b,"middle_group":mid,"return_group":ret}
                    x["adc0"].update(middle_group=mid+1,return_group=ret+1)
                    x["adc2"].update(middle_group=mid+2,return_group=ret+2)
                    cfg,tape,hi=P.rendered(x)
                    assert len(tape.splitlines())==4226 and 7000000<=hi<12000000
                    accepted+=1
    failures=0
    def denied(label,fn):
        nonlocal failures
        try:fn()
        except ValueError as e:
            assert label in str(e),(label,e);failures+=1;return
        raise AssertionError("Accepted "+label)
    for path,v,label in (
        (("request_nonce",),"z"*32,"NONCE"),(("path",),"/tmp/fake","PLAN_KEYS"),(("phase",),True,"PLAN_KEYS"),
        (("adc7",),{},"PLAN_KEYS"),(("rpm","initial"),2000.0,"RPM_SETTING"),(("rpm","middle"),False,"RPM_SETTING"),
        (("rpm","initial"),2200,"RPM_SETTING"),(("rpm","initial"),2500,"RPM_NOT_DISTINCT"),
        (("rpm","middle_group"),11,"RPM_B_GROUP"),(("rpm","return_group"),16,"RPM_B_TOO_SHORT"),
        (("adc0","initial_raw10"),512,"ADC_A_RANGE"),(("adc0","middle_raw10"),500,"ADC_B_RANGE"),
        (("adc2","initial_raw10"),False,"ADC_A_RANGE"),(("adc2","middle_group"),9,"ADC_B_GROUP"),
        (("adc2","return_group"),18,"ADC_RETURN_GROUP"),(("adc2","return_group"),27,"ADC_GROUP_COLLISION"),
        (("adc2","expected_hardware_channel"),3,"ADC_KEYS")):
        x=copy.deepcopy(base)
        if len(path)==1:x[path[0]]=v
        else:x[path[0]][path[1]]=v
        denied(label,lambda:P.rendered(x))
    lines=t.splitlines()
    item=lines.index(b"2664113;ADC;0;687")
    def change(i,other):return b"\n".join(lines[:i]+[other]+lines[i+1:])+b"\n"
    for raw,label in (
      (change(item,b"2664113;ADC;1;687"),"ADC_TAPE_STEP"),(change(item,b"2664114;ADC;0;687"),"ADC_TAPE_STEP"),
      (change(item,b"2664113;BUS;1;687"),"TAPE_ORDER_OR_KIND"),(change(0,b"0;RAM;0;8"),"PINNED_PREFIX"),
      (change(2,b"0;ADC;0;0421"),"TAPE_ROW"),(change(10,b"122000;HSI;1;0"),"HSI_POSITION_OR_PHASE"),
      (b"\n".join(lines[:-1])+b"\n","TAPE_COUNT")):
        denied(label,lambda:P.audit(base,raw))
    if o.emit_request:o.emit_request.write_bytes(c)
    if o.emit_tape:o.emit_tape.write_bytes(t)
    print(json.dumps({"status":"PASS","valid_preflight_combinations":accepted,"denied":failures,"native_worker_runs":0,
       "tape_sha256":hashlib.sha256(t).hexdigest(),"rows":stats['tape_rows'],"ticks":end},sort_keys=True))

if __name__=="__main__":main()

