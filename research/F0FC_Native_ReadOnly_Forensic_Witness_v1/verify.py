"""Independent byte/PC, fixed-point and provenance reconstruction for exact F0FC observations."""
from pathlib import Path
from fractions import Fraction
from bisect import bisect_right
from collections import defaultdict,Counter
import argparse
import copy
import csv
import io
import json
import re
import stat
import zipfile
from launch import HERE,N,PINS,STOP,need,read,record,sha
from prepare import LOAD,DOT49,TAPE

RECEIPT="d75b35865b898925dbbc7d7ae9caec501993a3edf0716d923e72cecf8d3efc96"
CFAF="7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35"
ROM_OPS={0x8228:"3620",0xf904:"fcf0",0x9a40:"a124821a",0x9a44:"39b60b",0x9a47:"6502001a",
         0x9a4b:"38b604",0x9a4e:"6502001a",0x9a52:"efe89b",0x9a55:"4c481e1c",0x9a59:"0f271c",
         0x9a5c:"782720",0x9a5f:"750820",0x9a62:"790720",0x9a65:"9b010f4000",0x9a6a:"df17",
         0x9b9a:"c301d4441e",0x9b9f:"c7014a4620",0xbd37:"a07c1e",0xbd3a:"a00a1c",0xbd3d:"a00c20"}
MASK_OPS={0x200a:"1480",0x3640:"a21b48",0x3657:"a24c4c",0x36a9:"b25051",0x36fc:"b34c0149",0x3703:"7a4c49",
          0x3710:"b24c51",0x3722:"764c49",0x36a2:"645648"}
LOAD_PINS={
 "final_b25/chain.csv":(1057823,"3b4510acf9698d9eb260ea2b26ebb05462a3d158915080f8d348ba68ac68b518"),
 "final_cfaf/chain.csv":(1057823,"8844ab8dfb4f7b5964df609a99434a599938d48068bdc6ea100679831aa54b06"),
 "b25.calls.csv":(15448,"86eb9a41cf3dc26ceb9af812f552cdeba5ad6f66e763dfcc258e0a3a019f0113"),
 "cfaf.calls.csv":(15448,"86eb9a41cf3dc26ceb9af812f552cdeba5ad6f66e763dfcc258e0a3a019f0113"),
}
HEX=re.compile("[0-9a-f]{1,4}")
DEC=re.compile("0|[1-9][0-9]*")
def uniq(pairs):
    d={}
    for k,v in pairs:
        need(k not in d,"DUPLICATE_RECEIPT_KEY")
        d[k]=v
    return d
def parse_rows(b,delimiter=";"):
    z=csv.DictReader(io.StringIO(b.decode("ascii")),delimiter=delimiter)
    need(z.fieldnames and len(z.fieldnames)==len(set(z.fieldnames)),"CSV_HEADER")
    out=list(z)
    need(all(None not in d and None not in d.values() for d in out),"CSV_COLUMNS")
    return out
def dec(r,k):
    x=r[k];need(DEC.fullmatch(x) is not None,"DEC_FIELD:"+k)
    return int(x)
def he(r,k):
    x=r[k];need(HEX.fullmatch(x) is not None,"HEX_FIELD:"+k)
    return int(x,16)
def part(mem,addr,n,origin):
    return mem[addr-origin:addr-origin+n]
def u16(mem,a,origin):
    return int.from_bytes(part(mem,a,2,origin),"little")
def quantize(x):
    # Fraction to int is truncation toward zero, including negative slope.
    return int(x)
def intervals(x,val):
    if val<=x[0]:return (0,0,Fraction(0))
    if val>=x[-1]:return (len(x)-1,len(x)-1,Fraction(0))
    i=bisect_right(x,val)-1
    return i,i+1,Fraction(val-x[i],x[i+1]-x[i])
