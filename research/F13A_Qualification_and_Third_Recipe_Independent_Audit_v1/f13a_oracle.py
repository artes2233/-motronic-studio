#!/usr/bin/env python3
"""Read-only operand and product provenance oracle for one exact M11 virtual recipe."""
from bisect import bisect_right
from collections import Counter
from fractions import Fraction
import csv, hashlib, io, json, re

ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
TAPE="123026ecaaa6bff96d43cfa69b79e006817145132af8cc5e9d472e149414004d"
M10="8b8112d3e0be1b17ee80d57a0ddc86fc024973d3736714bf8d5efeb5fd15eb93"
M10_RECEIPT="d75b35865b898925dbbc7d7ae9caec501993a3edf0716d923e72cecf8d3efc96"
REQUIRED={"native_access.csv","native_steps.csv","natural_calls.csv","view_events.csv","view_reads.csv",
 "next_call_access.csv","next_call_steps.csv","summary.txt","axis_publications.csv","adc_applied.csv"}
READS=((543,18313652,1375100,"3703"),(570,18313780,1375105,"3710"))
START=18313652
RESTORE=18313792
LIMIT=18470019
H=lambda b:hashlib.sha256(b).hexdigest()

def need(ok,msg):
    if not ok:raise ValueError(msg)

def read_json(b):
    def pairs(v):
        o=dict(v);need(len(o)==len(v),"duplicate JSON keys");return o
    return json.loads(b,object_pairs_hook=pairs,parse_constant=lambda x:need(False,"invalid JSON constant "+x))

def read_csv(b):
    r=csv.DictReader(io.StringIO(b.decode("ascii")),delimiter=";")
    need(r.fieldnames and len(r.fieldnames)==len(set(r.fieldnames)),"duplicate CSV fields")
    data=list(r)
    need(all(None not in x and None not in x.values() for x in data),"ambiguous CSV line")
    return data

def single(a,test,where):
    v=[r for r in a if test(r)]
    need(len(v)==1,where+" must match one exact row")
    return v[0]

def digits(r,*ks):
    return tuple(int(r[k]) for k in ks)

def HEX(r,k):return int(r[k],16)

def blend(a,b,f):return a+int((b-a)*f)

