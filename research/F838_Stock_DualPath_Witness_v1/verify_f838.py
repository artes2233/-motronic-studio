#!/usr/bin/env python3
"""Reconstruct F838 stock lookup and 46D0 lifetimes from frozen evidence. No VM."""
from collections import Counter,defaultdict
from fractions import Fraction
from bisect import bisect_right
from pathlib import Path
import argparse,csv,hashlib,io,json,re,zipfile

ZIP="8d098ea3032431cacd425a39958a8e32671068034e64f319dfa547d757749303"
REC="b61c4674bf16ef7ce0188c2daf97d8807c48d647bbee6fcf5b4d33706e3ebb29"
WORKER="d8b262507e5abc7af8b4984692a90bc4ec2f5b3af5445d61e3c40f41b5dd47f1"
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
TAPE="71b61fbb9275a86bc9c30ae42dc0ec4d26fe168e5774a0e315a2f907710f35a5"
OLD="1749bbf8e15dfa9af2c860979c1cd5a8d21674230c00383dcd84c5164c3e980d"
TRACE="4c361c4c87dc0036986bac612bf436ac81d9a59b1ac252e72caf18fe836549af"
STATIC="ede7cce4d9332d14cfc5766a2602cbca62d0b3acb267418b1cec46be3e002300"
DOT49="562c23131ea6e72b30d449ad5f70b9ac1956be9b29dee52c31da5fa7a4c9138b"
DOT51="8683c731ddb2bdc6288a9c9b57294fccc9383a5323c783596ce69661cd291fe3"
FULL="b90a5dc1cd9d51ebc4bd0c405184242366ac2c598625d1b10601ac982d072d89"
PROFILE="B25_7951_F838_STOCK_DOT51_PREFIX_NO_UART"
TRACE_NAME="native_b25/idle_upstream.csv"
CAP={"native_steps.csv":3145728,"native_access.csv":3145728,"descriptor_census.csv":524288,
     "46d0_lifetime.csv":524288,"lookup_entries.csv":262144,"boundaries.csv":8192,"applied_inputs.csv":65536,"summary.txt":4096}
SIZES={**{"native/"+n:z for n,z in CAP.items()},"receipt.json":12000,"worker.stdout":8192,"f838_stock_observer":524288,
       "prepare_stock.py":8192,"f838_stock.cpp":20000,"source_pins.txt":4096,"capture_once.py":15000,"input_tape.csv":9100,
       "README_RU.md":8192,"SHA256SUMS.txt":12000}
TERM=dict(z.split("=",1) for z in ("status=complete steps=137706 requested_tick=1800019 terminal_tick=1800028 applied=594/594 "
   "ADC=8 BOARD=1 HSI=580 P23=5 steps_observed=432 bytes_observed=1403 descriptor_rows=96 lookup_entries=601 data_low_82C2=0 "
   "lookup_low_82C2=0 lookup_entries_82C2=0 lookup_low_829E=11 lookup_entries_D5BC_82C0=8 first_pub_46D0_seq=2 first_46D0_read_seq=3 "
   "first_46D0_overwrite_seq=4 native_46D0_rows=29 no_uart_client=1 uart_output=0 reset=0 watchdog=0 HSI_lost=0 HSI_late=0 "
   "HSO_overwrite=0 overruns=0 collisions=0 rom_bytes_unchanged=1 mask_bytes_unchanged=1").split())
def need(q,msg):
    if not q:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def item(b):return {"bytes":len(b),"sha256":sha(b)}
def sealed(p,cap,pin):
    with Path(p).open("rb") as f:b=f.read(cap+1)
    need(len(b)<=cap and sha(b)==pin,"EXTERNAL_SOURCE_SHA:"+Path(p).name)
    return b
def uniq(p):
    d={}
    for k,v in p:need(k not in d,"DUPLICATE_JSON_KEY");d[k]=v
    return d
