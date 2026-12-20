#!/usr/bin/env python3
"""Independently reconstruct fixed A/B/A HSI1 and P23 tape, and join actual saved native speed rows."""
from bisect import bisect_right
from collections import Counter
from pathlib import Path
import argparse,csv,hashlib,io,json,math,re,zipfile

ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
WORKER="ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416"
MODEL_START=120000
HORIZON=8912345
EPOCHS=((0,8,240000,120000,2000),(8,16,300000,2040000,2500),(16,None,240000,4440000,2000))
ADC=[400,222,333,444,555,666,777,888]
SPEED="observed/speed.csv"
IDENT=("job_id","run_id","launcher_nonce")
RECEIPT_KEYS={"schema",*IDENT,"export_sha256","manifest_sha256"}

def need(a,r):
    if not a:raise ValueError(r)
def sha(x):return hashlib.sha256(x).hexdigest()
def pin(p,h,c=16*1024*1024):
    with p.open("rb") as f:b=f.read(c+1)
    need(0<len(b)<=c and sha(b)==h,"trusted file hash "+p.name)
    return b
def parsed(b):
    def pairs(x):
        z=dict(x);need(len(z)==len(x),"ambiguous JSON key")
        return z
    return json.loads(b,object_pairs_hook=pairs,parse_constant=lambda _:need(False,"nonfinite JSON"))
def csv_rows(b):
    return enumerate(csv.DictReader(io.StringIO(b.decode("ascii")),delimiter=";"),2)
def u16(v):return v&65535

def half(group):
    return 2500 if 8<=group<16 else 2000
def nominal_tick(position):
    # Independent closed-form integration over ordinal positions; there is no frequency reset at transition.
    group,k=divmod(position,120)
    if group<8:return MODEL_START+2000*position
    if group<16:return 2040000+2500*(position-8*120)
    return 4440000+2000*(position-16*120)

