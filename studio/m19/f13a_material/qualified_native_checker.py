"""Pure byte and arithmetic verification for the exact F13A qualification window."""
from collections import defaultdict
from fractions import Fraction
import csv
import io
import re

APPLY_TICK,RESTORE_TICK=18313652,18313792
WHITELIST=((543,1375100,18313652,"3703"),(570,1375105,18313780,"3710"))
SOURCE_ROM_SHA="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
SOURCE_MASK_SHA="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
def need(ok,why):
    if not ok:raise ValueError(why)
def rows(blob):
    t=csv.DictReader(io.StringIO(blob.decode("ascii")),delimiter=";")
    out=list(t)
    need(t.fieldnames and len(t.fieldnames)==len(set(t.fieldnames)) and
         all(None not in e and None not in e.values() for e in out),"CSV_ROLES")
    return out
def dec(r,k):
    n=r[k];need(re.fullmatch("0|[1-9][0-9]*",n) is not None,"DECIMAL_FIELD:"+k)
    return int(n)
def hx(r,k):
    n=r[k];need(re.fullmatch("[0-9a-f]{1,4}",n) is not None,"HEX_FIELD:"+k)
    return int(n,16)
def values(r,*ks):
    return tuple(dec(r,k) for k in ks)
def bytesval(rr,k="value_raw"):
    return int.from_bytes(bytes(dec(e,k) for e in rr),"little")
def valid_terminal(files,treated):
    s=dict(x.split("=",1) for x in files["summary.txt"].decode("ascii").split())
    e={"status":"complete","steps":"1386771","terminal_tick":"18470020","requested_tick":"18470019",
       "tape_events":"6014/6014","adc_input_events":"10","complete_products":"133","tracked_call":"132",
       "tracked_sel_tick":"18311086","tracked_first_step":"1374895","tracked_last_step":"1375419",
       "tracked_product_step":"1375131","native_access_rows":"1562","native_pc_rows":"525",
       "axis_store_rows":"471","no_uart_client":"1","rom_bytes_unchanged":"1","mask_bytes_unchanged":"1",
       "guest_resets":"0","watchdog":"0","HSI_lost":"0","HSO_overwrite":"0","overruns":"0","collisions":"0",
       "internal_uart_bytes":"0","mode":"f13a_fixed_view" if treated else "stock",
       "view_reads":"2" if treated else "0","view_events":"2" if treated else "0",
       "next_call":"133","next_product_step":"1385873","next_access_rows":"923","next_steps":"350"}
    need(s==e,"TOKENIZED_NATIVE_TERMINAL")
    return s
def step_track(files,prefix,call):
    a=rows(files[prefix+"access.csv"])
    p=rows(files[prefix+"steps.csv"])
    d={}
    prev=None
    for i,r in enumerate(p,1):
        n,lo,hi=values(r,"step","tick_before","tick_after")
        need(values(r,"sequence","call_id")== (i,call) and lo<hi and (prev is None or
           (dec(prev,"step")+1==n and dec(prev,"tick_after")==lo and
            dec(prev,"product_after")==dec(r,"product_before"))),"NATIVE_STEP_CONTINUITY")
        d[n]=r;prev=r
    # Scoped previous-PPC stack/vector rows at native interrupt entry; verified from actual same-step bytes.
    odd_by_step=defaultdict(list);g=defaultdict(list)
    prev=(-1,-1)
    for i,r in enumerate(a,1):
        seq,t,n,ctx,old,v=values(r,"seq","tick","step","call_id","old_raw","value_raw")
        addr=hx(r,"cpu_addr")
        need(seq==i and ctx==call and prev<=(n,t) and n in d and
             dec(d[n],"tick_before")<=t<dec(d[n],"tick_after") and
             0<=old<=255 and 0<=v<=255 and addr==hx(r,"requested_addr") and
             r["kind"] in ("R","W") and (r["kind"]=="W" or old==v),"NATIVE_ACCESS_OPERATION_SCOPE")
        if r["pc"]!=d[n]["pc"]:odd_by_step[n].append(r)
        g[n].append(r);prev=(n,t)
    for n,rs in odd_by_step.items():
        before,exe= d[n]["requested_pc"],d[n]["pc"]
        # Exact model stack push of requested next PC and little-endian vector.
        need(len(rs)==8 and len({r["pc"] for r in rs})==1 and n-1 in d and rs[0]["pc"]==d[n-1]["pc"]
             and [hx(r,"cpu_addr") for r in rs[:4]]==[0x18,0x19,0x18,0x19] and
             [r["kind"] for r in rs]==list("RRWWWWRR"),"STOCK_VECTOR_ENTRY_SHAPE")
        sp=bytesval(rs[:2]);new_sp=bytesval(rs[2:4])
        need(sp-2==new_sp and [hx(r,"cpu_addr") for r in rs[4:6]]==[new_sp,new_sp+1] and
            bytesval(rs[4:6])==int(before,16) and 0x2000<=hx(rs[6],"cpu_addr")<0x2030 and
            hx(rs[7],"cpu_addr")==hx(rs[6],"cpu_addr")+1 and bytesval(rs[6:8])==int(exe,16),
            "STOCK_VECTOR_ENTRY_NOT_A_LUT_BYTE")
    changes=[]
    for n,s in d.items():
        buf=list(dec(s,"product_before").to_bytes(4,"little"))
        for r in g[n]:
            ad=hx(r,"cpu_addr")
            if 0x1c<=ad<0x20:
                need(buf[ad-0x1c]==dec(r,"old_raw"),"PAIR_STATE_OLD_RAW")
                if r["kind"]=="W":buf[ad-0x1c]=dec(r,"value_raw");changes.append(r)
        need(int.from_bytes(buf,"little")==dec(s,"product_after"),"PAIR_STATE_AFTER_NATIVE_WRITES")
    return a,p,g,d,changes

