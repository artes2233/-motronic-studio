#!/usr/bin/env python3
"""Verify the already recorded F13A A/B qualification, not a worker launcher."""
import argparse, io, json, re, zipfile
from datetime import datetime
from pathlib import Path
from collections import Counter
from f13a_oracle import *

RECEIPT="9b4ed6ad01dc475a2352cf3d32d7d09ff26be27d5b70261aa3893a8bbf219555"
WORKER="5f2fdb5d9f4f88c61f2da62f46851bfeff06d6f6abcbdaa6928d81e58d75827a"
DOT49="562c23131ea6e72b30d449ad5f70b9ac1956be9b29dee52c31da5fa7a4c9138b"
LOAD="6283db270e4d1bc3f7d6a470d23e8cfca16489ab9f8783248e656fbf8deaa63f"
RECIPE="F0FC_F13A_CD33_D2_97_READ_VIEW_V1"
PINNED={"dot49_archive":DOT49,"load_archive":LOAD,"m10_archive":M10,"m10_detached_receipt":M10_RECEIPT,
  "mask":MASK,"rom":ROM,"tape":TAPE,"worker":WORKER}
SOURCES={"package/f13a_observer":WORKER,"package/input_tape.csv":TAPE,
  "package/f13a_recipe.inc":"b01da244d11c02aeb1fc0b8836cc1fffb87daccdc99ffc33976fef80b017df32",
  "package/prepare.py":"115cb46f49ed56ba0b97e10cd7e8027d47785f6b62983e225231939112d7f6fb",
  "package/launch.py":"d324f262bc96636e70e5abd08abe0b80d9c807b28c5fec1c85963680de699a6a",
  "build/core58.inc":"d6688640c0e57e266b1487b034842fa5076e850ff98e040f893ee5a477f8dac0",
  "build/board.inc":"43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b",
  "build/f0fc_readonly.cpp":"dc3a049b3ae082c36e8f67913cca6a095832976ac0bf56cfbea989c401c75c0c"}
BASE_KEYS=["adc_applied.csv","axis_publications.csv","native_access.csv","native_steps.csv","natural_calls.csv"]

def desc(b):return {"bytes":len(b),"sha256":H(b)}
def pin(p,h,cap=4*1024*1024):
    with p.open("rb") as f:b=f.read(cap+1)
    need(0<len(b)<=cap and H(b)==h,"external pin mismatch "+p.name)
    return b
def exact_binding(files,index):
    need(set(files)==set(index)==REQUIRED and {n:desc(b) for n,b in files.items()}==index,
         "detached role digest and byte length mismatch")
def verify_history(aa,bb,X,Y):
    A=read_csv(aa["next_call_access.csv"]);B=read_csv(bb["next_call_access.csv"])
    diff=[(x,y) for x,y in zip(A,B) if x!=y]
    need(len(A)==len(B)==923 and aa["next_call_steps.csv"]==bb["next_call_steps.csv"] and len(diff)==2,
      "exact bounded next-call history difference, no whole-state rollback")
    olds=[[],[],[]]
    for i,(x,y) in enumerate(diff):
        need(int(x["seq"])==767+i and x["kind"]=="W" and x["pc"]=="9b9a" and int(x["tick"])==18458828
             and HEX(x,"cpu_addr")==0x44d4+i and {k:v for k,v in x.items() if k!="old_raw"}==
             {k:v for k,v in y.items() if k!="old_raw"},"separate old state at next stock publication")
        for k,v in enumerate((x["old_raw"],y["old_raw"],x["value_raw"])):olds[k].append(int(v))
    oa,ob,n=(int.from_bytes(bytes(d),"little") for d in olds)
    need((oa,ob,n)==(40549,40752,37867) and X["next_call"]==Y["next_call"] and X["next_call"]["ram44d4"]==n
         and X["target"]["ram44d4"]==oa and Y["target"]["ram44d4"]==ob,"history bytes tie exact earlier A/B sink to same new sink")
    return {"old_target_words":[oa,ob],"replacement_word":n,"replacement_tick":18458828,
       "native_access_rows":len(A),"native_equal_step_rows":len(read_csv(aa["next_call_steps.csv"])),
       "differences":[{"A":x,"B":y} for x,y in diff],"entire_guest_state_rollback":False}
