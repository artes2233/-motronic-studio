#!/usr/bin/env python3
"""Independently verify actual F482 one-read A/B pair, including continuation after view close."""
import argparse,io,json,re,stat,zipfile
from pathlib import Path
from f482_oracle import *
from native_adc_same_run import tape_rows

REC="3f86638d6916e79eca18528f53981573c653f22b039d4b6fc2f2c3214a6b9535"
ZIP="46a27a9cb3e91200e7e1a30afac321456d44d88a4bed3a744503eeb8c90dfa29"
M13="6b1b1c52b4f4ff4923dece89e518f2ff6631002d2f062b4f8d9e61a211a1f093"
M13_REC="ae38674509fc4cb9c7be452c30581d184afb1bea04d4e8958d95a62be112b34b"
WORKER="503b20ebf51950c12f95d2f62798cca2184774986e141c73601fba49a6514bf4"
TAPE="2b8a3db9e3339c1a85cd49ac5b6057bce3eac80b3a1aa60201700376ca65fc45"
OLD_ROLES={"native_access.csv","native_steps.csv","windows.csv","applied_inputs.csv","summary.txt"}
NEW_ROLES=OLD_ROLES|{"view_reads.csv","view_events.csv","ad_chain.csv","ad_compare_steps.csv"}
PROFILE="B25_7951_F425_F482_CD66_D2_30_PRIVATE_VIEW_ONLY"
SCHEMA="motronic405-f425-f482-private-view-pair-receipt.v1"
PIN={"package/f482_fixed_observer":WORKER,"package/input_tape.csv":TAPE,
     "package/f482_recipe.inc":"ac2ab43f480a451155509c4cf72fb10d7a9518fa4b9cbab172546f00d8139dcf",
     "package/prepare_fixed.py":"17bbc17cc0a1d743d55d5822aeb15f79ac649a66b7fa8bba3dd34d1ee56ea92d",
     "package/launch_pair.py":"c7cf46bb6e7df317a3a5daf6fad27a8b19b074cd0c62a99ebb526fbb38d73b19",
     "build/core58.inc":"ee8321dd64ed0c4d518c7bcd22fbaaaadcf261829ba3bbee52eae1ab4a8f94af",
     "build/f482_model.cpp":"7ef987f1e3b2c43e2fe7eabd63a4ace4c47a9bc24ecd53e433c5ea906de6cf9d"}
HORIZON=7200003
def load(p,h,cap=6*1024*1024):
    with p.open("rb") as f:b=f.read(cap+1)
    need(0<len(b)<=cap and H(b)==h,"exact external SHA or length: "+p.name)
    return b
def desc(b):return {"bytes":len(b),"sha256":H(b)}
def clear_json(b):
    def strict(x):
        z=dict(x);need(len(z)==len(x),"duplicate JSON keys");return z
    return json.loads(b,object_pairs_hook=strict,parse_constant=lambda k:need(False,"invalid JSON number"))
def manifest(b,n):
    z=zipfile.ZipFile(io.BytesIO(b))
    names=z.namelist()
    need(len(names)==len(set(names))==n and not any(p.startswith("/") or ".." in p.split("/")
         or p.lower().endswith(".bin") or "\\" in p for p in names) and
         not any(stat.S_ISLNK(f.external_attr>>16) for f in z.infolist()) and z.testzip() is None and
         sum(f.file_size for f in z.infolist())<=8*1024*1024,"exact bounded CRC ZIP and no raw ROM export")
    [mn]=[k for k in names if k in ("SHA256SUMS","SHA256SUMS.txt")]
    inv={}
    for l in z.read(mn).decode("ascii").splitlines():
        h,p=l.split(maxsplit=1);p=p.removeprefix("./")
        need(p not in inv,"unique SHA inventory");inv[p]=h
    need(set(inv)==set(names)-{mn} and all(H(z.read(p))==h for p,h in inv.items()),"full ZIP detached release SHA inventory")
    return z,inv

def binding(data,expect):
    need(set(data)==set(expect)==NEW_ROLES and {k:desc(b) for k,b in data.items()}==expect,
         "exact outer receipt member SHA sizes, not internal claims")