def step_for(p,pc):
    r=[x for x in p if x["pc"]==pc]
    need(len(r)==1,"UNIQUE_ACTUAL_INSTRUCTION:"+pc)
    return r[0]
def value(g,p,pc,kind,aa,n=None):
    if n is None:n=dec(step_for(p,pc),"step")
    z=[r for r in g[n] if r["pc"]==pc and r["kind"]==kind and hx(r,"cpu_addr") in aa]
    need([hx(r,"cpu_addr") for r in z]==list(aa),"EXACT_NATIVE_ADDRESS_AND_PC:"+pc+"/"+kind)
    return bytesval(z),z

def table_reads(a,product_step,rom,treated,next_call=False):
    t=[s for s in a if dec(s,"step")<product_step and s["kind"]=="R" and 0xf11c<=hx(s,"cpu_addr")<0xf1dc]
    wanted=(
      [(612,"36f0",0xf134,128),(650,"36f0",0xf140,129)] if next_call else [
      (538,"36fc",0xf13b,128),(543,"3703",0xf13a,130 if treated else 129),
      (570,"3710",0xf13a,130 if treated else 129),(612,"36fc",0xf147,130),
      (617,"3703",0xf146,129),(640,"3722",0xf146,129)])
    need([(dec(s,"seq"),s["pc"],hx(s,"cpu_addr"),dec(s,"value_raw")) for s in t]==wanted,
          "EXACT_NONZERO_AND_ZERO_WEIGHT_BODY_READS")
    # The complete captured ROM access stream, not just selected table rows.
    diffs=[]
    for s in a:
        ad=hx(s,"cpu_addr")
        if ad<0x8000:continue
        need(s["kind"]=="R","STOCK_ROM_NATIVE_WRITE_NOT_ALLOWED")
        if rom[ad-0x8000]!=dec(s,"value_raw"):
            diffs.append((dec(s,"seq"),dec(s,"step"),dec(s,"tick"),s["pc"],ad,rom[ad-0x8000],dec(s,"value_raw")))
    expect=((*k,0xf13a,129,130) for k in WHITELIST) if treated and not next_call else ()
    need(diffs==list(expect),"ONLY_THE_TWO_FIXED_LOGICAL_READS_MAY_DIFFER")
    return t,diffs

