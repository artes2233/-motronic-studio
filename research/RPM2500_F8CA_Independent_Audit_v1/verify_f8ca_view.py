#!/usr/bin/env python3
"""Independent audit of recorded F8CA private read-view and stock F8CB decoy; no executor."""
import argparse, csv, hashlib, io, json, re
from pathlib import Path
from datetime import datetime
from collections import Counter

ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
TAPE="8c68b6caeb9afcd67b4daacebca1e3602f65203ad78bbd6a3f867be791ee2098"
SCE="813a9ee06c980d51a2dd8e4d65b61332a67bd8c52c25639a1ae78b5d04b03040"
WORKER="d1e086eacdf974ee1c032e0d2908d95d8449b1e926119367073a33959c93486a"
OLD_WORKER="ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416"
RECEIPT="671fb3a28b8c78cf5481bab0d455a28e900835eceedb3f5445a81ac2b614d29d"
DELTA="08664b427b149193f8d59be4039662b78ef3d90428455120905b4d996978a8a4"
SRC={"core58.inc":"1864b6df7f60d3a28c8ffebde89a77e4ed720d41bbd2ddc62661e7a5c5217a66",
     "bench_bounded.cpp":"f7d6388899c4c590f0b93a81b11ae60f3b75b9568ac807925f0f1396686bc390",
     "f8ca_proof.inc":"cca664dc2e3e9d91febd8673f866276e07ecd7eb432e07d906b581539ff7f16d",
     "anchor.inc":"a0334e8d828ea71dbc7e07b5eee58edba0bc55fea026979b75024d6bdb12e1c7"}
STD=set(("adc_conversions.csv","adc_lifecycle.csv","adc_ram_access.csv","adc_result_reads.csv","bus_outputs.csv",
         "diagnostics.csv","engine_status.csv","exchange.csv","maps.csv","speed.csv","summary.txt","trace.csv"))
EXTRA={"f8c4_access.csv","f8c4_phases.csv","f8c4_view.csv"}
CPU_STATIC={0x3640:"a21b48",0x3657:"a24c4c",0x36f0:"b24c49",0x3703:"7a4c49",0x3722:"764c49",
            0x9357:"a1ca821a",0x935b:"efdfa2",0x935e:"a04854",0x9361:"a301264550",
            0x9366:"a301284552",0x9375:"ef7f29",0x9378:"c301264550",0x937d:"c301284552",
            0xbcf7:"b18054",0xbd02:"48525458",0xbd2a:"f0"}
MODE={"PassiveReference":"accepted_passive_reference","A":"stock","B":"fixed_view","Restock":"stock","B_repeat":"fixed_view"}
HORIZON=2654321
BOUNDS={"cycle":571280,"last":578348,"step":45283,"resume":45818,"native_read_tick":571830,"native_read_step":45329}

def need(b,m):
    if not b:raise ValueError(m)
def h(b):return hashlib.sha256(b).hexdigest()
def pinned(p,s,cap=2**19):
    with p.open("rb") as f:b=f.read(cap+1)
    need(0<len(b)<=cap and h(b)==s,"wrong trusted hash "+p.name)
    return b
def asrows(b):
    return list(csv.DictReader(io.StringIO(b.decode("ascii")),delimiter=";"))
def descriptor(b):return {"bytes":len(b),"sha256":h(b)}