def close_values(A,S,label,ad,a_read):
    # Piece of original register path after close, no implication of whole-state reset.
    def ir(op,lo=0,hi=2**32):
        return choose(S,op,lo,hi)
    fst=ir("a3e6",STEP);f=ir("a3da",int(fst["step"])+1)
    dec=ir("a3dd",int(f["step"]));plus=ir("a3e2",int(dec["step"]));minus=ir("a3e6",int(plus["step"]))
    base=a_read["R20"][-1];witness=[x for x in A if int(f["step"])<=int(x["step"])<int(dec["step"])]
    d4=[r for r in witness if r["pc"]=="36a9" and r["kind"]=="R" and r["cpu_addr"] in ("d2","d4")]
    cell=[r for r in witness if r["pc"]=="36f0" and r["kind"]=="R" and r["cpu_addr"]=="f33f"]
    need(d(f,"r1a_before","r20_before")== (0x825a,base) and
         [(r["cpu_addr"],val(r)) for r in d4]==[("d4",62)] and [(r["cpu_addr"],val(r)) for r in cell]==[("f33f",36)] and
         d(dec,"r48_before","r1c_after")== (9216,36),"actual subsequent F337 context, D4/F33F not F425 table")
    need(d(plus,"r20_before","r20_after")== (base,base+30) and d(minus,"r20_before","r20_after","r1c_before")== (base+30,base-6,36),
         "separate following F337 return and final R20")
    z0=op_group(A,dec,wordroles("R",0x49,36,1)+wordroles("W",0x1c,36,2))
    z1=op_group(A,plus,wordroles("R",0x20,base,2)+wordroles("W",0x20,base+30,2))
    z2=op_group(A,minus,wordroles("R",0x1c,36,2)+wordroles("R",0x20,base+30,2)+wordroles("W",0x20,base-6,2))
    j=ir("a383",int(minus["step"]));p=ir("a386",int(j["step"]));nexti=ir("a389",int(p["step"]))
    n=ir("bd3d",int(nexti["step"]))
    need((j["next_pc"],int(p["tick_fetch"]),p["next_pc"],int(n["tick_fetch"]))==("a386",5517702,"a389",5520766) and
         d(p,"r20_before","ad_before","ad_after","af_before","af_after")== (base-6,66,ad,66,66) and
         d(nexti,"r1a_after")== (0x8284,) and d(n,"r20_before","r20_after")== (base-6,3480),
         "observed AD publication, AF coverage and next R20 definition by an independent later native operation")
    op_group(A,j,wordroles("R",0xb7,1,1))
    z3=op_group(A,p,wordroles("R",0x20,ad,1)+wordroles("W",0xad,ad,1))
    z4=op_group(A,n,wordroles("W",0x20,3480,2))
    need(not any(x["kind"]=="W" and x["cpu_addr"] in ("20","21") and int(minus["step"])<int(x["step"])<int(n["step"]) for x in A),
         "no intervening R20 write before later original redefinition fence")
    return {"later_F337_raw":36,"F337_D4_actual_sources":d4,"F337_cell":cell,
       "final_R20":base-6,"ad_written_native":ad,"unchanged_AF_at_store":66,
       "ad_time_tick":int(p["tick_fetch"]),"own_R20_write_and_AD_source_seqs":[z0,z1,z2,z3,z4],"separate_later_R20_overwrite":3480}
def ad_follow(data,actual,ad,rom):
    # Native passive observer remains armed after the first window through the first E597 compare.
    a=rows(data["ad_chain.csv"]);s=rows(data["ad_compare_steps.csv"])
    need([(d(r,"seq","step","tick"),r["pc"],r["cpu_addr"],r["kind"],d(r,"old_raw","value_raw")) for r in a]==[
      ((1,414928,5517702),"a386","ad","W",(66,ad)),((2,415936,5531478),"e597","ad","R",(ad,ad)),
      ((3,415936,5531478),"e597","af","R",(66,66))] and actual["ad_written_native"]==ad,
      "different AD survives past the closed view to actual subsequent consumer, not rollback or inferred read")
    need(len(s)==4 and [(r["requested_pc"],r["exec_pc"],r["next_pc"],d(r,"psw_before","psw_after")) for r in s]==
        [("e597","e597","e59a",(685,2733)),("e59a","e59a","e59c",(2733,2733)),
         ("e59c","e59c","e5cb",(2733,2733)),("e5cb","e5cb","e5d0",(2733,685))] and
        all(d(r,"ad_before","ad_after","af_before","af_after")== (ad,ad,66,66) for r in s),
        "observed same compare path/flags despite changed RAW; not an inferred branch effect")
    code=lambda p,n:rom[p-32768:p-32768+n]
    need(code(0xe597,3)==bytes.fromhex("98adaf"),"original E597 byte comparison")
    return {"native_reads":a[1:],"observed_steps":s,"bounded_paths_and_flags_equal_between_A_B":True,"scope_ends_at_same_observed_branch_path":True}