def view(events,marked,a,treated):
    if not treated:
        need(not events and not marked,"STOCK_VIEW_NOT_EMPTY")
        return
    expect=[
      ("APPLY_PRIVATE_DATA_READ_VIEW",APPLY_TICK,1375100,"3703",129,130,1),
      ("RESTORE_PRIVATE_DATA_READ_VIEW",RESTORE_TICK,1375106,"3713",130,129,0),
    ]
    need([(e["event"],dec(e,"tick"),dec(e,"step"),e["pc"],
         *values(e,"before_effective","after_effective","effective_view_cells")) for e in events]==expect and
         all((dec(e,"call_id"),hx(e,"cpu_addr"),*values(e,"stock_raw","guest_rom_diff","guest_mask_diff"))==
             (132,0xf13a,129,0,0) for e in events),"FIXED_DATA_VIEW_EVENT_SCOPE")
    need(len(marked)==2,"EXACT_TWO_NATIVE_READ_HITS")
    for i,(m,k) in enumerate(zip(marked,WHITELIST),1):
        witness=a[dec(m,"source_access_seq")-1]
        need((dec(m,"sequence"),dec(m,"source_access_seq"),dec(m,"step"),dec(m,"tick"),m["pc"])==(i,*k) and
            all(m[x]==witness[x] for x in ("step","tick","call_id","pc","requested_addr","cpu_addr"))
            and witness["kind"]=="R" and values(m,"call_id","stock_raw","effective_raw")==
            (132,129,130) and hx(m,"cpu_addr")==0xf13a and dec(witness,"value_raw")==130,
            "PRIVATE_READ_VIEW_NATIVE_SOURCE")

