#!/usr/bin/env python3
"""Source-bound independent fixed-model-RPM replay and exact read-only gateway tests."""
import argparse, hashlib, io, json, csv, zipfile, re, sys, ast, importlib
from bisect import bisect_right
from collections import Counter
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
WORKER="ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416"
SOURCE="1720338d44a22ca6d3a4be1c97b276396f41001020621196c1f6e24d9a955470"
OBSERVER_CPP="d29d9f70bcf40afc8f8177a101070ee142f3c3e56192573996c998c83a3272bc"
CORE="250272f0a31635f54887f01fc603cd69d5834e2417ac9e29ae9c46e6b820d1ea"
OLD_CAPTURE="a465e6430a2e0f63637dcbf03beaaa10f84b03c9d3c7f5f1a303c66a2f97d35d"
OLD_RECEIPT="9078a430bd27d32e9b8470d98d2d7335b2de8b97d4ca32e852826200d3d693bd"
BRIDGE="2a223eec873f9fb393201a05a0449848e49d4cc0b12b6c153367f212ba11fe32"
PROFILE="B25_MODEL_RPM2500_FIXED_V1"
SERIES="rpm_word4472_raw"
IDS=("job_id","run_id","launcher_nonce")
SPEED="observed/speed.csv"
HORIZON=10123459
ADC=[400,222,333,444,555,666,777,888]
RECEIPT_KEYS={"schema",*IDS,"manifest_sha256","export_sha256"}

def need(v,n):
    if not v:raise ValueError(n)
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(path,expected,cap=16777216):
    with path.open("rb") as fd:b=fd.read(cap+1)
    need(0<len(b)<=cap and sha(b)==expected,"trusted digest: "+path.name)
    return b
def j(b):
    def strict(pairs):
        d=dict(pairs);need(len(d)==len(pairs),"ambiguous keys")
        return d
    return json.loads(b,object_pairs_hook=strict,parse_constant=lambda x:need(False,"nonfinite JSON"))
def rows(b):
    return enumerate(csv.DictReader(io.StringIO(b.decode("ascii")),delimiter=";"),2)

