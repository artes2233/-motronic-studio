#!/usr/bin/env python3
"""Independent exact M15 B25 F838 forensic replay. Reads files only, never runs a VM."""
import argparse,copy,csv,hashlib,io,json,re,stat,zipfile
from pathlib import Path
from collections import Counter
from bisect import bisect_right

H=lambda b:hashlib.sha256(b).hexdigest()
RAW="8d098ea3032431cacd425a39958a8e32671068034e64f319dfa547d757749303"
REC="b61c4674bf16ef7ce0188c2daf97d8807c48d647bbee6fcf5b4d33706e3ebb29"
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
WORKER="d8b262507e5abc7af8b4984692a90bc4ec2f5b3af5445d61e3c40f41b5dd47f1"
TAPE="71b61fbb9275a86bc9c30ae42dc0ec4d26fe168e5774a0e315a2f907710f35a5"
DOT49="562c23131ea6e72b30d449ad5f70b9ac1956be9b29dee52c31da5fa7a4c9138b"
DOT51="8683c731ddb2bdc6288a9c9b57294fccc9383a5323c783596ce69661cd291fe3"
FULL="b90a5dc1cd9d51ebc4bd0c405184242366ac2c598625d1b10601ac982d072d89"
CORE="9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963"
BOARD="43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b"
INST="6f589f8846e91340fa91739abc24626b806e6a58febf591f7a85b33754917e76"
WRAPPER="399059eada30972e6d9e603ab74e0af5ebbd5a661053461b277f1c3c3558399f"
STATIC="ede7cce4d9332d14cfc5766a2602cbca62d0b3acb267418b1cec46be3e002300"
OLD="1749bbf8e15dfa9af2c860979c1cd5a8d21674230c00383dcd84c5164c3e980d"
OLD_MEMBER="native_b25/idle_upstream.csv"
OLD_MEMBER_SHA="4c361c4c87dc0036986bac612bf436ac81d9a59b1ac252e72caf18fe836549af"
PROFILE="B25_7951_F838_STOCK_DOT51_PREFIX_NO_UART"
STOP=1800019
NAMES={"46d0_lifetime","applied_inputs","boundaries","descriptor_census","lookup_entries","native_access","native_steps"}
NATIVE={n+".csv" for n in NAMES}|{"summary.txt"}
EXTRAS={"README_RU.md","capture_once.py","f838_stock.cpp","f838_stock_observer","input_tape.csv",
        "prepare_stock.py","receipt.json","source_pins.txt","worker.stdout"}
def need(result,reason):
    if not result:raise ValueError(reason)
def pin(p,h,cap):
    with p.open("rb") as f:b=f.read(cap+1)
    need(0<len(b)<=cap and H(b)==h,"externally pinned source: "+p.name)
    return b
def js(b):
    def pairs(p):
        d=dict(p);need(len(d)==len(p),"duplicate JSON key");return d
    return json.loads(b,object_pairs_hook=pairs,parse_constant=lambda k:need(False,"invalid JSON constant"))
def desc(b):return {"bytes":len(b),"sha256":H(b)}
def rows(b):
    g=list(csv.reader(io.StringIO(b.decode("ascii")),delimiter=";",strict=True))
    hdr,data=g[0],g[1:]
    need(len(hdr)==len(set(hdr)) and all(len(r)==len(hdr) for r in data),"regular native CSV")
    return [dict(zip(hdr,r)) for r in data]
def dec(r,*keys):return tuple(int(r[k]) for k in keys)
def vals(r,*keys):return tuple(r[k] for k in keys)
def read_arch(a,n,z,sha,size):
    b=z.read(n);need(H(b)==sha and len(b)==size,"exact member "+n);return b
def opread(A,n,step,pc,addr,raw,kind="R",old=None):
    r=A[n-1]
    need(dec(r,"seq","step","old_raw","value_raw")== (n,step,raw if old is None else old,raw) and
         vals(r,"phase","kind","pc","requested_addr","cpu_addr")==("OP",kind,pc,addr,addr),
         "exact native operand or sink row: "+str((n,step,pc,addr)))
    return r
