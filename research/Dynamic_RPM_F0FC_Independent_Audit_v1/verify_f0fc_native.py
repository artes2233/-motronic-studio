#!/usr/bin/env python3
"""Exact F0FC ROM geometry, independent Q8.8 arithmetic, and provenance checks. No VM launch."""
from bisect import bisect_right
from collections import Counter
from datetime import datetime
from fractions import Fraction
import argparse, csv, hashlib, io, json, re, zipfile
from pathlib import Path

ROMS={"B25":"57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822",
      "CFAF":"7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35"}
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
MAP=0xF0FC; BODY=0xF11C; DESCRIPTOR=0x8228; SLOT=0xF904; RW6E=0xF8CE; N=16*12
PC_OPS={0x9a40:"a124821a",0x9a4e:"6502001a",0x9a52:"efe89b",0x9a55:"4c481e1c",0x9a59:"0f271c",0x9b9a:"c301d4441e",0x9b9f:"c7014a4620",0xbd37:"a07c1e",0xbd3a:"a00a1c"}
MEM_OPS={0x3640:"a21b48",0x3657:"a24c4c",0x369c:"6c5848",0x36a2:"645648",0x36f0:"b24c49",0x36fc:"b34c0149",0x3703:"7a4c49",0x3710:"b24c51",0x3722:"764c49"}

def need(x,v):
    if not x:raise ValueError(v)
def sha(x):return hashlib.sha256(x).hexdigest()
def pinned(p,s,c=16*1024*1024):
    with p.open("rb") as f:b=f.read(c+1)
    need(0<len(b)<=c and sha(b)==s,"wrong external SHA "+p.name)
    return b
def obj(b):
    def unique(ls):
        o=dict(ls);need(len(o)==len(ls),"ambiguous JSON keys")
        return o
    return json.loads(b,object_pairs_hook=unique,parse_constant=lambda _:need(False,"invalid numeric representation"))
def csv_rows(b):
    head=b.splitlines()[0]
    sep=";" if b";" in head else ","
    r=csv.DictReader(io.StringIO(b.decode("ascii")),delimiter=sep)
    need(r.fieldnames and len(r.fieldnames)==len(set(r.fieldnames)),"ambiguous native CSV fields")
    out=list(r)
    need(all(None not in x and None not in x.values() for x in out),"bad CSV column count")
    return out

