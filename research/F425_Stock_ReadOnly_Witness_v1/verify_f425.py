#!/usr/bin/env python3
"""Reopen the frozen M13 capture; bounded file reads and no guest execution."""
from collections import Counter,defaultdict
from fractions import Fraction
from bisect import bisect_right
from pathlib import Path
import argparse,csv,hashlib,io,json,re,zipfile

ZIP="6b1b1c52b4f4ff4923dece89e518f2ff6631002d2f062b4f8d9e61a211a1f093"
REC="ae38674509fc4cb9c7be452c30581d184afb1bea04d4e8958d95a62be112b34b"
LOST="de09bf62e8eef00968a40cac2e320f20ca5c7f88259dd266d52b3a4fe776c703"
WORKER="b61b3d64ce5902f0fdabd7c69b202fc686ff277ab8974f4ef402938ab2bd2284"
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
TAPE="2b8a3db9e3339c1a85cd49ac5b6057bce3eac80b3a1aa60201700376ca65fc45"
FUEL="91215bb08a072ba1836dfb6ef206d93740f5859b61d9da72d2594f7fa765becc"
STEP="2b1c1ceaaa5eaa44bcde8ae13b481138ce9c2eabaffa8cc39340666efa32885d"
KERNEL="562c23131ea6e72b30d449ad5f70b9ac1956be9b29dee52c31da5fa7a4c9138b"
OLD="b3838331456071a80d2e1c496c17cc955d4e6b6b9883d61f3848451e5cd367ea"
TRACE="bf3e889a25d05bf407ef9e997f251c415e6203e3550ed3830ff95e83fa044136"
TRACE_NAME="v3-step-b25/native_ign.csv"
PROFILE="B25_7951_F425_STOCK_V3_STEP_ONLY"
STOP=7200003
ROLES={"native_steps.csv":3*1024*1024,"native_access.csv":3*1024*1024,"windows.csv":4096,"applied_inputs.csv":512*1024,"summary.txt":2048}
FILES={"f425_observer":524288,"README_RU.md":8192,"SHA256SUMS.txt":8192,"input_tape.csv":73195,
       "source_pins.txt":4096,"prepare.py":8192,"f425_readonly.cpp":20000,"launch.py":16384,
       "receipt.json":8192,"worker.stdout":4096,"recovery_provenance.json":8192,
       **{"native/"+n:c for n,c in ROLES.items()}}
SCOPE={"read_only_stock_model":True,"originals_unchanged":True,"virtual_sensor_input_only":True,
       "physical_ecu":False,"kline_or_uart_client":False,"view_or_mutation":False,"arbitrary_writer":False}
ROM_OPS={0xa2c5:"a152821a",0xa3da:"ef6092",0xa3dd:"af0149001c",0xa3e2:"651e0020",
         0xa3e6:"681c20",0xa386:"c4ad20",0xa389:"a184821a",0xbd3d:"a00c20"}
MASK_OPS={0x3640:"a21b48",0x364f:"41fe1f484c",0x3654:"646e4c",0x3657:"a24c4c",0x36a6:"ae4d50",0x36a9:"b25051",0x36ae:"ae4d52",
          0x36f0:"b24c49",0x36fc:"b34c0149",0x3703:"7a4c49",0x371c:"6c5048",0x371f:"8c5448",
          0x3722:"764c49",0x369c:"6c5848",0x369f:"8c5a48",0x36a2:"645648"}
CASES={
1:{"cd":66,"d2":30,"ad":66,"af":66,"old_lines":(2968,2969,2970,2975),
   "ticks":(5514472,5516520,5516544,5517702),"r20_overwrite":3480,"end_tick":5520766,
   "cells":[(449,0x36f0,0xf482,66),(487,0x36f0,0xf48e,72)]},
2:{"cd":66,"d2":38,"ad":61,"af":61,"old_lines":(3906,3914,3915,3925),
   "ticks":(7122494,7126376,7126400,7128852),"r20_overwrite":4522,"end_tick":7131014,
   "cells":[(2205,0x36fc,0xf483,66),(2210,0x3703,0xf482,66),(2233,0x3722,0xf482,66),
            (2269,0x36fc,0xf48f,72),(2274,0x3703,0xf48e,72),(2297,0x3722,0xf48e,72)]},
}

def need(q,error):
    if not q:raise ValueError(error)