def semcodes(rom,mask):
    r=lambda a,n:rom[a-0x8000:a-0x8000+n]
    m=lambda a,n:mask[a-0x2000:a-0x2000+n]
    need(r(0xb872,10)==bytes.fromhex("a19e821aefc47d2005b3") and
         r(0xb880,5)==bytes.fromhex("c701d04649") and
         r(0xd5b8,10)==bytes.fromhex("a1c0821aef7e609849d2") and
         r(0xcf9d,20)==bytes.fromhex("af01f1441c3bb6187f01d0461c9b69d7001dd307") and
         m(0x3640,3)==bytes.fromhex("a21b48") and m(0x364f,5)==bytes.fromhex("41fe1f484c"),
         "original relevant decoder bytes, no inferred labels")
    links={}
    for d,t in ((0x829e,0xf838),(0x82c2,0xf838),(0x82c0,0xf82e)):
        word=int.from_bytes(r(d,2),"little"); slot=0xf8ce+(word&0x1ffe)
        need(int.from_bytes(r(slot,2),"little")==t,"original static alias/slot")
        links[f"{d:04x}"]={"descriptor_word":word,"slot":f"{slot:04x}","table":f"{t:04x}",
                             "descriptor_mode_bit13":bool(word&0x2000)}
    need(r(0xf838,2)==b"\xcd\x08" and r(0xf842,2)==b"\xd2\x08" and r(0xf82e,2)==b"\xd4\x04","original RAW axes, not physical units")
    def axis(a,dim):
        d=r(a,dim);return [256-sum(d[k:]) for k in range(dim)]
    axes={"cd":axis(0xf83a,8),"d2":axis(0xf844,8),"d4_competing":axis(0xf830,4)}
    return links,axes,r,m
def census(ds,es,r):
    watched=lambda x:(0x829e<=x<=0x829f or 0x82be<=x<=0x82c5 or 0xf984<=x<=0xf989)
    forced=[x for x in es if x["descriptor_r1a"]=="82c2"]
    lows=[x for x in ds if x["cpu_addr"] in ("82c2","82c3") or x["requested_addr"] in ("82c2","82c3")]
    need(not forced and not lows,"no actual 82C2 entry/descriptor bytes in this bounded census; postincrement is not a dereference")
    need(len(es)==601 and len(ds)==96 and all(x["actual_pc"]=="363d" and x["rw6e"]=="f8ce" for x in es),
         "full independent lookup/descriptor observer streams")
    need(all(x["phase"]=="OP" and x["cpu_addr"]==x["requested_addr"] and watched(int(x["cpu_addr"],16)) and
             r(int(x["cpu_addr"],16),1)==bytes([int(x["raw"])]) for x in ds),
         "descriptor/slot values bound to actual original ROM and addresses")
    idx=[int(x["step"]) for x in es]
    need(all(a<b for a,b in zip(idx,idx[1:])),"ordered lookup epoch boundaries")
    joined={"829e":[],"82c0":[],"82c4":[]}
    counts=Counter()
    for d in ds:
        j=bisect_right(idx,int(d["step"]))-1
        need(j>=0,"actual descriptor operand belongs to a preceding qualifying entry")
        x=es[j];k=x["descriptor_r1a"]
        need((k,d["pc"],d["cpu_addr"]) in
             {(t,p,s) for t in joined for p,addrs in (("3640",{t,f"{int(t,16)+1:04x}"}),
                  ("3657",{"f988","f989"} if t=="829e" else {"f986","f987"} if t=="82c0" else set())) for s in addrs},
             "slot/operand association must come from its own preceding descriptor, never pointer-value alias")
        counts[(k,d["pc"],d["cpu_addr"])]+=1
        joined[k].append((x,d))
    summary={}
    for k,orig,n in (("829e",("b876","b879"),11),("82c0",("d5bc","d5bf"),8)):
        slot="f988" if k=="829e" else "f986"
        got=[x for x in es if x["descriptor_r1a"]==k]
        need(len(got)==n and all(vals(e,"prev_pc","stack_return")==orig for e in got),
             "exact competing callsite and return descriptors")
        lives=[]
        for x in got:
            a=[d for e,d in joined[k] if e is x]
            want=[("3640",k),("3640",f"{int(k,16)+1:04x}"),("3657",slot),("3657",f"{int(slot,16)+1:04x}")]
            need([vals(d,"pc","cpu_addr") for d in a]==want and
                 int(a[0]["step"])<=int(a[2]["step"]) and all(int(d["step"])>int(x["step"]) for d in a),
                 "one exact two-byte descriptor and one separate actual two-byte slot per qualifying entry")
            lives.append({"entry":x,"native_descriptor_and_slot_rows":a,"slot_delay_steps":int(a[2]["step"])-int(x["step"])})
        summary[k]=lives
    need([x["slot_delay_steps"] for x in summary["829e"]]==[7]*9+[71,7],"not all actual descriptor to slot delays are constant")
    need(len(joined["82c4"])==20 and set(x["pc"] for _,x in joined["82c4"])=={"3640"},"actual nearby 82C4 decoys")
    return summary