def stock_math(rom,mask,core):
    r=pin(rom,ROM,32768);m=pin(mask,MASK,8192)
    need(len(r)==32768 and len(m)==8192,"stock input profile exact geometry")
    frag={0x8b72:"a180841ca11e001e8c921c",0xde73:"a1808438a11e003a8c9238",
          0xe024:"a0403e4b0166442a3cab016a443ec30166442a",
          0xe03c:"a1005a40a162024288003edf090c01400c013ce7f2ff8c3c40d504a1ffff40c301724440"}
    for p,t in frag.items():need(r[p-32768:p-32768+len(t)//2].hex()==t,"stock arithmetic section "+hex(p))
    short=r[0x8b73-32768:0x8b75-32768]+r[0x8b77-32768:0x8b79-32768]
    long=r[0xe03d-32768:0xe03f-32768]+r[0xe041-32768:0xe043-32768]
    need(int.from_bytes(short,"little")==2_000_000 and int.from_bytes(long,"little")==40_000_000,"actual dividend bytes")
    for p,reg in ((0x8b83,0x1c),(0xde84,0x38),(0xe05b,0x40)):
        opcode=r[p-32768:p-32768+5]
        need(opcode==bytes((0xc3,1,0x72,0x44,reg)),"native producer writes word 4472 "+hex(p))
    cpp=pin(core/"bench_bounded.cpp",OBSERVER_CPP).decode()
    cpu=pin(core/"core58.inc",CORE).decode()
    need('p==0xe05b||p==0x8b83||p==0xde84' in cpp and
         "speed<<dec<<t<<';'<<hex<<p<<dec<<';'<<w(0x4472)<<';'<<r(0xcd)<<';'<<c.t1<<';'<<c.t2count" in cpp
         and 'if(e.kind=="HSI")c.hsi_pin(e.id,e.v);' in cpp,"observer uses pre-PC/tick and post-state")
    q=cpu.split("void mcs96_device::st_indexed_2w_full()",1)[1].split("}",2)[2][:500]
    need("next(m_long_index ? 8 : 7)" in q and "next_t1+=16" in cpu and
         "if(pin==1&&(ioc0&128)&&state!=bool(hsi&8))t2edge();" in cpu,
         "T1 /16 and HSI1-gated T2 from pinned engine")
    return {"rom_sha":ROM,"mask_sha":MASK,"stock_fragments":{f"{p:04X}":t for p,t in frag.items()},
            "stock_native_writer_pcs":["8B83","DE84","E05B"],"post_long_index_store_ticks":16,
            "dividend_short":2_000_000,"dividend_long":40_000_000,"timer1_clock_divisor_model":16,
            "observed_tick_semantics":"pre-instruction cycle and PC; RAW4472, CD, T1 and T2 are post-instruction"}

def replay(p,zc,rc,rpm):
    cap=pin(p/"capture.zip",zc);rec=j(pin(p/"launcher_receipt.json",rc,8192))
    need(set(rec)==RECEIPT_KEYS and rec["schema"]=="motronic405-fresh-receipt.v1" and
         rec["export_sha256"]==zc,"matching external supervisor receipt")
    with zipfile.ZipFile(io.BytesIO(cap)) as z:
        allnames=z.namelist();need(len(allnames)==len(set(allnames))==18 and z.testzip() is None,"zip role/CRC")
        mb=z.read("manifest.json");m=j(mb)
        need(sha(mb)==rec["manifest_sha256"] and set(allnames)=={"manifest.json",*m["files"]},"exact manifest receipt")
        f={n:z.read(n) for n in allnames if n!="manifest.json"}
    need(all(m[k]==rec[k] for k in IDS) and
         (m["rom_sha256"],m["mask_sha256"],m["worker_sha256"],m["observer_source_archive_sha256"])==(ROM,MASK,WORKER,SOURCE)
         and m["source_mode"]=="FRESH_STOCK_B25_VM" and m["physical_measurement"] is False and
         m["time_basis"]=="MODEL_CYCLES" and m["transport"]=="NONE","stock profile, source and scope")
    need(m["files"]=={n:{"bytes":len(b),"sha256":sha(b)} for n,b in f.items()},"every native source member")
    c=j(f["scenario.json"])
    bench={"schema":"motronic405-bench-v1","rpm_nominal":rpm,"adc_raw10":ADC,"phase_enabled":True,
           "duration_model_cycles":HORIZON,"steps":[]}
    need(c==bench and f["scenario.json"]==(json.dumps(bench,sort_keys=True,separators=(",",":"))+"\n").encode(),
         "fixed exact bench profile (no dynamic RPM input)")
    need(m["scenario_sha256"]==sha(f["scenario.json"]) and m["input_tape_sha256"]==sha(f["input_tape.csv"]),
         "exact sealed scenario and tape digest")
    half=4_000_000//rpm
    need(half*rpm==4_000_000 and half%16==0,"integral model time grid")
    head=[(0,"BOARD",0,32),(0,"P23",0,1)]+[(0,"ADC",ch,v) for ch,v in enumerate(ADC)]
    tape=[]
    et=[];es=[]
    for t0 in range(120000,HORIZON,half*120):
        nrev=(t0-120000)//(half*120)
        for k in range(1,117):
            t=t0+k*half
            if t>=HORIZON: break
            tape.append((t,"HSI",1,k%2));et.append(t);es.append(nrev*120+k)
        if nrev%2:
            for d,v in ((3*half,0),(3*half+5000,1)):
                if t0+d<HORIZON:tape.append((t0+d,"P23",0,v))
    expected=head+sorted(tape,key=lambda x:(x[0],x[1]))
    need(f["input_tape.csv"]=="".join(";".join(map(str,line))+"\n" for line in expected).encode(),
         "entire independently reconstructed tape, HSI1 polarity/gaps and P23 schedule")
    gap=Counter(b-a for a,b in zip(et,et[1:]))
    need(set(gap)=={half,5*half},"model missing-position spacing")
    term=m["terminal"];terminal=term["terminal_tick"]
    summary=dict(s.split("=",1) for s in f["observed/summary.txt"].decode().split())
    need(summary["status"]=="complete" and summary["ROM_check"]=="PASS" and
         summary["offline_no_uart_client"]=="1" and summary["mask"]=="stock_B25" and
         all(summary[k]=="0" for k in ("resets","watchdog","HSI_lost","HSO_overwrite","overruns","collisions"))
         and summary["events"]==f"{len(expected)}/{len(expected)}" and
         len(expected)==term["input_tape_rows"]==term["input_events_consumed"] and
         term["requested_horizon"]==HORIZON and 0<=terminal-HORIZON==term["overshoot_ticks"]<=1024 and
         int(summary["model_cycles"])==terminal and int(summary["steps"])==term["steps"],"stock terminal distinct counters")
    f1=40*half//16;want=40_000_000//f1
    slow=2_000_000//(2*half//16)
    ck=[]
    text=f[SPEED].decode("ascii").splitlines()
    need(text[0]=="cycle;pc;word4472_raw;cd_raw;timer1;timer2" and
         all("seq" not in k for k in text[0].split(";")),"no true source seq in speed CSV")
    for source_line,x in rows(f[SPEED]):
        t=int(x["cycle"]);pc=x["pc"];post=t+16
        v,cd,u,w=[int(x[k]) for k in ("word4472_raw","cd_raw","timer1","timer2")]
        need((not ck or t>ck[-1]["cycle"]) and post<=terminal and
             pc in ("8b83","de84","e05b"),"native speed PC/chronology")
        idx=bisect_right(et,post)-1
        need(idx>=0 and w==idx+1 and u==(post//16)%65536,"same-run post-store timer snapshots on actual tape")
        need(v==(want if pc=="e05b" else slow) and 0<=cd<=255,"observed raw matches store-path arithmetic")
        ck.append({"line":source_line,"cycle":t,"post":post,"pc":pc,"raw":v,"t1":u,"t2":w,"cd":cd,
                   "model_grid_index":es[idx],"latest_hsi":et[idx],"raw_text":text[source_line-1]})
    long=[x for x in ck if x["pc"]=="e05b"]
    origin=Counter();wrap=0
    for x,y in zip(long,long[1:]):
        need(y["model_grid_index"]-x["model_grid_index"]==40 and y["latest_hsi"]-x["latest_hsi"]==40*half
             and y["t2"]-x["t2"] in (36,40),"39/40/36 slot confusion or wrong width")
        d1=(x["latest_hsi"]//16)%65536;d2=(y["latest_hsi"]//16)%65536
        need((d2-d1)%65536==f1,"model T1 interval across wraps")
        origin[y["t2"]-x["t2"]]+=1
        wrap+=d2<d1
    need(len(long)>100 and len(ck)-len(long)==2 and set(origin)=={36,40} and wrap>0,"sample coverage")
    tr=list(rows(f["observed/trace.csv"]))
    t=tr[-1][1]
    need(len(tr)==term["trace_rows"] and int(t["cycles"])==terminal and int(t["step"])==term["steps"]
         and int(t["4472"])==want and int(t["timer2"])==len(et)
         and int(summary["final_4472_raw"])==want,"independent terminal trace native RAW4472 and T2")
    proof={"nominal_model_setting":rpm,"test_case":"constant input before run, no qualified dynamic RPM or hardware inference",
           "capture_sha256":zc,"receipt_sha256":rc,"ids":{k:rec[k] for k in IDS},"terminal":term,
           "tape":{"input_type_counts":dict(Counter(v[1] for v in expected)),"normal_half_ticks":half,
                   "gap_counts":dict(gap),"steady_sector_model_ticks":40*half,"derived_t1_divisor":f1,
                   "tape_derived_T1_wraps":wrap,"observed_t2_step_counts_between_long_stores":dict(origin)},
           "source_member":SPEED,"source_sha256":sha(f[SPEED]),"long_native_points":len(long),
           "startup_native_points":2,"observed_raw4472":want,"first_steady":long[0],"last_steady":long[-1],
           "native_divisor_register_directly_tapped":False,"source_seq_exists":False}
    return rec,m,c,f,proof,long

def point_to_csv(p,x,source_sha):
    need("seq" not in p and p["source_seq"] is None,"fake ADC-style sequence on speed point")
    need((p["source_member"],p["source_member_sha256"],p["source_line"],p["source_raw_csv"])==
         (SPEED,source_sha,x["line"],x["raw_text"]),"original saved CSV row and trusted digest")
    need((p["cycles"],p["post_instruction_model_cycle"],p["pc_hex"],p["value_raw"],p["plot_raw"],p["timer1_raw"],p["timer2_raw"],
          p["cd_raw"],p["address_hex"],p["time_basis"],p["units_status"],p["stage"])==
         (x["cycle"],x["post"],x["pc"],x["raw"],x["raw"],x["t1"],x["t2"],x["cd"],"4472",
          "MODEL_CYCLES","RAW_ONLY","SPEED_POST_INSTRUCTION_SNAPSHOT"),"no relabel of raw speed point or actual timer/PC")
    need((p["latest_tape_hsi_tick"],p["latest_tape_hsi_nominal_position"])==
         (x["latest_hsi"],x["model_grid_index"]),"point tape cursor agrees")
    need(not any(k in p for k in ("rpm_measured","rpm_physical","event_seq","adc_seq")),"no new physical or event field")

def graph(path,new):
    rec,m,c,f,proof,points=new
    raw=path.read_bytes();obj=j(raw)
    need(all(obj[k]==rec[k] for k in RECEIPT_KEYS),"foreign graph receipt")
    res=obj["result"];w=res["window"];series=res["series"][SERIES]
    a,b,cap=[w[k] for k in ("start_model_cycle","end_model_cycle","max_points_per_series")]
    need(0<=a<b<=m["terminal"]["terminal_tick"] and b-a<=5_000_000 and 4<=cap<=2000 and res["complete_source_verified"] is True
         and res["interpolation"]=="NONE" and res["validated_events"]==m["terminal"]["observer_events"] and
         set(res["series"])=={SERIES} and all(res["source"][k]==m[k] for k in (*IDS,"rom_sha256","mask_sha256","worker_sha256",
                   "input_tape_sha256","source_manifest_sha256","source_mode")),"graph verification/one qualified series")
    valid={x["line"]:x for x in points if a<=x["cycle"]<=b}
    result=series["points"];seen=[p["source_line"] for p in result]
    need(seen==sorted(set(seen)) and 0<len(result)<=cap and len(result)==series["returned_count"] and
         len(valid)==series["raw_matching_count"] and len(result)<=len(valid),"full eligible domain not guessed")
    for p in result:point_to_csv(p,valid[p["source_line"]],proof["source_sha256"])
    return {"sha256":sha(raw),"matched":len(seen),"eligible":len(valid),"source_lines":seen,
            "native_aligned_points":result}

RELEASE={"serve.py":"6b436f93ce68b79b78626a3e0cddc89c4ee0f38851597a75668dfa13ea2a90be",
         "START_RU.html":"baeefb8d3ca746c53903a3ea15c2492ec52d39a2fc1170623de2cb95b39c7eb6",
         "rpm_profile.py":"cfaea468dd3256082a2b69ca684f8d263ccbc118bc436cefd3eb0b193f092763",
         "observer":WORKER,"fresh_bridge.py":BRIDGE,
         "adc2_profile.py":"0014530031f793875f9dab5f6c9dae33f6226cdae7b09c231557afe2a9b0fb7e"}
NEW_CAPTURE="77fb139662b29117ef049d345eca273cb761714f274316458f5fbc0d4ea9ae10"
NEW_RECEIPT="1ac5748d15cd755ef16a4b55df8f3f98caefd8dc93bd65eb05cd6f0391f08e8f"

def refuses(label,fn,message):
    try:fn()
    except ValueError as e:
        need(str(e)==message,"unrelated rejection "+label+": "+str(e))
        return {"case":label,"decision":message}
    raise ValueError("false acceptance "+label)

def api(package,new,old,proof_dir,original_rom,window):
    read={n:pin(package/n,h) for n,h in RELEASE.items()}
    sys.path.insert(0,str(package))
    srv=importlib.import_module("serve")
    B=srv.fresh_bridge;R=srv.rpm_profile
    need(Path(srv.__file__).resolve()==package/"serve.py" and Path(R.__file__).resolve()==package/"rpm_profile.py",
         "exact executed profile modules")
    tree=ast.parse(read["serve.py"])
    listeners=[x for x in ast.walk(tree) if isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id=="LocalServer"]
    need(len(listeners)==1 and ast.literal_eval(listeners[0].args[0].elts[0])=="127.0.0.1","one loopback in real backend")
    rec,m,c,cdata,p,records=new
    ore,om,oc,of,op,_=old
    ref=package/"rpm_reference_2000"
    need(ore==j(pin(ref/"launcher_receipt.json",OLD_RECEIPT,8192)) and om==j(pin(ref/"manifest.json",ore["manifest_sha256"]))
         and all((ref/n).read_bytes()==of[n] for n in ("scenario.json","input_tape.csv",SPEED,"observed/trace.csv","observed/summary.txt")),
         "immutable installed old control is exact, not second live run")
    c0=B.Capture.__new__(B.Capture);c0.ids={k:rec[k] for k in IDS}
    bridge=R.ProfileBridge.__new__(R.ProfileBridge);bridge.current=c0
    query={**c0.ids,"start":333392,"end":583392,"limit":400,"series":SERIES}
    first=window["native_aligned_points"][0]
    match={row["line"]:row for row in records}[first["source_line"]]
    tc=SimpleNamespace(host="127.0.0.1:8765",token="X"*43,fresh=bridge)
    def exact_query(q):
        raw=json.dumps(q).encode("ascii")
        h=srv.Handler.__new__(srv.Handler);h.server=tc;h.client_address=("127.0.0.1",9999)
        h.path="/api/mvp03/window";h.rfile=io.BytesIO(raw);h.headers=Message()
        for k,v in {"Origin":"http://"+tc.host,"Host":tc.host,"X-Bench-Token":tc.token,"Content-Type":"application/json",
                    "Content-Length":str(len(raw)),"Sec-Fetch-Site":"same-origin"}.items():h.headers.add_header(k,v)
        out=[];h.send_data=lambda st,r,*a:out.append((st,j(r)))
        h.do_POST()
        need(len(out)==1 and out[0][0]==409,"qualification handling unexpectedly processed unsafe request")
        return out[0][1]["error"]
    out=[]
    with patch("socket.socket",side_effect=AssertionError("unexpected socket")), \
         patch.object(B.subprocess,"run",side_effect=AssertionError("unexpected VM")):
        out+=[
          {"case":"current identity without qualified evidence","decision":exact_query(query)},
          {"case":"mix old run ID with new job and nonce","decision":exact_query({**query,"run_id":ore["run_id"]})},
        ]
        need([k["decision"] for k in out]==["RPM_WINDOW_NOT_QUALIFIED","STALE_OR_FOREIGN_RUN"],"exact route refusals")
        for case,cfg in (("wrong nominal setting",{**c,"rpm_nominal":2499}),
                         ("phase disabled",{**c,"phase_enabled":False}),
                         ("dynamic RPM extras",{**c,"rpm_steps":[{"cycle":5,"rpm_nominal":2000}]}),
                         ("valid other profile: altered ADC0",{**c,"adc_raw10":[401,*ADC[1:]]})):
            need(R.matches(cfg) is False,"generic input is not the qualified fixed RPM profile")
            out.append({"case":case,"decision":"UNQUALIFIED_FOR_RPM_SERIES"})
        faulty=[
           ("invented ADC seq",{**first,"source_seq":11770},"fake ADC-style sequence on speed point"),
           ("altered source row with same raw and CSV label",{**first,"source_line":first["source_line"]+1},
                 "original saved CSV row and trusted digest"),
           ("physical RPM units instead of raw",{**first,"units_status":"MEASURED_RPM"},
                 "no relabel of raw speed point or actual timer/PC"),
        ]
        out.extend(refuses(label,lambda p=pt:point_to_csv(p,match,p["source_member_sha256"]),why)
                   for label,pt,why in faulty)
        out.append(refuses("wrong archived receipt on actual 2500 export",
                        lambda:B.read_bundle(proof_dir/"capture.zip",ore),"TRUSTED_EXPORT_SHA_MISMATCH"))
        opened=R.verify(proof_dir/"capture.zip",rec,original_rom,ref)
        need(opened["status"]=="VERIFIED_HOST_ARCHIVE_REOPENED" and opened["fresh_run"] is False,
             "import cannot become a new run")
    return {"qualified_runtime_pins":RELEASE,"live_vm_or_socket_used_by_audit":False,"rejects":out,
            "import":opened["status"]}

def main():
    pa=argparse.ArgumentParser(description=__doc__)
    for k in ("rom","mask","observer-source","new","old","package"):pa.add_argument("--"+k,required=True,type=Path)
    a=pa.parse_args()
    math=stock_math(a.rom,a.mask,a.observer_source)
    old=replay(a.old,OLD_CAPTURE,OLD_RECEIPT,2000)
    new=replay(a.new,NEW_CAPTURE,NEW_RECEIPT,2500)
    r,m,c,f,nt,_=new; older=old[0];ot=old[4]
    need(all(r[k]!=older[k] for k in IDS) and {**old[2],"rpm_nominal":2500}==new[2],
         "distinct run ids and single bench setting difference")
    g1=graph(a.new/"initial_window_response.json",new)
    g2=graph(a.new/"later_window_response.json",new)
    readout=j((a.new/"selected_detail.json").read_bytes())
    selected=readout["native_row"]
    need(selected in g1["native_aligned_points"] and readout["run_id"]==r["run_id"] and
         selected["source_line"]==4 and selected["cycles"]==383392 and selected["value_raw"]==10000,
         "actual UI detail from source-bound graph")
    note=readout["visible_text"]
    need("PC E05B" in note and "RAW 10000" in note and "строка 4" in note and
         nt["source_sha256"] in note and "не имеет ADC seq" in note and
         "физических оборотов и фазы не показывает" in note,"visible scope")
    run=j((a.new/"run_response.json").read_bytes())
    marker=run["qualified_rpm_profile"]
    need(all(run[k]==r[k] for k in RECEIPT_KEYS) and run["manifest"]==m and
         sha(run["manifest_canonical"].encode())==r["manifest_sha256"] and
         marker=={"id":PROFILE,"series":SERIES,"rpm_nominal":2500,"scenario_sha256":m["scenario_sha256"],
                  "first_steady_cycle":nt["first_steady"]["cycle"],"speed_member_sha256":nt["source_sha256"],
                  "word4472_raw":10000,"reference":{"role":"ARCHIVED_2000_NOT_NEW_RUN","rpm_nominal":2000,
                     "word4472_raw":8000,"run_id":older["run_id"],"export_sha256":OLD_CAPTURE}},
         "separate archived baseline never labeled a newly executed control")
    backend=api(a.package.resolve(),new,old,a.new,a.rom,g1)
    print(json.dumps({"scope":"actual recorded new stock model capture plus distinct archived baseline; replay only",
      "physical_speed_phase_units":"UNKNOWN","source_csv_has_sequence":False,
      "rom_and_observer":math,"old":ot,"new":nt,"verified_graphs":[g1,g2],
      "visible_selected_detail":readout,"exact_route_negatives":backend},indent=2,sort_keys=True))
if __name__=="__main__":main()