def sha(b):return hashlib.sha256(b).hexdigest()
def item(b):return {"bytes":len(b),"sha256":sha(b)}
def sealed(p,cap,pin):
    with Path(p).open("rb") as f:b=f.read(cap+1)
    need(len(b)<=cap and sha(b)==pin,"EXTERNAL_INPUT_SHA:"+Path(p).name)
    return b
def strict_object(pairs):
    d={}
    for k,v in pairs:
        need(k not in d,"DUPLICATE_JSON_KEY")
        d[k]=v
    return d
def j(b):return json.loads(b,object_pairs_hook=strict_object)
def rd(b):
    r=csv.DictReader(io.StringIO(b.decode("ascii")),delimiter=";")
    need(r.fieldnames and len(r.fieldnames)==len(set(r.fieldnames)),"CSV_NAMES")
    rows=list(r);need(all(None not in e and None not in e.values() for e in rows),"CSV_COLUMNS")
    return rows
def d(z,k):return int(z[k])
def h(z,k):return int(z[k],16)
def raw(z):return d(z,"value_raw")
def rom_byte(rom,a):return rom[a-0x8000]
def word(raw):return sum(x<<(8*n) for n,x in enumerate(raw))
def old_member(path):
    old=sealed(path,6*1024*1024,OLD)
    with zipfile.ZipFile(io.BytesIO(old)) as z:
        need(z.getinfo(TRACE_NAME).file_size==5876751,"ARCHIVE_MEMBER_SIZE")
        trace=z.read(TRACE_NAME)
    need(sha(trace)==TRACE,"ARCHIVE_TRACE_PIN")
    selected=set(x for cfg in CASES.values() for x in cfg["old_lines"])
    with io.StringIO(trace.decode("ascii")) as f:
        reader=csv.DictReader(f,delimiter=";")
        return {i:z for i,z in enumerate(reader,2) if i in selected}
def native_bundle(path,zipsha=ZIP,recsha=REC):
    b=sealed(path,1024*1024,zipsha)
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        infos=z.infolist()
        need(len(infos)==len(FILES) and {i.filename for i in infos}==set(FILES),"EXACT_ZIP_ROLES")
        need(all(0<i.file_size<=FILES[i.filename] and i.compress_type==zipfile.ZIP_DEFLATED for i in infos),
             "ZIP_MEMBER_LIMITS")
        need(z.testzip() is None,"ZIP_CRC")
        c={n:z.read(n) for n in FILES}
    need(sha(c["receipt.json"])==recsha,"EXTERNAL_DETACHED_RECEIPT_SHA")
    inventory={}
    for line in c["SHA256SUMS.txt"].decode("ascii").splitlines():
        info,n=line.split("  ",1);need(n not in inventory,"EXACT_INVENTORY")
        inventory[n]=info
    need(inventory=={k:sha(v) for k,v in c.items() if k!="SHA256SUMS.txt"},"COMPLETE_ROLE_HASHES")
    return c,j(c["receipt.json"])