def j(b):return json.loads(b,object_pairs_hook=uniq)
def rd(b):
    r=csv.DictReader(io.StringIO(b.decode("ascii")),delimiter=";")
    need(r.fieldnames and len(r.fieldnames)==len(set(r.fieldnames)),"CSV_FIELDS")
    x=list(r);need(all(None not in a and None not in a.values() for a in x),"CSV_WIDTH");return x
def d(x,n):return int(x[n])
def h(x,n):return int(x[n],16)
def raw(x):return d(x,"value_raw")
def word(r):return sum(v<<(8*i) for i,v in enumerate(r))
def record_old(p):
    with zipfile.ZipFile(io.BytesIO(sealed(p,2*1024*1024,OLD))) as z:
        need(z.getinfo(TRACE_NAME).file_size==188360,"ARCHIVED_MEMBER_SIZE")
        b=z.read(TRACE_NAME);need(sha(b)==TRACE,"ARCHIVED_MEMBER_PIN")
    keys=(7,8,10,11,15,16,17,18)
    return {i:v for i,v in enumerate(rd(b),2) if i in keys}
def open_capture(p):
    with zipfile.ZipFile(io.BytesIO(sealed(p,1024*1024,ZIP))) as z:
        iv=z.infolist();need(len(iv)==len(SIZES)==18 and {x.filename for x in iv}==set(SIZES),"EXACT_CAPTURE_ROLES")
        need(all(0<x.file_size<=SIZES[x.filename] and x.compress_type==zipfile.ZIP_DEFLATED for x in iv),"ZIP_BOUNDED_ROLES")
        need(z.testzip() is None,"ZIP_CRC");f={n:z.read(n) for n in SIZES}
    inv={}
    for x in f["SHA256SUMS.txt"].decode().splitlines():
        h0,n=x.split("  ",1);need(n not in inv,"EXACT_INVENTORY");inv[n]=h0
    need(inv=={n:sha(b) for n,b in f.items() if n!="SHA256SUMS.txt"},"ZIP_INVENTORY_HASH")
    return f
def bind(f,rom,mask):
    r=f["receipt.json"];need(sha(r)==REC,"EXTERNAL_DETACHED_RECEIPT")
    o=j(r)
    need((o["schema"],o["profile"],o["mode_at_capture"],o["one_process"],o["exit_code"],o["terminal"])==
         ("motronic405-f838-stock-passive-receipt.v1",PROFILE,"FRESH_STOCK_VM_READ_ONLY",True,0,TERM),"STOCK_ONLY_TERMINAL")
    need(o["pid"]>0 and 0<o["finished_ns"]-o["started_ns"]<25_000_000_000 and
         0<o["elapsed_monotonic_ns"]<25_000_000_000 and re.fullmatch("f838run-[a-f0-9]{32}",o["run_id"]) and
         re.fullmatch("[a-f0-9]{48}",o["launch_nonce"]),"EXACT_NEW_RUN_IDENTITY")
    need(o["source_identity"]=={"historical_idle_zip":OLD,"historical_b25_member":TRACE_NAME,"historical_b25_member_sha256":TRACE,
                                "static_dual_reference_zip":STATIC,"DOT49":DOT49,"DOT51":DOT51,"full_dot51_tape_sha256":FULL},
         "PINNED_PARENT_ARCHIVES")
    need(o["scope"]=={"read_only_stock_model":True,"only_fixed_sensor_prefix":True,"read_substitution":False,
         "physical_hardware":False,"external_transport":False,"forced_guest_state":False},"STRICT_READ_ONLY_SCOPE")
    need((len(rom),sha(rom),len(mask),sha(mask),sha(f["input_tape.csv"]),sha(f["f838_stock_observer"]))==
         (32768,ROM,8192,MASK,TAPE,WORKER),"EXACT_FULL_PROFILE_AND_TAPE")
    need(o["input_identity"]=={n:item(b) for n,b in {"rom":rom,"mask":mask,"sensor_tape":f["input_tape.csv"],
         "worker":f["f838_stock_observer"]}.items()} and o["originals_after"]=={"rom":item(rom),"mask":item(mask)},
         "ORIGINAL_STOCK_POST_AND_INPUT_CHECK")
    need(o["capture_members"]=={n:item(f["native/"+n]) for n in CAP},"EXACT_NATIVE_CAPTURE_MEMBER_HASH")
    need(f["worker.stdout"]==f["native/summary.txt"] and o["stdout"]==item(f["worker.stdout"]) and
         dict(x.split("=",1) for x in f["worker.stdout"].decode("ascii").split())==TERM,"EXACT_TERMINAL_NATIVE_STDOUT")
    return o