def inputs(d,rom,mask,reference):
    r,m=pinned(rom,ROM,32768),pinned(mask,MASK,8192)
    need(len(r)==32768 and len(m)==8192,"exact original firmware input geometry")
    pins={"rom":ROM,"mask":MASK,"worker":WORKER,"reference":OLD_WORKER,"scenario":SCE,"tape":TAPE,
          "semantic_delta":DELTA}
    for a,code in CPU_STATIC.items():
        b,o=(r,a-0x8000) if a>=0x8000 else (m,a-0x2000)
        need(b[o:o+len(code)//2].hex()==code,"original program byte witness "+hex(a))
    def at(a,n):return r[a-0x8000:a-0x8000+n]
    need(at(0x82ca,2)==b"\xc6\x00" and at(0xf994,2)==b"\xc4\xf8" and 0xf8ce+0xc6==0xf994
         and at(0xf8c4,10)==bytes((0xc9,4,5,5,112,131,37,37,53,53)),"exact source map slot/body and same-value decoy")
    p=d/"final"
    pinned(p/"f8ca_vm_fixed",WORKER)
    pinned(reference,OLD_WORKER)
    s=json.loads(pinned(p/"scenario.json",SCE,8192))
    tape=pinned(p/"input_tape.csv",TAPE,65536)
    need(s=={"schema":"motronic405-bench-v1","rpm_nominal":2160,"adc_raw10":[117,242,321,456,571,681,786,890],
             "phase_enabled":True,"duration_model_cycles":HORIZON,"steps":[]},"known bounded same-input scenario")
    head=[(0,"BOARD",0,32),(0,"P23",0,1)]+[(0,"ADC",i,v) for i,v in enumerate(s["adc_raw10"])]
    tt=[]
    def cyc(i):return 120000+(i*4_000_000+1080)//2160
    for rev in range(100):
        if cyc(120*rev+1)>=HORIZON:break
        tt.extend((cyc(120*rev+i),"HSI",1,i&1) for i in range(1,117) if cyc(120*rev+i)<HORIZON)
        if rev&1:
            p23=cyc(120*rev+3)
            tt.extend((p23+dt,"P23",0,v) for dt,v in ((0,0),(5000,1)) if p23+dt<HORIZON)
    wire=head+sorted(tt,key=lambda x:(x[0],x[1]))
    need(tape=="".join(";".join(map(str,t))+"\n" for t in wire).encode() and len(wire)==1346,
         "envelope and whole original tape rebuilt independently")
    src={n:pinned(d/"qualified_src"/n,sh).decode() for n,sh in SRC.items()}
    need('const u8 observed=private_f8ca_read_view&&a==0xf8ca?38:stock;' in src["core58.inc"]
         and 'return observed;} u16 any_r16' in src["core58.inc"] and 'mem[CELL] =' not in src["f8ca_proof.inc"]
         and src["f8ca_proof.inc"].count("stock_equal(c,rom)")==3 and
         "require(!in_view&&!c.private_f8ca_read_view" in src["f8ca_proof.inc"] and
         "ANCHOR_CALL=3,ARM_STEP=45283" in src["anchor.inc"],"production code is a fixed data-read view, no modified BIN")
    return r,pins,dict(Counter(t[1] for t in wire))

def captures(d,pins):
    cap=d/"capture"
    raw=pinned(cap/"receipt.json",RECEIPT,30000)
    doc=json.loads(raw)
    need(doc["schema"]=="motronic405-f8ca-process-evidence.v1" and doc["inputs_sha256"]==pins
         and doc["scope"]=="private-linux-vm-not-hardware" and doc["input_tape_events"]==1346
         and doc["requested_model_tick"]==HORIZON and doc["qualified_stock_gate_completed_before_B"] is True
         and doc["original_files_rehashed_after_all"] is True and doc["receipt_is_local_supervisor_observation_not_signature"] is True
         and all(doc[k] is False for k in ("transport","whole_state_rollback","write_hardware")),"detached process evidence policy")
    rr=doc["runs"]
    need([r["case"] for r in rr]==list(MODE) and
         all(len({r[k] for r in rr})==len(MODE) for k in ("run_id","launcher_nonce","pid_observed_by_launcher")),
         "distinct external PIDs/nonces/IDs and ordering")
    prev=0
    out={}
    for run in rr:
        name=run["case"]
        mode=MODE[name]
        need(run["exit"]==0 and run["physical"] is False and run["mode"]==mode and
             run["worker_sha256"]==(OLD_WORKER if name=="PassiveReference" else WORKER) and
             re.fullmatch(r"[a-f0-9]{48}",run["launcher_nonce"]) and
             run["run_id"]=="m8-"+name.lower()+"-"+run["launcher_nonce"] and
             prev<run["monotonic_start_ns"]<run["monotonic_finish_ns"] and
             datetime.fromisoformat(run["started_utc"])<datetime.fromisoformat(run["finished_utc"]),
             "trusted external supervisor execution window")
        prev=run["monotonic_finish_ns"]
        valid=STD if name=="PassiveReference" else STD|EXTRA
        dp=cap/name
        need({p.name for p in dp.iterdir()}==valid and set(run["members"])==valid,"complete bounded VM capture roles")
        files={n:(dp/n).read_bytes() for n in valid}
        need(run["members"]=={n:descriptor(b) for n,b in files.items()},"exact original witness file list and bytes")
        term=(cap/(name+".stdout.log")).read_bytes()
        need(descriptor(term)==run["stdout"] and term==files["summary.txt"] and len(term.splitlines())==1,
             "external stdout matches worker")
        y=dict(k.split("=",1) for k in term.decode().split())
        need((y["status"],y["steps"],y["model_cycles"],y["events"],y["ROM_check"],y["mask"],y["offline_no_uart_client"])==
             ("complete","201459","2654328","1346/1346","PASS","stock_B25","1") and
             all(y[k]=="0" for k in ("resets","watchdog","HSI_lost","HSO_overwrite","overruns","collisions")),
             "exact original terminal result")
        out[name]=files
    need(out["A"]==out["Restock"] and out["B"]==out["B_repeat"] and
         out["PassiveReference"]=={k:out["A"][k] for k in STD},"clean archived Restock and deterministic repeat")
    return out,[{"case":x["case"],"pid":x["pid_observed_by_launcher"],"run_id":x["run_id"],
                 "nonce":x["launcher_nonce"],"members":len(x["members"]),
                 "started_utc":x["started_utc"],"finished_utc":x["finished_utc"]} for x in rr]

def time_and_scope(ph,access,view,rom,treated):
    parts={}
    for x in ph:
        k=(int(x["call_id"]),x["phase"])
        need(k not in parts and int(x["tick_before"])<int(x["tick_after"]),"unique executed pre/post marker")
        parts[k]=x
    need({k for k,p in parts if p=="LOOKUP_CALL"}==set(range(1,17)),
         "distinct naturally reached lookup calls")
    past=-1
    for i,r in enumerate(access,1):
        t=int(r["cycle"]); addr=int(r["cpu_addr"],16)
        need(int(r["seq"])==i and t>=past,"exact native byte sequence and cycle")
        past=t
        if addr>=0x8000:
            need(r["kind"]=="R" and int(r["stock_raw"])==rom[addr-0x8000],"no guest ROM write or changed stock bytes")
        inside=treated and BOUNDS["cycle"]<=t<BOUNDS["last"]
        need(int(r["active_view"])==int(inside),"view active only inside native call")
    n=3
    choose=lambda p:parts[(n,p)]
    arm=choose("LOOKUP_CALL")
    need(tuple(arm[k] for k in ("pc","next_pc","tick_before","c9","r1a","rw6e","d2","cd","filter_before_or_after"))==
        ("935b","363d","571280","3","33482","63694","12","53","4178842"),"exact natural anchor and lookup bank")
    a=[r for r in access if r["call_id"]=="3"]
    decoded=[(r["pc"],r["cpu_addr"],r["stock_raw"]) for r in a
             if r["cpu_addr"] in ("82ca","82cb","f994","f995")]
    need(decoded==[("3640","82ca","198"),("3640","82cb","0"),("3657","f994","196"),("3657","f995","248")],
         "native two-byte descriptor and selected pointer slot")
    reads=[x for x in a if x["cpu_addr"] in ("f8ca","f8cb","f8cc","f8cd")]
    need(len(reads)==1 and tuple(reads[0][k] for k in ("seq","pc","cpu_addr","cycle","step","kind","stock_raw","effective_raw"))==
         ("104","36f0","f8ca","571830","45329","R","37","38" if treated else "37"),
         "only eligible exact active cell read, identical-RAW neighbor is not interchangeable")
    differences=[x for x in access if x["stock_raw"]!=x["effective_raw"]]
    need(differences==(reads if treated else []),"catalog of observed overrides is exactly one cell and one read")
    if treated:
        need([tuple(x[k] for k in ("event","call_id","cycle","step","pc","cpu_addr","stock_raw",
             "old_effective","new_effective","effective_view_differences","guest_rom_differences")) for x in view]==
             [("APPLY_PRIVATE_DATA_READ_VIEW","3","571280","45283","935b","f8ca","37","37","38","1","0"),
              ("RESTORE_PRIVATE_DATA_READ_VIEW","3","578348","45818","9361","f8ca","37","38","37","0","0")],
             "exact F8CA effective view open/close; no guest write")
    else:need(not view,"archive control must not contain a transaction")
    decoy=[x for x in access if x["call_id"]=="1" and x["cpu_addr"]=="f8cb"]
    dpub=parts[(1,"PUBLISH_R54")]
    need([(x["pc"],x["stock_raw"],x["effective_raw"],x["cycle"]) for x in decoy]==
         [("3703","37","37","290270"),("3722","37","37","291136")] and
         dpub["c9"]=="11" and dpub["r54"]=="11929" and
         parts[(1,"FILTER_CALL")]["r57"]=="0" and parts[(1,"PUBLISH_FILTER_HIGH")]["filter_before_or_after"]=="0",
         "real F8CB read-only witness preserved, no claimed F8CB treatment")
    pub=choose("PUBLISH_R54");resolve=choose("FILTER_LSB_NORMALIZED");fc=choose("FILTER_CALL")
    pq=int(reads[0]["effective_raw"])<<8
    need(pub["pc"]=="935e" and pub["tick_after"]=="578348" and int(pub["r48"])==int(pub["r54"])==pq and
         fc["active_view"]=="0" and fc["next_pc"]=="bcf7" and fc["r56"]=="218" and fc["r57"]=="1",
         "native reader feeds original R48→R54 and filter executes outside view")
    def getdata(rr,addresses,k,pcs):
        data=[]
        for i,ad in enumerate(addresses):
            [x]=[r for r in rr if r["cpu_addr"]==ad and r["pc"]==pcs[i] and r["kind"]==k]
            data.append(x)
        return int.from_bytes(bytes(int(x["effective_raw"]) for x in data),"little"),data
    early,_=getdata(a,("48","49"),"R",("935e","935e"))
    late,_=getdata(a,("54","55"),"W",("935e","935e"))
    need(early==late==pq,"actual copied bytes not inferred from interpolator value")
    waddr=("4526","4527","4528","4529")
    init,init_rows=getdata(a,waddr,"R",("9361","9361","9366","9366"))
    final,final_rows=getdata(a,waddr,"W",("9378","9378","937d","937d"))
    bcf7=int(resolve["r54"])
    need(resolve["pc"]=="bcf7" and bcf7==((pq&0xff00)|0x80)
         and init==int(fc["filter_before_or_after"])==4178842 and resolve["r57"]=="1","exact positive consumer branch inputs")
    predicted=init+int(resolve["r56"])*(bcf7-(init>>16))
    need(choose("FILTER_RETURN")["pc"]=="bd2a" and final==predicted and
         final==int(choose("PUBLISH_FILTER_HIGH")["filter_before_or_after"]),
         "both ordered stock word stores independently assemble the computed u32 accumulator")
    need(max(int(r["cycle"]) for r in init_rows)<int(resolve["tick_before"])<
         min(int(r["cycle"]) for r in final_rows)<max(int(r["cycle"]) for r in final_rows)
         and choose("PUBLISH_FILTER_LOW")["next_pc"]=="937d" and
         int(choose("PUBLISH_FILTER_LOW")["filter_before_or_after"])==(init&0xffff0000)|(final&0xffff),
         "partial then full W publication; no claim of whole word atomicity")
    later=[x for x in access if x["call_id"]=="4" and x["cpu_addr"]=="f8ca"]
    need(len(later)==1 and later[0]["pc"]=="36f0" and int(later[0]["cycle"])>BOUNDS["last"]
         and later[0]["effective_raw"]==later[0]["stock_raw"]=="37" and later[0]["active_view"]=="0" and
         parts[(4,"PUBLISH_R54")]["r54"]=="9472","same C9 native later re-read old cell after view closes")
    return {"stock_context":arm,"lookup_cell":reads[0],"f8cb_read_only":{"reads":decoy,"publication":dpub},
            "transactions":view,"lookup_q8_8_r54":pq,"bcf7_r54":bcf7,"input_w4526":init,"filter_R56":218,"filter_R57":1,
            "computed_and_observed_full_w4526":final,"write_byte_witnesses":final_rows,
            "later_read":later[0],"later_q8_8_r54":9472,
            "later_w4526":int(parts[(4,"PUBLISH_FILTER_HIGH")]["filter_before_or_after"])}

def mutation_neg(label, fn, reason):
    try:fn()
    except ValueError as e:
        need(str(e).startswith(reason),label+" rejected for unrelated reason "+str(e))
        return {"case":label,"blocked":str(e)}
    raise ValueError("false acceptance "+label)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("capture-root","rom","mask","reference-worker"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    rom,pins,counts=inputs(a.capture_root,a.rom,a.mask,a.reference_worker)
    f,runs=captures(a.capture_root,pins)
    load=lambda name:tuple(asrows(f[name][n]) for n in ("f8c4_phases.csv","f8c4_access.csv","f8c4_view.csv"))
    A,B,R,repeat=[load(n) for n in ("A","B","Restock","B_repeat")]
    a0,b0,re,rp=[time_and_scope(*data,rom,t) for data,t in ((A,False),(B,True),(R,False),(repeat,True))]
    need(a0==re and b0==rp and (a0["computed_and_observed_full_w4526"],b0["computed_and_observed_full_w4526"])==
         (6257908,6313716) and (a0["later_w4526"],b0["later_w4526"])==(10395112,10450702),
         "one-cell effect plus exact clean restock, previous internal state is not rolled back")
    # Negative datasets exist only in this process memory. None can become a real B capture.
    ph,ac,tx=B
    decoy=[dict(r) for r in ac]
    decoy[103]["cpu_addr"]="f8cb"  # source RAW37 at both nearby addresses; PC/tick/RAW stay untouched
    extra=[dict(r) for r in ac]
    for row in extra:
        if row["seq"]=="100":
            row["effective_raw"]=str((int(row["stock_raw"])+1)%256)
    lying_state=[dict(r) for r in ac]
    for row in lying_state:
        if row["call_id"]=="3" and row["kind"]=="W" and row["cpu_addr"]=="4529":
            row["effective_raw"]="1";row["stock_raw"]="1"
    negatives=[
      mutation_neg("same stock RAW, wrong adjacent decoy cell",lambda:time_and_scope(ph,decoy,tx,rom,True),"only eligible exact"),
      mutation_neg("second modified read of another logical byte",lambda:time_and_scope(ph,extra,tx,rom,True),"catalog of observed overrides"),
      mutation_neg("self-reported sum unchanged but one native consumer byte changed",
                   lambda:time_and_scope(ph,lying_state,tx,rom,True),"both ordered stock"),
      mutation_neg("reuse archived A access stream with honest-looking B phase outputs",
                   lambda:time_and_scope(ph,A[1],tx,rom,True),"view active only"),
    ]
    print(json.dumps({"scope":"EXACT HOST VM CAPTURES REOPENED; no new VM or physical execution in audit",
       "receipt_sha256":RECEIPT,"input_pins":pins,"all_tape_counts":counts,"actual_launches":runs,
       "member_hashes_verified":sum(x["members"] for x in runs),"actual_original_program_opcodes":
       {f"{pc:04X}":v for pc,v in CPU_STATIC.items()},
       "limits":{"target":"F8CA only private data read view", "F8CB":"read-only decoy, no treatment",
                 "original_bin_bytes_changed":0,"whole_guest_rollback":False,"multiple_stimuli":False,"physical_units":"UNKNOWN",
                 "physical_ram_write":False,"transport":"NONE","two_word_publication_atomic":False},
       "A":a0,"B":b0,"stock_restart_all_15_worker_files_match":True,"effect_repeat_all_15_worker_files_match":True,
       "passive_reference_all_12_worker_files_match_A":True,
       "verified_delta_accumulator":b0["computed_and_observed_full_w4526"]-a0["computed_and_observed_full_w4526"],
       "adverse_cases":negatives},indent=2,sort_keys=True))
if __name__=="__main__":main()
