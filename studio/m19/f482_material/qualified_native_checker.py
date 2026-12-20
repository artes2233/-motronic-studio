#!/usr/bin/env python3
"""Offline M14 validation; no model execution."""
import argparse,csv,hashlib,io,json,re,zipfile
from collections import defaultdict,Counter
from pathlib import Path
ZIP="46a27a9cb3e91200e7e1a30afac321456d44d88a4bed3a744503eeb8c90dfa29"
REC="3f86638d6916e79eca18528f53981573c653f22b039d4b6fc2f2c3214a6b9535"
M13="6b1b1c52b4f4ff4923dece89e518f2ff6631002d2f062b4f8d9e61a211a1f093"
M13_REC="ae38674509fc4cb9c7be452c30581d184afb1bea04d4e8958d95a62be112b34b"
WORKER="503b20ebf51950c12f95d2f62798cca2184774986e141c73601fba49a6514bf4"
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
TAPE="2b8a3db9e3339c1a85cd49ac5b6057bce3eac80b3a1aa60201700376ca65fc45"
DOT49="562c23131ea6e72b30d449ad5f70b9ac1956be9b29dee52c31da5fa7a4c9138b"
FUEL="91215bb08a072ba1836dfb6ef206d93740f5859b61d9da72d2594f7fa765becc"
R0=("native_steps.csv","native_access.csv","windows.csv","applied_inputs.csv","summary.txt")
R1=("view_events.csv","view_reads.csv","ad_chain.csv","ad_compare_steps.csv")
CAPS0=dict(zip(R0+R1,(3145728,3145728,8192,524288,2048,4096,8192,262144,8192)))
TOP={"pair_receipt.json":16384,"f482_fixed_observer":524288,"f482_recipe.inc":14000,"input_tape.csv":73195,
     "prepare_fixed.py":20000,"source_pins.txt":4096,"launch_pair.py":24000,"pack_raw.py":14000,
     "README_RU.md":8192,"SHA256SUMS.txt":12000}
CAPS={**TOP,**{f"{c}/native/{n}":m for c in ("A","B") for n,m in CAPS0.items()},
      "A/worker.stdout":8192,"B/worker.stdout":8192}
SCOPE={"model_only":True,"fixed_data_read_view":True,"writes_original_or_guest_memory":False,
       "arbitrary_writes":False,"physical_ecu":False,"external_transport":False,
       "export_modified_rom":False,"whole_state_rollback":False}
TARGET={"table":"F425","row_index":5,"column_index":1,"address":"f482","cd":66,"d2":30,"b6":0,"stock_raw":66,
        "effective_raw":67,"fetched_pc":"36f0","step":414806,"tick":5516150,"native_seq":449,
        "restore_before_tick_end":5516162,"mutable_slots":0,"expected_view_hit_count":1}
TERM=dict(s.split("=",1) for s in ("status=complete steps=539079 requested_tick=7200003 terminal_tick=7200020 final_next_pc=dae1 "
    "final_executed_pc=dae1 applied=4613/4613 BOARD=1 ADC=9 HSI=4564 P23=39 windows=2 last_window_step=533957 step_rows=1136 "
    "access_rows=3322 no_uart_client=1 uart_output=0 guest_resets=0 watchdog=0 HSI_lost=0 HSI_late=0 "
    "HSO_overwrite=0 overruns=0 collisions=0 rom_bytes_unchanged=1 mask_bytes_unchanged=1").split())
def need(ok,error):
    if not ok:raise ValueError(error)
def sha(b):return hashlib.sha256(b).hexdigest()
def item(b):return {"bytes":len(b),"sha256":sha(b)}
def seal(p,cap,pin):
    with Path(p).open("rb") as f:b=f.read(cap+1)
    need(len(b)<=cap and sha(b)==pin,"EXTERNAL_FILE_SHA:"+Path(p).name);return b
def pairs(x):
    d={}
    for k,v in x:
        need(k not in d,"DUPLICATE_JSON_KEY");d[k]=v
    return d