def limbs(f,rom,mask):
    st=rd(f["native/native_steps.csv"]);mem=rd(f["native/native_access.csv"]);by={}
    ro=defaultdict(list);prev=None;irq=[]
    for i,step in enumerate(st,1):
        n=d(step,"step");a=d(step,"tick_before");b=d(step,"tick_fetch");c=d(step,"tick_after")
        need(d(step,"seq")==i and n not in by and (not prev or n>d(prev,"step")) and 0<=a<=b<c<=1800028,
             "DETAILED_PC_STEP_CURSOR")
        if prev and n==d(prev,"step")+1:
            need(step["tick_before"]==prev["tick_after"] and step["requested_pc"]==prev["next_pc"],"NATIVE_PC_TIME_LINK")
        by[n]=step;prev=step
    old=(-1,-1)
    for i,a in enumerate(mem,1):
        n=d(a,"step");t=d(a,"tick");s=by[n];p=h(a,"cpu_addr")
        need(d(a,"seq")==i and (n,t)>=old and s["scope_mask"]==a["scope_mask"] and a["requested_addr"]==a["cpu_addr"] and
             a["kind"] in ("R","W") and 0<=raw(a)<256 and 0<=d(a,"old_raw")<256,"PASSIVE_BYTE_CURSOR")
        if a["phase"]=="ENTRY":
            need(d(s,"tick_before")<=t<=d(s,"tick_fetch") and d(s,"tick_fetch")!=d(s,"tick_before"),"IRQ_PREFETCH_NOT_LUT")
            irq.append(a)
        else:
            need(a["phase"]=="OP" and a["pc"]==s["exec_pc"] and d(s,"tick_fetch")<=t<d(s,"tick_after"),"BYTE_ACCESS_REAL_OPCODE")
            ro[n].append(a)
        if a["kind"]=="R":
            need(raw(a)==d(a,"old_raw"),"NO_READ_SUBSTITUTION")
            if p>=32768:need(raw(a)==rom[p-32768],"ORIGINAL_ROM_BYTE_EXACT")
            if 8192<=p<16384:need(raw(a)==mask[p-8192],"ORIGINAL_MASK_BYTE_EXACT")
        else:need(p<8192 or 16384<=p<32768,"NO_ORIGINAL_IMAGE_WRITE")
        old=(n,t)
    need((len(st),len(mem),len(irq))==(432,1403,8),"NATIVE_EXEC_ACCESS_COUNTERS")
    return st,mem,by,ro,irq