def axes(rom):
    data=part(rom,0xf0fc,0xe0,0x8000)
    need(data[:2]==bytes((0xcd,16)) and data[18:20]==bytes((0xd2,12)) and len(data)==224,
         "GEOMETRY_DESCRIPTOR")
    x=[256-sum(data[i:18]) for i in range(2,18)]
    y=[256-sum(data[i:32]) for i in range(20,32)]
    need(x==[20,25,33,43,55,63,74,84,94,103,113,125,135,144,150,160] and
         y==[20,30,40,52,64,78,92,106,120,134,148,162],"GEOMETRY_AXIS_KNOTS")
    body=[list(data[j:j+12]) for j in range(32,224,12)]
    return x,y,body
def interpolate(cd,d2,x,y,body):
    lo,hi,row_fraction=intervals(x,cd)
    a,b,col_fraction=intervals(y,d2)
    qrows=[]
    for row in (lo,hi):
        left,right=body[row][a]*256,body[row][b]*256
        qrows.append(left+quantize((right-left)*col_fraction))
    return qrows[0]+quantize((qrows[1]-qrows[0])*row_fraction),qrows,row_fraction,col_fraction

def exact_sources(rom,mask,cfaf,dot49,load):
    need((sha(rom),sha(mask),sha(cfaf))==(PINS["rom"],PINS["mask"],CFAF),"FULL_PROFILE_SHA_SEPARATION")
    for pc,x in ROM_OPS.items():
        need(part(rom,pc,len(x)//2,0x8000).hex()==x,"B25_EXACT_OPCODE:"+hex(pc))
    for pc,x in MASK_OPS.items():
        need(part(mask,pc,len(x)//2,0x2000).hex()==x,"MASK_EXACT_OPCODE:"+hex(pc))
    sensor=read(HERE/"input_tape.csv",98573,PINS["tape"],98573)
    with zipfile.ZipFile(io.BytesIO(read(dot49,4*1024*1024,DOT49))) as z:
        tape=z.read("coord49/scenario.csv")
        need(sha(tape)==TAPE and sensor==b"".join(l for l in tape.splitlines(keepends=True)
             if int(l.split(b";",1)[0])<STOP),"EXACT_ARCHIVED_SENSOR_TAPE_PREFIX")
    archive=read(load,1024*1024,LOAD)
    obj=[]
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        for bank,profile in (("b25",PINS["rom"]),("cfaf",CFAF)):
            files={}
            for name in (f"final_{bank}/chain.csv",f"{bank}.calls.csv"):
                blob=z.read(name)
                need((len(blob),sha(blob))==LOAD_PINS[name],"ACCEPTED_ARCHIVE_MEMBER_PIN:"+name)
                files[name]=blob
            chain=parse_rows(files[f"final_{bank}/chain.csv"],",")
            call=parse_rows(files[f"{bank}.calls.csv"],",")
            r=chain[3823];c=call[131] # line numbers include one header
            need((r["pc"],r["cycle"],r["cd"],r["d2"],r["d3"],r["b6"],r["r1e"],r["r48"],r["product_after"],
                  c["cycle"],c["descriptor"],c["table"],c["product"])==
                 ("9a55","18347310","33","97","10","0","40346","32933","1328714818","18343284",
                  "0x8228","0xf0fc","1328714818"),"SEPARATE_ARCHIVED_PROFILE_ANCHOR")
            obj.append({"case":bank.upper(),"rom_sha256":profile,"mode":"ARCHIVED_NOT_FRESH",
                "chain_member":f"final_{bank}/chain.csv","chain_member_sha256":sha(files[f"final_{bank}/chain.csv"]),
                "chain_line":3825,"chain_row":r,"calls_member":f"{bank}.calls.csv",
                "calls_member_sha256":sha(files[f"{bank}.calls.csv"]),"calls_line":133,"calls_row":c})
    need(part(rom,0xf0fc,224,0x8000)==part(cfaf,0xf0fc,224,0x8000) and rom!=cfaf
         and obj[0]["chain_member_sha256"]!=obj[1]["chain_member_sha256"],
         "IDENTICAL_LOCAL_BYTES_NOT_PROFILE_IDENTITY")
    return obj

def receipt_files(capture,trusted):
    b=read(capture/"receipt.json",32768,trusted)
    o=json.loads(b,object_pairs_hook=uniq)
    need(o["schema"]=="motronic405-f0fc-forensic-process.v1" and o["rom_profile"]=="B25_7951_ONLY" and
         o["scope"]=="STOCK_SENSOR_INPUTS_READ_ONLY_VM_NO_UART_CLIENT" and o["inputs_sha256"]==PINS and
         o["process_exit"]==0 and o["archive_not_substituted"] is True and
         o["original_inputs_rechecked"] is True and o["physical"] is False and o["permitted_write"] is False and
         o["host_requested_cycles"]==STOP and o["input_tape_event_count"]==6014 and
         o["pid_observed"]>0 and o["elapsed_monotonic_ns"]>0 and
         re.fullmatch("[0-9a-f]{48}",o["launcher_nonce"]) and o["run_id"]=="f0fc-ro-"+o["launcher_nonce"],
         "EXACT_DETACHED_RECEIPT_SCOPE")
    p=capture/"native"
    need({x.name for x in p.iterdir()}==set(o["member_inventory"])==N,"CAPTURE_MEMBER_ROLES")
    blobs={}
    for name in N:
        loc=p/name
        need(stat.S_ISREG(loc.lstat().st_mode),"NONREGULAR_CAPTURE")
        b=read(loc,2*1024*1024)
        need(record(b)==o["member_inventory"][name],"DETACHED_NATIVE_MEMBER_PIN:"+name)
        blobs[name]=b
    std=read(capture/"worker.stdout",8192)
    need(std==blobs["summary.txt"] and record(std)==o["worker_stdout"],"DETACHED_NATIVE_STDOUT")
    return o,blobs

def fields(blobs):
    return tuple(parse_rows(blobs[n]) for n in ("natural_calls.csv","native_access.csv","native_steps.csv",
                                                "axis_publications.csv","adc_applied.csv"))
def last_writer(x,addr):
    return next((r for r in reversed(x) if r["kind"]=="W" and he(r,"cpu_addr")==addr),None)
def raw(r):return dec(r,"value_raw")
def route_exact(steps):
    for row,code,nxt in zip(steps[:6],("9a40","9a44","9a47","9a4b","9a4e","9a52"),
                           ("9a44","9a47","9a4b","9a4e","9a52","363d")):
        need(row["requested_pc"]==row["pc"]==code and row["next_pc"]==nxt,"ACTUAL_F0FC_BRANCH_PC")
    need([dec(row,"r1a_after") for row in steps[:6]]==[0x8224,0x8224,0x8226,0x8226,0x8228,0x8228],
         "NATIVE_BRANCH_DESCRIPTOR")
def reconstruct(calls,access,steps,publications,inputs,rom,blobs=None):
    # Independent original-stock geometry and interpolation. No access is inferred from geometry alone.
    x,y,body=axes(rom)
    need(len(calls)==133 and [dec(c,"call_id") for c in calls]==list(range(1,134)),"INCREASING_NATURAL_CALLS")
    route_exact(steps)
    pcovers={}
    prior=None
    for seq,r in enumerate(steps,1):
        n=dec(r,"step");lo=dec(r,"tick_before");hi=dec(r,"tick_after")
        need(dec(r,"sequence")==seq and dec(r,"call_id")==132 and lo<hi and
            (prior is None or (n==dec(prior,"step")+1 and lo==dec(prior,"tick_after") and
             dec(prior,"product_after")==dec(r,"product_before"))),"NATIVE_STEP_SEQUENCE")
        pcovers[n]=r;prior=r
    idx=defaultdict(list)
    retired=[];lastcycle=-1;laststep=-1;entry_rows=[]
    for s,r in enumerate(access,1):
        n,t=dec(r,"step"),dec(r,"tick")
        w=pcovers.get(n);a=he(r,"cpu_addr")
        # During the stock vector entry the accessor carries the preceding PPC
        # while later in the same step the next actual opcode at 8014 executes.
        transition=(n==1374934 and w is not None and r["pc"]=="36c1" and
           w["requested_pc"]=="36c3" and w["pc"]=="8014" and w["next_pc"]=="8015" and
           a in (0x18,0x19,0xf8,0xf9,0x200a,0x200b))
        if transition:entry_rows.append(r)
        need(w is not None and (r["pc"]==w["pc"] or transition) and dec(w,"tick_before")<=t<dec(w,"tick_after") and
             s==dec(r,"seq") and n>=laststep and t>=lastcycle and dec(r,"call_id")==132 and r["kind"] in ("R","W")
             and 0<=raw(r)<=255 and 0<=dec(r,"old_raw")<=255,"ACCESS_EXACT_SOURCE_STEP")
        need(a==he(r,"requested_addr"),"OBSERVED_LOGICAL_TO_RESOLVED_IDENTITY")
        if r["kind"]=="R":
            need(dec(r,"old_raw")==raw(r),"READ_ACCESS_CHANGED_VALUE")
            if 0x8000<=a:
                need(raw(r)==rom[a-0x8000],"READ_FROM_ORIGINAL_STOCK_ROM")
        lastcycle=t;laststep=n;idx[n].append(r)
    need([(dec(z,"seq"),z["kind"],he(z,"cpu_addr"),raw(z),dec(z,"tick")) for z in entry_rows]==
         [(130,"R",0x18,250,18311542),(131,"R",0x19,0,18311542),
          (132,"W",0x18,248,18311542),(133,"W",0x19,0,18311542),
          (134,"W",0xf8,195,18311542),(135,"W",0xf9,54,18311542),
          (136,"R",0x200a,20,18311574),(137,"R",0x200b,128,18311574)],
         "EXACT_STACK_VECTOR_TRANSITION_NOT_LOOKUP_OPERANDS")
    # Replay all observable writes affecting the pair for every instruction, not only selected snapshots.
    for n,r in pcovers.items():
        p=list(dec(r,"product_before").to_bytes(4,"little"))
        for z in idx[n]:
            a=he(z,"cpu_addr")
            if 0x1c<=a<0x20:
                need(p[a-0x1c]==dec(z,"old_raw"),"PAIR_LAST_WRITE_AT_INSTRUCTION")
                if z["kind"]=="W":
                    p[a-0x1c]=raw(z);retired.append(z)
        need(int.from_bytes(p,"little")==dec(r,"product_after"),"PAIR_OBSERVED_STORE_VS_SNAPSHOT")
    def exact_step(pc):
        z=[r for r in steps if r["pc"]==pc]
        need(len(z)==1,"EXACT_STEP_IN_SCOPE:"+pc)
        return z[0]
    def selected(pc,kind,addresses,n=None):
        if n is None:n=dec(exact_step(pc),"step")
        z=[r for r in idx[n] if r["pc"]==pc and r["kind"]==kind and he(r,"cpu_addr") in addresses]
        need([he(r,"cpu_addr") for r in z]==list(addresses),"NATIVE_ADDRESS_OR_ACCESS_TYPE:"+pc+"/"+kind)
        return z
    def value(pc,kind,addresses,n=None):
        src=selected(pc,kind,addresses,n)
        return int.from_bytes(bytes(raw(z) for z in src),"little"),src
    v44,p44=value("9a44","R",(0xb6,))
    v4b,p4b=value("9a4b","R",(0xb6,))
    desc,ds=value("3640","R",(0x8228,0x8229),1374902)
    base,bs=value("3654","R",(0x6e,0x6f),1374907)
    pointer,ps=value("3657","R",(0xf904,0xf905),1374908)
    need((v44,v4b,desc,base,pointer)==(0,0,0x2036,0xf8ce,0xf0fc) and base+(desc&0x1ffe)==0xf904,
        "NATIVE_B6_DESCRIPTOR_POINTER")
    cut=dec(exact_step("9a55"),"step")
    axis_reads=[z for z in access if dec(z,"step")<cut and z["kind"]=="R" and
                 he(z,"cpu_addr") in (0xcd,0xd2,0xd3)]
    need([(z["pc"],z["cpu_addr"],raw(z),dec(z,"seq")) for z in axis_reads]==
         [("36a9","cd",33,62),("36a9","d2",97,398)],"EXACT_LOOKUP_AXES_NOT_D3")
    t=dec(exact_step("9a52"),"tick_before")
    pubs={}
    for addr,p,expected_seq,val in (("cd","beeb",468,33),("d2","beb9",466,97),("d3","bec4",467,10)):
        q=[r for r in publications if r["cpu_addr"]==addr and dec(r,"tick")<t]
        need(q and (q[-1]["pc"],dec(q[-1],"seq"),raw(q[-1]))==(p,expected_seq,val),
             "LAST_AXIS_PUBLICATION:"+addr)
        pubs[addr]=q[-1]
    c=calls[131]
    need((dec(c,"lookup_tick"),dec(c,"product_tick"),dec(c,"product_step"),dec(c,"cd"),dec(c,"d2"),dec(c,"d3"),
          dec(c,"b6"),he(c,"descriptor"))==(18311136,18314272,1375131,33,97,10,0,0x8228),"FRESH_CALL_CURSOR_AND_INPUTS")
    need(dec(c,"lookup_tick")==t and len(publications)==471 and
         [dec(z,"seq") for z in publications]==list(range(1,472)),"RECEIPT_AXIS_CARDINALITY")
    actual_cells=[z for z in access if dec(z,"step")<cut and z["kind"]=="R" and 0xf11c<=he(z,"cpu_addr")<0xf1dc]
    want=[(538,"36fc",0xf13b,128),(543,"3703",0xf13a,129),(570,"3710",0xf13a,129),
          (612,"36fc",0xf147,130),(617,"3703",0xf146,129),(640,"3722",0xf146,129)]
    need([(dec(z,"seq"),z["pc"],he(z,"cpu_addr"),raw(z)) for z in actual_cells]==want,
        "EXACT_BODY_ACCESS_PC_ADDRESS_RAW")
    q,qrows,ro,co=interpolate(33,97,x,y,body)
    alt,_,_,_=interpolate(33,10,x,y,body)
    need((q,qrows,ro,co,alt)==(32933,[32933,33115],Fraction(0),Fraction(5,14),32768),
         "INDEPENDENT_Q8_AND_ZERO_ROW_WEIGHT")
    # The original outer lerp actually consumed a zero Q8.8 numerator (not just geometric inference).
    delta,m_delta=value("369c","R",(0x48,0x49),1375127)
    weight,m_weight=value("369c","R",(0x58,0x59),1375127)
    after,m_after=value("369c","W",(0x48,0x49,0x4a,0x4b),1375127)
    final,m_final=value("36a2","W",(0x48,0x49),1375129)
    need((delta,weight,after,final)==(182,0,0,q),"NATIVE_ZERO_WEIGHT_MULTIPLY_AND_RESULT")
    r48,opq=value("9a55","R",(0x48,0x49))
    r1e,opr=value("9a55","R",(0x1e,0x1f))
    product,wprod=value("9a55","W",(0x1c,0x1d,0x1e,0x1f))
    need((r48,r1e,product,dec(c,"r48"),dec(c,"input_r1e"),dec(c,"product_after"))==
         (q,40346,q*40346,q,40346,q*40346),"NATIVE_9A55_UNSIGNED_PRODUCT")
    nr,rnorm=value("9a59","R",(0x1c,0x1d,0x1e,0x1f))
    k,count=value("9a59","W",(0x27,))
    np,wnorm=value("9a59","W",(0x1c,0x1d,0x1e,0x1f))
    expect_k=32-product.bit_length()
    need(nr==product and k==expect_k==1 and np==product<<k==2657429636,"NATIVE_9A59_FULL_NORMALIZATION")
    rc,sr=value("9a5c","R",(0x27,))
    a20,sub20=value("9a5c","W",(0x20,))
    b20,add20=value("9a5f","W",(0x20,))
    c20,end20=value("9a62","W",(0x20,))
    f400f,f400src=value("9a65","R",(0x400f,))
    need((rc,a20,b20,c20,f400f)==(1,240,248,241,0) and exact_step("9a6a")["next_pc"]=="9a83",
         "NATIVE_EXPONENT_CHAIN_OR_SKIPPED_SECOND_FACTOR")
    high,highsrc=value("9b9a","R",(0x1e,0x1f))
    dst,dstsrc=value("9b9a","W",(0x44d4,0x44d5))
    exp,expsrc=value("9b9f","R",(0x20,))
    dexp,dexpsrc=value("9b9f","W",(0x464a,))
    need((high,dst,exp,dexp)==(np>>16,np>>16,c20,c20),"EXACT_NATIVE_SINK_NOT_A_PHYSICAL_SENSOR")
    ended=dec(highsrc[0],"seq")
    for a,z in zip((0x1e,0x1f),wnorm[-2:]):
        need(last_writer(access[:ended-1],a)==z,"NORMALIZED_HIGH_LAST_WRITER")
    need(not any(dec(wnorm[-1],"seq")<dec(w,"seq")<ended for w in retired),
         "NO_PRODUCT_PAIR_REDEFINITION_BEFORE_SINK")
    rh,rsrc=value("bd37","R",(0x7c,0x7d))
    newh,news=value("bd37","W",(0x1e,0x1f))
    newl,newlow=value("bd3a","W",(0x1c,0x1d))
    need((rh,newh,newl,dec(exact_step("bd3a"),"product_after"))==(17,17,30566,1144678),
         "EXACT_PRODUCT_HIGH_LOW_OVERWRITE")
    need(all(dec(z,"step")>dec(dstsrc[-1],"step") for z in news+newlow) and
         not any(he(w,"cpu_addr") in (0x1c,0x1d,0x1e,0x1f) and w not in news+newlow
                 for w in retired if ended<dec(w,"seq")<=dec(newlow[-1],"seq")),
         "REDEFINED_PAIR_AFTER_SINK")
    need(len(inputs)==10 and [(dec(r,"requested_tick"),dec(r,"applied_tick"),dec(r,"ch"),dec(r,"raw")) for r in inputs[-2:]]==[(12000000,12000000,0,0),(18000000,18000000,0,111)],
         "EXACT_OBSERVED_SENSOR_EVENTS")
    cells=[]
    for ad in (0xf13a,0xf13b,0xf146,0xf147):
        i,j=divmod(ad-0xf11c,12)
        weight={(0xf13a):Fraction(9,14),0xf13b:Fraction(5,14),0xf146:Fraction(0),0xf147:Fraction(0)}[ad]
        hypothetical=copy.deepcopy(body);hypothetical[i][j]+=1
        p,_,_,_=interpolate(33,97,x,y,hypothetical)
        need((p!=q)==bool(weight),"DIGITAL_NONZERO_SENSITIVITY")
        cells.append({"cpu_addr_hex":f"{ad:04X}","rom_offset":ad-0x8000,"row_index_0":i,"column_index_0":j,
                      "cell_cd_knot":x[i],"cell_d2_knot":y[j],"stock_raw":body[i][j],
                      "effective_weight":str(weight),"plus_one_raw_projected_q8":p,"projection_executed":False,
                      "native_reads":[z for z in actual_cells if he(z,"cpu_addr")==ad]})
    return {"scope":"READ_ONLY_STOCK_B25_VM","no_writable_cells":True,"physical_units":"UNKNOWN",
      "fresh_observed_call":c,"lookups_in_native_scope":len(calls),"qualified_read_case":"F0FC@9A52/8228",
      "pointer":{"descriptor_cpu":"8228","descriptor_word":"2036","rw6e":"F8CE","slot":"F904","table":"F0FC",
                 "native_b6_reads":p44+p4b,"descriptor_reads":ds,"rw6e_reads":bs,"directory_reads":ps},
      "geometry":{"shape":[16,12],"rows_cd":x,"columns_d2":y,"data_CPU_start":"F11C","data_CPU_end_exclusive":"F1DC"},
      "axis_reads":axis_reads,"last_observed_axis_publishes":pubs,"selected_raw_cells":cells,
      "bounded_stack_vector_entry_exception":{"step":1374934,"observed_rows":entry_rows,
       "interpretation":"stock save of requested PC 36C3 and vector 200A=8014; older PPC field not an opcode attribution for these eight rows; no physical IRQ identity"},
      "q8_witness":{"stock":q,"wrong_axis_D3_counterfactual":alt,"inner_rows_q8":qrows,
                    "outer_fraction":"0/10","inner_fraction":"5/14","zero_outer_delta_operand":delta,
                    "zero_outer_weight_native_rows":m_delta+m_weight+m_after,"final_R48_native_stores":m_final},
      "arithmetic_chain":{"raw_9A55_reads":opq+opr,"raw_9A55_store":wprod,"R1E_before":r1e,"product":product,
         "first_product_r1e_high":product>>16,"first_product_r1c_low":product&65535,
         "normalize_read_write":rnorm+count+wnorm,"normalize_shift":k,"normalized":np,
         "normalized_r1e_high":np>>16,"normalized_r1c_low":np&65535,"r20_raw_route":sr+sub20+add20+end20,
         "skipped_branch_read_400F":f400src,"high_word_consumed_9B9A":highsrc+dstsrc,
         "actual_44D4_word_raw":dst,"r20_consumed_9B9F":expsrc+dexpsrc,"actual_464A_raw":dexp,
         "native_later_pair_overwrite":rsrc+news+newlow,"new_pair_after_BD3A_raw":1144678,
         "BD3A_source_scope":"CPU opcode names R0A; MMIO read not instrumented. Both R1C bytes were observed written.",
         "pair_store_atomicity":"NOT_CLAIMED"}}

def terminal(blobs):
    t=dict(w.split("=",1) for w in blobs["summary.txt"].decode("ascii").strip().split())
    expected={"status":"complete","steps":"1386771","terminal_tick":"18470020","requested_tick":str(STOP),
      "tape_events":"6014/6014","adc_input_events":"10","complete_products":"133","tracked_call":"132",
      "tracked_sel_tick":"18311086","tracked_first_step":"1374895","tracked_last_step":"1375419",
      "tracked_product_step":"1375131","native_access_rows":"1562","native_pc_rows":"525","axis_store_rows":"471",
      "no_uart_client":"1","rom_bytes_unchanged":"1","mask_bytes_unchanged":"1","guest_resets":"0",
      "watchdog":"0","HSI_lost":"0","HSO_overwrite":"0","overruns":"0","collisions":"0","internal_uart_bytes":"0"}
    need(t==expected,"EXACT_BOUNDED_TERMINAL_AND_NO_UART_CLIENT")
    for k,n in (("native_access.csv",1562),("native_steps.csv",525),("axis_publications.csv",471),
                ("natural_calls.csv",133),("adc_applied.csv",10)):
        need(len(parse_rows(blobs[k]))==n,"NATIVE_TERMINAL_ROW_COUNT:"+k)
    return t

def adversarials(src,rom):
    out={}
    for case in ("same_raw_other_cell","D3_substituted_as_axis","false_nonzero_outer_weight","wrong_sink_same_word",
                 "forged_product_raw","missing_pair_overwrite","stale_axis_publication"):
        calls,access,steps,pubs,inputs=copy.deepcopy(src)
        if case=="same_raw_other_cell":
            # F13A=129 and wrong F146=129 preserve the observed byte and all scalar results.
            access[542].update(requested_addr="f146",cpu_addr="f146")
        elif case=="D3_substituted_as_axis":
            access[397].update(requested_addr="d3",cpu_addr="d3")
        elif case=="false_nonzero_outer_weight":
            access[654].update(old_raw="1",value_raw="1")
        elif case=="wrong_sink_same_word":
            access[763].update(requested_addr="44d6",cpu_addr="44d6")
            access[764].update(requested_addr="44d7",cpu_addr="44d7")
        elif case=="forged_product_raw":
            access[689]["value_raw"]="147"
        elif case=="missing_pair_overwrite":
            access.pop(786)
            for i,r in enumerate(access,1):r["seq"]=str(i)
        else:
            pubs[466]["value_raw"]="97"
        try:reconstruct(calls,access,steps,pubs,inputs,rom)
        except ValueError as e:out[case]=str(e)
        else:raise ValueError("FALSE_EVIDENCE_ACCEPTED:"+case)
    return out

def run(a):
    rom=read(a.rom,32768,PINS["rom"],32768)
    mask=read(a.mask,8192,PINS["mask"],8192)
    c=read(a.cfaf,32768,CFAF,32768)
    read(HERE/"f0fc_observer",4*1024*1024,PINS["worker"])
    old=exact_sources(rom,mask,c,a.dot49,a.load)
    meta,blobs=receipt_files(a.capture,a.trusted)
    term=terminal(blobs)
    src=fields(blobs);native=reconstruct(*src,rom)
    need(native["fresh_observed_call"]["product_after"]==old[0]["chain_row"]["product_after"],
         "FRESH_MATCHES_ARCHIVED_ARITHMETIC_ONLY_NOT_PROVENANCE")
    n=next(r for r in native["selected_raw_cells"] if r["cpu_addr_hex"]=="F13A")
    projected=n["plus_one_raw_projected_q8"]
    v=projected*40346
    return {"schema":"motronic405-f0fc-readonly-native-forensic-witness.v1",
      "status":"PASS_READ_ONLY_STOCK_NATIVE_FORENSIC","physical":False,"permitted_write":False,"editable":False,
      "report_creation_executes_vm":False,"fresh_at_original_measurement":True,"this_reopen_is_fresh_run":False,
      "source_pins":PINS,"detached_receipt_sha256":a.trusted,"run_id":meta["run_id"],
      "archived_B25_CFAF_not_claimed_new":old,"same_selected_table_bytes_do_not_merge_profiles":True,
      "bounded_terminal":term,"native":native,"negative_cases":adversarials(src,rom),
      "future_candidate_only":{"not_executed":True,"physical":False,"permitted_write":False,
         "candidate":"F13A","condition_raw":{"cd":33,"d2":97,"d3_decoy":10,"b6_mask03":0},"old_raw":129,
         "hypothetical_one_increment":130,"q8_projection":projected,"q8_projection_delta":projected-32933,
         "product_projection":v,"normalized_high_projection":(v<<(32-v.bit_length()))>>16,
         "why":"F13A has nonzero influence and two witnessed reads; +1 keeps the same interpolation slope sign.",
         "still_required":"Independent acceptance then a separately approved model-only proof, no mapping to physical action."}}

def parser():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("rom","mask","cfaf","dot49","load","capture"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--trusted-receipt-sha",dest="trusted",default=RECEIPT)
    return p
if __name__=="__main__":
    print(json.dumps(run(parser().parse_args()),sort_keys=True,ensure_ascii=True,indent=2))