def fcontent(p,r,ctx,label):
    nonce=r["launcher_nonce"];delta=r["mono_end_ns"]-r["mono_start_ns"]
    need(r["case"]==label and re.fullmatch(r"[0-9a-f]{48}",nonce) and r["run_id"]=="f13a-"+label.lower()+"-"+nonce and
         r["pid_observed"]>0 and r["exit_code"]==0 and 0<delta<16000000000 and
         datetime.fromisoformat(r["started_utc"])<datetime.fromisoformat(r["finished_utc"]),
         "actual Popen PID, external timestamp, nonce, terminal status")
    need({f.name for f in (p/label).iterdir()}==REQUIRED,"exact native role set")
    files={n:pin(p/label/n,x["sha256"],2*1024*1024) for n,x in r["members"].items()}
    exact_binding(files,r["members"])
    log=pin(p/(label+".stdout"),r["stdout"]["sha256"],8192)
    need(desc(log)==r["stdout"] and log==files["summary.txt"],"externally captured worker completion stdout")
    return files,compare_roles(files,ctx,label=="B")
def verify(a):
    ctx=stock_context(a.rom.read_bytes(),a.mask.read_bytes());q=a.source/"capture"
    r=read_json(pin(q/"receipt.json",RECEIPT,8192))
    need(r["schema"]=="motronic405-f13a-private-view-qualification-process.v1" and r["recipe"]==RECIPE
      and r["scope"]=="EXACT_B25_SENSOR_ONLY_PRIVATE_DATA_READ_VIEW" and r["mode_profiles"]==["stock","f13a_fixed_view"]
      and r["original_input_pins"]==PINNED and r["m10_same_native_members_for_fresh_A"]==BASE_KEYS
      and (r["requested_model_tick"],r["input_events"])==(LIMIT,6014)
      and all(r[k] is False for k in ("physical_ecu","uart_client","guest_writer","permitted_write"))
      and all(r[k] is True for k in ("fresh_A_gate_checked_before_B","after_final_source_pin_recheck",
          "m10_summary_original_fields_equal_for_A")),"exact kept-separate supervisor receipt and scope")
    s={n:pin(a.source/n,h) for n,h in SOURCES.items()}
    code=s["build/core58.inc"].decode();guard=s["package/f13a_recipe.inc"].decode();obs=s["build/f0fc_readonly.cpp"].decode()
    need("read_value=f13a_fixed_data_view&&a==0xf13a?130:raw" in code and
       len(re.findall(r"f13a_fixed_data_view\s*=(?!=)",code))==1 and
       "c.f13a_fixed_data_view=applied=true" in guard and "c.f13a_fixed_data_view=false;restored=true" in guard and
       "images_same(c,rom,mask)" in guard and "fixed read PC/step/clock/ordinal not matched" in guard and
       "original model ROM or mask changed" in obs and 'mode=="stock"||mode=="f13a_fixed_view"' in obs,
       "exact implementation is a guarded substituted return value, not guest ROM mutation")
    tape=s["package/input_tape.csv"]; rr=[x.split(";") for x in tape.decode().splitlines()]
    need(all(a=="1" and raw in ("0","1") for _,kind,a,raw in rr if kind=="HSI"),"HSI1 only")
    kinds=Counter("HSI1" if x[1]=="HSI" else x[1] for x in rr)
    need(kinds=={"BOARD":1,"ADC":10,"P23":51,"HSI1":5952},"exact pure sensor input classes")
    pin(a.load,LOAD)
    with zipfile.ZipFile(io.BytesIO(pin(a.dot49,DOT49))) as z:
        whole=z.read("coord49/scenario.csv")
    need(b"".join(x for x in whole.splitlines(keepends=True) if int(x.split(b";",1)[0])<=LIMIT)==tape,
         "original exact byte tape prefix through horizon")
    with zipfile.ZipFile(io.BytesIO(pin(a.m10,M10))) as z:
        mr=z.read("capture/receipt.json")
        need(H(mr)==M10_RECEIPT and z.read("input_tape.csv")==tape,"original M10 archived receipt and tape")
        old={n:z.read("capture/native/"+n) for n in (*BASE_KEYS,"summary.txt")}
    R=r["runs"]
    need([(x["case"],x["mode"]) for x in R]==[("A","stock"),("B","f13a_fixed_view")],"exact two qualification processes")
    A,B=R
    need(A["mono_end_ns"]<=B["mono_start_ns"] and datetime.fromisoformat(A["finished_utc"])<=datetime.fromisoformat(B["started_utc"])
      and all(A[k]!=B[k] for k in ("run_id","launcher_nonce","pid_observed")) and
      len({A["launcher_nonce"],B["launcher_nonce"],read_json(mr)["launcher_nonce"]})==3,
      "two externally recorded sequential processes, not M10 replay identity")
    aa,X=fcontent(q,A,ctx,"A");bb,Y=fcontent(q,B,ctx,"B")
    os=dict(v.split("=",1) for v in old["summary.txt"].decode().split())
    need(all(aa[k]==old[k] for k in BASE_KEYS) and {k:X["terminal"][k] for k in os}==os
         and all(aa[k]==bb[k] for k in ("adc_applied.csv","axis_publications.csv")),
         "A native matches M10 archive while A/B observations share the exact input prefix")
    for n,t in (("native_access.csv","tick"),("native_steps.csv","tick_before")):
        u,v=([x for x in read_csv(f[n]) if int(x[t])<START] for f in (aa,bb))
        need(u==v and u,"identical watched prefix before treatment")
    hist=verify_history(aa,bb,X,Y)
    bad=[]
    def refuse(name,fn,expected):
        try:fn()
        except ValueError as ex:
            need(expected in str(ex),"wrong rejection "+name);bad.append({"case":name,"denied":str(ex)})
        else:raise ValueError("unexpected pass "+name)
    def mutation(n,needle,wrong):
        need(bb[n].count(needle)==1,"one exact negative input row")
        return {**bb,n:bb[n].replace(needle,wrong,1)}
    one=mutation("native_access.csv",b"570;18313780;1375105;132;R;3710;f13a;f13a;130;130",b"570;18313780;1375105;132;R;3710;f13a;f13a;129;129")
    decoy=mutation("native_access.csv",b"617;18313952;1375119;132;R;3703;f146;f146;129;129",b"617;18313952;1375119;132;R;3703;f146;f146;130;130")
    later=mutation("view_events.csv",b";18313792;1375106;3713;",b";18314800;1375106;3713;")
    history=mutation("next_call_access.csv",b"767;18458828;1385901;133;W;9b9a;44d4;44d4;48;235",
        b"767;18458828;1385901;133;W;9b9a;44d4;44d4;101;235")
    refuse("one missing true operand with good reported result",lambda:compare_roles(one,ctx,True),"outside the two")
    refuse("same PC and stock value but zero-weight F146 substituted",lambda:compare_roles(decoy,ctx,True),"outside the two")
    refuse("restore marker moved after sink",lambda:compare_roles(later,ctx,True),"restoration interval")
    refuse("invent rollback by rewriting previous state on stock write",lambda:verify_history(aa,history,X,Y),"exact bounded next-call history difference")
    refuse("stock A's sealed native inventory presented with B",lambda:exact_binding(bb,A["members"]),"detached role digest")
    self_reported={k:desc(v) for k,v in decoy.items()}
    need(all(desc(decoy[k])==h for k,h in self_reported.items()),"negative self-hash construction")
    refuse("recomputed inner inventory cannot replace detached digest",lambda:exact_binding(decoy,B["members"]),"detached role digest")
    return {"receipt_sha256":RECEIPT,"inputs":PINNED,"worker_source_pins":SOURCES,"tape_input_kinds":dict(kinds),
       "runs":{u["case"]:{k:u[k] for k in ("run_id","launcher_nonce","pid_observed","started_utc","finished_utc","mono_start_ns","mono_end_ns","exit_code")} for u in R},
       "M10_exact_original_roles_equal_to_A":BASE_KEYS,"sealed_native_roles_per_run":len(REQUIRED),
       "results":{"A":X,"B":Y},"observable_history":hist,"arithmetic_discriminants":ctx["cases"],"negative_tests":bad,
       "boundaries":{"qualification_execution_not_UI_evidence":True,"audit_spawned_workers":0,"read_view_cells":1,
          "observed_guarded_read_count":2,"physical":False,"transport":False,"guest_writer":False,"permitted_write":False,
          "A_used_as_archive_control_in_UI":True}}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("source","rom","mask","m10","dot49","load"):p.add_argument("--"+k,type=Path,required=True)
    print(json.dumps(verify(p.parse_args()),indent=2,sort_keys=True))
if __name__=="__main__":main()