def evaluate(k,data,rom,state):
    A=rows(data["native_access.csv"]);S=rows(data["native_steps.csv"]);vs=rows(data["view_reads.csv"])
    mode="STOCK_CONTROL" if k=="A" else "PRIVATE_F482_READ_VIEW"
    vv=rows(data["view_events.csv"]);ev=state["single_effective_raw"]
    need(len(vs)==1 and d(vs[0],"seq","native_seq","case_id","step","tick","stock_raw","effective_raw")== (1,449,1,STEP,TICK,66,ev)
       and tuple(vs[0][n] for n in ("pc","requested_addr","cpu_addr","mode"))==("36f0","f482","f482",mode),
       "exact sole native observer joins stock and effective F482 data transfer")
    want=[] if k=="A" else [(1,"APPLY",TICK,66,67),(2,"RESTORE",POST,67,66)]
    need([(int(v["seq"]),v["action"],int(v["tick"]),int(v["before_raw"]),int(v["after_raw"])) for v in vv]==want and
         all(int(v["step"])==STEP and v["pc"]=="36f0" and v["cpu_addr"]=="f482" for v in vv),
         "one tight restoration marker before any downstream guest behavior and no write mode")
    slot=[q for q in A if int(q["cpu_addr"],16)>=32768]
    effective=[]
    for q in slot:
        cpu=int(q["cpu_addr"],16);orig=rom[cpu-32768]
        need(q["kind"]=="R" and int(q["requested_addr"],16)==cpu and int(q["old_raw"])==orig,
             "all observed original ROM bytes requested=resolved; no guest write or old RAW claim")
        if val(q)!=orig:effective.append((int(q["seq"]),q["pc"],q["cpu_addr"],int(q["tick"]),val(q)))
    need(effective==([] if k=="A" else [(449,"36f0","f482",TICK,67)]),"one and only one altered actual ROM-data operand")
    target=check_first(A,S,state)
    ad=state["conditional_AD_if_same_F337_and_B7"]
    follow=close_values(A,S,k,ad,target)
    watch=ad_follow(data,follow,ad,rom)
    later=[q for q in A if q["kind"]=="R" and q["cpu_addr"]=="f482" and int(q["tick"])>POST]
    need([(int(r["case_id"]),int(r["seq"]),r["pc"],int(r["tick"]),val(r)) for r in later]==[
         (2,2210,"3703",7125790,66),(2,2233,"3722",7125918,66)],"later natural F482 reads restored original RAW in separate observed context")
    a2=choose(S,"a3da",525000)
    need(d(a2,"tick_fetch","cd_before","d2_before","ad_before","af_before","r1a_before")== (7122494,66,38,61,61,0x8254) and
       [(q["cpu_addr"],val(q)) for q in A if q["case_id"]=="2" and q["pc"]=="36a9" and int(q["seq"])<2210 and q["cpu_addr"] in ("cd","d2","d4")]
       ==[("cd",66),("d2",38)],"actual later native same byte at D2=38, not same treatment phase")
    return {"native_first_view":target,"stripped_modeled_view_after":POST,"F337_and_AD":follow,"AD_consumer_after_scope":watch,
      "later_stock_reads":later,"later_D2":38,"explicit_no_whole_state_rollback":True},A,S

