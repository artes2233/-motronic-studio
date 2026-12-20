#!/usr/bin/env python3
"""M14 virtual read-only F482 arithmetic and observers. Never invokes a VM."""
from fractions import Fraction
from native_adc_same_run import H,need
import csv,io

ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
TARGET=0xf482
TICK=5516150
POST=5516162
STEP=414806
ACCESS=449

def rows(b):
    r=csv.DictReader(io.StringIO(b.decode("ascii")),delimiter=";")
    need(r.fieldnames and len(set(r.fieldnames))==len(r.fieldnames),"distinct native source columns")
    a=list(r);need(all(None not in x and None not in x.values() for x in a),"full native source rows");return a

def predict(rom,mask):
    need(len(rom)==32768 and H(rom)==ROM and len(mask)==8192 and H(mask)==MASK,"original B25 ROM and mask full hashes")
    rb=lambda a,k:rom[a-32768:a-32768+k]
    mb=lambda a,k:mask[a-8192:a-8192+k]
    need(rb(0x8254,2)==b"\x74\x20" and rb(0xf942,2)==b"\x25\xf4" and rb(0x825a,2)==b"\x66\x00"
       and rb(0xf934,2)==b"\x37\xf3" and mb(0x36f0,3)==b"\xb2\x4c\x49" and
       rb(0xa3e2,4)==bytes.fromhex("651e0020") and rb(0xa3e6,3)==bytes.fromhex("681c20"),
       "original pointer and actual native instruction identities")
    addr=0xf425; axis=[]
    for tag,n in ((0xcd,16),(0xd2,12)):
        need(rb(addr,2)==bytes((tag,n)),"axis source identity and bound")
        v=rb(addr+2,n);u=256-sum(v);grid=[]
        for i in v:grid.append(u);u+=i
        axis.append(grid);addr+=len(v)+2
    y0=axis[0].index(63);y1=axis[0].index(74);x=axis[1].index(30)
    need(addr==0xf445 and (y0,y1,x)==(5,6,1) and addr+y0*12+x==TARGET and addr+y1*12+x==0xf48e
        and rb(0xf482,2)==bytes([66,66]) and rb(0xf48e,2)==bytes([72,72]),
       "one nonzero cell and an equal RAW neighbor are different exact addresses")
    need(rb(0xf337,2)==bytes([0xd4,6]) and 256-sum(rb(0xf339,6))==70 and rb(0xf33f,1)==bytes([36]),
        "separate map F337 can clamp D4=62 to RAW36")
    case={}
    for key,value in (("A",66),("B",67)):
        plus=32872+30
        term=(72-value)*256
        n=(66-63)*256;m=(74-63)*256
        quotient,rem=divmod(n*term,m)
        q=value*256+quotient
        h=q>>8
        after=plus-h;published=after+30-36
        case[key]={"true_stock_raw":66,"single_effective_raw":value,"lower_q8":value*256,
          "upper_q8":72*256,"outer_product":n*term,"outer_numerator":n,"outer_denominator":m,
          "outer_quotient":quotient,"outer_remainder":rem,"q8":q,"r49":h,
          "F425_R20":[32872,plus,after],"conditional_F337_R20_if_same_D4_and_return":[after,after+30,published],
          "conditional_AD_if_same_F337_and_B7":published&255}
    need((case["A"]["q8"],case["B"]["q8"],case["A"]["conditional_AD_if_same_F337_and_B7"],
       case["B"]["conditional_AD_if_same_F337_and_B7"])==(17314,17501,61,60),"independent truncation and low-byte oracle")
    return {"profile":"EXACT_ORIGINAL_B25_MASK_IN_MODEL","target":"F482","equal_raw_wrong_neighbor":"F483",
      "expected_step":STEP,"expected_native_pc":"36f0","expected_in_opcode_tick":TICK,
      "scope_close_tick":POST,"true_address_weight":str(Fraction(8,11)),
      "following_F337_requires_own_native_sources":True,"values":case}

