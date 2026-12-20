#!/usr/bin/env python3
"""Read-only independent analysis of the one recovered M13 F425 stock capture."""
import argparse, collections, csv, io, json, re, zipfile
from bisect import bisect_right
from fractions import Fraction
from pathlib import Path
from native_adc_same_run import H,need,tape_rows

ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
OLDZIP="b3838331456071a80d2e1c496c17cc955d4e6b6b9883d61f3848451e5cd367ea"
OLDCAP="bf3e889a25d05bf407ef9e997f251c415e6203e3550ed3830ff95e83fa044136"
OLDRUN="f425run-ff235351c5cee408418181a27dfb6ba4"
OLDNONCE="efcb9692c590bf3af17b262fd4f5c7793f2fa9d3ff59132c"
OLDRECEIPT="de09bf62e8eef00968a40cac2e320f20ca5c7f88259dd266d52b3a4fe776c703"
DOT49="562c23131ea6e72b30d449ad5f70b9ac1956be9b29dee52c31da5fa7a4c9138b"
SOURCE="91215bb08a072ba1836dfb6ef206d93740f5859b61d9da72d2594f7fa765becc"
FULL="2b1c1ceaaa5eaa44bcde8ae13b481138ce9c2eabaffa8cc39340666efa32885d"
TAPE="2b8a3db9e3339c1a85cd49ac5b6057bce3eac80b3a1aa60201700376ca65fc45"
WORKER="b61b3d64ce5902f0fdabd7c69b202fc686ff277ab8974f4ef402938ab2bd2284"
HORIZON=7200003
OLD={"applied_inputs.csv":"34a3eee75867b3b5403d3755f07852ee5cf1173860bf613cba231796ea6679cd",
 "native_access.csv":"02b2d3a1deb5cb56394b5e0c0f6db094379595b1d544f64e2e923425826bfe95",
 "native_steps.csv":"fdc46e23486a0ce206ad0b3831fe48109ac80fef9ef0669f8c53c897df2bde23",
 "summary.txt":"c22da171dacfa15a90560b9490cc81c4964ff7f8dce74bdc844373984f3bf4d3",
 "windows.csv":"0da1a94d529e55f7f0545cbe16ca5111470f1c0d6bdb234f0911776c80346c2a"}
SRC_PINS={"f425_readonly.cpp":"feeb63fa1057e53af0daedcad5ccb61a4f4c845abe901169d99ef3ac4ad1b000",
 "prepare.py":"25257b2c8898a9afcd5382c77d54b1d114102007ca18bd54730c0c231f5cf0d8",
 "f425_observer":WORKER,"input_tape.csv":TAPE}
CASES={1:{"arch_lines":[2968,2969,2970,2971,2972,2973,2974,2975,2976],"start":5514416,"lookup":5514472,
           "D2":30,"AD":66,"Q":17314,"first_after_AD":3480,"reads":[(449,"36f0","f482",66),(487,"36f0","f48e",72)]},
       2:{"arch_lines":[3906,3914,3915,3916,3922,3923,3924,3925,3926],"start":7122438,"lookup":7122494,
           "D2":38,"AD":61,"Q":17314,"first_after_AD":4522,"reads":[(2205,"36fc","f483",66),(2210,"3703","f482",66),
             (2233,"3722","f482",66),(2269,"36fc","f48f",72),(2274,"3703","f48e",72),(2297,"3722","f48e",72)]}}
WORD=lambda x:int.from_bytes(bytes(x),"little")
def same(b):return {"bytes":len(b),"sha256":H(b)}
def pin(p,h,c=8*1024*1024):
    with p.open("rb") as u:b=u.read(c+1)
    need(0<len(b)<=c and H(b)==h,"external source hash "+p.name);return b
def rows(b):
    r=csv.DictReader(io.StringIO(b.decode("ascii")),delimiter=";")
    need(r.fieldnames and len(r.fieldnames)==len(set(r.fieldnames)),"native unique CSV columns")
    out=list(r);need(all(None not in a and None not in a.values() for a in out),"all native line fields")
    return out