def j(b):return json.loads(b,object_pairs_hook=pairs)
def rd(b):
    r=csv.DictReader(io.StringIO(b.decode("ascii")),delimiter=";");f=r.fieldnames
    need(f and len(f)==len(set(f)),"CSV_FIELDS")
    v=list(r);need(all(None not in x and None not in x.values() for x in v),"CSV_WIDTH");return v
def d(z,k):return int(z[k])
def h(z,k):return int(z[k],16)
def raw(z):return d(z,"value_raw")
def word(o):return sum(b<<(8*i) for i,b in enumerate(o))
def open_capture(path):
    with zipfile.ZipFile(io.BytesIO(seal(path,1024*1024,ZIP))) as z:
        iv=z.infolist()
        need(len(iv)==len(CAPS)==30 and {i.filename for i in iv}==set(CAPS),"EXACT_ZIP_ROLES")
        need(all(0<i.file_size<=CAPS[i.filename] and i.compress_type==zipfile.ZIP_DEFLATED for i in iv),"ZIP_MEMBER_LIMITS")
        need(z.testzip() is None,"ZIP_CRC");f={n:z.read(n) for n in CAPS}
    inv={}
    for x in f["SHA256SUMS.txt"].decode("ascii").splitlines():
        a,n=x.split("  ",1);need(n not in inv,"EXACT_ZIP_LISTING");inv[n]=a
    need(inv=={n:sha(v) for n,v in f.items() if n!="SHA256SUMS.txt"},"EXACT_ZIP_INVENTORY")
    return f
def open_base(path):
    with zipfile.ZipFile(io.BytesIO(seal(path,1024*1024,M13))) as z:
        rec=z.read("receipt.json");need(sha(rec)==M13_REC,"EXACT_M13_RECEIPT");rc=j(rec)
        f={n:z.read("native/"+n) for n in R0}
    need(all(item(b)==rc["capture_members"][n] for n,b in f.items()),"M13_ROLE_HASH_BINDING")
    return rc,f
def bind(f,base,rom,mask):
    need(sha(f["pair_receipt.json"])==REC,"EXTERNAL_PAIR_RECEIPT_SHA")
    rc=j(f["pair_receipt.json"])
    need((rc["schema"],rc["profile"],rc["status"],rc["process_count"],rc["requested_tick"])==
         ("motronic405-f425-f482-private-view-pair-receipt.v1","B25_7951_F425_F482_CD66_D2_30_PRIVATE_VIEW_ONLY",
          "CAPTURED_A_AND_B",2,7200003) and rc["scope"]==SCOPE and rc["target"]==TARGET and
         re.fullmatch("f482batch-[a-f0-9]{32}",rc["batch_id"]),"ONLY_FIXED_MODEL_SCOPE")
    need((rc["pinned_M13_capture_sha256"],rc["pinned_M13_receipt_sha256"],rc["reference_stock_run_id"],
          rc["dot49_source_sha256"],rc["fuel_source_sha256"])==(M13,M13_REC,base[0]["run_id"],DOT49,FUEL),"EXACT_STOCK_M13_ORIGIN")
    need((len(rom),sha(rom),len(mask),sha(mask),sha(f["f482_fixed_observer"]),sha(f["input_tape.csv"]))==
         (32768,ROM,8192,MASK,WORKER,TAPE),"WHOLE_PROFILE_BUILD_TAPE_PIN")
    need(rc["input_identity"]=={k:item(b) for k,b in {"rom":rom,"mask":mask,"worker":f["f482_fixed_observer"],
         "tape":f["input_tape.csv"]}.items()} and rc["original_files_after"]=={"rom":item(rom),"mask":item(mask)},
         "ORIGINAL_FILES_AND_WORKER_PINS")
    a,b=rc["runs"]
    need(a["finished_ns"]<=b["started_ns"] and all(a[k]!=b[k] for k in ("run_id","launch_nonce","pid")),
         "DISTINCT_SEQUENTIAL_PROCESS_IDS")
    for entry,c,mode in zip(rc["runs"],("A","B"),("stock","f482")):
        need((entry["case"],entry["mode"],entry["exit_code"],entry["terminal"])==(c,mode,0,TERM) and
             re.fullmatch("f482run-[a-f0-9]{32}",entry["run_id"]) and re.fullmatch("[a-f0-9]{48}",entry["launch_nonce"]) and
             entry["pid"]>0 and 0<entry["finished_ns"]-entry["started_ns"]<30_000_000_000 and
             0<entry["elapsed_monotonic_ns"]<30_000_000_000,"EXACT_SEPARATE_PROCESS_LANE")
        need(entry["native"]=={n:item(f[f"{c}/native/{n}"]) for n in CAPS0},"DETACHED_NATIVE_MEMBER_HASH:"+c)
        x=f[f"{c}/worker.stdout"]
        need(x==f[f"{c}/native/summary.txt"] and entry["worker_stdout"]==item(x) and
             dict(s.split("=",1) for s in x.decode("ascii").split())==TERM,"NATIVE_TERMINAL_AND_STDOUT:"+c)
    for n,b in base[1].items():
        need(f["A/native/"+n]==b and rc["M13_stock_native_parity_A"][n]==
             {"M13_sha256":sha(b),"A_sha256":sha(b),"matches_byte_for_byte":True},"M13_EXACT_BYTE_PARITY:"+n)
    need(set(rc["M13_stock_native_parity_A"])==set(R0),"M13_EXACT_ROLE_SET")
    return rc