def chronology(data,ron,mask):
    E,S,A,C,W,B=(data[k] for k in ("lookup_entries","native_steps","native_access","descriptor_census","46d0_lifetime","boundaries"))
    for group,n in ((E,601),(S,432),(A,1403),(C,96),(W,29),(B,11)):
        need([int(r["seq"]) for r in group]==list(range(1,n+1)),"complete separately counted observer lane")
    L,G,r,m=semcodes(ron,mask)
    join=census(C,E,r)
    I={int(i["step"]):i for i in S}
    st=lambda q:I[q]
    need(len(I)==len(S) and all(int(x["tick_before"])<=int(x["tick_fetch"])<int(x["tick_after"]) for x in S) and
         all((int(a["step"]),int(a["tick_after"]))<(int(b["step"]),int(b["tick_after"])) for a,b in zip(S,S[1:])),
         "ordered instruction cursors, no fictitious instruction on untaped gap")
    for x in A:
        y=st(int(x["step"]))
        need(y["scope_mask"]==x["scope_mask"],"same window mask, no dropped overlap")
        if x["phase"]=="OP":
            need(vals(y,"exec_pc","tick_fetch")==vals(x,"pc","tick"),"retired opcode source row/PC/tick")
        else:need(x["phase"]=="ENTRY","narrow observer phase, no invented sample")
        ad=int(x["cpu_addr"],16)
        if ad>=0x8000:need(x["kind"]=="R" and r(ad,1)==bytes([int(x["value_raw"])]),"stock ROM native bytes only")
    ent=[x for x in A if x["phase"]=="ENTRY"]
    ir=st(30435)
    need([int(x["seq"]) for x in ent]==list(range(387,395)) and
         vals(ir,"requested_pc","exec_pc","next_pc")==("36f0","800c","800d") and
         [(x["kind"],x["cpu_addr"],int(x["value_raw"])) for x in ent]==
         [("R","18",250),("R","19",0),("W","18",248),("W","19",0),("W","f8",240),("W","f9",54),("R","2006",12),("R","2007",128)] and
         all(x["pc"]=="36ee" and x["step"]==ir["step"] for x in ent) and m(0x2006,2)==b"\x0c\x80",
         "exact bounded native entry data with old PPC and actual vector, not lookup source rows")
    detail={}
    for label,lo,hi,sels,seqs,expected in (
          ("knot",30315,30470,(33,30),(351,448),(13458,52)),
          ("between_columns",41117,41251,(33,56),(1265,1270,1293,1329,1334,1357),(17676,69))):
        g=[x for x in E if int(x["step"])==lo]
        need(len(g)==1 and vals(g[0],"prev_pc","actual_pc","descriptor_r1a")==("b876","363d","829e") and
             dec(g[0],"cd","d2","b6")==(*sels,0),"qualified actually executed B25 829E context")
        axis_a,axis_b=G["cd"],G["d2"];ind=bisect_right(axis_a,sels[0])-1;jnd=bisect_right(axis_b,sels[1])-1
        p0,p1=sels[0]-axis_a[ind],axis_a[ind+1]-axis_a[ind]
        q0,q1=sels[1]-axis_b[jnd],axis_b[jnd+1]-axis_b[jnd]
        low=0xf84c+ind*8+jnd;high=low+8
        raw=(r(low,2),r(high,2))
        need(raw==(bytes((32,48)),bytes((80,96))) if label=="knot" else
             raw==(bytes((48,57)),bytes((96,112))),"exact in-ROM row bytes; knot high-column neighbors are not asserted read")
        a0,a1=[(x<<8)+((y-x)*256*q0)//q1 for x,y in raw]
        true=a0+((a1-a0)*p0)//p1
        need((true,true>>8)==expected and dec(st(hi-3),"r48_after")== (true,) and
             vals(st(hi-3),"exec_pc","next_pc")==("36a2","36a5") and
             vals(st(hi-1),"exec_pc","next_pc")==("b879","b880"),
             "independent two-stage RAW interpolation, actual returned Q and full high byte")
        axis = ((55,30326,189,30369),(980,41128,1114,41171))[bool(q0)]
        m1=opread(A,axis[0],axis[1],"36a9","cd",sels[0]);m2=opread(A,axis[2],axis[3],"36a9","d2",sels[1])
        ops=[]
        spec=((30423,"36f0",low,32),(30458,"36f0",high,80)) if not q0 else (
            (41221,"36fc",low+1,57),(41223,"3703",low,48),(41227,"3722",low,48),
            (41236,"36fc",high+1,112),(41238,"3703",high,96),(41242,"3722",high,96))
        for s,(j,p,d,v) in zip(seqs,spec):ops.append(opread(A,s,j,p,f"{d:04x}",v))
        body=[int(x["seq"]) for x in A if lo<=int(x["step"])<=hi and x["kind"]=="R" and
              0xf84c<=int(x["cpu_addr"],16)<=0xf88b]
        need(body==list(seqs),"exact actual F838 cell reads, same-valued neighbor is a different operand")
        if q0:
            need(dec(st(41227),"r48_after")== (a0,) and dec(st(41242),"r48_after")== (a1,),
                 "intermediate per-row native Q values, not output-only matching")
        v=0 if not q0 else 52;pub=496 if not q0 else 1403
        out=opread(A,pub,hi,"b880","46d0",true>>8,"W",v)
        high_source=opread(A,pub-1,hi,"b880","49",true>>8)
        need(dec(st(hi),"ram46d0_before","ram46d0_after")== (v,true>>8),"native 46D0 before/after")
        detail[label]={"entry":g[0],"observed_axes":[m1,m2],"actual_cells":ops,
            "outer_low_high_weights":{"low":p1-p0,"high":p0,"denominator":p1},
            "inner_low_high_weights":{"low":q1-q0,"high":q0,"denominator":q1},
            "native_R48":st(hi-3),"published_raw_high":true>>8,"native_high_read":high_source,"native_46D0":out}
    # 82C0 actual call has a normal postincrement; do not decode the next descriptor from later R1A.
    d5=E[91]
    need(vals(d5,"prev_pc","actual_pc","descriptor_r1a","stack_return","d4")==("d5bc","363d","82c0","d5bf","62"),"exact D5BC competing entry")
    d5read=[opread(A,n,41009,"3640",address,rr) for n,address,rr in ((574,"82c0",184),(575,"82c1",0))]
    d5reg=[opread(A,n,41009,"3640",address,rr,"W",old) for n,address,rr,old in ((578,"1a",194,192),(579,"1b",130,130))]
    slot=[opread(A,n,41015,"3657",address,rr) for n,address,rr in ((595,"f986",46),(596,"f987",248))]
    ax=opread(A,615,41019,"36a9","d4",62)
    dr=[opread(A,698,41049,"36fc","f836",30),opread(A,703,41051,"3703","f835",40)]
    d4=G["d4_competing"];z=bisect_right(d4,62)-1
    need(d4==[23,50,117,170] and dec(st(41058),"r48_after")== (40*256-10*256*(62-d4[z])//(d4[z+1]-d4[z]),) and
         dec(st(41061),"r48_before","r1a_before","r1a_after")== (9782,0x82c2,0x82c2),
         "actual different D4 return to D5BF, with postincremented R1A only")
    compare=[opread(A,745,41061,"d5bf","49",38),opread(A,746,41061,"d5bf","d2",56)]
    redef={x["step"] for x in A if x["kind"]=="W" and x["cpu_addr"] in ("1a","1b") and 41061<=int(x["step"])<=41115}
    need(redef=={"41115"} and dec(st(41115),"r1a_before","r1a_after")== (0x82c2,0x829e) and
         vals(st(41115),"exec_pc","scope_mask")==("b872","6"),"first actual R1A redefinition, never assumed consumed from pointer adjacency")
    opread(A,927,41115,"b872","1a",158,"W",194);opread(A,928,41115,"b872","1b",130,"W",130)
    # Global watched byte lifetime is distinct from sparse detailed opcode windows.
    want=[(28312,341892,"R","cfa5",0,0),(30470,371198,"W","b880",0,52),
          (40583,507916,"R","cfa5",52,52),(41251,517496,"W","b880",52,69)]
    need([(int(x["step"]),int(x["tick"]),x["kind"],x["pc"],int(x["old_raw"]),int(x["value_raw"])) for x in W[:4]]==want and
         all(vals(x,"phase","requested_addr","cpu_addr")==("OP","46d0","46d0") for x in W),
         "global first reader and first overwrite bounded by actual 46D0 publication; prior read excluded")
    for a,b in zip(W,W[1:]):need(int(a["tick"])<int(b["tick"]) and a["value_raw"]==b["old_raw"],
                                  "global reader/write lifetime must remain uninterrupted")
    mark=[
         opread(A,497,34496,"cf9d","44f1",0),opread(A,500,34497,"cfa2","b6",8),
         opread(A,524,40581,"cf9d","44f1",0),opread(A,527,40582,"cfa2","b6",0),
         opread(A,528,40583,"cfa5","46d0",52),opread(A,529,40583,"cfa5","1c",0),
         opread(A,530,40583,"cfa5","1c",0,"W",0),opread(A,531,40583,"cfa5","1d",0,"W",0),
         opread(A,534,40584,"cfaa","ead7",10),opread(A,540,40588,"cfbd","46d1",0,"W",0),
         opread(A,558,40595,"cfd9","46d1",0),opread(A,560,40596,"cfde","1c",0),
         opread(A,561,40596,"cfde","6002",0,"W",0)]
    need(vals(st(34497),"requested_pc","exec_pc","next_pc")==("cfa2","cfa2","cfbd") and
         not any(x["kind"]=="R" and x["cpu_addr"]=="46d0" and 34496<=int(x["step"])<=34506 for x in A) and
         vals(st(40582),"exec_pc","next_pc")==("cfa2","cfa5") and
         dec(st(40583),"r1c_before","r1c_after","ram44f1_before","ram46d0_before")== (0,0,0,52),
         "skip earlier branch, first actual read has zero other operand, no proof of nonzero downstream effect")
    for w,x in ((W[1],detail["knot"]["native_46D0"]),(W[2],mark[4]),(W[3],detail["between_columns"]["native_46D0"])):
        need(all(x[k]==v for k,v in w.items() if k!="seq"),"global watched lane joins actual detailed native row")
    need([a["event"] for a in B]==["OPEN_829E_KNOT","CLOSE_829E_KNOT_WRITE","OPEN_PRE_FIRST_46D0_READER",
         "CLOSE_46D0_READER_PASS","OPEN_PRE_FIRST_46D0_READER","CLOSE_46D0_READER_PASS","OPEN_D5B8_COMPETING_FLOW",
         "D5BC_RETURN_SEQUENTIAL_R1A","OPEN_829E_NEXT","D5_COMPETING_FIRST_R1A_REDEFINITION","CLOSE_829E_NEXT_WRITE"] and
         all(int(a["step"]) in I for a in B),"scoped mark boundaries, no marker invented for unreached descriptor")
    return {"static_rom_descriptor_links":L,"model_raw_axes":G,"qualified_829E":detail,"global_829E_low_slot_pairs":join["829e"],
        "global_82C0_low_slot_pairs":join["82c0"],"competing_D5BC":{"entry":d5,"actual_descriptor_bytes":d5read,
        "postincrement_register_write":d5reg,"first_later_redefinition":st(41115),"actual_slot_bytes":slot,"actual_d4":ax,
        "actual_cells":dr,"return_q8_8":9782,"compare_rows":compare},"global_46D0_rows_before_through_overwrite":W[:4],
        "first_reader_native_rows":mark,"actual_82C2_entries":0,"actual_82C2_or_82C3_data_accesses":0,
        "82C2_alternate":"STATIC_ALIAS_WITHIN_SAME_ROM; BOUNDED_OBSERVATION_NOT_REACHABILITY",
        "interrupt_entry_detail":{"entry_rows":ent,"observed_step":ir},"not_full_state_or_physical_equivalence":True}

def bind(b,rec,detached):
    need(H(detached)==REC,"externally recorded detached launcher receipt SHA")
    need(H(b)==RAW,"externally recorded immutable raw ZIP SHA, self-rehash cannot refresh")
    z=zipfile.ZipFile(io.BytesIO(b));l=z.infolist()
    need(len(l)==len({x.filename for x in l})==18 and {x.filename for x in l}==
         {"SHA256SUMS.txt",*EXTRAS,*("native/"+n for n in NATIVE)} and
         sum(x.file_size for x in l)<=2*1024*1024 and not any(stat.S_ISLNK(x.external_attr>>16) for x in l) and z.testzip() is None,
         "bounded archive and exact source roles")
    f={x.filename:z.read(x) for x in l if x.filename!="SHA256SUMS.txt"}
    m=z.read("SHA256SUMS.txt").decode().splitlines()
    need(len(m)==len(f) and dict(l.split("  ",1)[::-1] for l in m)=={n:H(v) for n,v in f.items()} and
         f["receipt.json"]==detached and rec["capture_members"]=={n:desc(f["native/"+n]) for n in NATIVE} and
         rec["stdout"]==desc(f["worker.stdout"]) and f["worker.stdout"]==f["native/summary.txt"],
         "detached supervisor receipt binds every native role and exact terminal stdout")
    return f

def audit(a):
    db=pin(a.receipt,REC,8192);rec=js(db)
    raw=pin(a.raw,RAW,256*1024);f=bind(raw,rec,db)
    rr=pin(a.rom,ROM,32768);mm=pin(a.mask,MASK,8192)
    t=rec["terminal"]
    need(len(rr)==32768 and len(mm)==8192 and rec["profile"]==PROFILE and
         rec["schema"]=="motronic405-f838-stock-passive-receipt.v1" and rec["mode_at_capture"]=="FRESH_STOCK_VM_READ_ONLY" and
         rec["exit_code"]==0 and rec["one_process"] is True and type(rec["pid"]) is int and rec["pid"]>0 and
         (rec["finished_ns"]>rec["started_ns"] and rec["elapsed_monotonic_ns"]>0) and
         re.fullmatch(r"f838run-[0-9a-f]{32}",rec["run_id"]) and re.fullmatch(r"[0-9a-f]{48}",rec["launch_nonce"]),
         "exact frozen historical capture identity; audit cannot certify a fresh new process")
    rsrc={"historical_idle_zip":OLD,"historical_b25_member":OLD_MEMBER,"historical_b25_member_sha256":OLD_MEMBER_SHA,
          "static_dual_reference_zip":STATIC,"DOT49":DOT49,"DOT51":DOT51,"full_dot51_tape_sha256":FULL}
    need(rec["source_identity"]==rsrc and
         rec["input_identity"]=={"rom":desc(rr),"mask":desc(mm),"worker":desc(f["f838_stock_observer"]),"sensor_tape":desc(f["input_tape.csv"])} and
         H(f["f838_stock_observer"])==WORKER and H(f["f838_stock.cpp"])==WRAPPER and
         rec["originals_after"]=={"rom":desc(rr),"mask":desc(mm)} and
         rec["scope"]=={"external_transport":False,"forced_guest_state":False,"only_fixed_sensor_prefix":True,
              "physical_hardware":False,"read_only_stock_model":True,"read_substitution":False},"source/ROM/worker pins and no treatment")
    need(t==dict(x.split("=") for x in f["native/summary.txt"].decode("ascii").split()) and
         t["steps"]=="137706" and t["requested_tick"]==str(STOP) and t["terminal_tick"]=="1800028" and t["applied"]=="594/594" and
         t["status"]=="complete" and all(t[k]=="0" for k in ("uart_output","reset","watchdog","HSI_lost","HSI_late","HSO_overwrite",
          "overruns","collisions","data_low_82C2","lookup_low_82C2","lookup_entries_82C2")) and
         all(t[k]=="1" for k in ("rom_bytes_unchanged","mask_bytes_unchanged","no_uart_client")),
         "actual bounded terminal, no reset/UART or treatment")
    with zipfile.ZipFile(io.BytesIO(pin(a.dot49,DOT49,4*1024*1024))) as z:
        core=read_arch(a,"coord47/candidate/core58.inc",z,CORE,108298)
        read_arch(a,"coord47/deps/board.inc",z,BOARD,1666)
    with zipfile.ZipFile(io.BytesIO(pin(a.dot51,DOT51,4*1024*1024))) as z:
        full=read_arch(a,"coord51/scenario_final.csv",z,FULL,900093)
    core_diff_verified=None
    if a.instrumented_core:
        x=pin(a.instrumented_core,INST,128*1024)
        for before,after,n in [
             (b"",b"// Host-only observers. Exact guest ROM, mask, branch, state and access results are unchanged.\nvoid (*f425_byte_observer)(u64,u16,u16,u16,u8,u8,bool)=nullptr;\nvoid (*f425_opcode_observer)(u64,u16)=nullptr;\n",1),
             (b"",b"const u16 requested=a;",2),
             (b"return a==0?0:mem[a];",b"const u8 raw=a==0?0:mem[a];\nif(f425_byte_observer)f425_byte_observer(cycles,PPC,requested,a,raw,raw,false);\nreturn raw;",1),
             (b"if(a && (a<0x2000 || (a>=0x4000 && a<0x8000))) mem[a]=v;",b"if(a && (a<0x2000 || (a>=0x4000 && a<0x8000))){\nconst u8 old=mem[a];mem[a]=v;\nif(f425_byte_observer)f425_byte_observer(cycles,PPC,requested,a,old,v,true);\n}",1),
             (b"",b"\tif(f425_opcode_observer)f425_opcode_observer(cycles,PPC);\n",2)]:
            need(x.count(after)==n,"only exact pre-agreed passive instrumentation changed")
            x=x.replace(after,before)
        need(x==core,"removing passive hooks gives byte-exact accepted CPU")
        core_diff_verified=INST
    with zipfile.ZipFile(io.BytesIO(pin(a.static,STATIC,32*1024))) as z:
        sta=js(z.read("report.json"))["profiles"]["B25"]
        need(sta["sha256"]==ROM and sta["descriptors"]["829E"]["word"]=="20BA" and
             sta["descriptors"]["82C2"]["word"]=="00BA","read separate static B25 source without relabeling")
    with zipfile.ZipFile(io.BytesIO(pin(a.old,OLD,2*1024*1024))) as z:
        old=rows(read_arch(a,OLD_MEMBER,z,OLD_MEMBER_SHA,188360))
    hist=[{k:x[k] for k in ("cycle","pc","cd","d2","r49","ram46d0_after")} for x in old
          if x["cycle"] in ("369170","371198","517496")]
    need([vals(x,"cycle","pc","cd","d2","r49","ram46d0_after") for x in hist]==
         [("369170","b86f","33","30","8","0"),("371198","b880","33","30","52","52"),("517496","b880","33","56","69","69")],
         "historical context agrees on publication, but is not the native reader or new session")
    tape=b"".join(l for l in full.splitlines(keepends=True) if int(l.split(b";")[0])<STOP)
    need(tape==f["input_tape.csv"] and H(tape)==TAPE and len(tape)==9100,"exact noncontact stock input tape from separate archive")
    outs={n:rows(f["native/"+n+".csv"]) for n in NAMES}
    ap=outs["applied_inputs"]
    sched=[x.decode("ascii").strip().split(";") for x in tape.splitlines()]
    need(len(ap)==len(sched)==594 and Counter(x[1] for x in sched)==Counter({"ADC":8,"BOARD":1,"HSI":580,"P23":5}) and
         all((str(i),x[0],x[0],*x[1:])==vals(y,"seq","requested_tick","applied_tick","kind","index","raw")
             for i,(x,y) in enumerate(zip(sched,ap),1)),
         "entire sensor prefix consumed same exact model t, not UI echo, no host UART")
    sem=chronology(outs,rr,mm); rejects={}
    def rej(label,call,reason):
        try:call()
        except ValueError as e:need(reason in str(e),"unrelated negative result: "+str(e));rejects[label]=str(e)
        else:raise ValueError("unexpectedly accepted changed "+label)
    def trial(n,i,k,v):
        x=copy.deepcopy(outs);x[n][i-1][k]=v;return chronology(x,rr,mm)
    rej("postincrement mislabeled as a new real 82C2 entry",lambda:trial("lookup_entries",92,"descriptor_r1a","82c2"),"no actual 82C2")
    rej("F988 pointer alias attributed to a different entry epoch",lambda:trial("lookup_entries",36,"descriptor_r1a","82c0"),"slot/operand association")
    def neighbor():
        q=copy.deepcopy(outs)
        q["native_access"][350]["cpu_addr"]=q["native_access"][350]["requested_addr"]="f85b"
        need(rr[0xf85b-0x8000]==32,"fixture needs neighboring same-RAW node")
        return chronology(q,rr,mm)
    rej("different same-valued ROM cell",neighbor,"exact native operand")
    rej("false first reader despite an earlier branch bypass",lambda:trial("native_steps",161,"next_pc","cfa5"),"skip earlier branch")
    rej("write occurrence reordered as the first read",lambda:trial("46d0_lifetime",3,"kind","W"),"global first reader")
    rej("different externally trusted capture bytes",lambda:bind(raw+b" ",rec,db),"immutable raw ZIP")
    return {"status":"PASS_INDEPENDENT_OFFLINE","archive_sha256":RAW,"frozen_receipt_sha256":REC,
         "native_crc_archive_roles":18,"payload_sha_inventory_rows":17,"run_id_at_capture":rec["run_id"],
         "source_pins":rsrc,"passive_core_diff_verified_sha256":core_diff_verified,"detached_pid_at_capture":rec["pid"],
         "native_counts":{"retired_steps":137706,"sparse_steps":432,"sparse_byte_accesses":1403,
           "descriptor_entries":601,"descriptor_census_bytes":96,"global_46d0_bytes":29,"tape_consumed":594,"overshoot":9},
         "historical_same_pin_comparison":hist,"all_native_members_sha256":rec["capture_members"],"forensics":sem,
         "configured_model_cycles_only":True,"external_transport":False,"new_VM_runs_by_auditor":0,"negative_tests":rejects}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("raw","receipt","rom","mask","dot49","dot51","static","old"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--instrumented-core",type=Path)
    print(json.dumps(audit(p.parse_args()),sort_keys=True,indent=2))
if __name__=="__main__":main()