def pack_source(rom_path,mask_path,profile):
    r=pinned(rom_path,ROMS[profile],32768)
    mask=pinned(mask_path,MASK,8192)
    need(len(r)==32768 and len(mask)==8192,"one exact full ROM and full mask variant")
    def rb(p,n):return r[p-0x8000:p-0x8000+n]
    n=MAP
    regs=[]
    axes=[]
    for key,k in ((0xcd,16),(0xd2,12)):
        need(rb(n,2)==bytes((key,k)),"axis register and length")
        ds=rb(n+2,k)
        a=[]
        x=256-sum(ds)
        for v in ds:
            a.append(x);x+=v
        need(x==256 and min(ds)>0 and n+2+k<=BODY,"strict F0FC interval geometry")
        axes.append(a);regs.append(key)
        n+=2+k
    need(n==BODY and rb(DESCRIPTOR,2)==b"\x36\x20" and
         SLOT==RW6E+(int.from_bytes(rb(DESCRIPTOR,2),"little")&0x1ffe) and
         int.from_bytes(rb(SLOT,2),"little")==MAP,"original descriptor -> slot -> map body")
    for pc,x in PC_OPS.items():
        need(rb(pc,len(x)//2).hex()==x,"exact original use-site instruction "+hex(pc))
    for pc,x in MEM_OPS.items():
        need(mask[pc-0x2000:pc-0x2000+len(x)//2].hex()==x,"exact original mask read opcode "+hex(pc))
    return {"profile":profile,"full_rom_sha256":ROMS[profile],"mask_sha256":MASK,"axes":axes,
            "cells":list(rb(BODY,N)),"source_table_sha256":sha(rb(MAP,BODY+N-MAP)),
            "body_sha256":sha(rb(BODY,N)),"rom":r,"mask":mask}

def bracket(coords,x):
    # All strict knots are known. Which neighbor the original instruction also reads
    # on an exact boundary is accounted for by the captured trace, not invented here.
    need(0<=x<=255,"RAW input width")
    if x<=coords[0]:return 0,0,Fraction(0)
    if x>=coords[-1]:return len(coords)-1,len(coords)-1,Fraction(0)
    j=bisect_right(coords,x)
    return j-1,j,Fraction(x-coords[j-1],coords[j]-coords[j-1])

def equation(e,cd,d2):
    r0,r1,wr=bracket(e["axes"][0],cd)
    c0,c1,wc=bracket(e["axes"][1],d2)
    corner=((r0,c0),(r0,c1),(r1,c0),(r1,c1))
    weights=((1-wr)*(1-wc),(1-wr)*wc,wr*(1-wc),wr*wc)
    term={}
    for (y,x),w in zip(corner,weights):
        addr=BODY+12*y+x
        term[addr]=term.get(addr,Fraction(0))+w
    need(sum(term.values())==1 and all(w>=0 for w in term.values()),"nonnegative normalization")
    q00,q01,q10,q11=[256*e["cells"][12*y+x] for y,x in corner]
    # Stock order: signed truncation toward zero for each of the two horizontal mixes, then vertical.
    def blend(a,b,w):return a+int((b-a)*w)
    val=blend(blend(q00,q01,wc),blend(q10,q11,wc),wr)
    return val,{a:v for a,v in term.items() if v},(r0,r1,c0,c1)

def probe(selected,reads,e):
    out={}
    for spec in selected:
        t=spec["call"]
        cd,d2,d3=(spec[k] for k in ("CD","D2","D3"))
        exact_r48,active,geo=equation(e,cd,d2)
        alternative,active_d3,_=equation(e,cd,d3)
        need(spec["R48_before"]==exact_r48 and 0<=spec["R1E_before"]<=65535 and
             spec["pc"]=="9A55" and spec["next_pc"]=="9A59","original lookup result exactly goes to unsigned consumer")
        lo,hi=spec["R1C_after"],spec["R1E_after"]
        need(0<=lo<=65535 and 0<=hi<=65535 and ((hi<<16)|lo)==exact_r48*spec["R1E_before"],
             "exact unsigned downstream high and low words")
        pick=[r for r in reads if r["call"]==t and BODY<=r["address"]<BODY+N]
        need(pick and all(r["raw"]==e["cells"][r["address"]-BODY] for r in pick),"every observed cell RAW matches actual profile bytes")
        got={r["address"] for r in pick}
        need(set(active)<=got,"missing native DATA read for nonzero interpolation support")
        # CPU may read a zero-weight neighboring value at exact knot: classifies evidence, not treatment.
        out[t]={"q8":exact_r48,"substituting_D3_oracle":alternative,"D3_value_distinguishes":exact_r48!=alternative,
           "active_geometry_distinguishes_D3":set(active)!=set(active_d3),"r1e_r1c_u32":(hi<<16)|lo,
           "digital_geometry":geo,"real_cell_reads":pick,
           "nonzero_weights":{f"{a:04X}":str(v) for a,v in sorted(active.items())},
           "read_only_zero_weight_addresses":[f"{a:04X}" for a in sorted(got-set(active))]}
    return out

ARCH="6283db270e4d1bc3f7d6a470d23e8cfca16489ab9f8783248e656fbf8deaa63f"
DOT="562c23131ea6e72b30d449ad5f70b9ac1956be9b29dee52c31da5fa7a4c9138b"
ORIG_TAPE="32eb094f500efc0c1cd7f1e944a361aaa2c316880e75f34000e6a4262e09b5c7"
CUT_TAPE="123026ecaaa6bff96d43cfa69b79e006817145132af8cc5e9d472e149414004d"
STOP=18470019
SOURCE_FILES={"native_access.csv","native_steps.csv","natural_calls.csv","axis_publications.csv","adc_applied.csv","summary.txt"}

def baseline_archive(p,e,c):
    with zipfile.ZipFile(io.BytesIO(pinned(p,ARCH))) as z:
        ns=z.namelist();need(z.testzip() is None and len(ns)==len(set(ns)),"old source comparator CRC/roles")
        a=z.read("final_b25/chain.csv")
        b=z.read("final_cfaf/chain.csv")
    def view(buf,profile,member):
        r=csv_rows(buf)[3825-2]
        need(r["cycle"]=="18347310" and r["pc"]=="9a55" and int(r["next_pc"])==0x9a59 and
             (r["cd"],r["d2"],r["d3"],r["r48"],r["r1e"],r["product_after"])==
             ("33","97","10","32933","40346","1328714818"),"old comparator role and exact archive line")
        return {"profile":profile,"member":member,"line":3825,"sha256":sha(buf),
                "raw_line":buf.decode("ascii").splitlines()[3825-1],"profile_rom_sha256":ROMS[profile]}
    b25=view(a,"B25","final_b25/chain.csv")
    cfaf=view(b,"CFAF","final_cfaf/chain.csv")
    need(cfaf["raw_line"]==b25["raw_line"] and cfaf["profile_rom_sha256"]!=b25["profile_rom_sha256"] and
         e["source_table_sha256"]==c["source_table_sha256"] and e["body_sha256"]==c["body_sha256"],
         "byte-equal table/old row are not interchangeable profile provenance")
    return {"scope":"two archive member attributions, CFAF not a new run", "B25":b25,"CFAF":cfaf,
            "table_bytes_equal_B25_CFAF":True,"whole_member_bytes_equal":a==b}

def tape_and_apply(parent,cut,obs,term):
    with zipfile.ZipFile(io.BytesIO(pinned(parent,DOT))) as z:
        orig=z.read("coord49/scenario.csv")
        need(len(orig)==900093 and sha(orig)==ORIG_TAPE,"original source tape pin")
    want=b"".join(l for l in orig.splitlines(keepends=True)
                  if int(l.split(b";",1)[0])<STOP)
    small=pinned(cut,CUT_TAPE,150000)
    need(want==small and len(small)==98573 and small.count(b"\n")==6014,"no edited stimuli, exact time cutoff prefix")
    expected=[]
    kinds=Counter();last=-1
    for i,line in enumerate(small.decode("ascii").splitlines(),1):
        s,k,a,v=line.split(";")
        t,a,v=int(s),int(a),int(v);need(last<=t<STOP,"tape terminal chronology")
        last=t;kinds[k]+=1
        if k=="ADC":
            need(0<=a<=7 and 0<=v<=1023,"external ADC only")
            expected.append((t,a,v))
        elif k=="HSI":need(a==1 and v in (0,1),"HSI1 only")
        elif k=="P23":need(a==0 and v in (0,1),"external model P23")
        else:need(i==1 and (t,k,a,v)==(0,"BOARD",0,32),"never an injected UART/bus/register or mutation")
    actual=[]
    lag=0
    for i,r in enumerate(csv_rows(obs["adc_applied.csv"]),1):
        ask,when=int(r["requested_tick"]),int(r["applied_tick"])
        need(int(r["seq"])==i and 0<=when-ask<=1024 and when<=term,"observed applied ADC timing")
        lag=max(lag,when-ask);actual.append((ask,int(r["ch"]),int(r["raw"])))
    need(expected==actual,"not same-run ADC application source")
    return {"prefix_sha256":CUT_TAPE,"role_counts":dict(kinds),"adc_events":len(actual),"max_observed_adc_delivery_lag_model_ticks":lag}

def observe(obs,e):
    summary=dict(x.split("=",1) for x in obs["summary.txt"].decode().split())
    need(summary["status"]=="complete" and summary["tape_events"]=="6014/6014" and
         summary["requested_tick"]==str(STOP) and STOP<=int(summary["terminal_tick"])<=STOP+1024 and
         all(summary[k]=="1" for k in ("no_uart_client","rom_bytes_unchanged","mask_bytes_unchanged")) and
         all(summary[k]=="0" for k in ("guest_resets","watchdog","HSI_lost","HSO_overwrite","overruns","collisions")),
         "terminal/model read-only scope")
    need(set(obs)==SOURCE_FILES,"exact tracked observer member set")
    steps=csv_rows(obs["native_steps.csv"]);access=csv_rows(obs["native_access.csv"])
    calls=csv_rows(obs["natural_calls.csv"]);axes=csv_rows(obs["axis_publications.csv"])
    call=int(summary["tracked_call"])
    def pts(rs,name,true_count):
        need(len(rs)==int(summary[name])==true_count,"expected count authentic native source "+name)
    pts(steps,"native_pc_rows",len(steps));pts(access,"native_access_rows",len(access))
    pts(calls,"complete_products",len(calls));pts(axes,"axis_store_rows",len(axes))
    need(all(x["call_id"]==str(call) and int(x["sequence"])==i for i,x in enumerate(steps,1)) and
         [int(x["step"]) for x in steps]==list(range(int(summary["tracked_first_step"]),
              int(summary["tracked_last_step"])+1)) and
         all(int(o["tick_after"])==int(n["tick_before"]) for o,n in zip(steps,steps[1:])),"exact contiguous instruction window")
    need(all(x["call_id"]==str(call) and int(x["seq"])==i for i,x in enumerate(access,1)) and
         all(int(o["tick"])<=int(n["tick"]) and int(o["step"])<=int(n["step"]) for o,n in zip(access,access[1:])),
         "selected complete scoped observer rows")
    need([int(d["call_id"]) for d in calls]==list(range(1,len(calls)+1)),"natural completed product indexes")
    roles={"9a52":"363d","9a55":"9a59","9a59":"9a5c"}
    ss={}
    for p,n in roles.items():
        rr=[d for d in steps if d["pc"]==d["requested_pc"]==p and d["next_pc"]==n]
        need(len(rr)==1,"exact completed selected original instruction "+p)
        ss[p]=rr[0]
    a,b,c=(ss[k] for k in ("9a52","9a55","9a59"))
    vals=[int(a[k]) for k in ("cd_before","d2_before","d3_before","b6_before","r1a_before","rw6e_before")]
    cd,d2,d3,b6,descriptor,bp=vals
    want,cfalse=[equation(e,cd,s)[0] for s in (d2,d3)]
    active=next(x for x in calls if int(x["call_id"])==call)
    same=(int(a["tick_before"]),int(b["tick_before"]),int(b["step"]),cd,d2,d3,b6,descriptor,want,
          int(b["product_before"])>>16,int(b["product_after"]))
    norm=tuple(int(active[k],16 if k=="descriptor" else 10) for k in
               ("lookup_tick","product_tick","product_step","cd","d2","d3","b6","descriptor",
                "r48","input_r1e","product_after"))
    need(vals[4:]==[DESCRIPTOR,RW6E] and not b6&3 and d2!=d3 and want!=cfalse and same==norm and
         int(b["step"])==int(summary["tracked_product_step"]) and int(b["r48_before"])==want,
         "actual F0FC selection, not D3/nearby descriptor")
    contradictors=[int(x["call_id"]) for x in calls if int(x["call_id"])<call and
                   int(x["b6"])&3==0 and int(x["descriptor"],16)==DESCRIPTOR and
                   equation(e,int(x["cd"]),int(x["d2"]))[0]!=equation(e,int(x["cd"]),int(x["d3"]))[0]]
    need(not contradictors,"selected claim not first reached D2/D3 discriminator of recorded calls")
    epoch=[int(a["tick_after"]),int(b["tick_before"])]
    ins={int(x["step"]):x for x in steps}
    native=[]; interrupt_entry=[]
    for x in access:
        pc=x["pc"];t=int(x["tick"]);s=int(x["step"]);ad=int(x["cpu_addr"],16);value=int(x["value_raw"])
        trace=ins.get(s)
        if trace is not None:
            need(int(trace["tick_before"])<=t<=int(trace["tick_after"]),"native access outside exact recorded instruction tick")
            if trace["pc"]!=pc:
                # The hook is entered before PPC is switched to the handler on this one witnessed
                # model interrupt-entry. Verify the previous PPC and the whole stack/vector role;
                # never ascribe its bytes to a lookup operand or infer a hardware IRQ timing.
                prior=ins.get(s-1,{})
                need((int(x["seq"]),s,ad) in [(130+i,1374934,v)
                     for i,v in enumerate((0x18,0x19,0x18,0x19,0xf8,0xf9,0x200a,0x200b))] and
                     (trace["requested_pc"],trace["pc"],prior.get("pc"),pc)==("36c3","8014","36c1","36c1")
                     and e["mask"][0xa:0xc]==bytes.fromhex("1480"),
                     "unattributed non-operand stale PC in a byte access")
                interrupt_entry.append(x)
                continue
        if not epoch[0]<=t<epoch[1]:continue
        if ad>=0x8000:
            need(x["kind"]=="R" and int(x["requested_addr"],16)==ad and
                 value==int(x["old_raw"])==e["rom"][ad-0x8000],"passive original memory read, requested=resolved")
        if BODY<=ad<BODY+N:
            need(pc in {f"{v:04x}" for v in MEM_OPS if v>=0x36f0} and trace is not None and
                 trace["requested_pc"]==pc,"expected native LUT DATA reader")
            native.append({"call":call,"seq":int(x["seq"]),"tick":t,"step":s,"pc":pc,"address":ad,"raw":value,
                           "source_line":int(x["seq"])+1})
    over=[(x["kind"],x["cpu_addr"],x["value_raw"]) for x in interrupt_entry]
    need(over==[("R","18","250"),("R","19","0"),("W","18","248"),("W","19","0"),
                ("W","f8","195"),("W","f9","54"),("R","200a","20"),("R","200b","128")],
         "exact model interrupt-entry stack saves 36C3 and vector 8014")
    def find_read(addr):
        return [x for x in access if x["cpu_addr"]==f"{addr:04x}" and x["kind"]=="R"
                and epoch[0]<=int(x["tick"])<epoch[1]]
    path={}
    for pc,ad,seq in (("3640",DESCRIPTOR,(0x36,0x20)),("3657",SLOT,(0xfc,0xf0))):
        rr=[r for z in (ad,ad+1) for r in find_read(z) if r["pc"]==pc]
        need(len(rr)==2 and tuple(int(y["value_raw"]) for y in rr)==seq,"native descriptor/slot actual use "+hex(ad))
        path[f"{ad:04X}"]=rr
    for off,n,raw in ((MAP,0xcd,16),(MAP+18,0xd2,12)):
        need(any(int(t["value_raw"])==n for t in find_read(off)) and
             any(int(t["value_raw"])==raw for t in find_read(off+1)),"actual two axes read from correct table")
    prior={}
    for ad,v in ((0xcd,cd),(0xd2,d2),(0xd3,d3)):
        rr=[q for q in axes if int(q["cpu_addr"],16)==ad and int(q["tick"])<int(a["tick_before"])]
        need(rr and int(rr[-1]["value_raw"])==v,"native prior axis publication")
        prior[f"{ad:02X}"]=rr[-1]
    p=int(b["product_after"]);q=int(c["product_after"]);shift=min(31,32-p.bit_length())
    need(int(c["product_before"])==p and q==((p<<shift)&0xffffffff) and int(c["r27_after"])==shift and
         int(c["step"])==int(b["step"])+1,"next original NORML consumes exact product")
    selected={"call":call,"CD":cd,"D2":d2,"D3":d3,"pc":"9A55","next_pc":"9A59",
              "R48_before":int(b["r48_before"]),"R1E_before":int(b["product_before"])>>16,
              "R1E_after":p>>16,"R1C_after":p&65535}
    report=probe([selected],native,e)[call]
    report.update(selected,descriptor_and_pointer_reads=path,prior_axis_writes=prior,
                  actual_mul_row=b,actual_normalization_row=c,normalization_shift=shift,
                  separate_model_interrupt_entry_hook_rows=interrupt_entry)
    # Find a later real definition, don't infer that these digital values escape to external outputs.
    later=[x for x in steps if int(x["step"])>int(c["step"]) and x["product_after"]!=x["product_before"]]
    report["first_later_observed_redefinition"]=later[0] if later else None
    after=[x for x in steps if int(x["step"])>int(c["step"]) and x["pc"]==x["requested_pc"]=="9a65"]
    if after:
        v=after[0]
        need(v["product_before"]==str(q),"no unsupported join to later actual 9A65")
        report["next_completed_original_9A65"]=v
    def block(lo0,hi0,want):
        a=[r for r in access if lo0<=int(r["seq"])<=hi0]
        plan=[(r["pc"],r["kind"],r["cpu_addr"],int(r["value_raw"])) for r in a]
        need(plan==want,"exact original byte-ordered product/sink/redefinition source")
        return a
    def wd(raw,n):return list(raw.to_bytes(n,"little"))
    def row(pc,k,ad,raw):return [(pc,k,f"{ad+i:x}",v) for i,v in enumerate(raw)]
    active_axes=[z for z in access if epoch[0]<=int(z["tick"])<epoch[1] and z["pc"]=="36a9" and
                 z["cpu_addr"] in ("cd","d2","d3")]
    need([(x["seq"],x["cpu_addr"],x["value_raw"]) for x in active_axes]==[("62","cd","33"),("398","d2","97")],
         "the lookup actually read D2, not D3")
    report["actual_axis_reads"]=active_axes
    report["zero_outer_row_native_bytes"]=block(655,662,row("369c","R",0x58,[0,0])+
        row("369c","R",0x48,wd(182,2))+row("369c","W",0x48,wd(0,4)))
    report["zero_outer_row_final_mix"]=block(673,678,row("36a2","R",0x56,wd(want,2))+
        row("36a2","R",0x48,wd(0,2))+row("36a2","W",0x48,wd(want,2)))
    report["mul_native_bytes"]=block(685,692,row("9a55","R",0x48,wd(want,2))+
        row("9a55","R",0x1e,wd(selected["R1E_before"],2))+row("9a55","W",0x1c,wd(p,4)))
    report["normalization_native_bytes"]=block(693,701,row("9a59","R",0x1c,wd(p,4))+
        row("9a59","W",0x27,[shift])+row("9a59","W",0x1c,wd(q,4)))
    need(not [z for z in access if 701<int(z["seq"])<=767 and z["kind"]=="W"
              and int(z["cpu_addr"],16) in range(0x1c,0x20)],"normalised product survives until exact sink")
    w44=q>>16
    r20=[u for u in steps if u["pc"]==u["requested_pc"]=="9b9f"][0]
    braw=(int(c["r20_before"])-shift+1)&255
    need(int(r20["r20_before"])==braw==241 and int(r20["product_before"])==q,"digital exponent still from selected normalization")
    report["observed_sink_native_bytes"]=block(762,767,row("9b9a","R",0x1e,wd(w44,2))+row("9b9a","W",0x44d4,wd(w44,2))+
        row("9b9f","R",0x20,[braw])+row("9b9f","W",0x464a,[braw]))
    need(first_pc(later)=="bd37" and [x["pc"] for x in later[:2]]==["bd37","bd3a"] and
         [int(x["product_after"]) for x in later[:2]]==[1124484,1144678],"exact later pair redefinition fence")
    report["later_pair_redefinition_bytes"]=block(782,787,row("bd37","R",0x7c,wd(17,2))+
        row("bd37","W",0x1e,wd(17,2))+row("bd3a","W",0x1c,wd(30566,2)))
    report["later_0a_mmio_read_in_native_memory_hook"]=False
    report["digital_publication"]={"44D4_44D5_U16":w44,"464A_U8":braw,
        "limit":"exact current normalized high word and companion exponent; no final physical output claim"}
    return {"selected":report,"terminal":summary},native,selected

def first_pc(d):
    return d[0]["pc"] if d else None

def rejected(name,fn,reason):
    try:fn()
    except ValueError as exc:
        need(str(exc)==reason,"unrelated negative "+name+" "+str(exc))
        return {"case":name,"refusal":str(exc)}
    raise ValueError("false acceptance "+name)

RUN_RECEIPT="d75b35865b898925dbbc7d7ae9caec501993a3edf0716d923e72cecf8d3efc96"
WORKER="a84d2079cac7ae0721761773fe04e4065316707816ed1f36aa3102eeb2d39f07"
HARNESS="3dd8508ea61f7ccb2704e7b0d4e21116a36893bb7a5a44badd3d683896f095ce"
LAUNCH="9c5b77ad8c39f6d373401b1dbf53bf7b4c18a3cb348502792fe72bb97c0c2a4b"

def verify_recorded(path):
    run=path/"run"
    worker=pinned(path/"package/f0fc_observer",WORKER)
    launcher=pinned(path/"package/launch.py",LAUNCH)
    harness=pinned(path/"package/f0fc_readonly.cpp",HARNESS).decode()
    need("input(const fs::path& p)" in harness and "adc_applied.csv" in harness and
         "!c.capture_drops" in harness and "original model ROM or mask changed" in harness,
         "exact read-only sensor harness with end-of-run ROM/mask comparison")
    rc=obj(pinned(run/"receipt.json",RUN_RECEIPT,8192))
    need(rc["schema"]=="motronic405-f0fc-forensic-process.v1" and
         rc["scope"]=="STOCK_SENSOR_INPUTS_READ_ONLY_VM_NO_UART_CLIENT" and
         rc["rom_profile"]=="B25_7951_ONLY" and
         rc["inputs_sha256"]=={"archival_f0fc_result":ARCH,"dot49_archive":DOT,"mask":MASK,
                            "rom":ROMS["B25"],"tape":CUT_TAPE,"worker":WORKER}
         and rc["host_requested_cycles"]==STOP and rc["input_tape_event_count"]==6014
         and rc["archive_not_substituted"] is True and rc["original_inputs_rechecked"] is True and
         rc["permitted_write"] is False and rc["physical"] is False,"trusted separate native process scope")
    need(rc["pid_observed"]>0 and rc["process_exit"]==0 and 0<rc["elapsed_monotonic_ns"]<16*10**9 and
         rc["run_id"]=="f0fc-ro-"+rc["launcher_nonce"] and re.fullmatch(r"[0-9a-f]{48}",rc["launcher_nonce"]) and
         datetime.fromisoformat(rc["utc_end"])>datetime.fromisoformat(rc["utc_start"]),
         "freshness relies on recorded process and launcher nonce, not the same scalar as old report")
    dp=run/"native"
    need({p.name for p in dp.iterdir()}==set(rc["member_inventory"])==SOURCE_FILES,"six exact native members")
    ff={}
    for n,d in rc["member_inventory"].items():
        data=pinned(dp/n,d["sha256"],2*1024*1024)
        need(len(data)==d["bytes"],"sealed native member byte count")
        ff[n]=data
    bs=pinned(run/"worker.stdout",rc["worker_stdout"]["sha256"],8192)
    need(len(bs)==rc["worker_stdout"]["bytes"] and bs==ff["summary.txt"],"independent worker stdout")
    return ff,rc

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("root","rom","cfaf","mask","old-load","dot49"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    e=pack_source(a.rom,a.mask,"B25")
    other=pack_source(a.cfaf,a.mask,"CFAF")
    baseline=baseline_archive(a.old_load,e,other)
    f,rc=verify_recorded(a.root)
    metrics,reads,selected=observe(f,e)
    source=tape_and_apply(a.dot49,a.root/"package/input_tape.csv",f,int(metrics["terminal"]["terminal_tick"]))
    report=metrics["selected"]
    need(report["nonzero_weights"]=={"F13A":"9/14","F13B":"5/14"} and
         report["read_only_zero_weight_addresses"]==["F146","F147"] and report["R48_before"]==32933 and
         report["r1e_r1c_u32"]==1328714818,"contributing versus actually read but zero weighted neighbors")
    extra=[dict(x) for x in reads]
    decoy=next(i for i,z in enumerate(extra) if z["address"]==0xf13b)
    extra[decoy]["address"]=0xf134
    need(extra[decoy]["raw"]==e["cells"][0xf134-BODY],"adversary uses a genuinely equal-RAW cell")
    bad_scalar={**selected,"D2":selected["D3"]}
    bad_product={**selected,"R1E_after":selected["R1E_after"]^1}
    rec_bad=json.loads(json.dumps(f["native_access.csv"].decode())) # isolated model-log alteration, no input edit
    bad_sink=f.copy()
    bad_sink["native_access.csv"]=rec_bad.replace(";W;9b9a;44d5;44d5;166;158\n",";W;9b9a;44d5;44d5;166;157\n").encode()
    neg=[
       rejected("wrong address with same RAW128 substituted into actual weighted witness",
                lambda:probe([selected],extra,e),"missing native DATA read for nonzero interpolation support"),
       rejected("D3 aliases D2 but incompatible true result",lambda:probe([bad_scalar],reads,e),
                "original lookup result exactly goes to unsigned consumer"),
       rejected("identical cell bytes with a false high-half product",lambda:probe([bad_product],reads,e),
                "exact unsigned downstream high and low words"),
       rejected("false downstream store with same reported accumulator",lambda:observe(bad_sink,e),
                "exact original byte-ordered product/sink/redefinition source"),
       rejected("CFAF has equal F0FC bytes but is not the proved B25 ROM",
                lambda:pack_source(a.cfaf,a.mask,"B25"),"wrong external SHA "+a.cfaf.name),
    ]
    print(json.dumps({"scope":"one recorded new B25 read-only native observation; independent archive replay does not execute a VM",
          "side_effects":{"physical":False,"transport":"NONE","permitted_write":False,"map_treatment":False,
                          "actual_mu_and_axis_observable":"MEMORY ONLY; no injected UART client, no final actuator or physical quantity"},
          "receipt_sha256":RUN_RECEIPT,"worker_sha256":WORKER,"run_id":rc["run_id"],"native_member_inventory":rc["member_inventory"],
          "source":source,"native":metrics,"separate_archived_context":baseline,"rejections":neg},
          sort_keys=True,indent=2))
if __name__=="__main__":main()