def trust(c,o,m,b,expected_sha=REC):
    need(sha(c["receipt.json"])==expected_sha and j(c["receipt.json"])==o,"EXTERNAL_DETACHED_RECEIPT_SHA")
    need((o["schema"],o["profile"],o["mode_at_capture"],o["created_by"],o["one_spawn"],o["exit_code"])==
         ("motronic405-f425-stock-read-only-receipt.v1",PROFILE,"FRESH_STOCK_VM_READ_ONLY","SEPARATE_FIXED_HOST_LAUNCHER",True,0)
         and o["scope"]==SCOPE,"EXACT_LAUNCH_SCOPE")
    for key,pat in [("job_id","f425job-[0-9a-f]{32}"),("run_id","f425run-[0-9a-f]{32}"),
                    ("launcher_nonce","[0-9a-f]{48}")]:
        need(re.fullmatch(pat,o[key]),"RUN_ID_SALT:"+key)
    need(o["pid"]>0 and 0<o["finished_at_ns"]-o["started_at_ns"]<30_000_000_000
         and 0<o["elapsed_monotonic_ns"]<30_000_000_000,"RECOVERY_PROCESS_METADATA")
    need((o["historical_archive_sha256"],o["historical_trace_member_sha256"],o["dot49_base_sha256"],
          o["fuel_source_tape_sha256"],o["full_v3_step_tape_sha256"],o["target_tick"])==
         (OLD,TRACE,KERNEL,FUEL,STEP,STOP),"EXACT_PROFILE_INPUT_PARENT")
    need((len(m),sha(m),len(b),sha(b))==(8192,MASK,32768,ROM),"EXACT_B25_ORIGINALS")
    need((sha(c["f425_observer"]),sha(c["input_tape.csv"]))==(WORKER,TAPE),"EXACT_WORKER_OR_TAPE")
    need(o["input_identities"]=={k:item(v) for k,v in {"rom":b,"mask":m,"worker":c["f425_observer"],
          "sensor_tape":c["input_tape.csv"]}.items()} and o["original_images_after"]=={"rom":item(b),"mask":item(m)},
         "LAUNCHER_SOURCE_PROVENANCE")
    for n in ROLES:need(o["capture_members"][n]==item(c["native/"+n]),"DETACHED_CAPTURE_HASH:"+n)
    need(set(o["capture_members"])==set(ROLES) and c["worker.stdout"]==c["native/summary.txt"] and
         o["worker_stdout"]==item(c["worker.stdout"]),"BOUND_NATIVE_STDOUT")
    state={}
    for k,v in [s.split("=",1) for s in c["worker.stdout"].decode("ascii").split()]:
        need(k not in state,"DUPLICATE_TERMINAL_COUNTER");state[k]=v
    term={"status":"complete","steps":"539079","requested_tick":"7200003","terminal_tick":"7200020",
          "final_next_pc":"dae1","final_executed_pc":"dae1","applied":"4613/4613","BOARD":"1",
          "ADC":"9","HSI":"4564","P23":"39","windows":"2","last_window_step":"533957","step_rows":"1136",
          "access_rows":"3322","no_uart_client":"1","uart_output":"0","guest_resets":"0","watchdog":"0",
          "HSI_lost":"0","HSI_late":"0","HSO_overwrite":"0","overruns":"0","collisions":"0",
          "rom_bytes_unchanged":"1","mask_bytes_unchanged":"1"}
    need(state==o["terminal"]==term,"TERMINAL_COUNTERS")
    rec=j(c["recovery_provenance.json"])
    recorded={n:v["sha256"] for n,v in o["capture_members"].items()}
    need(rec["lost_first_receipt_sha256_from_original_tool_measurement_not_retained"]==LOST!=expected_sha and
         rec["current_recovery_receipt_sha256"]==expected_sha and rec["current_recovery_run_id"]==o["run_id"] and
         rec["current_native_role_hashes"]==recorded==rec["lost_first_native_hashes_from_original_tool_measurement"] and
         rec["five_native_role_sha256_matches"]==len(ROLES)==5 and rec["does_not_claim_first_run_reopened"] is True,
         "SEPARATE_RECOVERY_AND_LOST_ATTESTATIONS")
    return state
def applied(c):
    tape=[x.split(";") for x in c["input_tape.csv"].decode("ascii").splitlines()]
    app=rd(c["native/applied_inputs.csv"])
    need(len(tape)==len(app)==4613,"SENSOR_TAPE_COUNT")
    prev=-1
    for i,(observed,expected) in enumerate(zip(app,tape),1):
        need(d(observed,"seq")==i and [observed[k] for k in ("requested_tick","kind","index","raw")]==expected,
             "EXACT_SENSOR_INPUT_ROLE_AND_VALUE")
        t=d(observed,"applied_tick")
        need(t>=prev and 0<=t-int(expected[0])<=192 and t<STOP,"INPUT_APPLIED_TICK_TRACK")
        prev=t
    need(Counter(x["kind"] for x in app)=={"BOARD":1,"ADC":9,"HSI":4564,"P23":39},"SENSOR_ROLES_ONLY")
    switch=[x for x in app if x["kind"]=="ADC" and x["index"]=="0"]
    need([x["raw"] for x in switch]==["111","300"] and switch[1]["requested_tick"]=="5200000","EXACT_ADC0_SWITCH")
    return {"tape_rows":len(tape),"applied_rows":len(app),"adc0_rows":switch}