def calc(a,p,g,changes,c,rom,treated,next_call=False):
    num=133 if next_call else 132
    look=step_for(p,"9a52");mul=step_for(p,"9a55");norm=step_for(p,"9a59")
    cut=dec(mul,"step")
    body,deltas=table_reads(a,cut,rom,treated,next_call)
    cds=[r for r in a if r["kind"]=="R" and dec(r,"step")<cut and hx(r,"cpu_addr") in (0xcd,0xd2,0xd3)]
    target_D2D3=(12,12) if next_call else (97,10)
    d2,d3=target_D2D3
    need((dec(c,"call_id"),*values(c,"cd","d2","d3","b6"))==(num,33,d2,d3,0)
      and values(c,"lookup_tick","product_tick","product_step")==(
         dec(look,"tick_before"),dec(mul,"tick_before"),cut)
      and hx(c,"descriptor")==0x8228 and look["next_pc"]=="363d" and
      [(r["pc"],hx(r,"cpu_addr"),dec(r,"value_raw")) for r in cds]==[("36a9",0xcd,33),("36a9",0xd2,d2)],
      "EXACT_NATURAL_CD_D2_D3_CONTEXT")
    for n,expected in (("9a44",0),("9a4b",0)):
        b6,_=value(g,p,n,"R",(0xb6,))
        need(b6==expected,"OBSERVED_B6_BRANCH_NOT_FORCED")
    dsv,desc=value(g,p,"3640","R",(0x8228,0x8229),dec(look,"step")+2)
    base,bv=value(g,p,"3654","R",(0x6e,0x6f),dec(look,"step")+7)
    ptr,pv=value(g,p,"3657","R",(0xf904,0xf905),dec(look,"step")+8)
    need((dsv,base,ptr,base+(dsv&0x1ffe))==(0x2036,0xf8ce,0xf0fc,0xf904),"NATIVE_POINTER_CHAIN")
    if next_call:
        lower,upper=128*256,129*256
    else:
        def lerp(a,b):return a*256+int((b-a)*256*Fraction(5,14))
        lower=lerp(130 if treated else 129,128);upper=lerp(129,130)
    q=lower
    raw_q,read_q=value(g,p,"9a55","R",(0x48,0x49))
    r1e,read_r=value(g,p,"9a55","R",(0x1e,0x1f))
    prod,wprod=value(g,p,"9a55","W",(0x1c,0x1d,0x1e,0x1f))
    need((raw_q,r1e,prod)==(q,37867 if next_call else 40346,q*(37867 if next_call else 40346)) and
        (raw_q,r1e,prod)==values(c,"r48","input_r1e","product_after"),"ACTUAL_UNSIGNED_9A55_PRODUCT")
    pp,pin=value(g,p,"9a59","R",(0x1c,0x1d,0x1e,0x1f))
    n,sh=value(g,p,"9a59","W",(0x27,))
    np,pout=value(g,p,"9a59","W",(0x1c,0x1d,0x1e,0x1f))
    need((pp,n,np)==(prod,32-prod.bit_length(),prod<<(32-prod.bit_length())),"ACTUAL_9A59_NORMALIZATION")
    lookup_only=[r for r in p if dec(look,"step")<dec(r,"step")<cut]
    wt,weights=value(g,lookup_only,"369c","R",(0x58,0x59))
    gap,delta=value(g,lookup_only,"369c","R",(0x48,0x49))
    zz,zero=value(g,lookup_only,"369c","W",(0x48,0x49,0x4a,0x4b))
    final,fn=value(g,lookup_only,"36a2","W",(0x48,0x49))
    need((wt,gap,zz,final)==(0,upper-lower,0,q),"ACTUAL_OUTER_ROW_ZERO_TIMES_DIFFERENCE")
    hi,read_hi=value(g,p,"9b9a","R",(0x1e,0x1f))
    pub,sink=value(g,p,"9b9a","W",(0x44d4,0x44d5))
    exponent,read_exp=value(g,p,"9b9f","R",(0x20,))
    e,sink_exp=value(g,p,"9b9f","W",(0x464a,))
    need(hi==pub==(np>>16) and exponent==e and
         not any(dec(pout[-1],"seq")<dec(r,"seq")<dec(read_hi[0],"seq") for r in changes),
         "ACTUAL_HIGH_WORD_AND_EXPONENT_PUBLICATIONS")
    high_old,overh=value(g,p,"bd37","W",(0x1e,0x1f))
    low_old,overl=value(g,p,"bd3a","W",(0x1c,0x1d))
    need(all(dec(r,"seq")>dec(sink_exp[-1],"seq") for r in overh+overl),"ACTUAL_LATE_PAIR_REDEFINITION")
    return {"call_id":num,"axis_cd":33,"axis_d2":d2,"decoy_d3":d3,"cell_reads":body,"effective_view_differences":deltas,
      "axis_reads":cds,"descriptor_reads":desc,"pointer_reads":pv,"rw6e_reads":bv,
      "q8_8":q,"r48_operand_reads":read_q,"r1e_operand_read":r1e,"r1e_operand_read_rows":read_r,
      "product_raw_u32":prod,"product_write_rows":wprod,"normalized_raw_u32":np,"normalization_shift":n,
      "normalization_rows":pin+sh+pout,"zero_outer_row_rows":weights+delta+zero+fn,"zero_outer_row_inner_q8_8":upper,
      "native_9B9A_store_raw_u16":pub,"before_native_9B9A_store_raw_u16":bytesval(sink,"old_raw"),
      "native_9B9A_tick":dec(sink[0],"tick"),"native_9B9A_rows":read_hi+sink,
      "native_9B9F_raw":e,"native_9B9F_rows":read_exp+sink_exp,
      "subsequent_pair_overwrite_raw_u32":(high_old<<16)|low_old,"subsequent_pair_overwrite_rows":overh+overl}

def audit_case(files,rom,treated):
    terminal=valid_terminal(files,treated)
    calls=rows(files["natural_calls.csv"])
    need(len(calls)==133 and [dec(x,"call_id") for x in calls]==list(range(1,134)),"ALL_ORDERED_NATURAL_CALLS")
    a,p,g,d,changes=step_track(files,"native_",132)
    n,ps,ng,nd,nc=step_track(files,"next_call_",133)
    need((len(a),len(p),len(n),len(ps))==(1562,525,923,350),"EXACT_NATIVE_COUNTS")
    v,vr=rows(files["view_events.csv"]),rows(files["view_reads.csv"])
    view(v,vr,a,treated)
    target=calc(a,p,g,changes,calls[131],rom,treated)
    after=calc(n,ps,ng,nc,calls[132],rom,False,next_call=True)
    need(dec(target["r48_operand_reads"][0],"tick")>RESTORE_TICK and
         after["native_9B9A_tick"]>target["native_9B9A_tick"] and
         all(x["cpu_addr"]!="f13a" for x in after["cell_reads"]), "AFTER_RESTORE_KEEP_LATER_AXIS_DISTINCT")
    return {"target":target,"later_stock":after,"view_events":v,"view_reads":vr,"terminal":terminal}