def d(x,*k):return tuple(int(x[a]) for a in k)
def a(x):return int(x["cpu_addr"],16)
def hex2(x):return f"{x:x}"
def bytes_at(x,n):return list(x.to_bytes(n,"little"))
def val(r):return int(r["value_raw"])
def select(pp,op,lo=None,hi=None,idx=0):
    hits=[x for x in pp if x["exec_pc"]==x["requested_pc"]==op and
          (lo is None or int(x["step"])>=lo) and (hi is None or int(x["step"])<hi)]
    need(len(hits)>idx,"required actual stock PC "+op);return hits[idx]
def old_lookup(b,f):
    ret=rows(b);return {n:{k:ret[n-2][k] for k in f} for n in set(sum([v["arch_lines"] for v in CASES.values()],[]))}
def description(rom,mask):
    need(same(rom)=={"bytes":32768,"sha256":ROM} and same(mask)=={"bytes":8192,"sha256":MASK},"exact B25 firmware images")
    R=lambda at,n:rom[at-32768:at-32768+n]
    M=lambda at,n:mask[at-8192:at-8192+n]
    ops={0xa2c5:"a152821a",0xa3dd:"af0149001c",0xa3e2:"651e0020",0xa3e6:"681c20",0xa3da:"ef6092"}
    std={0x364f:"41fe1f484c",0x3654:"646e4c",0x36f0:"b24c49",0x36fc:"b34c0149",0x3703:"7a4c49",0x369c:"6c5848",0x36a2:"645648",0x3722:"764c49"}
    need(all(R(p,len(v)//2).hex()==v for p,v in ops.items()) and all(M(p,len(v)//2).hex()==v for p,v in std.items()),
        "exact stock branch, arithmetic and native lookup opcodes")
    pointer=lambda q:0xf8ce+(WORD(R(q,2))&0x1ffe)
    x,y=pointer(0x8254),pointer(0x825a)
    need((x,y,WORD(R(x,2)),WORD(R(y,2)))==(0xf942,0xf934,0xf425,0xf337),"two true stock descriptor and slot identities")
    addr=0xf425;axis=[]
    for tag,k in ((0xcd,16),(0xd2,12)):
        need(R(addr,2)==bytes((tag,k)),"correct independently decoded axis")
        s=R(addr+2,k);v=256-sum(s);coord=[]
        for n in s:coord.append(v);v+=n
        need(v==256 and min(s)>0,"positive actual axis differences");axis.append(coord);addr+=k+2
    def itm(g,x):
        i=bisect_right(g,x)-1;return i,Fraction(x-g[i],g[i+1]-g[i])
    k,u=itm(axis[0],66)
    out={}
    for x0 in (30,38):
        n,v=itm(axis[1],x0)
        cell=[addr+i*12+j for i in (k,k+1) for j in (n,n+1)]
        weights=[(1-u)*(1-v),(1-u)*v,u*(1-v),u*v]
        vals=[R(p,1)[0] for p in cell]
        need(addr==0xf445 and cell==[0xf482,0xf483,0xf48e,0xf48f] and vals==[66,66,72,72],
             "independent adjacent addresses match same-valued RAW decoys")
        blend=lambda a,b,w:a+int((b-a)*w)
        z=[256*j for j in vals];q=blend(blend(z[0],z[1],v),blend(z[2],z[3],v),u)
        need(q==17314,"independent stock Q8.8 including truncation")
        out[x0]={"Q":q,"CD_bounds":axis[0][k:k+2],"D2_bounds":axis[1][n:n+2],
            "nonzero_weights":{f"{p:04X}":str(w) for p,w in zip(cell,weights) if w},
            "zero_weight_addresses":[f"{p:04X}" for p,w in zip(cell,weights) if not w],
            "horizontal_fraction":str(v),"outer_fraction":str(u)}
    need(R(0xf337,2)==bytes([0xd4,6]) and 256-sum(R(0xf339,6))==70 and R(0xf33f,1)==bytes([36]),
         "separate F337 data table and D4 clamp")
    return out
def exact_access(s,A,spec):
    data=[q for q in A if q["phase"]=="OP" and q["step"]==s["step"]]
    need([(q["kind"],a(q),val(q)) for q in data]==spec,"native exact ordered register reads/writes at "+s["exec_pc"])
    return [int(x["seq"]) for x in data]
def word_roles(k,p,v,n):return [(k,p+i,w) for i,w in enumerate(bytes_at(v,n))]
def split_phase(pc,bus,mask):
    steps={x["step"]:x for x in pc}
    foreign=collections.defaultdict(list)
    for z in bus:
        s=steps[z["step"]];t=int(z["tick"])
        need(z["case_id"]==s["case_id"] and int(s["tick_before"])<=t<int(s["tick_after"]),
             "native source joins exact case and observed instruction time")
        if z["phase"]=="OP":
            need(s["exec_pc"]==z["pc"] and t>=int(s["tick_fetch"]),"true fetched native opcode on normal access")
        else:
            need(z["phase"]=="ENTRY" and t<=int(s["tick_fetch"]) and s["requested_pc"]!=s["exec_pc"],
                 "pre-fetch IRQ-entry access separated from stale PPC")
            foreign[z["step"]].append(z)
    need(len(foreign)==5,"exact bounded VM interrupt entry set")
    for k,aa in foreign.items():
        x=steps[k];actual=int(x["exec_pc"],16);req=int(x["requested_pc"],16)
        sp=int(x["sp_before"]);vec={0x800c:0x2006,0x8014:0x200a}[actual]
        want=word_roles("R",0x18,sp,2)+word_roles("W",0x18,sp-2,2)+word_roles("W",sp-2,req,2)+word_roles("R",vec,actual,2)
        need([(y["kind"],a(y),val(y)) for y in aa]==want and WORD(mask[vec-8192:vec-8192+2])==actual and
             [y["tick"] for y in aa]==[x["tick_before"]]*6+[x["tick_fetch"]]*2 and
             all(y["pc"]==steps[str(int(k)-1)]["exec_pc"] for y in aa),
            "native stack save and original mask vector justify the exception; not physical IRQ evidence")
    return len(foreign),sum(map(len,foreign.values()))
def evaluate(n,pc,bus,geo,ram):
    cfg=CASES[n];P=[s for s in pc if int(s["case_id"])==n];A=[a for a in bus if int(a["case_id"])==n]
    ns=lambda s:int(s["step"])
    first=select(P,"a2c5");begin=select(P,"a3da",ns(first))
    x=select(P,"a3dd",ns(begin));x2=select(P,"a3e2",ns(x));sub=select(P,"a3e6",ns(x2))
    y=select(P,"a3da",ns(sub));yr=select(P,"a3dd",ns(y));yplus=select(P,"a3e2",ns(yr));ys=select(P,"a3e6",ns(yplus))
    check=select(P,"a383",ns(ys));pub=select(P,"a386",ns(check));after=select(P,"a389",ns(pub));overwrite=P[-1]
    need(d(first,"tick_fetch","cd_before","d2_before","ad_before","af_before","b6_before")== (
        cfg["start"],66,cfg["D2"],cfg["AD"],cfg["AD"],0) and
        d(begin,"tick_fetch","r1a_before","r20_before","r1c_before")== (cfg["lookup"],0x8254,32872,30) and
        begin["next_pc"]=="363d","exact natural gated stock F425 route")
    gate=select(P,"a2c9",ns(first),ns(begin))
    gate_seq=exact_access(gate,A,word_roles("R",0xb6,0,1))
    lut=[s for s in A if ns(begin)<=int(s["step"])<ns(x) and s["phase"]=="OP"]
    need(all(z["kind"]=="R" and int(z["requested_addr"],16)==a(z) and int(z["old_raw"])==val(z)==ram[a(z)-32768]
             for z in A if a(z)>=32768),"actual immutable original external-ROM bytes")
    axis=[z for z in lut if z["kind"]=="R" and z["pc"]=="36a9" and a(z) in (0xcd,0xd2,0xd4)]
    need([(a(z),val(z)) for z in axis]==[(0xcd,66),(0xd2,cfg["D2"])],"actual selected CD and D2 operand, not aliased D4")
    ptr=[z for z in lut if z["kind"]=="R" and a(z) in (0x8254,0x8255,0xf942,0xf943)]
    need([(z["pc"],a(z),val(z)) for z in ptr]==[("3640",0x8254,0x74),("3640",0x8255,0x20),("3657",0xf942,0x25),("3657",0xf943,0xf4)],
         "actual descriptor and ROM slot link, not equal-shaped substitute")
    masked=select(P,"364f",ns(begin),ns(x));base=select(P,"3654",ns(masked),ns(x))
    offset_seq=exact_access(masked,A,word_roles("R",0x48,0x2074,2)+word_roles("W",0x4c,0x2074&0x1ffe,2))
    pointer_seq=exact_access(base,A,word_roles("R",0x6e,0xf8ce,2)+word_roles("R",0x4c,0x74,2)+word_roles("W",0x4c,0xf942,2))
    cell=[z for z in lut if z["kind"]=="R" and 0xf445<=a(z)<0xf505]
    need([(int(z["seq"]),z["pc"],z["cpu_addr"],val(z)) for z in cell]==cfg["reads"],
         "exact selected F425 body source PC/ordinal/address, independent of coincident RAW")
    low=set(int(k,16) for k in geo["nonzero_weights"])
    need(low<={a(z) for z in cell},"all nonzero support really read")
    hm=[z for z in P if ns(begin)<ns(z)<ns(x) and z["exec_pc"] in ("371c","371f")]
    if n==1:
        need(not hm and len(cell)==2 and geo["horizontal_fraction"]=="0","knot30 actually bypasses second-column mixing")
    else:
        need([z["exec_pc"] for z in hm]==["371c","371f","371c","371f"] and geo["horizontal_fraction"]=="4/5",
             "actual two horizontal multiplications with nonzero fraction 8/10")
        for k,z in enumerate(hm):
            w=word_roles("R",0x50,2048,2)+word_roles("R",0x48,0,2) if k%2==0 else \
              word_roles("R",0x54,2560,2)+word_roles("R",0x48,0,4)
            exact_access(z,A,w+word_roles("W",0x48,0,4))
    outer=select(P,"369c",ns(begin),ns(x));den=select(P,"369f",ns(outer),ns(x));q=select(P,"36a2",ns(den),ns(x))
    os=exact_access(outer,A,word_roles("R",0x58,768,2)+word_roles("R",0x48,1536,2)+word_roles("W",0x48,1179648,4))
    ds=exact_access(den,A,word_roles("R",0x5a,2816,2)+word_roles("R",0x48,1179648,4)+word_roles("W",0x48,418+(2560<<16),4))
    qs=exact_access(q,A,word_roles("R",0x56,16896,2)+word_roles("R",0x48,418,2)+word_roles("W",0x48,17314,2))
    need(d(q,"r48_after")== (17314,) and d(x,"r48_before","r1c_after")== (17314,67),"true full Q from mask passed to high-byte consumer")
    def chain(export,plus,minus,hh,v):
        need(ns(plus)==ns(export)+1 and ns(minus)==ns(plus)+1 and d(export,"r1c_after","r20_before")== (hh,v) and
            d(plus,"r20_before","r20_after")== (v,v+30) and d(minus,"r1c_before","r20_before","r20_after")== (hh,v+30,v+30-hh),
            "separate zero-extended R49, +30 immediate, and -lookup in same stock order")
        x=exact_access(export,A,word_roles("R",0x49,hh,1)+word_roles("W",0x1c,hh,2))
        y=exact_access(plus,A,word_roles("R",0x20,v,2)+word_roles("W",0x20,v+30,2))
        z=exact_access(minus,A,word_roles("R",0x1c,hh,2)+word_roles("R",0x20,v+30,2)+word_roles("W",0x20,v+30-hh,2))
        return {"native_access_seqs":[x,y,z],"plus_immediate_tick":int(plus["tick_fetch"]),
            "subtract_tick":int(minus["tick_fetch"]),"R20":[v,v+30,v+30-hh],"high_RAW":hh}
    fst=chain(x,x2,sub,67,32872)
    fw=[z for z in A if ns(y)<=ns(z)<ns(yr) and z["kind"]=="R"];fwd4=[z for z in fw if z["pc"]=="36a9" and a(z) in (0xd2,0xd4)]
    fr=[z for z in fw if z["pc"]=="36f0" and a(z)==0xf33f]
    fptr=[z for z in fw if z["pc"] in ("3640","3657") and a(z) in (0x825a,0x825b,0xf934,0xf935)]
    need(d(y,"r1a_before","r20_before")== (0x825a,32835) and
         [(a(z),val(z)) for z in fwd4]==[(0xd4,62)] and
         [(a(z),val(z)) for z in fr]==[(0xf33f,36)] and
         [(a(z),val(z)) for z in fptr]==[(0x825a,0x66),(0x825b,0),(0xf934,0x37),(0xf935,0xf3)] and
         d(yr,"r48_before")== (9216,),"separate native F337 use-site D4=62; not the prior D2 map")
    other=chain(yr,yplus,ys,36,32835)
    bp=exact_access(check,A,word_roles("R",0xb7,1,1))
    pubseq=exact_access(pub,A,word_roles("R",0x20,61,1)+word_roles("W",0xad,61,1))
    need(d(pub,"ad_before","ad_after","af_before","af_after","r20_before","r20_after")== (cfg["AD"],61,cfg["AD"],cfg["AD"],32829,32829)
         and d(after,"r1a_after")== (0x8284,) and pub["next_pc"]=="a389" and check["next_pc"]=="a386",
         "specific native low-byte AD publication including same-value store; A389 loaddesc only")
    over=cfg["first_after_AD"]
    need(overwrite["exec_pc"]=="bd3d" and not any(z["kind"]=="W" and a(z) in (0x20,0x21) and
         ns(ys)<ns(z)<ns(overwrite) for z in A) and d(overwrite,"r20_before","r20_after")== (32829,over),
         "first later native R20 overwrite fences this proof")
    ls=exact_access(overwrite,A,word_roles("W",0x20,over,2))
    return {"case":n,"seen_axes":{"CD":66,"D2":cfg["D2"],"AD_before":cfg["AD"],"AF_before":cfg["AD"]},
      "original_lookup_tick":cfg["lookup"],"descriptor_word_raw":"2074","masked_offset_raw":"0074","RW6E_base_raw":"F8CE",
      "native_mask_and_pointer_addition":[offset_seq,pointer_seq],"stock_descriptor_access":ptr,"native_axis_reads":axis,
      "original_cell_rows":cell,"horizontal_bracket_nonzero":bool(hm),"outer_mult_access":os,
      "outer_div_access":ds,"Q8_8_writes":qs,"Q8_8":17314,"geometric_weights":geo,"B6_guard_seqs":gate_seq,
      "F425_R20_flow":fst,"following_F337_distinct_D4":fwd4,"F337_first_cell":fr,"F337_R20_flow":other,
      "B7_guard_seqs":bp,"published_AD_native_seqs":pubseq,"published_AD":61,"publish_tick":int(pub["tick_fetch"]),
      "AD_write_changed_value":cfg["AD"]!=61,"AF_unchanged_during_AD_store":True,
      "first_R20_redefinition":{"pc":"BD3D","tick":int(overwrite["tick_fetch"]),"new":over,"native_access_seqs":ls}}
def run(cli):
    p=cli.source
    rj=pin(p/"run/receipt.json",cli.receipt_sha,64*1024);r=json.loads(rj)
    need(r["schema"]=="motronic405-f425-stock-read-only-receipt.v1" and r["profile"]=="B25_7951_F425_STOCK_V3_STEP_ONLY"
      and r["mode_at_capture"]=="FRESH_STOCK_VM_READ_ONLY" and r["exit_code"]==0 and r["one_spawn"] is True
      and 0<r["elapsed_monotonic_ns"]<16*10**9 and r["started_at_ns"]<r["finished_at_ns"] and r["pid"]>0 and
      r["run_id"]!=OLDRUN and r["launcher_nonce"]!=OLDNONCE and cli.receipt_sha!=OLDRECEIPT and
      re.fullmatch(r"f425run-[0-9a-f]{32}",r["run_id"]) and re.fullmatch(r"[0-9a-f]{48}",r["launcher_nonce"]) and
      r["scope"]=={"arbitrary_writer":False,"kline_or_uart_client":False,"originals_unchanged":True,"physical_ecu":False,
      "read_only_stock_model":True,"view_or_mutation":False,"virtual_sensor_input_only":True},"separate recovered actual stock process identity and scope")
    rb=pin(cli.rom,ROM);mb=pin(cli.mask,MASK);g=description(rb,mb)
    pins={n:pin(p/"package"/n,x) for n,x in SRC_PINS.items()}
    seed=pin(cli.fuel,SOURCE).splitlines()
    frame=[x for x in seed if int(x.split(b";",1)[0])<50000000 and not x.startswith(b"5200000;ADC;0;")]
    frame.append(b"5200000;ADC;0;300"); frame.sort(key=lambda x:int(x.split(b";",1)[0]))
    full=b"".join(x+b"\n" for x in frame)
    tb=b"".join(x+b"\n" for x in frame if int(x.split(b";",1)[0])<HORIZON)
    need(len(full)==544296 and H(full)==FULL and tb==pins["input_tape.csv"] and len(tb)==73195 and
      r["input_identities"]=={"rom":same(rb),"mask":same(mb),"sensor_tape":same(tb),"worker":same(pins["f425_observer"])} and
      r["original_images_after"]=={"rom":same(rb),"mask":same(mb)} and r["target_tick"]==HORIZON and
      (r["dot49_base_sha256"],r["fuel_source_tape_sha256"],r["full_v3_step_tape_sha256"],
      r["historical_archive_sha256"],r["historical_trace_member_sha256"])==(DOT49,SOURCE,FULL,OLDZIP,OLDCAP),
      "closed original tape provenance, whole machine pins and unchanged original images")
    with zipfile.ZipFile(io.BytesIO(pin(cli.legacy,OLDZIP))) as z:
        archive=z.read("v3-step-b25/native_ign.csv")
    need(H(archive)==OLDCAP,"prior archived use remains additional attribution, not new process")
    indices=old_lookup(archive,("cycle","pc","exec","next","w20","w20_after","w1a","w1a_after","b49","b49_after","cd","d2","ad","af","ad_after"))
    dpath=p/"run/native"
    need(set(r["capture_members"])==set(OLD)=={x.name for x in dpath.iterdir()},"exact five native roles")
    b={n:pin(dpath/n,v["sha256"]) for n,v in r["capture_members"].items()}
    need({n:same(v) for n,v in b.items()}==r["capture_members"],"external receipt matches all native role lengths and SHA")
    parity={n:H(v)==OLD[n] for n,v in b.items()}
    need(all(parity.values()),"all five recovery payloads must match recorded pre-reconnect known hashes")
    logs=pin(p/"run/worker.stdout",r["worker_stdout"]["sha256"])
    term=dict(t.split("=",1) for t in b["summary.txt"].decode("ascii").split())
    need(same(logs)==r["worker_stdout"] and logs==b["summary.txt"] and term==r["terminal"] and term["status"]=="complete" and
      int(term["terminal_tick"])==7200020 and int(term["steps"])==539079 and term["applied"]=="4613/4613" and
      term["rom_bytes_unchanged"]==term["mask_bytes_unchanged"]==term["no_uart_client"]=="1" and
      all(term[k]=="0" for k in ("uart_output","guest_resets","watchdog","HSI_lost","HSI_late","HSO_overwrite","overruns","collisions")),
      "same externally captured true terminal, completed applied tape, no reported faults")
    feed=tape_rows(tb,HORIZON);native=rows(b["applied_inputs.csv"]);hits=[];lags=collections.Counter();prev=-1
    need(len(feed)==len(native)==4613,"all input tape lines consumed and separate from native observer")
    for n,(src,row) in enumerate(zip(feed,native),1):
        rq,done,ix,raw=d(row,"requested_tick","applied_tick","index","raw")
        need(d(row,"seq")== (n,) and (rq,row["kind"],ix,raw)==
            (src["tick"],src["kind"],src["channel_or_pin"],src["value"]) and rq<=done<=7200020 and done>=prev,
            "native applied input exact event, time, channel and value on same run")
        lags[done-rq]+=1;prev=done
        if row["kind"]=="ADC" and ix==0:hits.append(row)
    need([d(q,"seq","requested_tick","applied_tick","raw") for q in hits]==[(3,0,0,111),(3313,5200000,5200000,300)],
         "native ADC0 apply evidence, not unobserved sensor causality")
    ss=rows(b["native_steps.csv"]);aa=rows(b["native_access.csv"]);ww=rows(b["windows.csv"])
    need((len(ss),len(aa),len(ww))==(1136,3322,2) and all(int(q["seq"])==i for data in (ss,aa) for i,q in enumerate(data,1)),
         "actual independently counted native observer rows, no fabricated pulse time")
    for case in (1,2):
        v=[q for q in ss if int(q["case_id"])==case];w=ww[case-1]
        f,t=d(w,"first_step","terminal_step")
        need([int(q["step"]) for q in v]==list(range(f,t+1)) and all(
            a0["tick_after"]==b0["tick_before"] for a0,b0 in zip(v,v[1:])) and
            v[0]["tick_before"]==w["first_tick"] and v[-1]["tick_after"]==w["terminal_tick"] and
            w["end_pc"]=="bd3d" and w["end_reason"]=="FIRST_R20_WRITE_AFTER_AD_PUBLICATION","continuous bounded native observation windows")
    entry=split_phase(ss,aa,mb);res={n:evaluate(n,ss,aa,g[CASES[n]["D2"]],rb) for n in (1,2)}
    for n,e in res.items():
        old=indices[CASES[n]["arch_lines"][0]]
        need(old["pc"]==old["exec"]=="a3da" and old["next"]=="363d" and
             d(old,"cycle","cd","d2","ad","af")== (e["original_lookup_tick"],66,CASES[n]["D2"],CASES[n]["AD"],CASES[n]["AD"]),
             "exact same archived context but fresh separate execution")
    def mut(seq,**v):return [({**x,**v} if int(x["seq"])==seq else x) for x in aa]
    tests={}
    def negative(name,fn,word):
        try:fn()
        except ValueError as e:need(word in str(e),"wrong negative "+name);tests[name]=str(e)
        else:raise ValueError("unexpected accept "+name)
    negative("same RAW neighbor instead of actual knot byte",lambda:evaluate(1,ss,mut(449,cpu_addr="f483",requested_addr="f483"),g[30],rb),"body source")
    negative("D4 incorrectly supplied to F425 at same value",lambda:evaluate(2,ss,mut(1700,cpu_addr="d4",requested_addr="d4"),g[38],rb),"selected CD and D2")
    negative("false attribution of subtraction byte",lambda:evaluate(2,ss,mut(2349,value_raw="30"),g[38],rb),"ordered register")
    negative("same-value AD store hidden",lambda:evaluate(2,ss,[x for x in aa if x["seq"]!="2804"],g[38],rb),"ordered register")
    negative("pre-fetch interrupt entry promoted to regular LUT data",lambda:split_phase(ss,mut(1228,phase="OP"),mb),"true fetched")
    return {"receipt_sha256":cli.receipt_sha,"lost_first_receipt_not_reused":OLDRECEIPT,"new_run_id":r["run_id"],
      "new_launcher_nonce":r["launcher_nonce"],"recorded_pid":r["pid"],"scope":r["scope"],"deterministic_five_capture_member_matches":parity,
      "capture_members":r["capture_members"],"applied_ADC0_context":hits,"tape_sha256":TAPE,"tape_inputs":len(feed),
      "input_lag_histogram":dict(sorted(lags.items())),"native_model_entry_groups_and_rows":entry,"terminal":term,
      "archived_rows_examined":indices,"cases":res,"negative_tests":tests,"guest_originals_not_mutated":True,
      "physical":False,"input_application_is_not_isolated_control_causality":True,"audit_vm_spawns":0}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("source","rom","mask","fuel","legacy"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--receipt-sha",required=True)
    print(json.dumps(run(p.parse_args()),indent=2,sort_keys=True))
if __name__=="__main__":main()