def structure(c,b,m):
    ar=rd(c["native/native_access.csv"]);steps=rd(c["native/native_steps.csv"])
    ws=rd(c["native/windows.csv"])
    need((len(ar),len(steps),len(ws))==(3322,1136,2),"OBSERVED_STREAM_COUNTS")
    by_case=defaultdict(list);by_step={};prev=None
    names=[k[:-7] for k in steps[0] if k.endswith("_before") and k!="tick_before"]
    for i,s in enumerate(steps,1):
        n=d(s,"step");lo=d(s,"tick_before");fetch=d(s,"tick_fetch");hi=d(s,"tick_after")
        case=d(s,"case_id")
        need(n not in by_step and d(s,"seq")==i and case in (1,2) and 0<=lo<=fetch<hi<STOP,"EXACT_STEP_CONTINUITY")
        if prev and prev["case_id"]==s["case_id"]:
            need(n==d(prev,"step")+1 and lo==d(prev,"tick_after") and s["requested_pc"]==prev["next_pc"]
                and all(s[k+"_before"]==prev[k+"_after"] for k in names),"TRACE_SNAPSHOT_LINK")
        by_case[case].append(s);by_step[n]=s;prev=s
    groups=defaultdict(list);entry=defaultdict(list);cursor=(-1,-1)
    for i,r in enumerate(ar,1):
        n=d(r,"step");t=d(r,"tick");case=d(r,"case_id");s=by_step.get(n)
        need(s is not None and d(r,"seq")==i and d(s,"case_id")==case and (n,t)>=cursor
             and r["kind"] in ("R","W") and r["phase"] in ("OP","ENTRY")
             and 0<=raw(r)<256 and 0<=d(r,"old_raw")<256,"ACCESS_EXACT_CURSOR")
        now=h(r,"cpu_addr")
        need(0<=now<=0xffff and r["requested_addr"]==r["cpu_addr"],"ADDRESS_ALIAS_IN_SCOPE")
        if r["kind"]=="R":
            need(d(r,"old_raw")==raw(r),"STOCK_READ_VIEW_UNCHANGED")
            if now>=0x8000:need(raw(r)==rom_byte(b,now),"ROM_READ_NOT_PINNED")
            if 0x2000<=now<0x4000:need(raw(r)==m[now-0x2000],"MASK_READ_NOT_PINNED")
        else:need(not (0x2000<=now<0x4000 or now>=0x8000),"NO_ORIGINAL_IMAGE_WRITES")
        if r["phase"]=="OP":
            need(s["exec_pc"]==r["pc"] and d(s,"tick_fetch")<=t<d(s,"tick_after"),"OP_PC_ASSOCIATION")
            groups[n].append(r)
        else:
            need(d(s,"tick_before")<=t<=d(s,"tick_fetch") and d(s,"tick_fetch")!=d(s,"tick_before"),"ENTRY_NOT_OPCODE")
            entry[n].append(r)
        cursor=(n,t)
    for n,s in by_step.items():
        es=entry.get(n,[])
        if s["requested_pc"]==s["exec_pc"]:
            need(not es and s["tick_before"]==s["tick_fetch"],"NO_ENTRY_IN_ORDINARY_STEP")
        else:
            need(len(es)==8 and (prev:=by_step.get(n-1)) and all(x["pc"]==prev["exec_pc"] for x in es),
                 "IRQ_PREFETCH_EXACT_LAYOUT")
            wanted=d(s,"sp_before");sp=(wanted-2)&0xffff
            vec=h(es[-2],"cpu_addr")
            need((vec,h(s,"exec_pc")) in ((0x2006,0x800c),(0x200a,0x8014)) and
                 d(s,"tick_fetch")-d(s,"tick_before")==32 and
                 [(x["kind"],h(x,"cpu_addr")) for x in es]==
                 [("R",0x18),("R",0x19),("W",0x18),("W",0x19),("W",sp),("W",sp+1),("R",vec),("R",vec+1)] and
                 [word(raw(x) for x in es[k:k+2]) for k in (0,2,4,6)]==
                 [wanted,sp,h(s,"requested_pc"),h(s,"exec_pc")],"EXACT_PREFETCH_IRQ_STACK_VECTOR")
    need(len(entry)==5 and sum(len(x) for x in entry.values())==40,"PREFETCH_IRQ_NOT_LUT_OPERANDS")
    for i,(w,case) in enumerate(zip(ws,(1,2)),1):
        z=by_case[case];a=z[0];e=z[-1]
        need(d(w,"case_id")==i and (w["first_step"],w["first_tick"],w["terminal_step"],w["terminal_tick"],w["end_pc"])==
            (a["step"],a["tick_before"],e["step"],e["tick_after"],e["exec_pc"]) and
            w["end_reason"]=="FIRST_R20_WRITE_AFTER_AD_PUBLICATION","OBSERVED_WINDOW_BOUNDARIES")
    return by_case,groups,ar,{str(i):len([x for z in entry.values() for x in z if d(x,"case_id")==i]) for i in CASES}