def stock_context(rom,mask):
    need(len(rom)==32768 and H(rom)==ROM and len(mask)==8192 and H(mask)==MASK,"exact B25 + mask hashes")
    def segment(a,n):return rom[a-0x8000:a-0x8000+n]
    masks={0x36fc:"b34c0149",0x3703:"7a4c49",0x3710:"b24c51",0x369c:"6c5848",0x36a2:"645648"}
    stock={0x9a52:"efe89b",0x9a55:"4c481e1c",0x9a59:"0f271c",0x9b9a:"c301d4441e",0x9b9f:"c7014a4620",0xbd37:"a07c1e",0xbd3a:"a00a1c"}
    need(all(mask[a-0x2000:a-0x2000+len(s)//2].hex()==s for a,s in masks.items()) and
         all(segment(a,len(s)//2).hex()==s for a,s in stock.items()),"stock ROM and original read/mul/normalization/sink opcodes")
    slot=0xf8ce+(int.from_bytes(segment(0x8228,2),"little")&0x1ffe)
    need(slot==0xf904 and int.from_bytes(segment(slot,2),"little")==0xf0fc,"exact descriptor -> slot -> table")
    cursor=0xf0fc
    axes=[]
    for reg,n in ((0xcd,16),(0xd2,12)):
        need(segment(cursor,2)==bytes([reg,n]),"correct independent axis encoding")
        jumps=segment(cursor+2,n);v=256-sum(jumps);a=[]
        for d in jumps:a.append(v);v+=d
        need(v==256 and len(set(a))==n,"monotonic axis geometry")
        cursor+=2+n;axes.append(a)
    need(cursor==0xf11c,"exact F0FC byte-body start")
    def coords(a,v):
        if v<=a[0]:return 0,0,Fraction(0)
        if v>=a[-1]:return len(a)-1,len(a)-1,Fraction(0)
        i=bisect_right(a,v);return i-1,i,Fraction(v-a[i-1],a[i]-a[i-1])
    y0,y1,wy=coords(axes[0],33);x0,x1,wx=coords(axes[1],97)
    scope=[cursor+12*y+x for y in (y0,y1) for x in (x0,x1)]
    need(scope==[0xf13a,0xf13b,0xf146,0xf147] and (wy,wx)==(0,Fraction(5,14)),
         "target nonzero weight; not lower-priority equal-valued zero-weight row")
    need([segment(a,1)[0] for a in scope]==[129,128,129,130],"exact neighbor RAW")
    vals={}
    for name,left,sub in (("A_both_original",129,129),("B_one_cell_two_reads",130,130),
            ("incomplete_base_read_only",130,129),("incomplete_subtraction_read_only",129,130)):
        # 36FC reads right, 3703 uses left base, 3710 uses same left to form difference.
        # Native signed integer delta truncates toward zero; CD outer numerator is zero at knot.
        q=256*left+int(256*(128-sub)*wx)
        prod=q*40346;sh=32-prod.bit_length();norm=prod<<sh
        vals[name]={"q8":q,"product_u32":prod,"normalized_u32":norm,"shift":sh,"ram44d4":norm>>16,
           "ram464a":(241-sh+1)&255}
    need([c["q8"] for c in vals.values()]==[32933,33098,33189,32842],"distinct one-operand counterfactuals")
    nx0,nx1,_=coords(axes[1],12)
    clamp=cursor+12*y0+nx0
    need(nx0==nx1 and clamp==0xf134 and segment(clamp,1)==bytes([128]),"post-restore different clamped coordinate")
    return {"cases":vals,"next_clamped_body":clamp,"next_clamped_stock_raw":128,"member_rom":rom}

def group_bytes(a,st,pc,exact):
    rr=[r for r in a if int(r["step"])==st and r["pc"]==pc]
    get=[(r["kind"],HEX(r,"cpu_addr"),int(r["value_raw"])) for r in rr]
    need(get==exact,"native memory operand joins at "+pc+"/"+str(st))
    return [int(r["seq"]) for r in rr]
def wordroles(k,a,v,l):return [(k,a+i,b) for i,b in enumerate(v.to_bytes(l,"little"))]
def step_for(steps,pc,start=None):
    return single(steps,lambda r:r["pc"]==r["requested_pc"]==pc and
                             (start is None or int(r["step"])>=start),
                             "actual executed "+pc)

def exact_phase(s,a,p0,want):
    mul=step_for(s,"9a55",p0);ms=int(mul["step"])
    pre,d3,cd,b6,rb,q=digits(mul,"d2_before","d3_before","cd_before","b6_before","product_before","r48_before")
    need((pre,d3,cd,b6,q)==(want["d2"],want["d3"],33,0,want["q8"]) and rb>>16==want["input_r1e"],
         "actual native selected source axes and R48 operand")
    product=q*(rb>>16)
    need(product==want["product_u32"]==int(mul["product_after"]),"actual native unsigned product")
    mm=group_bytes(a,ms,"9a55",wordroles("R",0x48,q,2)+wordroles("R",0x1e,rb>>16,2)+wordroles("W",0x1c,product,4))
    n=step_for(s,"9a59",ms+1);ns=int(n["step"])
    shift=32-product.bit_length();nor=(product<<shift)&0xffffffff
    need(ns==ms+1 and digits(n,"product_before","product_after","r27_after")== (product,nor,shift)
         and (nor,shift)==(want["normalized_u32"],want["shift"]),"consecutive stock NORML results")
    nn=group_bytes(a,ns,"9a59",wordroles("R",0x1c,product,4)+wordroles("W",0x27,shift,1)+wordroles("W",0x1c,nor,4))
    w=step_for(s,"9b9a",ns+1);b=step_for(s,"9b9f",ns+1)
    ws,bs=digits(w,"step")[0],digits(b,"step")[0]
    final_nor,raw=digits(b,"product_before","r20_before");raw&=255
    need(w["next_pc"]=="9b9f" and ws+1==bs and final_nor==int(w["product_before"])==nor
         and raw==(int(n["r20_before"])-shift+1)&255,"actual digital exponent and normalized high word")
    need((nor>>16,raw)==(want["ram44d4"],want["ram464a"]),"qualified observed sink values")
    need(not any(r["kind"]=="W" and 0x1c<=HEX(r,"cpu_addr")<=0x1f and ns<int(r["step"])<=bs for r in a),
         "no redefinition of normalization pair before the sinks")
    ww=group_bytes(a,ws,"9b9a",wordroles("R",0x1e,nor>>16,2)+wordroles("W",0x44d4,nor>>16,2))
    bb=group_bytes(a,bs,"9b9f",wordroles("R",0x20,raw,1)+wordroles("W",0x464a,raw,1))
    return {"mul_tick":int(mul["tick_before"]),"mul_step":ms,"mul_access_seq":mm,"norm_access_seq":nn,
      "sink_tick":int(w["tick_before"]),"sink_step":ws,"sink_w_access_seq":ww,"sink_b_access_seq":bb,
      "q8":q,"input_r1e":rb>>16,"product_u32":product,"normalized_u32":nor,"r1c":nor&65535,
      "r1e":nor>>16,"shift":shift,"ram44d4":nor>>16,"ram464a":raw}

def post_limits(steps,access,calls,context,before):
    n=single(calls,lambda x:x["call_id"]=="133","immediate subsequent natural call")
    need(digits(n,"d2","d3","cd","b6","r48")== (12,12,33,0,32768) and n["descriptor"]=="8228",
         "next call is a different clamped D2, never F13A reread")
    k=single(steps,lambda r:r["pc"]==r["requested_pc"]=="9a52","first following lookup setup")
    need(digits(k,"tick_before","r1a_before","rw6e_before")== (int(n["lookup_tick"]),0x8228,0xf8ce),
         "next observed call matches natural summary without guessing snapshot")
    ms=int(n["product_step"]);clamp=context["next_clamped_body"]
    raw_next=[r for r in access if RESTORE<int(r["tick"]) and int(k["step"])<=int(r["step"])<ms
         and r["kind"]=="R" and HEX(r,"cpu_addr")==clamp]
    need(raw_next and all(digits(r,"old_raw","value_raw")==(128,128) for r in raw_next)
         and not any(HEX(r,"cpu_addr")==0xf13a for r in access),"subsequent view absent, actual F134 original read, not same read")
    prod=int(n["r48"])*int(n["input_r1e"]);sh=32-prod.bit_length();nor=prod<<sh
    need(prod==int(n["product_after"]),"next natural multiplication input")
    norm=step_for(steps,"9a59",ms+1)
    brexp=(int(norm["r20_before"])-sh+1)&255
    t=exact_phase(steps,access,ms,{"d2":12,"d3":12,"q8":32768,"input_r1e":int(n["input_r1e"]),"product_u32":prod,
        "normalized_u32":nor,"shift":sh,"ram44d4":nor>>16,"ram464a":brexp})
    need(t["mul_tick"]==int(n["product_tick"]) and int(n["lookup_tick"])>before["sink_tick"],
         "later sink is separately fenced by own actual route")
    return {"read_pc_and_access_seq":[[x["pc"],int(x["seq"])] for x in raw_next], "cell":f"{clamp:04X}",
      "raw_cell":128,"D2":12,"same_cell_reread":False,**t}

def compare_roles(b,ctx,treatment):
    need(set(b)==REQUIRED,"one exact set of native material, no archived/missing member substitution")
    r={n:read_csv(b[n]) for n in REQUIRED if n.endswith(".csv")}
    steps,a,calls,e,reads,snext,anext=[r[k] for k in ("native_steps.csv","native_access.csv","natural_calls.csv",
       "view_events.csv","view_reads.csv","next_call_steps.csv","next_call_access.csv")]
    for rows,seq in ((steps,"sequence"),(snext,"sequence"),(a,"seq"),(anext,"seq")):
        start=int(rows[0][seq]);need(start in (0,1) and all(int(q[seq])==i for i,q in enumerate(rows,start)),
            "native ordinal continuity (role-specific, not shared across unrelated CSVs)")
    need([int(x["call_id"]) for x in calls]==list(range(1,134)) and all(x["call_id"]=="132" for x in a+steps)
         and all(x["call_id"]=="133" for x in anext+snext),"exact watch window and product counters")
    rs=ctx["member_rom"]
    changed=[]
    for name,rows in (("target",a),("next",anext)):
        for q in rows:
            ad=HEX(q,"cpu_addr")
            if ad<0x8000:continue
            n=rs[ad-0x8000]
            trial=(int(q["seq"]),int(q["tick"]),int(q["step"]),q["pc"])
            fixed=bool(treatment and name=="target" and trial in READS and ad==0xf13a)
            want=130 if fixed else n
            need(q["kind"]=="R" and HEX(q,"requested_addr")==ad and
                 digits(q,"old_raw","value_raw")== (want,want),
                 "stock address/read invariant outside the two exact F13A effective reads")
            if fixed:changed.append(trial)
    need(changed==list(READS if treatment else ()),"exact two effective reads of one address, not an observer-only change")
    cells=[(int(q["seq"]),q["pc"],q["cpu_addr"],int(q["value_raw"])) for q in a
         if q["kind"]=="R" and int(q["tick"])<18314272 and 0xf11c<=HEX(q,"cpu_addr")<0xf1dc]
    expected=[(538,"36fc","f13b",128),(543,"3703","f13a",130 if treatment else 129),
        (570,"3710","f13a",130 if treatment else 129),(612,"36fc","f147",130),
        (617,"3703","f146",129),(640,"3722","f146",129)]
    need(cells==expected,"exact earlier cells and equal-valued decoys before the product")
    if treatment:
        need([(x["event"],)+digits(x,"tick","step")+(x["pc"],x["cpu_addr"])+
          digits(x,"stock_raw","before_effective","after_effective","effective_view_cells","guest_rom_diff","guest_mask_diff")
          for x in e]==[("APPLY_PRIVATE_DATA_READ_VIEW",START,1375100,"3703","f13a",129,129,130,1,0,0),
             ("RESTORE_PRIVATE_DATA_READ_VIEW",RESTORE,1375106,"3713","f13a",129,130,129,0,0,0)]
          and all(x["call_id"]=="132" for x in e),"exact view restoration interval before subsequent computations")
        need([(int(x["sequence"]),int(x["call_id"]))+digits(x,"source_access_seq","tick","step")+
              (x["pc"],x["requested_addr"],x["cpu_addr"])+digits(x,"stock_raw","effective_raw")
              for x in reads]==[(i,132,s,t,n,pc,"f13a","f13a",129,130) for i,(s,t,n,pc) in enumerate(READS,1)],
             "true stock-byte/effective-value dual evidence joins matching exact native rows")
    else:
        need(not e and not reads,"stock A must have zero expected view markers and guarded effective reads")
    begin=step_for(steps,"9a52")
    need(digits(begin,"tick_before","step","r1a_before","rw6e_before","cd_before","d2_before","d3_before","b6_before")
       ==(18311136,1374900,0x8228,0xf8ce,33,97,10,0),"exact unchanged call132 branch, pointer and axes")
    nose=[x for x in a if x["pc"]=="36a9" and 1374900<=int(x["step"])<1375131 and x["cpu_addr"] in ("cd","d2","d3")]
    need([(int(x["seq"]),x["cpu_addr"],int(x["value_raw"])) for x in nose]==[(62,"cd",33),(398,"d2",97)],
         "actual D2 not D3 read")
    word_ops=ctx["cases"]["B_one_cell_two_reads" if treatment else "A_both_original"]
    q=word_ops["q8"]
    upper_q=blend(129*256,130*256,Fraction(5,14))
    zero=group_bytes(a,1375127,"369c",wordroles("R",0x58,0,2)+wordroles("R",0x48,upper_q-q,2)+wordroles("W",0x48,0,4))
    blend_final=group_bytes(a,1375129,"36a2",wordroles("R",0x56,q,2)+wordroles("R",0x48,0,2)+wordroles("W",0x48,q,2))
    actual=exact_phase(steps,a,1375131,{"d2":97,"d3":10,"input_r1e":40346,**word_ops})
    n=single(calls,lambda x:x["call_id"]=="132","call132 natural summary")
    need(digits(n,"lookup_tick","product_tick","product_step","r48","input_r1e","product_after")==
        (18311136,actual["mul_tick"],actual["mul_step"],q,40346,actual["product_u32"]) and
        RESTORE<actual["mul_tick"]<actual["sink_tick"],"the influence survives restoration until native sink (not rollback)")
    last=step_for(steps,"bd37",actual["sink_step"]);lo=step_for(steps,"bd3a",actual["sink_step"])
    need(int(last["product_before"])==actual["normalized_u32"] and lo["product_before"]==last["product_after"],
        "selected normalized pair has a subsequent new definition, not arbitrary same-valued output")
    soon=[x for x in a if x["kind"]=="W" and actual["sink_step"]<int(x["step"])<=int(lo["step"])
        and HEX(x,"cpu_addr") in range(0x1c,0x20)]
    need([(x["pc"],HEX(x,"cpu_addr")) for x in soon]==[("bd37",0x1e),("bd37",0x1f),("bd3a",0x1c),("bd3a",0x1d)],
        "actual later definition high/low pair fence")
    need(int(last["product_after"])==((int(soon[2]["old_raw"])+int(soon[3]["old_raw"])*256)+
        (int(soon[0]["value_raw"])+int(soon[1]["value_raw"])*256)*65536) and
        int(lo["product_after"])==((int(soon[2]["value_raw"])+int(soon[3]["value_raw"])*256)+
        (int(soon[0]["value_raw"])+int(soon[1]["value_raw"])*256)*65536),"later independent actual high and low values")
    flags=dict(x.split("=",1) for x in b["summary.txt"].decode("ascii").split())
    eq={"status":"complete","steps":"1386771","terminal_tick":"18470020","requested_tick":"18470019","tape_events":"6014/6014",
       "complete_products":"133","tracked_call":"132","rom_bytes_unchanged":"1","mask_bytes_unchanged":"1","no_uart_client":"1",
       "mode":"f13a_fixed_view" if treatment else "stock","view_reads":"2" if treatment else "0",
       "view_events":"2" if treatment else "0","next_call":"133"}
    zeros=("guest_resets","watchdog","HSI_lost","HSO_overwrite","overruns","collisions","internal_uart_bytes")
    need(all(flags.get(k)==v for k,v in eq.items()) and all(flags.get(k)=="0" for k in zeros) and
       (int(flags["native_access_rows"]),int(flags["native_pc_rows"]),int(flags["next_access_rows"]),int(flags["next_steps"]))==
       (len(a),len(steps),len(anext),len(snext)),"complete terminal, zero reported faults, counters count different scopes")
    post=post_limits(snext,anext,calls,ctx,actual)
    return {"target":actual,"later_redefinition":[int(last["product_after"]),int(lo["product_after"])],
      "later_redefinition_steps":[int(last["step"]),int(lo["step"])],"terminal":flags,"next_call":post,
      "nonzero_weights":{"F13A":"9/14","F13B":"5/14"},"zero_weight_actually_read":["F146","F147"],
      "zero_outer_numerator_seqs":zero,"unused_outer_q_delta":upper_q-q,"cell_reads":cells,"view_events":e,"guarded_reads":reads,"final_lut_seqs":blend_final,
      "source_sha256":{k:H(v) for k,v in sorted(b.items())}}