def d(x,*k):return tuple(int(x[i]) for i in k)
def val(x):return int(x["value_raw"])
def wordroles(kind,a,v,n):return [(kind,a+i,k) for i,k in enumerate(v.to_bytes(n,"little"))]
def op_group(A,s,want):
    rr=[r for r in A if r["step"]==s["step"] and r.get("phase","OP")=="OP"]
    need([(x["kind"],int(x["cpu_addr"],16),val(x)) for x in rr]==want and
         all(x["pc"]==s.get("exec_pc",s.get("pc")) for x in rr),"exact native operand memory at step "+s["step"])
    return [int(x["seq"]) for x in rr]
def choose(S,pc,after=0,before=2**31,idx=0):
    w=[r for r in S if r.get("exec_pc",r.get("pc"))==r["requested_pc"]==pc
       and after<=int(r["step"])<before]
    need(len(w)>idx,"source site not found "+pc);return w[idx]

def check_first(A,S,state):
    """Audit first natural stock or private model treatment, not later inferred physical output."""
    a=choose(S,"a3da",414661,before=STEP);peak=choose(S,"36f0",STEP,STEP+1)
    need(d(a,"tick_before","cd_before","d2_before","b6_before","ad_before","af_before","r1a_before")==
         (5514472,66,30,0,66,66,0x8254),"selected natural F425 call context and exact original descriptor")
    need(d(peak,"tick_before","tick_after","r4c_before")== (TICK,POST,TARGET) and peak["next_pc"]=="36f3",
         "exact native vulnerable-to-alias read guard: same address/PC, only specified opcode window")
    out=choose(S,"a3dd",STEP)
    one=[r for r in A if int(r["step"])==STEP and r["kind"]=="R" and 0xf445<=int(r["cpu_addr"],16)<0xf505]
    need(len(one)==1,"single actual logical cell load at this opcode")
    z=one[0]
    need(d(z,"seq","tick")== (ACCESS,TICK) and z["pc"]=="36f0" and
         (z["requested_addr"],z["cpu_addr"],val(z))==("f482","f482",state["single_effective_raw"]),
         "exact F482 native operation and effective RAW, not a neighbor with same stock byte")
    later_rows=[x for x in A if STEP<int(x["step"])<int(out["step"]) and x["kind"]=="R" and 0xf445<=int(x["cpu_addr"],16)<0xf505]
    need([(x["pc"],x["cpu_addr"],val(x)) for x in later_rows]==[("36f0","f48e",72)],"upper row untouched, no second distinct altered cell before publication")
    om=choose(S,"369c",STEP,int(out["step"]));od=choose(S,"369f",STEP,int(out["step"]));qm=choose(S,"36a2",STEP,int(out["step"]))
    prod=state["outer_product"];q=state["outer_quotient"];rem=state["outer_remainder"];low=state["lower_q8"]
    k0=op_group(A,om,wordroles("R",0x58,768,2)+wordroles("R",0x48,state["upper_q8"]-low,2)+wordroles("W",0x48,prod,4))
    k1=op_group(A,od,wordroles("R",0x5a,2816,2)+wordroles("R",0x48,prod,4)+wordroles("W",0x48,q+(rem<<16),4))
    k2=op_group(A,qm,wordroles("R",0x56,low,2)+wordroles("R",0x48,q,2)+wordroles("W",0x48,state["q8"],2))
    hi=state["r49"];plus=choose(S,"a3e2",int(out["step"]));sub=choose(S,"a3e6",int(plus["step"]))
    v0,v1,v2=state["F425_R20"]
    need(d(qm,"r48_after")== (state["q8"],) and d(out,"r48_before","r1c_after","r20_before")==(state["q8"],hi,v0) and
        d(plus,"r20_before","r20_after")== (v0,v1) and d(sub,"r1c_before","r20_before","r20_after")== (hi,v1,v2),
        "actual returned Q/upper byte, fixed +30, actual negative table term")
    k3=op_group(A,out,wordroles("R",0x49,hi,1)+wordroles("W",0x1c,hi,2))
    k4=op_group(A,plus,wordroles("R",0x20,v0,2)+wordroles("W",0x20,v1,2))
    k5=op_group(A,sub,wordroles("R",0x1c,hi,2)+wordroles("R",0x20,v1,2)+wordroles("W",0x20,v2,2))
    return {"target_read":z,"first_unchanged_later_corner":later_rows[0],"R48":state["q8"],"R49":hi,
      "R20":state["F425_R20"],"native_outer_mul_div_join":[k0,k1,k2],"native_R20_source_join":[k3,k4,k5]}