def semantics(c,b,m,old):
    for addr,hx in ROM_OPS.items():need(b[addr-0x8000:addr-0x8000+len(hx)//2].hex()==hx,"EXACT_CONSUMER_OPCODE")
    for addr,hx in MASK_OPS.items():need(m[addr-0x2000:addr-0x2000+len(hx)//2].hex()==hx,"EXACT_INTERPOLATOR_OPCODE")
    data=b[0xf425-0x8000:0xf505-0x8000]
    need(len(data)==224 and data[:2]==bytes((0xcd,16)) and data[18:20]==bytes((0xd2,12)),"EXACT_F425_GEOMETRY")
    ax0=[256-sum(data[i:18]) for i in range(2,18)]
    ax1=[256-sum(data[i:32]) for i in range(20,32)]
    need(ax0==[20,25,33,43,55,63,74,84,94,103,110,125,135,144,152,160] and
         ax1==[20,30,40,52,64,78,92,106,120,132,148,164],"ORIGINAL_F425_AXES")
    by_case,groups,all_access,irq=structure(c,b,m)
    result=[]
    for case,cfg in CASES.items():
        ss=by_case[case];pid=lambda z:d(z,"step")
        get=lambda addr:[z for z in ss if h(z,"exec_pc")==addr]
        s0=ss[0]
        need(h(s0,"exec_pc")==0xa2c5 and d(s0,"r1a_after")==0x8252,"NATURAL_SELECTOR_ENTRY")
        lookup=[z for z in get(0xa3da) if h(z,"next_pc")==0x363d]
        need(len(lookup)==2 and tuple(d(z,"r1a_before") for z in lookup)==(0x8254,0x825a),"PRIMARY_AND_FOLLOWING_DESCRIPTOR")
        u,v=lookup
        qreturn=get(0xa3dd);adda=get(0xa3e2);subb=get(0xa3e6)
        need(len(qreturn)==len(adda)==len(subb)==2,"EXACT_TWO_ARITHMETIC_CHAINS")
        a,a2=qreturn;g,g2=adda;f,f2=subb
        ad=get(0xa386);need(len(ad)==1 and ad[0]["next_pc"]=="a389","EXACT_AD_PUBLICATION")
        ad=ad[0];end=ss[-1]
        need((d(u,"cd_before"),d(u,"d2_before"),d(u,"ad_before"),d(u,"af_before"),d(u,"b6_before"),d(u,"r48_before")>>8)==
             (cfg["cd"],cfg["d2"],cfg["ad"],cfg["af"],0,30),"NATURAL_AXIS_CONTEXT_NOT_ENTRY_BYTE_AS_RESULT")
        need(tuple(d(x,"tick_before") for x in (u,a,f,ad))==cfg["ticks"],"AUTHENTIC_ARCHIVE_CLOCK_PARITY")
        r=[x for x in all_access if d(x,"case_id")==case and x["phase"]=="OP"]
        def of(pc,lo,hi):
            out=[z for z in get(pc) if pid(lo)<pid(z)<pid(hi)]
            need(len(out)==1,"EXACT_OPCODE_IN_CALL_SCOPE:"+hex(pc));return out[0]
        def value(z,kind,*addresses):
            rows=[]
            for x in addresses:
                candidates=[q for q in groups[pid(z)] if q["kind"]==kind and h(q,"cpu_addr")==x]
                need(len(candidates)==1,"EXACT_OPERAND_AT_NATIVE_OPCODE:"+z["exec_pc"]+":"+hex(x))
                rows.extend(candidates)
            return word(raw(q) for q in rows),rows
        def verify_route(entry,ret,desc,off,slot,table):
            p=of(0x3640,entry,ret);p_mask=of(0x364f,entry,ret);p0=of(0x3654,entry,ret);p1=of(0x3657,entry,ret)
            dep,depr=value(p,"R",desc,desc+1);sel,selr=value(p0,"R",0x6e,0x6f)
            tbl,tblr=value(p1,"R",slot,slot+1)
            op,opr=value(p_mask,"R",0x48,0x49);offset,msk=value(p_mask,"W",0x4c,0x4d)
            pointer,selw=value(p0,"W",0x4c,0x4d)
            need((op,dep,sel,tbl)==(dep,0x2074 if desc==0x8254 else 0x0066,0xf8ce,table) and
                 offset==dep&0x1ffe==off and sel+off==slot==pointer and
                 d(p,"r1a_before")==desc and d(p1,"r4c_after")==table,"EXACT_NATIVE_DESCRIPTOR_DEREFERENCE")
            return {"descriptor_cpu":f"{desc:04x}","descriptor_word":dep,"mask":0x1ffe,
                    "masked_offset":offset,"rw6e":sel,"pointer_slot":f"{slot:04x}","table":f"{tbl:04x}",
                    "native_rows":depr+opr+msk+selr+selw+tblr}
        route=verify_route(u,a,0x8254,0x74,0xf942,0xf425)
        next_route=verify_route(v,a2,0x825a,0x66,0xf934,0xf337)
        cand=[z for z in get(0x36a9) if pid(u)<pid(z)<pid(a)]
        need(len(cand)==2,"EXACT_TWO_AXIS_FETCH_OPS")
        xx,xr=value(cand[0],"R",0xcd);yy,yr=value(cand[1],"R",0xd2)
        need((xx,yy)==(cfg["cd"],cfg["d2"]),"ACTUAL_CD_AND_D2_SOURCE")
        rows=[z for z in r if pid(u)<d(z,"step")<pid(a) and z["kind"]=="R" and 0xf445<=h(z,"cpu_addr")<0xf505]
        need([(d(z,"seq"),h(z,"pc"),h(z,"cpu_addr"),raw(z)) for z in rows]==cfg["cells"],"EXACT_BODY_READ_PC_ADDRESS_RAW")
        body={}
        for x in rows:body.setdefault(h(x,"cpu_addr"),[]).append(x)
        i=bisect_right(ax0,xx)-1;k=bisect_right(ax1,yy)-1
        wx=Fraction(xx-ax0[i],ax0[i+1]-ax0[i]);wy=Fraction(yy-ax1[k],ax1[k+1]-ax1[k])
        need((i,k,wx,wy)==(5,1,Fraction(3,11),Fraction(0 if case==1 else 4,5)),"ROW_COL_FRACTIONS")
        rows_q=[];cells=[]
        ft=lambda v:{"numerator":v.numerator,"denominator":v.denominator}
        for ri, rw in zip((i,i+1),(1-wx,wx)):
            vals=[]
            for col,cw in zip((k,k+1),(1-wy,wy)):
                loc=0xf445+ri*12+col
                v0=rom_byte(b,loc);vals.append(v0*256)
                reads=body.get(loc,[])
                need(bool(reads)==bool(cw),"ZERO_WEIGHT_BEHAVIOR")
                cells.append({"row_zero_based":ri,"column_zero_based":col,"cpu_addr":f"{loc:04x}",
                  "raw_stock":v0,"row_weight":ft(rw),"column_weight":ft(cw),"combined_geometric_weight":ft(rw*cw),
                  "contributes_before_quantization":bool(rw*cw),"actual_operand_reads":reads})
            rows_q.append(vals[0]+int((vals[1]-vals[0])*wy))
        lo,hi=rows_q
        carry=lo+int((hi-lo)*wx)
        inner=[z for z in get(0x371c) if pid(u)<pid(z)<pid(a)]
        den=[z for z in get(0x371f) if pid(u)<pid(z)<pid(a)]
        need(len(inner)==len(den)==(0 if case==1 else 2),"KNOT_SHORT_CIRCUIT_VS_NATIVE_COLUMN_INTERPOLATION")
        inproof=[]
        for mul,div in zip(inner,den):
            num,ns=value(mul,"R",0x50,0x51);dv,ds=value(div,"R",0x54,0x55);diff,rr=value(mul,"R",0x48,0x49)
            prod,pr=value(mul,"W",0x48,0x49,0x4a,0x4b)
            need((num,dv,diff,prod)==(8*256,10*256,0,0),"NATIVE_NONZERO_COLUMN_WEIGHT_ZERO_SLOPE")
            inproof.append({"weight":ft(Fraction(num,dv)),"register_numerator":num,"register_denominator":dv,
                            "row_corner_difference_q8":diff,"output_product":prod,"native_rows":ns+ds+rr+pr})
        mul=of(0x369c,u,a);div=of(0x369f,u,a);finish=of(0x36a2,u,a)
        num,nr=value(mul,"R",0x58,0x59);denom,dr=value(div,"R",0x5a,0x5b)
        delta,dd=value(mul,"R",0x48,0x49);outmul,om=value(mul,"W",0x48,0x49,0x4a,0x4b)
        outdiv,ov=value(div,"W",0x48,0x49);bottom,bs=value(finish,"R",0x56,0x57)
        q48,qrows=value(finish,"W",0x48,0x49)
        need((num,denom,delta,outmul,outdiv,bottom,q48,carry)==(3*256,11*256,hi-lo,(hi-lo)*3*256,418,lo,17314,17314)
             and d(finish,"r48_after")==d(a,"r48_before")==q48,"NATIVE_FULL_Q8_OUTPUT_AND_ROW_WEIGHT")
        def chain(o,addu,sub):
            b49,b49r=value(o,"R",0x49);extend,exr=value(o,"W",0x1c,0x1d)
            before,br=value(addu,"R",0x20,0x21);plus,plr=value(addu,"W",0x20,0x21)
            term,tr=value(sub,"R",0x1c,0x1d);subin,sin=value(sub,"R",0x20,0x21);out,or0=value(sub,"W",0x20,0x21)
            need(b49==extend==term and plus==subin==before+30 and out==subin-term,"EXACT_R20_ARITHMETIC_NATIVE")
            return {"returned_byte":b49,"entry_r20":before,"addition_immediate":30,"after_add_r20":plus,
                    "after_sub_r20":out,"consumption_pc":sub["exec_pc"],"consumption_tick":d(sub,"tick_before"),
                    "native_rows":b49r+exr+br+plr+tr+sin+or0}
        ch=chain(a,g,f);ch2=chain(a2,g2,f2)
        need((ch["returned_byte"],ch["entry_r20"],ch["after_add_r20"],ch["after_sub_r20"],
              ch2["returned_byte"],ch2["entry_r20"],ch2["after_add_r20"],ch2["after_sub_r20"])==
             (q48>>8,32872,32902,32835,36,32835,32865,32829),"DISTINCT_F425_AND_F337_SINK")
        f337src,srcrows=value(of(0x36f0,v,a2),"R",0xf33f)
        need(f337src==36,"NATIVE_F337_SOURCE")
        wr20=[z for z in r if d(z,"step")>pid(f) and z["kind"]=="W" and h(z,"cpu_addr") in (0x20,0x21)]
        need([(d(z,"step"),h(z,"cpu_addr")) for z in wr20]==
             [(pid(s),k) for s in (g2,f2,end) for k in (0x20,0x21)],"NO_HIDDEN_R20_OVERWRITE_BEFORE_SINK")
        ra20,ra=value(ad,"R",0x20);vad,sa=value(ad,"W",0xad)
        prev_ad=d(sa[0],"old_raw");overw,er=value(end,"W",0x20,0x21)
        need((ra20,vad,prev_ad,d(ad,"r20_before"),d(ad,"ad_after"))==(61,61,cfg["ad"],32829,61) and
             (h(end,"exec_pc"),d(end,"r20_before"),overw,d(end,"tick_before"))==(0xbd3d,32829,cfg["r20_overwrite"],cfg["end_tick"])
             and word(d(z,"old_raw") for z in er)==32829,"ACTUAL_AD_SINK_AND_FIRST_REAL_R20_OVERWRITE")
        parity=[]
        for n,src in zip(cfg["old_lines"],(u,a,f,ad)):
            z=old[n]
            need((d(z,"cycle"),z["pc"],z["exec"],z["next"],d(z,"cd"),d(z,"d2"),d(z,"ad"),d(z,"af"),d(z,"b6"),
                  d(z,"b49"),d(z,"w20"),d(z,"w20_after"),d(z,"w1a"),d(z,"ad_after"))==
                (d(src,"tick_before"),src["requested_pc"],src["exec_pc"],src["next_pc"],d(src,"cd_before"),
                 d(src,"d2_before"),d(src,"ad_before"),d(src,"af_before"),d(src,"b6_before"),d(src,"r48_before")>>8,
                 d(src,"r20_before"),d(src,"r20_after"),d(src,"r1a_before"),d(src,"ad_after")),
                "ARCHIVED_PROJECTION_NOT_NATIVE_REPLAY_TRANSPLANT")
            parity.append({"physical_archive_csv_line":n,"archive_pc":z["pc"],"archive_tick":d(z,"cycle"),
                           "matching_native_tick":d(src,"tick_before"),"matching_native_step":pid(src),
                           "archive_mode":"ARCHIVED_NOT_FRESH"})
        result.append({"case_id":case,"predicate":{"cd":xx,"d2":yy,"b6":0,"ad_before":cfg["ad"],"af_before":cfg["af"]},
                       "lookup_tick":d(u,"tick_before"),"lookup_step":pid(u),"archive_projection_parity":parity,
                       "first_call_route":route,"axis_sources":xr+yr,"rows_q8":rows_q,"corners":cells,
                       "observed_cell_read_count":len(rows),"inner_weight_native_witness":inproof,
                       "row_math":{"delta_q8":delta,"multiply":outmul,"truncated_divide":outdiv,
                                   "fraction":ft(Fraction(num,denom)),"q8_full":q48,"q8_native_byte_writes":qrows,
                                   "native_rows":nr+dr+dd+om+ov+bs},
                       "retired_lookup_byte":{"not_entry_49":True,"entry_b49":d(u,"r48_before")>>8,
                                              "returned_b49":d(a,"r48_before")>>8,"tick":d(a,"tick_before")},
                       "first_r20_chain":ch,"following_F337":{"route":next_route,"one_source_row":srcrows,"r20_chain":ch2},
                       "ad_sink":{"pc":"a386","tick":d(ad,"tick_before"),"raw_old":prev_ad,"raw_new":vad,"native_rows":ra+sa},
                       "first_overwrite_r20":{"pc":"bd3d","tick":d(end,"tick_before"),"word_old":32829,"word_new":overw,
                                              "native_rows":er,"timer_mmio_operand_not_observed":True},
                       "entry_irq_byte_rows_not_lut":irq[str(case)]})
    need(len(result)==2 and result[0]["rows_q8"]==result[1]["rows_q8"] and
         result[0]["observed_cell_read_count"]!=result[1]["observed_cell_read_count"],"NATURAL_EQUAL_OUTPUT_DIFFERENT_CELL_PROOF")
    return {"stock_geometry":{"descriptor":"F425","body_start":"f445","body_end_exclusive":"f505",
             "rows":16,"columns":12,"raw_scalar_units":"UNKNOWN","row_axis_CD":ax0,"column_axis_D2":ax1},
            "cases":result,"only_model_stock_read_only":True,"guest_axes_and_guest_state_unforced":True,
            "equal_q_does_not_identify_axes_or_cell":True,"cell_editability":False}

def main(a):
    c,o=native_bundle(a.capture,a.capture_sha,a.receipt_sha)
    m=sealed(a.mask,8192,MASK);b=sealed(a.rom,32768,ROM)
    terminal=trust(c,o,m,b,a.receipt_sha)
    old=old_member(a.historical)
    return {"schema":"motronic405-f425-witness-report.v1","status":"PASS","new_vm_runs_in_verifier":0,
            "archive_reopen_fresh_run":False,"raw_zip_sha256":a.capture_sha,"detached_receipt_sha256":a.receipt_sha,
            "run_id_at_capture":o["run_id"],"terminal":terminal,"inputs":applied(c),
            "source_context":{"historical_zip_sha256":OLD,"historical_csv_member":TRACE_NAME,
                              "historical_csv_sha256":TRACE,"same_selected_archived_projection_not_same_execution":True,
                              "prior_recovery_disclosure":j(c["recovery_provenance.json"])},
            **semantics(c,b,m,old)}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("capture","rom","mask","historical"):p.add_argument(k,type=Path)
    p.add_argument("--capture-sha",default=ZIP);p.add_argument("--receipt-sha",default=REC)
    a=p.parse_args();print(json.dumps(main(a),indent=2,sort_keys=True,ensure_ascii=True))