def schedule(adc=ADC):
    initial=[(0,"BOARD",0,32),(0,"P23",0,1)]+[(0,"ADC",i,x) for i,x in enumerate(adc)]
    wave=[]
    position=1
    phase=[]
    while nominal_tick(position)<HORIZON:
        g,k=divmod(position,120)
        if 1<=k<=116:wave.append((nominal_tick(position),"HSI",1,k%2,position))
        if k==0 and g%2==1:
            t=nominal_tick(position)
            lo=t+3*half(g);hi=t+11*half(g)//2
            for a,v in ((lo,0),(hi,1)):
                if a<HORIZON:phase.append((a,"P23",0,v))
        position+=1
    tape=initial+sorted([w[:4] for w in wave]+phase,key=lambda a:(a[0],a[1]))
    rows={t:i for i,(t,k,a,v) in enumerate(tape,1) if k=="HSI"}
    want="".join(";".join(map(str,x))+"\n" for x in tape).encode()
    gaps=[{"left":w[4],"right":z[4],"ticks":z[0]-w[0]}
          for w,z in zip(wave,wave[1:]) if w[4]//120!=z[4]//120 and z[4]//120 in (8,16)]
    need(gaps==[{"left":956,"right":961,"ticks":10500},{"left":1916,"right":1921,"ticks":12000}],
         "angular grid missing slots are preserved over both boundaries")
    return want,wave,rows,{"counts":dict(Counter(r[1] for r in tape)),"boundary_ticks":[2040000,4440000],
       "position_gaps_at_switch":gaps,"gap_distribution":dict(Counter(b[0]-a[0] for a,b in zip(wave,wave[1:]))),
       "last_hsi":{"ordinal":len(wave),"tape_line":rows[wave[-1][0]],"cycle":wave[-1][0],"model_position":wave[-1][4]},
       "p23_low_high_widths":dict(Counter(y[0]-x[0] for x,y in zip(phase[::2],phase[1::2])))}

def capture(path,cz,rz):
    rb=pin(path/"launcher_receipt.json",rz,8192)
    rc=parsed(rb)
    b=pin(path/"capture.zip",cz)
    need(rc["export_sha256"]==cz and all(type(rc[k]) is str for k in IDENT),"detached outer capture digest, not inner manifest claim")
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        ns=z.namelist()
        need(len(ns)==len(set(ns)) and sum(x.file_size for x in z.infolist())<=64*1024*1024 and z.testzip() is None,
             "bounded actual archive inventory and CRC")
        m=parsed(z.read("manifest.json"))
        need(sha(z.read("manifest.json"))==rc["manifest_sha256"] and set(ns)=={"manifest.json",*m["files"]},
             "external manifest and exact members")
        f={n:z.read(n) for n in ns if n!="manifest.json"}
    need(m["files"]=={n:{"bytes":len(b),"sha256":sha(b)} for n,b in f.items()},"each member content digest is exact")
    return rc,m,f

def derive_source(f,term,adc=ADC):
    tape,hs,tape_lines,schedule_proof=schedule(adc)
    need(f["input_tape.csv"]==tape,"independent byte-for-byte HSI1/polarity/P23/ADC input tape mismatch")
    x=f[SPEED]
    need(x.splitlines()[0]==b"cycle;pc;word4472_raw;cd_raw;timer1;timer2","native speed.csv has no true sequence")
    hs_counts=[v[0] for v in hs];read=[]
    raw=x.decode("ascii").splitlines()
    for line,row in csv_rows(x):
        t,pc,word,cd,t1,t2=row.values()
        t,word,cd,t1,t2=map(int,(t,word,cd,t1,t2))
        post=t+16
        ix=bisect_right(hs_counts,post)-1
        need(ix>=0 and 0<=t<post<=term and (not read or t>read[-1]["pre_tick"]) and
             0<=cd<=255 and 0<=word<=65535 and pc in ("8b83","de84","e05b"),"exact native time, word and PC scope")
        # T1 is the observed post-instruction free-running model counter. It is not the actual divisor register.
        need(t2==ix+1 and t1==u16(post//16),"original post-T1/T2 disagree with delivered HSI1")
        edge=hs[ix]
        read.append({"source_member":SPEED,"sha256":sha(x),"source_line":line,"raw_csv":raw[line-1],
                  "pc":pc,"pre_tick":t,"post_tick":post,"word_raw":word,"native_cd":cd,"native_t1":t1,"native_t2":t2,
                  "tape_edge":{"ordinal":ix+1,"actual_source_line":tape_lines[edge[0]],
                               "tick":edge[0],"model_position":edge[4]},"source_seq":None})
    need(len(read)>100 and read[-1]["pc"]=="e05b","actual sustained native samples")
    long=[d for d in read if d["pc"]=="e05b"]
    assert len(read)-len(long)>=1
    analysis=[];counts=Counter();wrap=0
    for first,second in zip(long,long[1:]):
        y,x=first["tape_edge"],second["tape_edge"]
        # These are the adjacent *observed* native long source stamps. Each interval must actually span 40 slots.
        need(x["model_position"]-y["model_position"]==40 and x["ordinal"]-y["ordinal"] in (36,40),
             "T2/nominal sector alignment (never infer lost HSI from 36 edges)")
        lo,hi=y["tick"],x["tick"]
        cross=[t for t in (2040000,4440000) if lo<t<hi]
        if cross:
            need(len(cross)==1,"two phase switches inside one steady-rate source sample")
            k="MIXED_A_TO_B" if cross[0]==2040000 else "MIXED_B_TO_A"
        else:
            k=("A" if hi<2040000 else "B" if hi<4440000 else "A_RETURN")
        low,high=u16(lo//16),u16(hi//16)
        wrap+=high<low
        div=u16(high-low)
        expected=40_000_000//div
        need(div==(hi-lo)//16 and second["word_raw"]==expected,
             "exact native E05B result contradicts derived model schedule arithmetic")
        if not cross:
            need(second["word_raw"]==(6400 if k=="B" else 8000),"steady classification is interval-derived, never selected by raw")
        s={"epoch":k,"crossed_boundaries":cross,"native":second,"previous_source_line":first["source_line"],
           "divisor_derived_from_HSI1_positions":div,"actual_operand_register_tapped":False,
           "raw_expected_by_model":expected,"from_tape":y,"to_tape":x}
        counts[k]+=1;analysis.append(s)
    need(all(counts[k]>=4 for k in ("A","B","A_RETURN")) and
         counts["MIXED_A_TO_B"]==counts["MIXED_B_TO_A"]==1,"both mixed windows and all three plateaus present")
    return read,long[0],analysis,{**schedule_proof,"observed_speed_rows":len(read),"long_native_rows":len(long),
                                  "native_epoch_counts":dict(counts),"tape_timer1_wraps":wrap,
                                  "initial_long_without_previous_observed_source":"NOT_USED_TO_QUALIFY_PLATEAU"}

LIVE_PINS={"START_RU.html":"b14e4f63d589f479bf856335b7d82d1d6e9f65473d4ec6be8c6b5e555d122079",
 "serve.py":"b7a0bb338efd38189af7077050334362c7838b33d9be6382bacdb07e56dc56c4",
 "rpm_aba_plan.py":"0a690ea202aa1ca9157c4e29161d32f80e5ac51c15589ec17f2b6c376d35b49f",
 "rpm_aba_profile.py":"ebcd6644dd1cf0763edfd63c2206e903b0d018ebee2e8f3aa81d84a875f9e429",
 "fresh_bridge.py":"e6d9950b1a328d0acc437987b72b4bbed396e66506912ca4a22a0670ba3576ac",
 "observer":WORKER,"f20a_lesson.py":"fd916af8d4adbc3caa8de0d7e602e12ebceb046023e3cd16914220939f193bce",
 "f8ca_lesson.py":"8dba3e61b9d6d744e7afd783ee3d2a32d827a1d3534fa60608b8a17be50d16b7"}
CAP="8de88c81ce7d034dc76b1473cb1d0889405f6f703bb9abfb0e0399cf03166137"
REC="9e891394b20d59ae02038c113f0d46b03b4a18a0848d18ec61c1dac4d4ae2e70"
TAPE="4a4f47c374f1c64c5b9a7c352be159e7417fcd6fc03bbef0c631297e6240fd5c"
PROFILE="B25_MODEL_RPM_2000_1600_2000_PREPLANNED_V1"
SCHEMA="motronic405-model-rpm-plan.v1"
BOARD={ "schema":SCHEMA,"profile":PROFILE,"duration_model_cycles":HORIZON,"first_group_tick":120000,
       "initial_model_rpm":2000,"steps_model_rpm":[{"start_group":8,"model_rpm":1600},{"start_group":16,"model_rpm":2000}],
       "adc_raw10":ADC,"phase_policy":"ODD_GLOBAL_GROUP_P23_SLOTS_3_TO_5_5"}
LABEL={"A":"STEADY_A_INITIAL","B":"STEADY_B_1600","A_RETURN":"STEADY_A_RETURN",
       "MIXED_A_TO_B":"MIXED_A_INITIAL_TO_B_1600","MIXED_B_TO_A":"MIXED_B_1600_TO_A_RETURN"}
SER="rpm_aba_word4472_raw"
def edge_check(d,x):
    pos=x["model_position"];g,k=divmod(pos,120)
    cls="A_INITIAL" if g<8 else "B_1600" if g<16 else "A_RETURN"
    need(d=={"ordinal":x["ordinal"],"tape_line":x["actual_source_line"],"requested_tick":x["tick"],"kind":"HSI1",
              "group":g,"position_in_group":k,"nominal_slot":pos,"level":k&1,"phase":cls},"exact native HSI1 edge/epoch/line")

def graph_point(p,x,now):
    fields={"source_member":SPEED,"source_member_sha256":x["sha256"],"source_line":x["source_line"],
            "source_raw_csv":x["raw_csv"],"cycles":x["pre_tick"],"post_instruction_model_cycle":x["post_tick"],
            "pc_hex":"e05b","address_hex":"4472","raw":x["word_raw"],"value_raw":x["word_raw"],"plot_raw":x["word_raw"],
            "cd_raw":x["native_cd"],"timer1_raw":x["native_t1"],"timer2_raw":x["native_t2"],"time_basis":"MODEL_CYCLES",
            "units_status":"RAW_ONLY","stage":"SPEED_POST_INSTRUCTION_SNAPSHOT","source_seq":None,"input_tape_sha256":TAPE}
    need(all(p.get(k)==v and k in p for k,v in fields.items()) and "seq" not in p,
         "production plotted value must retain exact native speed CSV, no claimed ADC seq or physical units")
    edge_check(p["latest_hsi"],x["tape_edge"])
    if now is None:
        need(p["classification"]=="INITIAL_UNPAIRED" and p["interval"] is None,"initial no prior source, not plateau")
        return
    need(p["classification"]==LABEL[now["epoch"]],"the mixed sector can never be relabeled steady from its current edge")
    v=p["interval"];edge_check(v["previous_hsi"],now["from_tape"])
    z=now["to_tape"];y=now["from_tape"]
    need(v["previous_speed_source_line"]==now["previous_source_line"] and
         v["nominal_positions"]==40 and v["elapsed_model_ticks"]==z["tick"]-y["tick"] and
         v["actual_hsi_edges"]==z["ordinal"]-y["ordinal"] and
         v["derived_t1_delta"]==now["divisor_derived_from_HSI1_positions"] and
         v["expected_raw_from_tape_period"]==now["raw_expected_by_model"] and v["raw_equals_period_prediction"] is True and
         v["t1_low_wrap"]==(u16(z["tick"]//16)<u16(y["tick"]//16)),
         "source-derived sector raw arithmetic/phase exact")

def authorize_and_render(p,pf,rom,other,r,m):
    import importlib,sys,ast,subprocess
    from unittest.mock import patch
    fs={k:pin(p/k,v) for k,v in LIVE_PINS.items()}
    sys.path.insert(0,str(p))
    srv=importlib.import_module("serve");P=importlib.import_module("rpm_aba_plan");W=importlib.import_module("rpm_aba_profile")
    b=srv.fresh_bridge
    need(Path(W.__file__).resolve()==p/"rpm_aba_profile.py" and Path(b.__file__).resolve()==p/"fresh_bridge.py" and
         srv.HTML_SHA==LIVE_PINS["START_RU.html"],"exact installed backend")
    listeners=[v for v in ast.walk(ast.parse(fs["serve.py"])) if isinstance(v,ast.Call) and isinstance(v.func,ast.Name) and
               v.func.id=="LocalServer"]
    need(len(listeners)==1 and ast.literal_eval(listeners[0].args[0].elts[0])=="127.0.0.1" and
         len(srv.FRESH_ROUTES+srv.F8CA_ROUTES+srv.LESSON_ROUTES)==13 and
         not [n for n in srv.FRESH_ROUTES if "aba" in n or "live" in n or "write" in n],
         "existing single loopback, no generic live update route")
    ground={"job_id":r["job_id"],"run_id":r["run_id"],"launcher_nonce":r["launcher_nonce"]}
    c=b.Capture.__new__(b.Capture);c.ids=ground
    bridge=W.ProfileBridge.__new__(W.ProfileBridge);bridge.current=c
    q={**ground,"start":350000,"end":5000000,"limit":400,"series":SER}
    previous=parsed(other.read_bytes())
    need(all(previous[k]!=r[k] for k in IDENT),"old comparison is separately sealed")
    def denied(name,fn,key):
        try:fn()
        except ValueError as e:
            need(str(e)==key,"wrong reason "+name+": "+str(e))
            return {"scenario":name,"result":key}
        raise ValueError("false acceptance "+name)
    out=[]
    with patch("socket.socket",side_effect=AssertionError("no sockets")), \
         patch.object(subprocess,"Popen",side_effect=AssertionError("no VM")):
        for label,bad in (
             ("extra live RPM setter field",{**BOARD,"set_during_run":True}),
             ("changed phase policy",{**BOARD,"phase_policy":"FREE_CHANGE"}),
             ("off-boundary rate change",{**BOARD,"steps_model_rpm":[{"start_group":7,"model_rpm":1600},BOARD["steps_model_rpm"][1]]}),
             ("arbitrary RPM",{**BOARD,"steps_model_rpm":[{"start_group":8,"model_rpm":1800},BOARD["steps_model_rpm"][1]]}),
             ("unrepresentable partial interval event",{**BOARD,"steps_model_rpm":[{"start_group":8.5,"model_rpm":1600},BOARD["steps_model_rpm"][1]]})):
            out.append(denied(label,lambda:b.render(bad),"RPM_ABA_EXACT_PREPLANNED_PROFILE"))
        out += [
          denied("previous authenticated stock run id in current graph",lambda:bridge.request("window",{**q,"run_id":previous["run_id"]}),
                 "STALE_OR_FOREIGN_RUN"),
          denied("current identity without qualified A/B/A source",lambda:bridge.request("window",q),"RPM_ABA_WINDOW_NOT_QUALIFIED"),
          denied("old trusted receipt on new capture",lambda:b.read_bundle(pf/"capture.zip",previous),"TRUSTED_EXPORT_SHA_MISMATCH")]
        o=W.verify(pf/"capture.zip",r,rom)
        need(o["status"]=="VERIFIED_HOST_ARCHIVE_REOPENED" and o["fresh_run"] is False,"historical import cannot be labeled newly executed")
    return {"negatives":out,"reopened":o["status"],"exact_runtime_files":LIVE_PINS,"one_existing_api":True}

def main():
    pa=argparse.ArgumentParser(description=__doc__)
    for n in ("proof","package","prior-stock-receipt","rom","mask"):pa.add_argument("--"+n,type=Path,required=True)
    a=pa.parse_args();pr=a.proof
    r,m,f=capture(pr,CAP,REC)
    need(set(r)==RECEIPT_KEYS and r["schema"]=="motronic405-fresh-receipt.v1" and
         all(r[k]==m[k] for k in IDENT) and m["source_mode"]=="FRESH_STOCK_B25_VM" and
         m["rom_sha256"]==ROM and m["mask_sha256"]==MASK and m["worker_sha256"]==WORKER and
         m["transport"]=="NONE" and m["physical_measurement"] is False and m["time_basis"]=="MODEL_CYCLES",
         "exact original ROM/mask/worker and captured mode")
    rawrom=pin(a.rom,ROM,32768);pin(a.mask,MASK,8192)
    need(rawrom[0x6052:0x6055].hex()=="8c3c40" and rawrom[0x605b:0x6060].hex()=="c301724440" and
         rawrom[0x603c:0x6044].hex()=="a1005a40a1620242","exact original E05B consumer and long path dividend")
    need(parsed(f["scenario.json"])==BOARD and m["input_tape_sha256"]==sha(f["input_tape.csv"])==TAPE and
         sha(f["scenario.json"])==m["scenario_sha256"],"profile is exactly before-run scenario and full tape")
    term=m["terminal"];t=term["terminal_tick"]
    rr=dict(i.split("=",1) for i in f["observed/summary.txt"].decode().split())
    trace=list(csv_rows(f["observed/trace.csv"]));te=trace[-1][1]
    need(rr["status"]=="complete" and rr["ROM_check"]=="PASS" and rr["offline_no_uart_client"]=="1" and
         all(rr[k]=="0" for k in ("resets","watchdog","HSI_lost","HSO_overwrite","overruns","collisions")) and
         term["requested_horizon"]==HORIZON and t-HORIZON==term["overshoot_ticks"]==9 and
         rr["model_cycles"]==te["cycles"]==str(t) and str(term["steps"])==te["step"]==rr["steps"] and
         int(te["4472"])==8000 and te["timer2"]=="4020" and
         term["input_events_consumed"]==term["input_tape_rows"]==4064 and rr["events"]=="4064/4064" and
         len(trace)==term["trace_rows"]!=term["observer_events"],"actual terminal inputs, observer, trace separation")
    rows,first,info,schedule_out=derive_source(f,t)
    need(len(rows)==102 and schedule_out["native_epoch_counts"]=={"A":19,"MIXED_A_TO_B":1,"B":23,"MIXED_B_TO_A":1,"A_RETURN":55},
         "separate stable/mixed counts")
    graph=parsed((pr/"window_response.json").read_bytes());res=graph["result"]
    need(all(graph[k]==r[k] for k in RECEIPT_KEYS) and all(res["source"][k]==m[k] for k in (*IDENT,"rom_sha256","mask_sha256",
         "worker_sha256","source_mode","input_tape_sha256","source_manifest_sha256")) and
         res["complete_source_verified"] is True and res["interpolation"]=="NONE" and res["validated_events"]==term["observer_events"],
         "actual window keeps exact run and source identity")
    w=res["window"];low=w["start_model_cycle"];high=w["end_model_cycle"]
    eligible={z["source_line"]:z for z in rows if z["pc"]=="e05b" and low<=z["pre_tick"]<=high}
    by={z["native"]["source_line"]:z for z in info}
    need(set(res["series"])=={SER},"only real native requested graph")
    series=res["series"][SER];pp=series["points"]
    need(len(pp)==len(eligible)==series["raw_matching_count"]==series["returned_count"] and
         not series["downsampled"] and len(pp)==56 and len({d["source_line"] for d in pp})==56,"each eligible graph point retained")
    for z in pp:
        k=z["source_line"]
        graph_point(z,eligible[k],by.get(k))
    actual_mix=[z for z in info if z["crossed_boundaries"]]
    need([(z["native"]["source_line"],z["native"]["word_raw"],z["to_tape"]["actual_source_line"]) for z in actual_mix]==
         [(24,7804,950),(48,6530,1886)],"neither mixed sector can count toward a plateau")
    selected=parsed((pr/"selected_detail.json").read_bytes())
    need(selected["run_id"]==r["run_id"] and selected["point"] in pp and
         selected["point"]["classification"]=="MIXED_B_1600_TO_A_RETURN" and selected["point"]["source_line"]==48
         and "1886" in selected["visible_text"] and "не имеет ADC seq" in selected["visible_text"],
         "actual selected detail exact source shows mixed and no fake sequence")
    run=parsed((pr/"run_response.json").read_bytes())
    need(all(run[k]==r[k] for k in RECEIPT_KEYS) and sha(run["manifest_canonical"].encode())==r["manifest_sha256"]
         and run["qualified_rpm_aba_profile"]["steady_raw_codes"]==[8000,6400,8000]
         and run["qualified_rpm_aba_profile"]["boundary_model_ticks"]==[2040000,4440000],"run response owns same capture")
    out=authorize_and_render(a.package.resolve(),pr,a.rom,a.prior_stock_receipt,r,m)
    mutations=[]
    for case,change,reason in (
       ("transient relabeled plateau",{"classification":"STEADY_A_RETURN"},
        "the mixed sector can never be relabeled steady from its current edge"),
       ("made-up HSI original tape line",{ "latest_hsi":{**selected["point"]["latest_hsi"],"tape_line":1885}},
        "exact native HSI1 edge/epoch/line"),
       ("synthetic ADC seq",-1,"production plotted value must retain exact native speed CSV, no claimed ADC seq or physical units")):
        new={**selected["point"],**(change if isinstance(change,dict) else {"seq":change})}
        try:graph_point(new,eligible[48],by[48])
        except ValueError as e:
            need(str(e)==reason,"unrelated graph negative");mutations.append({"case":case,"refused":str(e)})
        else:raise ValueError("forged point accepted "+case)
    print(json.dumps({"scope":"REAL STOCK MODEL CAPTURE REOPENED; no new VM or network ran in audit",
       "capture_sha256":CAP,"receipt_sha256":REC,"run_ids":{k:r[k] for k in IDENT},
       "stock_prerequisites":{"rom":ROM,"mask":MASK,"worker":WORKER,"phase_lock_physical":False,"transport":"NONE",
                              "physical_units":"UNKNOWN","live_rpm_setter":False},
       "schedule_and_native":schedule_out,
       "last_partial_group":{"group":34,"positions_fed":76,"planned_stop":HORIZON,"observed_stop":t},
       "terminal":term,"initial_unpaired_e05b":first,"actual_mixed_in_native_order":actual_mix,
       "exact_graph_points":len(pp),"graph_source_receipt":graph["manifest_sha256"],"selected_graph_detail":selected,
       "strict_archival_source_and_profile_tests":out,"independent_graph_negatives":mutations},
       sort_keys=True,indent=2))
if __name__=="__main__":main()