def content(f,rom,mask):
    opcode={"rom":{0xa3da:"ef6092",0xa3dd:"af0149001c",0xa3e2:"651e0020",0xa3e6:"681c20",
                0xa386:"c4ad20",0xbd3d:"a00c20",0xe597:"98adaf"},
            "mask":{0x364f:"41fe1f484c",0x36f0:"b24c49",0x3685:"a04856",0x369c:"6c5848",
                    0x369f:"8c5a48",0x36a2:"645648"}}
    for im,base,op in ((rom,32768,opcode["rom"]),(mask,8192,opcode["mask"])):
        for p,x in op.items():need(im[p-base:p-base+len(x)//2].hex()==x,"EDITION_PINNED_OPCODE")
    def file(c,n):return rd(f[f"{c}/native/{n}"])
    def check_inputs():
        ab=f["A/native/applied_inputs.csv"];bb=f["B/native/applied_inputs.csv"]
        a=rd(ab);t=[x.split(";") for x in f["input_tape.csv"].decode("ascii").splitlines()]
        need(ab==bb and len(a)==len(t)==4613,"MATCHED_ACTUAL_SENSOR_INPUT_TAPE")
        for i,(x,y) in enumerate(zip(a,t),1):
            need(d(x,"seq")==i and [x[k] for k in ("requested_tick","kind","index","raw")]==y and
                 0<=d(x,"applied_tick")-int(y[0])<=192,"NATIVE_APPLIED_INPUT_MATCH")
        need(Counter(x["kind"] for x in a)=={"ADC":9,"BOARD":1,"P23":39,"HSI":4564},"SENSOR_ONLY_TAPE")
        transition=[x for x in a if x["kind"]=="ADC" and x["index"]=="0"]
        need([(x["requested_tick"],x["raw"]) for x in transition]==[("0","111"),("5200000","300")],
             "NATURAL_STIMULUS")
        return {"matched_events":4613,"applied_tape_sha256":sha(ab),"adc0":transition}
    a,b=(file(k,"native_access.csv") for k in ("A","B"));s,t=(file(k,"native_steps.csv") for k in ("A","B"))
    need(len(a)==len(b)==3322 and len(s)==len(t)==1136,"MATCHED_NATIVE_CARDINALITIES")
    memkeys=("seq","case_id","step","tick","phase","kind","pc","requested_addr","cpu_addr")
    pckeys=("seq","case_id","step","tick_before","tick_fetch","tick_after","requested_pc","exec_pc","next_pc")
    for i,(x,y) in enumerate(zip(a,b),1):
        need(d(x,"seq")==i and all(x[k]==y[k] for k in memkeys) and x["cpu_addr"]==x["requested_addr"],
             "EXACT_MATCHED_NATIVE_ADDRESS_AND_CURSOR")
        p=h(x,"cpu_addr")
        if p>=32768 or 8192<=p<16384:
            stable=rom[p-32768] if p>=32768 else mask[p-8192]
            need(x["kind"]==y["kind"]=="R" and d(x,"old_raw")==raw(x)==d(y,"old_raw")==stable,"ORIGINAL_MEMORY_UNCHANGED")
            if i!=449:need(raw(y)==stable,"NO_EDIT_IN_OTHER_ROM_READ")
    for i,(x,y) in enumerate(zip(s,t),1):
        need(d(x,"seq")==i and all(x[n]==y[n] for n in pckeys),"MATCHED_ALL_RETIRED_PC_CYCLES")
    need((h(b[448],"pc"),h(b[448],"cpu_addr"),d(b[448],"step"),d(b[448],"tick"),b[448]["phase"],b[448]["kind"],
          d(b[448],"old_raw"),raw(b[448]))==(0x36f0,0xf482,414806,5516150,"OP","R",66,67) and
         a[:448]==b[:448] and s[:145]==t[:145],"ONLY_QUALIFIED_F482_OPERAND_AND_NO_EARLIER_DIFFERENCE")
    tailsteps=[x for x in t if x["case_id"]=="2"];tailacc=[x for x in b if x["case_id"]=="2"]
    need(tailsteps==[x for x in s if x["case_id"]=="2"] and len(tailsteps)==648 and
         tailacc==[x for x in a if x["case_id"]=="2"] and len(tailacc)==1876 and
         f["A/native/windows.csv"]==f["B/native/windows.csv"],"MATCHED_COMPLETE_LATER_STOCK_WINDOW")
    lat=[x for x in tailacc if x["kind"]=="R" and x["cpu_addr"]=="f482"]
    need([(d(x,"seq"),x["pc"],d(x,"tick"),raw(x)) for x in lat]==[(2210,"3703",7125790,66),(2233,"3722",7125918,66)],
         "POST_RESTORE_SAME_CELL_REALLY_REREAD")
    outputs={}
    for lane,m,st,u,first,last,rad in (("A",a,s,66,32835,32829,61),("B",b,t,67,32834,32828,60)):
        si={d(x,"step"):x for x in st};n=defaultdict(list)
        for x in m:
            cur=si[d(x,"step")];need(cur["case_id"]==x["case_id"],"NATIVE_SOURCE_CASE")
            if x["phase"]=="OP":
                need(cur["exec_pc"]==x["pc"] and d(cur,"tick_fetch")<=d(x,"tick")<d(cur,"tick_after"),"NATIVE_OP_SOURCE")
                n[d(x,"step")].append(x)
            else:need(x["phase"]=="ENTRY" and d(cur,"tick_before")<=d(x,"tick")<=d(cur,"tick_fetch"),"NATIVE_ENTRY_NOT_LUT")
        def op(step,pc,kind,*p):
            need(h(si[step],"exec_pc")==pc,"EXACT_CONSUMER_PC")
            rr=[]
            for where in p:
                match=[z for z in n[step] if z["kind"]==kind and h(z,"cpu_addr")==where]
                need(len(match)==1,"EXACT_OPERAND:"+hex(pc)+":"+hex(where));rr+=match
            return word(raw(x) for x in rr),rr
        need([si[414806][k] for k in ("cd_before","d2_before","b6_before","r4c_before","r1a_before","tick_before","tick_after","next_pc")]==
             ["66","30","0","62594","33366","5516150","5516162","36f3"],"EXACT_GUARDED_NATURAL_STATE")
        look=[]
        for args,expected in [
            ((414667,0x3640,"R",0x8254,0x8255),0x2074),((414671,0x364f,"W",0x4c,0x4d),0x74),
            ((414672,0x3654,"R",0x6e,0x6f),0xf8ce),((414673,0x3657,"R",0xf942,0xf943),0xf425),
            ((414677,0x36a9,"R",0xcd),66),((414740,0x36a9,"R",0xd2),30)]:
            v,r=op(*args);need(v==expected,"NATIVE_DESCRIPTOR_AND_AXIS");look+=r
        hit,hrows=op(414806,0x36f0,"R",0xf482);neighbor,nrows=op(414818,0x36f0,"R",0xf48e)
        need(hit==u and neighbor==72 and d(nrows[0],"tick")==5516294,"EXACT_F482_PLUS_UNCHANGED_NEIGHBOR")
        xs=file(lane,"view_reads.csv");ev=file(lane,"view_events.csv")
        need([list(z.values()) for z in xs]==[["1","449","1","414806","5516150","36f0","f482","f482","66",str(u),
                 "STOCK_CONTROL" if lane=="A" else "PRIVATE_F482_READ_VIEW"]],"SEPARATE_EXACT_GUARD_LEDGER")
        exp=[["1","APPLY","5516150","414806","36f0","f482","66","67"],
             ["2","RESTORE","5516162","414806","36f0","f482","67","66"]] if lane=="B" else []
        need([list(z.values()) for z in ev]==exp,"EXACT_APPLY_RESTORE_BEFORE_NEXT_OPERAND")
        math=[]
        bottom,r=op(414813,0x3685,"W",0x56,0x57);math+=r
        delta,r=op(414825,0x369c,"R",0x48,0x49);math+=r
        nr,r=op(414825,0x369c,"R",0x58,0x59);math+=r
        prod,r=op(414825,0x369c,"W",0x48,0x49,0x4a,0x4b);math+=r
        den,r=op(414826,0x369f,"R",0x5a,0x5b);math+=r
        div,r=op(414826,0x369f,"W",0x48,0x49);math+=r
        q,r=op(414827,0x36a2,"W",0x48,0x49);math+=r
        need((bottom,delta,nr,prod,den,div,q)==(u*256,(72-u)*256,768,delta*768,2816,prod//2816,bottom+div) and
             q==u*256+((72-u)*256*3)//11==d(si[414827],"r48_after"),"INDEPENDENT_ARITHMETIC_AND_FULL_NATIVE_Q8")
        def chain(ret,plus,sub):
            raw,rr=op(ret,0xa3dd,"R",0x49)
            acc,ar=op(plus,0xa3e2,"R",0x20,0x21)
            add,br=op(plus,0xa3e2,"W",0x20,0x21)
            term,tr=op(sub,0xa3e6,"R",0x1c,0x1d)
            before,sr=op(sub,0xa3e6,"R",0x20,0x21)
            after,er=op(sub,0xa3e6,"W",0x20,0x21)
            need(add==acc+30==before and raw==term and after==before-term,"NATIVE_IMMEDIATE_PLUS_THEN_TABLE_SUBTRACTION")
            return (raw,acc,add,after),rr+ar+br+tr+sr+er
        firstchain,fr=chain(414829,414830,414831);nextchain,sr=chain(414910,414911,414912)
        need(firstchain==(q>>8,32872,32902,first) and nextchain==(36,first,first+30,last),"R20_TWO_DISTINCT_TABLE_CHAIN_RESULTS")
        f337=[]
        for args,ex in [
            ((414849,0x3640,"R",0x825a,0x825b),0x66),((414855,0x3657,"R",0xf934,0xf935),0xf337),
            ((414859,0x36a9,"R",0xd4),62),((414905,0x36f0,"R",0xf33f),36)]:
            v,r=op(*args);need(v==ex,"FOLLOWING_F337_EXACT_DIFFERENT_TABLE");f337+=r
        lo,rr=op(414928,0xa386,"R",0x20);sink,ww=op(414928,0xa386,"W",0xad)
        new,ow=op(415148,0xbd3d,"W",0x20,0x21)
        aftersink=[x for x in m if x["case_id"]=="1" and d(x,"step")>414928 and x["kind"]=="W" and x["cpu_addr"] in ("20","21")]
        need(lo==sink==rad and d(ww[0],"old_raw")==66 and aftersink==ow and word(d(x,"old_raw") for x in ow)==last and
             new==3480 and d(si[415148],"ad_before")==rad,"NO_GLOBAL_ROLLBACK_AND_FIRST_R20_OVERWRITE")
        ar=file(lane,"ad_chain.csv");path=file(lane,"ad_compare_steps.csv")
        need([(d(x,"seq"),d(x,"step"),d(x,"tick"),x["pc"],x["cpu_addr"],x["kind"],d(x,"old_raw"),raw(x)) for x in ar]==[
             (1,414928,5517702,"a386","ad","W",66,rad),(2,415936,5531478,"e597","ad","R",rad,rad),
             (3,415936,5531478,"e597","af","R",66,66)],"ACTUAL_AD_READ_IN_E597_WITHOUT_INTERVENING_WRITE")
        need([(d(x,"step"),x["exec_pc"],x["next_pc"]) for x in path]==[(415936,"e597","e59a"),(415937,"e59a","e59c"),
             (415938,"e59c","e5cb"),(415939,"e5cb","e5d0")] and
             all(tuple(d(x,k) for k in ("ad_before","af_before","ad_after","af_after"))==(rad,66,rad,66) for x in path),
             "EXACT_OBSERVED_E597_PATH")
        outputs[lane]={"descriptor_and_axes":look,"view_read":xs[0],"apply_restore":ev,"first_native_cells":hrows+nrows,
          "q8_math":{"r48":q,"low_row":bottom,"high_row":18432,"weight":"3/11","product":prod,"quotient":div,"native":math},
          "F425_R20":{"values_return_enter_plus_sub":firstchain,"native":fr},"F337_R20":{"values_return_enter_plus_sub":nextchain,
          "source_native":f337,"arithmetic_native":sr},"AD":{"raw_old":66,"raw_new":sink,"native_rows":rr+ww},
          "first_R20_overwrite":{"previous":last,"after":new,"native":ow,"AD_not_rolled_back":rad},
          "E597_native_operands":ar,"E597_compared_steps":path}
    ap,bp=(outputs[k]["E597_compared_steps"] for k in ("A","B"))
    need(all(all(x[k]==y[k] for k in x if not k.startswith("ad_")) for x,y in zip(ap,bp)),
         "E597_AF_PSW_AND_EXECUTION_PATH_UNCHANGED")
    anchor=next(x for x in tailsteps if d(x,"step")==533314)
    endq=next(x for x in tailsteps if d(x,"step")==533608)
    need((anchor["cd_before"],anchor["d2_before"],anchor["tick_before"],endq["r48_after"])==
         ("66","38","7122494","17314"),"LATER_STOCK_CONTEXT_AND_Q")
    return {"inputs":check_inputs(),"lanes":outputs,"later_stock":{
             "natural_CD":66,"natural_D2":38,"F482_read_B_twice_stock66":lat,"identical_step_rows":648,
             "identical_access_rows":1876,"full_q8_both":17314,"whole_state_comparison":False},
            "matched_captures":{"identical_pc_step_cycle_identity":len(s),"identical_access_cursor_identity":len(a),
                 "first_window_step_rows_with_value_changes":sum(x!=y for x,y in zip(s,t)),
                 "first_window_access_rows_with_value_changes":sum(x!=y for x,y in zip(a,b))},
            "qualified_scope":"ONE_FIXED_MODEL_OPERAND_WITH_DOWNSTREAM_AD_AND_E597_INPUT_EFFECT",
            "no_observed_E597_AF_PSW_OR_BRANCH_change":True,"physical_units":"UNKNOWN","whole_state_rollback":False}
def main(a):
    f=open_capture(a.capture);r=seal(a.rom,32768,ROM);m=seal(a.mask,8192,MASK);base=open_base(a.m13)
    rc=bind(f,base,r,m)
    return {"status":"PASS","schema":"motronic405-f425-f482-private-view-witness.v1","capture_sha256":ZIP,
            "external_receipt_sha256":REC,"worker_sha256":WORKER,"new_model_runs_in_verifier":0,
            "fresh_archive_reopen":False,"parent_M13":M13,"scope":SCOPE,"target":TARGET,
            "launch_ids":{x["case"]:x["run_id"] for x in rc["runs"]},"terminal":TERM,**content(f,r,m)}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("capture","m13","rom","mask"):p.add_argument(n,type=Path)
    print(json.dumps(main(p.parse_args()),indent=2,sort_keys=True,ensure_ascii=True))