def prove(f,rom,mask,old):
    for b0,base,x in (
      (rom,32768,{0xb86f:"39b609",0xb872:"a19e821a",0xb876:"efc47d",0xb880:"c701d04649",0xd5b8:"a1c0821a",
                  0xd5bc:"ef7e60",0xd5bf:"9849d2",0xcf9d:"af01f1441c",0xcfa2:"3bb618",0xcfa5:"7f01d0461c",
                  0xcfbd:"c701d1461d",0xcfd9:"b301d1461c",0xcfde:"c70102601c"}),
      (mask,8192,{0x3640:"a21b48",0x364f:"41fe1f484c",0x3654:"646e4c",0x3657:"a24c4c",0x365a:"3d4908",
                  0x36a9:"b25051",0x36a2:"645648"})):
        for a,v in x.items():need(b0[a-base:a-base+len(v)//2].hex()==v,"ORIGINAL_OPCODE_BOUND:"+hex(a))
    def rb(p,n=1):return rom[p-32768:p-32768+n]
    stockword=lambda p:word(rb(p,2))
    need((stockword(0x829e),stockword(0x82c0),stockword(0x82c2),stockword(0xf986),stockword(0xf988))==
         (0x20ba,0xb8,0xba,0xf82e,0xf838),"STATIC_SAME_SLOT_NOT_SAME_DESCRIPTOR")
    st,mem,by,ro,irq=limbs(f,rom,mask)
    def op(n,pc,k,*addr):
        need(h(by[n],"exec_pc")==pc,"ACTUAL_OPCODE_PIN:"+hex(pc))
        r=[]
        for p in addr:
            x=[z for z in ro[n] if z["kind"]==k and h(z,"cpu_addr")==p]
            need(len(x)==1,"EXACT_ACTUAL_OPERAND:"+hex(pc)+":"+hex(p));r+=x
        return word(raw(z) for z in r),r
    def expect(x,w,why):
        v,r=op(*x);need(v==w,why);return r
    def file(n):return rd(f["native/"+n])
    l=file("lookup_entries.csv");c=file("descriptor_census.csv")
    need([d(x,"seq") for x in l]==list(range(1,602)) and [d(x,"seq") for x in c]==list(range(1,97)) and
         all(x["actual_pc"]=="363d" for x in l) and
         all(d(a,"step")<d(b,"step") and d(a,"tick")<d(b,"tick") for a,b in zip(l,l[1:])),"NATURAL_LOOKUP_CENSUS_ORDER")
    need(not any(h(x,"descriptor_r1a")==0x82c2 for x in l) and
         not any(h(x,"requested_addr") in (0x82c2,0x82c3) or h(x,"cpu_addr") in (0x82c2,0x82c3) for x in c),
         "NO_82C2_DATA_READ_OR_LOOKUP_IN_THIS_EXACT_BOUNDS")
    count=Counter(h(x,"cpu_addr") for x in c)
    need(count=={0x829e:11,0x829f:11,0xf988:11,0xf989:11,0x82c0:8,0x82c1:8,0xf986:8,0xf987:8,0x82c4:10,0x82c5:10} and
         all(x["phase"]=="OP" and h(x,"requested_addr")==h(x,"cpu_addr") and
             d(x,"raw")==rb(h(x,"cpu_addr"))[0] and x["pc"] in ("3640","3657") for x in c),"CENSUS_PHYSICAL_ADDRESS_COUNTS")
    d5=[x for x in l if h(x,"prev_pc")==0xd5bc]
    p2=[x for x in l if h(x,"descriptor_r1a")==0x829e]
    need(len(d5)==8 and all(h(x,"descriptor_r1a")==0x82c0 and x["stack_return"]=="d5bf" for x in d5) and
         len(p2)==11 and all(x["prev_pc"]=="b876" and x["stack_return"]=="b879" for x in p2),
         "SEPARATE_NATIVE_CALLER_AND_RETURN_CENSUS")
    axes=rb(0xf838,84)
    xs=[256-sum(axes[n:10]) for n in range(2,10)];ys=[256-sum(axes[n:20]) for n in range(12,20)]
    need(axes[:2]==bytes((205,8)) and axes[10:12]==bytes((210,8)) and xs==[15,25,30,37,50,75,125,155] and
         ys==[30,55,80,91,104,120,133,157],"EXACT_F838_8X8_GEOMETRY")
    cs=[]
    for band,w in [
     (1,(30312,30314,30316,30320,30321,30322,30323,30326,30369,30465,30466,30467,30470,30,13458,0,52,
         [(351,0x36f0,0xf85c,32),(448,0x36f0,0xf864,80)])),
     (2,(41114,41116,41118,41122,41123,41124,41125,41128,41171,41246,41247,41248,41251,56,17676,52,69,
         [(1265,0x36fc,0xf85e,57),(1270,0x3703,0xf85d,48),(1293,0x3722,0xf85d,48),
          (1329,0x36fc,0xf866,112),(1334,0x3703,0xf865,96),(1357,0x3722,0xf865,96)]))]:
        opstart,caller,decoded,masker,adder,deref,branch,xr,yr,mul,div,finish,pub,y,q,oldraw,newraw,cells=w
        need(h(by[opstart],"exec_pc")==0xb86f and by[opstart]["next_pc"]=="b872" and
             h(by[caller],"exec_pc")==0xb876 and by[caller]["next_pc"]=="363d" and d(by[caller],"r1a_before")==0x829e and
             by[branch]["next_pc"]=="3665","ACTUAL_2D_BRANCH_AND_DESCRIPTOR")
        route=[]
        for p,v0 in [((decoded,0x3640,"R",0x829e,0x829f),0x20ba),((masker,0x364f,"W",0x4c,0x4d),0xba),
                     ((adder,0x3654,"R",0x6e,0x6f),0xf8ce),((adder,0x3654,"W",0x4c,0x4d),0xf988),
                     ((deref,0x3657,"R",0xf988,0xf989),0xf838),((xr,0x36a9,"R",0xcd),33),
                     ((yr,0x36a9,"R",0xd2),y)]:
            route+=expect(p,v0,"EXACT_2D_NATIVE_ROUTE")
        rows=[a for a in mem if d(a,"scope_mask")&band and a["kind"]=="R" and 0xf84c<=h(a,"cpu_addr")<0xf88c]
        need([(d(a,"seq"),h(a,"pc"),h(a,"cpu_addr"),raw(a)) for a in rows]==cells,"EXACT_ACTIVE_CELL_READS_NOT_EQUAL_RAW_SUBSTITUTE")
        i=bisect_right(xs,33)-1;k=bisect_right(ys,y)-1
        dr=Fraction(33-xs[i],xs[i+1]-xs[i]);dc=Fraction(y-ys[k],ys[k+1]-ys[k])
        comp=[];qrows=[]
        for row in (i,i+1):
            addr=0xf84c+8*row+k
            a,b=rb(addr,2);qrows.append(a*256+int((b-a)*256*dc))
            for ci,(v0,w0) in enumerate(zip((a,b),(1-dc,dc))):
                matching=[z for z in rows if h(z,"cpu_addr")==addr+ci]
                need(bool(matching)==bool(w0),"ZERO_WEIGHT_ROWS_OR_COLUMNS_NOT_ACTUAL_READS")
                comp.append({"row_index":row,"column_index":k+ci,"cpu_addr":f"{addr+ci:04x}","raw":v0,
                             "column_weight":str(w0),"row_weight":str(1-dr if row==i else dr),"native_reads":matching})
        row_steps=[by[n] for n in ((30424,30459) if band==1 else (41227,41242))]
        need([d(z,"r48_after") for z in row_steps]==qrows,"ACTUAL_PER_ROW_Q8")
        low,high=qrows
        numer,rn=op(mul,0x369c,"R",0x58,0x59);den,rd0=op(div,0x369f,"R",0x5a,0x5b)
        quot,rq=op(div,0x369f,"W",0x48,0x49);qactual,rf=op(finish,0x36a2,"W",0x48,0x49)
        need((numer,den,quot,qactual)==(768,1792,int((high-low)*dr),q) and
             Fraction(numer,den)==dr and qactual==low+quot==d(by[finish],"r48_after"),"EXACT_FULL_NATIVE_Q")
        inner=[x for x in st if d(x,"scope_mask")&band and x["exec_pc"] in ("371c","371f")]
        if band==1:need(not inner,"ZERO_WEIGHT_KNOT_NATIVE_BYPASS")
        else:
            need([x["exec_pc"] for x in inner]==["371c","371f","371c","371f"],"ACTUAL_NONZERO_COLUMN_INTERP")
            for u,v in zip(inner[::2],inner[1::2]):
                a,_=op(d(u,"step"),0x371c,"R",0x50,0x51);b,_=op(d(v,"step"),0x371f,"R",0x54,0x55)
                need((a,b)==(256,6400) and Fraction(a,b)==dc,"NATIVE_COLUMN_WEIGHT")
        ret,retrow=op(pub,0xb880,"R",0x49);wr,wrow=op(pub,0xb880,"W",0x46d0)
        need(ret==wr==newraw==qactual>>8 and d(wrow[0],"old_raw")==oldraw,"B880_ACTUAL_46D0_BYTE")
        cs.append({"scope":band,"cd":33,"d2":y,"row_weight":str(dr),"column_weight":str(dc),"stock_geometry":comp,
                   "row_q8":qrows,"row_q8_step_sources":row_steps,"lookup_route_native":route,"row_math_native":rn+rd0+rq+rf,
                   "q8_full":qactual,"publication_native":retrow+wrow,"publication_tick":d(by[pub],"tick_before"),
                   "published_raw":wr})
    d5proof=[]
    for p,v0 in [
       ((41006,0xd5b8,"W",0x1a,0x1b),0x82c0),((41007,0xd5bc,"W",0xfa,0xfb),0xd5bf),
       ((41009,0x3640,"R",0x82c0,0x82c1),0xb8),((41009,0x3640,"W",0x1a,0x1b),0x82c2),
       ((41015,0x3657,"R",0xf986,0xf987),0xf82e),((41019,0x36a9,"R",0xd4),62),
       ((41049,0x36fc,"R",0xf836),30),((41051,0x3703,"R",0xf835),40),
       ((41056,0x3710,"R",0xf835),40),((41115,0xb872,"W",0x1a,0x1b),0x829e)]:
        d5proof+=expect(p,v0,"D5BC_POSTINCREMENT_NOT_AN_82C2_DEREFERENCE")
    need(by[41016]["next_pc"]=="365d" and by[41061]["r1a_before"]=="33474" and
         (h(by[41061],"exec_pc"),d(by[41061],"r48_before"),d(by[41115],"r1a_before"))==(0xd5bf,9782,33474) and
         [d(z,"step") for z in mem if 41061<=d(z,"step")<=41115 and z["kind"]=="W" and z["cpu_addr"] in ("1a","1b")]==[41115,41115],
         "D5BC_COMPETING_POINTER_OVERWRITE_BEFORE_REUSE")
    one=rb(0xf82e,10)
    one_axis=[256-sum(one[i:6]) for i in range(2,6)]
    one_cells=list(one[6:])
    need(one[:2]==bytes((0xd4,4)) and one_axis==[23,50,117,170] and one_cells==[50,40,30,20],
         "ORIGINAL_F82E_1D_GEOMETRY")
    expected_1d=one_cells[1]*256+int(Fraction(256*(one_cells[2]-one_cells[1])*(62-one_axis[1]),one_axis[2]-one_axis[1]))
    need(expected_1d==d(by[41061],"r48_before")==9782,"F82E_1D_NEGATIVE_INTERPOLATION")
    lifetime=file("46d0_lifetime.csv")
    need(len(lifetime)==29 and [d(z,"seq") for z in lifetime]==list(range(1,30)) and
         all(x["requested_addr"]==x["cpu_addr"]=="46d0" and x["phase"]=="OP" for x in lifetime),"EXACT_46D0_GLOBAL_CENSUS")
    life=lifetime[1:4]
    need([(d(z,"step"),d(z,"tick"),z["kind"],z["pc"],d(z,"old_raw"),raw(z)) for z in life]==
      [(30470,371198,"W","b880",0,52),(40583,507916,"R","cfa5",52,52),(41251,517496,"W","b880",52,69)],
      "FIRST_READER_AND_FIRST_OVERWRITE_IN_ORDER")
    need(by[34497]["next_pc"]=="cfbd" and d(by[34497],"b6_before")==8 and not any(d(z,"step") in range(34496,34507) for z in lifetime)
         and by[40582]["next_pc"]=="cfa5" and d(by[40582],"b6_before")==0,"EARLIER_B6_BYPASS_VS_TRUE_READ")
    downstream=[]
    for p,v0 in [((40581,0xcf9d,"R",0x44f1),0),((40583,0xcfa5,"R",0x46d0),52),
                 ((40583,0xcfa5,"R",0x1c),0),((40583,0xcfa5,"W",0x1c,0x1d),0),
                 ((40588,0xcfbd,"W",0x46d1),0),((40595,0xcfd9,"R",0x46d1),0),
                 ((40596,0xcfde,"W",0x6002),0)]:downstream+=expect(p,v0,"REAL_46D0_CONSUMPTION_ZERO_PRODUCT")
    parity=[]
    for i,n in [(7,30312),(8,30470),(10,34498),(11,34506),(15,40588),(16,40596),(17,41114),(18,41251)]:
        r=old[i];s=by[n]
        need((r["cycle"],r["pc"],r["next"],r["b6"],r["cd"],r["d2"],r["ram46d0"],r["ram46d0_after"],r["ram46d1_after"])==
             (s["tick_before"],s["exec_pc"],s["next_pc"],s["b6_before"],s["cd_before"],s["d2_before"],
              s["ram46d0_before"],s["ram46d0_after"],s["ram46d1_after"]),"HISTORICAL_CONTEXT_NOT_RELABELED_NATIVE")
        parity.append({"archived_physical_line":i,"native_step":n,"tick":d(s,"tick_before"),"pc":s["exec_pc"]})
    tape=[z.split(";") for z in f["input_tape.csv"].decode().splitlines()];app=file("applied_inputs.csv")
    need(len(tape)==len(app)==594 and all(d(z,"seq")==n and [z[k] for k in ("requested_tick","kind","index","raw")]==x and
        0<=d(z,"applied_tick")-int(x[0])<=192 for n,(z,x) in enumerate(zip(app,tape),1)),"EXACT_DOT51_APPLIED_SENSOR_PREFIX")
    return {"observed_829E_2d":cs,"actual_82C2_F838_1d":"NOT_OBSERVED_BOUNDED_PREFIX_ONLY",
            "unbounded_absence_claim":False,"lookup_entries_total":601,"actual_829E_entries":11,"actual_82C2_entries":0,
            "D5BC_counterexample":{"natural_entries":len(d5),"actual_descriptor":"82c0","actual_map":"f82e","actual_axis_D4":62,
             "q8":expected_1d,"actual_F82E_axis_RAW":one_axis,"actual_F82E_stock_cells":one_cells,"returned_PC":"d5bf","R1A_after_lookup_only":"82c2","first_later_overwrite_PC":"b872",
             "actual_witness":d5proof,"not_a_dereference_of_82c2":True},
            "46D0_lifetime":{"publication_first_read_first_overwrite":life,"observed_global_accesses":len(lifetime),
             "earlier_bypass":{"tick":424972,"B6":8},"genuine_consumer_FP_input_44F1":0,
             "native_downstream_zero_product_and_stores":downstream,"no_physical_actuator_claim":True},
            "exact_archive_context_projection":parity,"scope":{"native_prefetch_IRQ_accesses":len(irq),"exact_applied_sensor_prefix_rows":594,
             "physical_units":"UNKNOWN","no_edit_qualification":True}}
def main(a):
    f=open_capture(a.capture);rom=sealed(a.rom,32768,ROM);mask=sealed(a.mask,8192,MASK)
    rc=bind(f,rom,mask)
    return {"status":"PASS","schema":"motronic405-f838-native-forensic-witness.v1","reopen_is_new_run":False,
            "new_VM_runs_in_verifier":0,"capture_zip_sha256":ZIP,"detached_receipt_sha256":REC,"captured_run_id":rc["run_id"],
            "terminal":TERM,**prove(f,rom,mask,record_old(a.old))}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("capture","rom","mask","old"):p.add_argument(n,type=Path)
    print(json.dumps(main(p.parse_args()),indent=2,sort_keys=True,ensure_ascii=True))