def run(a):
    p=a.source
    ra=load(p/"capture/pair_receipt.json",REC,65536);r=clear_json(ra)
    fw=load(a.rom,ROM,32768);mask=load(a.mask,MASK,8192);pred=predict(fw,mask)
    bins={n:load(p/n,h) for n,h in PIN.items()}
    core=bins["build/core58.inc"].decode();model=bins["build/f482_model.cpp"].decode()
    need("const u8 effective=f482_private_view?f482_private_view(cycles,PPC,requested,a,raw):raw;" in core and
      "return effective;" in core and "need(equal(rom.begin(),rom.end(),c.mem.begin()+32768)&&equal(mask.begin(),mask.end(),c.mem.begin()+8192)" in model,
      "pinned actual worker source implements guarded read view and unchanged original arrays")
    need(r["schema"]==SCHEMA and r["profile"]==PROFILE and r["process_count"]==2 and
      re.fullmatch(r"f482batch-[0-9a-f]{32}",r["batch_id"]) and r["requested_tick"]==HORIZON and
      r["pinned_M13_capture_sha256"]==M13 and r["pinned_M13_receipt_sha256"]==M13_REC and
      r["input_identity"]=={"rom":desc(fw),"mask":desc(mask),"tape":desc(bins["package/input_tape.csv"]),
        "worker":desc(bins["package/f482_fixed_observer"])} and r["original_files_after"]=={"rom":desc(fw),"mask":desc(mask)} and
      r["scope"]=={"arbitrary_writes":False,"export_modified_rom":False,"external_transport":False,"fixed_data_read_view":True,
        "model_only":True,"physical_ecu":False,"whole_state_rollback":False,"writes_original_or_guest_memory":False} and
      r["status"]=="CAPTURED_A_AND_B", "exact current pair scope and provenance")
    need(r["target"]=={"address":"f482","b6":0,"cd":66,"column_index":1,"d2":30,"effective_raw":67,
        "expected_view_hit_count":1,"fetched_pc":"36f0","mutable_slots":0,"native_seq":449,"restore_before_tick_end":POST,
        "row_index":5,"step":STEP,"stock_raw":66,"table":"F425","tick":TICK},"one exact declared address/opcode/time target")
    aa,bb=r["runs"]
    need([(x["case"],x["mode"]) for x in (aa,bb)]==[("A","stock"),("B","f482")] and
      all(aa[n]!=bb[n] for n in ("pid","run_id","launch_nonce")) and aa["finished_ns"]<bb["started_ns"],
      "two distinct recorded gated launches, not duplicate copies or same paused session")
    with zipfile.ZipFile(io.BytesIO(load(a.m13,M13))) as z:
        old_ref=z.read("receipt.json");need(H(old_ref)==M13_REC and clear_json(old_ref)["run_id"]==r["reference_stock_run_id"],
          "prior durable and independent F425 stock control")
        old_data={n:z.read("native/"+n) for n in OLD_ROLES}
        need(z.read("input_tape.csv")==bins["package/input_tape.csv"],"no alteration of mutually used stimulus")
    datas={};pr={};term={};proof={}
    for x in (aa,bb):
        c=x["case"];root=p/"capture"/c
        need(x["pid"]>0 and x["exit_code"]==0 and 0<x["elapsed_monotonic_ns"]<=16*10**9 and x["started_ns"]<x["finished_ns"] and
        re.fullmatch(r"f482run-[a-f0-9]{32}",x["run_id"]) and re.fullmatch(r"[a-f0-9]{48}",x["launch_nonce"]),"external process PID/nonce/exits/timing")
        data={n:load(root/"native"/n,v["sha256"]) for n,v in x["native"].items()}
        binding(data,x["native"])
        lg=load(root/"worker.stdout",x["worker_stdout"]["sha256"],8192)
        term[c]=dict(g.split("=",1) for g in lg.decode().split())
        need(desc(lg)==x["worker_stdout"] and lg==data["summary.txt"] and term[c]==x["terminal"] and
            term[c]["status"]=="complete" and term[c]["applied"]=="4613/4613" and
            term[c]["terminal_tick"]=="7200020" and term[c]["steps"]=="539079" and
            all(term[c][f]=="0" for f in ("guest_resets","watchdog","HSI_late","HSI_lost","HSO_overwrite","uart_output","overruns","collisions")) and
            all(term[c][f]=="1" for f in ("rom_bytes_unchanged","mask_bytes_unchanged","no_uart_client")),
            "same native terminal cuts and program continues clean")
        pr[c],A,S=evaluate(c,data,fw,pred["values"][c]);datas[c]=data;proof[c]=(A,S)
        need((len(A),len(S))==(3322,1136),"actual bounded native observations")
    x,y=datas["A"],datas["B"]
    need(all(x[n]==old_data[n] for n in OLD_ROLES) and x["applied_inputs.csv"]==y["applied_inputs.csv"] and
         x["windows.csv"]==y["windows.csv"] and x["summary.txt"]==y["summary.txt"] and
         len(tape_rows(bins["package/input_tape.csv"],HORIZON))==4613,"exact five new control roles from old qualified M13 and matched applied input bytes")
    aA,sA=proof["A"];aB,sB=proof["B"]
    data_fields=("old_raw","value_raw")
    step_fields=("seq","case_id","step","tick_before","tick_fetch","tick_after","requested_pc","exec_pc","next_pc")
    need(len(aA)==len(aB) and len(sA)==len(sB) and
      all({k:v for k,v in u.items() if k not in data_fields}=={k:v for k,v in w.items() if k not in data_fields} for u,w in zip(aA,aB)) and
      all(tuple(u[k] for k in step_fields)==tuple(w[k] for k in step_fields) for u,w in zip(sA,sB)),
      "same observed time and native cursor, addresses, PCs and operation kinds")
    ds=[(u,v) for u,v in zip(sA,sB) if u!=v];dm=[(u,v) for u,v in zip(aA,aB) if u!=v]
    need(len(ds)==343 and all(int(u["step"])>=STEP and u["case_id"]=="1" for u,v in ds) and
       len(dm)==36 and all(int(u["seq"])>=449 and u["case_id"]=="1" for u,v in dm) and
       sum(i["case_id"]=="2" for i in sA)==648 and sum(i["case_id"]=="2" for i in aA)==1876,
       "deterministic bounded observation difference, no logical location or later context substitutions")
    negatives={}
    def fail(n,f,t):
        try:f()
        except ValueError as e:need(t in str(e),"wrong reason "+n);negatives[n]=str(e)
        else:raise ValueError("accepted negative "+n)
    def edit(data,n,b,c):
        need(data[n].count(b)==1,"negative targets one source row")
        return {**data,n:data[n].replace(b,c,1)}
    mut=edit(y,"native_access.csv",b"449;1;414806;5516150;OP;R;36f0;f482;f482;66;67",
             b"449;1;414806;5516150;OP;R;36f0;f483;f483;66;67")
    fail("same stock raw wrong ROM cell",lambda:evaluate("B",mut,fw,pred["values"]["B"]),"altered actual ROM-data operand")
    cur=edit(y,"ad_chain.csv",b"2;415936;5531478;e597;ad;R;60;60",b"2;415936;5531478;e597;ad;R;61;61")
    fail("pretend earlier AD signal was reset after releasing view",lambda:evaluate("B",cur,fw,pred["values"]["B"]),"different AD survives")
    late=edit(y,"view_events.csv",b"2;RESTORE;5516162;",b"2;RESTORE;5517762;")
    fail("view falsely held after downstream AD store",lambda:evaluate("B",late,fw,pred["values"]["B"]),"restoration marker")
    fail("recalculate claims on input but original detached receipt never reissued",lambda:binding(cur,bb["native"]),"outer receipt")
    fail("stock reference or archived A receipt reused as fresh different B",lambda:binding(y,aa["native"]),"outer receipt")
    z,inv=manifest(load(a.capture,ZIP),30)
    with z:
        exact={**{"pair_receipt.json":ra},**{n.split("/")[-1]:b for n,b in bins.items() if n.startswith("package/")},
               **{c+"/worker.stdout":datas[c]["summary.txt"] for c in ("A","B")},
               **{f"{c}/native/{n}":b for c,k in datas.items() for n,b in k.items()}}
        need(all(z.read(n)==b for n,b in exact.items()),"frozen ZIP includes the exact inspected receipt, worker, traces and code")
    return {"frozen_raw_capture_sha256":ZIP,"detached_pair_receipt_sha256":REC,"raw_ZIP_CRC_entries":30,"raw_ZIP_SHA_entries":len(inv),
      "direct_audited_zip_members":len(exact),"fresh_processes":{k:{i:x[i] for i in ("run_id","launch_nonce","pid","started_ns","finished_ns")} for k,x in zip(("A","B"),(aa,bb))},
      "source_pins":PIN,"source_stock_equals_M13_roles":sorted(OLD_ROLES),"input_applied_byte_equal":True,"observer_step_values_different":343,
      "observer_access_values_different":36,"later_identical_context_step_rows":648,"later_identical_context_access_rows":1876,
      "theoretical_oracle":pred,"actual_pair":pr,"terminal":term,"negative_tests":negatives,"read_only_model":True,
      "arbitrary_physical_write_or_transport":False,"no_VM_reruns_by_auditor":0}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("source","rom","mask","m13","capture"):p.add_argument("--"+n,type=Path,required=True)
    print(json.dumps(run(p.parse_args()),indent=2,sort_keys=True))
if __name__=="__main__":main()
