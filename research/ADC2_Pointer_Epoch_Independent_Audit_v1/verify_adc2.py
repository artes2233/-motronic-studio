#!/usr/bin/env python3
"""Independent, read-only ADC2 trace replay with exact source joins and API validation. No new VM or sockets."""
import argparse, csv, gzip, hashlib, importlib, io, json, re, sys, zipfile
from collections import Counter
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROM = "57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK = "5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
OBSERVER = "ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416"
NATIVE_SRC = "1720338d44a22ca6d3a4be1c97b276396f41001020621196c1f6e24d9a955470"
SERVER = "b158aac77abd3650f07190689abd534c0eb31f686b6b5a34ec889841ea57fbae"
HTML = "87127946d0a82051a9ba94f819661285b73d4fa029d79423d05775fc10918e6d"
BRIDGE = "2a223eec873f9fb393201a05a0449848e49d4cc0b12b6c153367f212ba11fe32"
RENDERER = "79115fe2045997a4b84b51b675c076e816194e2e08bf215efd8cb2e776488af7"
ROLES = ("observed/adc_lifecycle.csv","observed/adc_result_reads.csv","observed/adc_ram_access.csv")
IDENT = ("job_id","run_id","launcher_nonce")
ID_RXS = (r"job-[0-9a-f]{32}",r"run-[0-9a-f]{32}",r"[0-9a-f]{48}")
BASE_ADC = [400,222,333,444,555,666,777,888]
PROFILE = "B25_ADC2_DIRECT_RAW_ABA_V1"
SERIES = "adc2_result_high"
PROFILE_CLOCK = (2_923_137, 6_743_521, 10_123_459)

def need(ok,msg):
    if not ok: raise ValueError(msg)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def ordered_json(b):
    def pairs(p):
        o={}
        for k,v in p:
            need(k not in o, "duplicate key "+k)
            o[k]=v
        return o
    return json.loads(b,object_pairs_hook=pairs,parse_constant=lambda _ : need(False,"not finite"))

def read_pin(p,h,maxbytes=16*1024*1024):
    with p.open("rb") as fp: b=fp.read(maxbytes+1)
    need(len(b)<=maxbytes and sha(b)==h,"external SHA "+p.name)
    return b

def csvs(b):
    return enumerate(csv.DictReader(io.StringIO(b.decode("ascii")),delimiter=";"),2)

def inspect_bundle(path, receipt_p, expected_capture_sha, expected_receipt_sha):
    data=read_pin(path,expected_capture_sha)
    receipt=ordered_json(read_pin(receipt_p,expected_receipt_sha,8192))
    need(set(receipt)=={"schema",*IDENT,"export_sha256","manifest_sha256"} and
         receipt["schema"]=="motronic405-fresh-receipt.v1" and receipt["export_sha256"]==sha(data)
         and all(re.fullmatch(rx,receipt[k]) for k,rx in zip(IDENT,ID_RXS)),"detached supervisor receipt")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        sizes=[e.file_size for e in z.infolist()]
        names=z.namelist()
        need(len(names)==18 and len(names)==len(set(names)) and max(sizes)<8*1024*1024 and
             sum(sizes)<35*1024*1024 and z.testzip() is None,"capture ZIP roles/bounds/CRC")
        mb=z.read("manifest.json")
        need(sha(mb)==receipt["manifest_sha256"],"external manifest SHA")
        m=ordered_json(mb)
        need(set(names)=={"manifest.json",*m["files"]} and set(ROLES)<=set(names), "manifest names")
        f={n:z.read(n) for n in names if n!="manifest.json"}
    need(m["files"]=={n:{"bytes":len(b),"sha256":sha(b)} for n,b in f.items()},"capture all roles exact")
    need(m["schema"]=="motronic405-fresh-manifest.v1"
         and (m["rom_sha256"],m["mask_sha256"],m["worker_sha256"],m["observer_source_archive_sha256"])==
             (ROM,MASK,OBSERVER,NATIVE_SRC)
         and m["source_mode"]=="FRESH_STOCK_B25_VM" and m["causal_basis"]=="UNKNOWN"
         and m["physical_measurement"] is False and m["transport"]=="NONE" and m["time_basis"]=="MODEL_CYCLES"
         and all(m[k]==receipt[k] for k in IDENT),"exact stock profile, units, and receipt")
    need(m["scenario_sha256"]==sha(f["scenario.json"]) and m["input_tape_sha256"]==sha(f["input_tape.csv"])
         and m["source_manifest_sha256"]==sha(f["source_manifest.json"]),"source digests")
    sm=ordered_json(f["source_manifest.json"])
    need(sm.get("schema")=="motronic405-native-members.v1" and all(sm[k]==receipt[k] for k in IDENT) and
         sm["files"]=={n:d for n,d in m["files"].items() if n.startswith("observed/")},"source manifest run binding")
    c=ordered_json(f["scenario.json"])
    return receipt,m,f,c

def check_rom_route(rom_path,mask_path):
    rom=read_pin(rom_path,ROM,32768)
    need(len(rom)==32768 and len(read_pin(mask_path,MASK,8192))==8192,"stock file geometry")
    def addr(cpu,n): return rom[cpu-0x8000:cpu-0x8000+n]
    pairs=[]
    for pc in range(0x8196,0x81BE,4):
        cmd=int.from_bytes(addr(pc,2),"little")
        sink=int.from_bytes(addr(pc+2,2),"little")
        if cmd==10:pairs.append((pc,sink))
    need(pairs==[(0x819A,0x463F),(0x81AA,0x463F),(0x81B6,0x463F)] and
         all(addr(pc,3).hex()==frag for pc,frag in {0xDABE:"b04402",0xDAD4:"a27144",0xDAE4:"c64403"}.items()),
         "exact stock ADC2 scan-table/static route")
    return {"command_hex":"0A","scan_slots_cpu":[f"{pc:04X}" for pc,_ in pairs],
            "static_raw_sink_cpu":"463F","stage":"STOCK_STATIC_NOT_A_STORE_TIMESTAMP"}

def tape_and_terminal(f,m,c):
    need(set(c)=={"schema","rpm_nominal","phase_enabled","duration_model_cycles","adc_raw10","steps"} and
         c["schema"]=="motronic405-bench-v1" and c["rpm_nominal"]==2000 and
         c["phase_enabled"] is True and c["adc_raw10"]==BASE_ADC,
         "scope only nominal 2000 model profile with ADC0 fixed")
    steps=c["steps"]
    need(len(steps)==2 and all(set(a)=={"adc_channel","cycle","raw10"} and a["adc_channel"]==2 for a in steps) and
         [a["raw10"] for a in steps]==[617,333],"fixed two ADC2 transitions")
    horizon=c["duration_model_cycles"]
    ta,tb=[a["cycle"] for a in steps]
    need((ta,tb,horizon)==PROFILE_CLOCK,"qualified example timing")
    expected_adc=[(0,k,raw) for k,raw in enumerate(BASE_ADC)]+[(ta,2,617),(tb,2,333)]
    expected_tape=[(0,"BOARD",0,32),(0,"P23",0,1)] + [(t,"ADC",k,raw) for t,k,raw in expected_adc]
    # Direct math for this exact qualified 2000-RPM model, not evidence of clock or measured RPM.
    # 4e6/2000 = 2000 model ticks/half-position. Each rev omits slots 117..120 by design.
    hsi=[]
    p23=[(0,"P23",0,1)]
    for rev,base in enumerate(range(120000,horizon,240000)):
        for slot in range(1,117):
            if base+slot*2000<horizon:
                hsi.append((base+slot*2000,"HSI",1,slot&1))
        if rev%2:
            for t,val in ((base+6000,0),(base+11000,1)):
                if t<horizon:p23.append((t,"P23",0,val))
    expected_tape=expected_tape[:10]+sorted(expected_tape[10:]+hsi+p23[1:],
                                            key=lambda q:(q[0],{"ADC":1,"HSI":2,"P23":3}[q[1]],q[2]))
    actual_tape=[]
    for ln in f["input_tape.csv"].decode("ascii").splitlines():
        t,k,a,v=ln.split(";")
        actual_tape.append((int(t),k,int(a),int(v)))
    need(expected_tape==actual_tape,"full ordered tape bijective exact raw/HSI/P23")
    term=m["terminal"]
    s=dict(item.split("=",1) for item in f["observed/summary.txt"].decode("ascii").strip().split())
    need(len(f["observed/summary.txt"].splitlines())==1 and s["status"]=="complete" and s["ROM_check"]=="PASS"
         and s["mask"]=="stock_B25" and s["offline_no_uart_client"]=="1"
         and all(s[k]=="0" for k in ("resets","watchdog","HSI_lost","HSO_overwrite","overruns","collisions")),
         "native terminal control")
    traces=list(csvs(f["observed/trace.csv"]))
    last=traces[-1][1]
    need(len(actual_tape)==term["input_tape_rows"]==term["input_events_consumed"] and
         s["events"]==f"{len(actual_tape)}/{len(actual_tape)}" and
         (int(last["cycles"]),int(last["step"]))==(term["terminal_tick"],term["steps"]) and
         s["model_cycles"]==str(term["terminal_tick"]) and s["steps"]==str(term["steps"])
         and len(traces)==term["trace_rows"] and horizon==term["requested_horizon"] and
         term["terminal_tick"]-horizon==term["overshoot_ticks"]>=0 and term["overshoot_ticks"]<=1024,
         "independent input count vs worker and trace terminal")
    return expected_adc,(ta,tb),{"HSI":len(hsi),"P23":len(p23),"ADC":len(expected_adc),"BOARD":1}

def native_rows(f,m,receipt):
    all_csv={}
    for n in ROLES:
        for lin,r in csvs(f[n]):
            seq=int(r["seq"])
            need(seq not in all_csv,"duplicate observer seq")
            all_csv[seq]=(n,lin,r)
    journals={}
    prev=-1
    with gzip.GzipFile(fileobj=io.BytesIO(f["native_full_export.jsonl.gz"])) as g:
        for seq,line in enumerate(g,1):
            need(seq in all_csv and len(line)<=4096 and seq<=100000,"sealed journal bounds")
            e=ordered_json(line)
            n,lin,r=all_csv[seq]
            t=int(r["cycle"])
            need(prev<=t and t<=m["terminal"]["terminal_tick"],"native sequence timestamps")
            prev=t
            need((e["seq"],e["source_member"],e["source_line"],e["raw"],e["native_kind"],e["cycles"],e["pc_hex"],e["value_raw"])==
                 (seq,n,lin,r,r["kind"],t,r["pc"],int(r["value"]))
                 and e["source_member_sha256"]==m["files"][n]["sha256"] and e["time_basis"]=="MODEL_CYCLES"
                 and all(e[k]==receipt[k] for k in IDENT)
                 and all(e[k]==m[k] for k in ("rom_sha256","mask_sha256","worker_sha256","scenario_sha256",
                             "input_tape_sha256","source_manifest_sha256","source_mode","causal_basis")),
                 "all original event rows joined to retained JSONL")
            journals[seq]=e
    need(len(journals)==len(all_csv)==m["terminal"]["observer_events"] and
         len(journals)!=m["terminal"]["input_events_consumed"],"observations are not inputs")
    return all_csv,journals

def adc2_stages(f,m,all_csv,expected_adc,edges):
    sources={int(r["cycle"]):(lin,r) for lin,r in csvs(f["observed/adc_conversions.csv"])}
    need(len(sources)==m["terminal"]["adc_samples"],"conversion counterpart coverage")
    applied=[]
    seq_s=0
    states=[]
    # Each requested analog state is a separate generation by its 'A' raw event, not latest numeric value alone.
    current=None
    next_adc=None
    result=None
    samples_by_generation=Counter()
    high_seqs=[]
    def witness(seq):
        n,line,raw=all_csv[seq]
        return {"member":n,"line":line,"sha256":m["files"][n]["sha256"],"raw":raw}
    for seq in range(1,len(all_csv)+1):
        _,_,r=all_csv[seq]
        kind=r["kind"];t=int(r["cycle"]);a=int(r["address_hex"],16);raw=int(r["value"]); aux=int(r["aux"])
        if kind=="A":
            need(0<=a<=7 and 0<=t-aux<=1024,"input event time shift/ADC index")
            applied.append((aux,a,raw))
            if a==2:
                current=len(states)
                states.append({"requested_tick":aux, "applied_tick":t, "raw10":raw,"apply":witness(seq)})
        if kind=="S":
            need(result is None,"ADC2 overwritten/unsatisfied high read before new sample")
            next_adc=a&7
            result=None
            if next_adc!=2: continue
            need(current is not None and a==0xA and r["pc"]=="dabe" and
                 raw==states[current]["raw10"] and t>=states[current]["applied_tick"],"ADC2 native select/raw")
            ln,c=sources[t]
            need((int(c["command"]),int(c["selector"]),int(c["raw10"]),c["pc"])==(a,aux,raw,r["pc"]),
                 "ADC2 conversion twin exact")
            samples_by_generation[current]+=1
            keep="sample" not in states[current]
            result={"current":current,"sample_tick":t,"raw10":raw,"sample_seq":seq,"busy":False,
                    "completed":False,"keep":keep}
            if keep:
                states[current].update(sample=witness(seq),conversions_csv={"line":ln,"row":c})
        if result is None: continue
        keep=result["keep"]
        state=states[result["current"]]
        if kind=="B":
            need(next_adc==2 and t-result["sample_tick"]==16 and a==2 and raw&8,"ADC2 busy")
            result["busy"]=True
            if keep: state["busy"]=witness(seq)
        elif kind=="C":
            need(next_adc==2 and result["busy"] and a==2 and raw==((result["raw10"]<<6)|2) and
                 t-result["sample_tick"] in (182,316), "ADC2 full raw, tag and latency")
            result["completed"]=True
            result["completion_tick"]=t
            if keep: state["complete"]=witness(seq)
        elif kind=="R" and r["pc"]=="dae4" and a==3:
            need(next_adc==2 and result["completed"] and aux==0 and 0<t-result["completion_tick"]<=64
                 and raw==(result["raw10"]>>2),"ADC2 post-completion reader")
            high_seqs.append(seq)
            if keep:
                state["stock_high_read"]=witness(seq)
                state["high_read_raw_byte"]=raw
            result=None
    need(applied==expected_adc and len(states)==3 and all("stock_high_read" in s for s in states)
         and [s["high_read_raw_byte"] for s in states]==[83,154,83],"A/S/B/C/R witnessed all three generations")
    need([s["requested_tick"] for s in states]==[0,*edges] and sum(samples_by_generation.values())>3,
         "ADC2 evidence count")
    observed=[]
    for line,r in csvs(f["observed/engine_status.csv"]):
        if r["address"]!="463f":continue
        b,t=int(r["raw_value"]),int(r["cycle"])
        if not observed or b!=int(observed[-1]["row"]["raw_value"]):
            observed.append({"line":line,"row":r})
    need([int(v["row"]["raw_value"]) for v in observed]==[0,83,154,83],"independent periodic 463F levels")
    need(all(int(a["row"]["cycle"])>=int(s["stock_high_read"]["raw"]["cycle"]) for s,a in zip(states,observed[1:])),
         "463F observation cannot precede observed ADC2 uptake")
    need(len(high_seqs)==sum(samples_by_generation.values()),"lost ADC2 high-read/ADC2 sample join")
    return states,observed,dict(samples_by_generation),high_seqs

def check_graph(graph_path,receipt,m,j,high_seqs):
    r=ordered_json(graph_path.read_bytes())
    need(all(r[k]==receipt[k] for k in (*IDENT,"export_sha256","manifest_sha256")), "exact graph receipt")
    q=r["result"]
    need(q["schema"]=="motronic_studio_adc03_window.v1" and q["interpolation"]=="NONE" and
         q["complete_source_verified"] is True and q["validated_events"]==m["terminal"]["observer_events"] and
         set(q["series"])=={SERIES},"qualified ADC2 window shape")
    w=q["window"]
    a,b,cap=(w[k] for k in ("start_model_cycle","end_model_cycle","max_points_per_series"))
    need(0<=a<=b<=m["terminal"]["terminal_tick"] and b-a<=5_000_000 and 4<=cap<=2000,
         "qualified ADC2 window bounds")
    need(all(q["source"][k]==m[k] for k in (*IDENT,"rom_sha256","mask_sha256","worker_sha256",
                                     "input_tape_sha256","source_manifest_sha256","source_mode")),"exact graph source")
    series=q["series"][SERIES]
    avail=[s for s in high_seqs if a<=j[s]["cycles"]<=b]
    points=series["points"]
    active=[p["seq"] for p in points]
    need(active and active==sorted(set(active)) and set(active)<=set(avail) and len(active)<=cap and
         len(avail)==series["raw_matching_count"] and len(active)==series["returned_count"] and
         (len(active)!=len(avail))==series["downsampled"] and series["status"]=="OBSERVED","full eligible read population and graph subset")
    for p in points:
        e=j[p["seq"]]
        need(p["adc_channel"]==2 and p["units_status"]=="RAW_ONLY" and p["is_new_sample"] is False and
             p["plot_raw"]==e["value_raw"] and
             all(p[k]==e.get(k) for k in ("seq","cycles","pc_hex","address_hex","native_kind","stage","value_raw",
                 "source_member","source_member_sha256","source_line","causal_basis","time_basis")),
             "point alias or source row not exact ADC2 high byte")
    return {"sha256":sha(graph_path.read_bytes()),"window_model_ticks":[a,b],"eligible_high_reads":len(avail),
            "points_joined":len(active),"raw_byte_levels":sorted(set(p["plot_raw"] for p in points)),
            "point_min_seq":active[0],"point_max_seq":active[-1]}

def test_exact_api(package, cfg, receipt, old, journal, seq, capture, release):
    # Only exact already accepted local modules are imported. Intercept any socket / process / temp-dir attempts.
    scripts={"serve.py":release["serve.py"],"START_RU.html":release["START_RU.html"],"fresh_bridge.py":BRIDGE,
             "run405.py":RENDERER,"observer":OBSERVER}
    if "adc2_profile.py" in release:scripts["adc2_profile.py"]=release["adc2_profile.py"]
    for name,h in scripts.items():read_pin(package/name,h)
    sys.path.insert(0,str(package))
    server=importlib.import_module("serve")
    B=server.fresh_bridge
    need(Path(B.__file__).parent==package and Path(server.__file__).parent==package,
         "production modules loaded exact checkout")
    pin={k:receipt[k] for k in IDENT}
    foreign={k:old[k] for k in IDENT}
    need(all(pin[k]!=foreign[k] for k in IDENT) and receipt["export_sha256"]!=old["export_sha256"],"separate recorded prior run")
    c=B.Capture.__new__(B.Capture);c.ids=pin;c.receipt=receipt;c.raw=journal
    P=server.adc2_profile.ProfileBridge if "adc2_profile.py" in release else B.FreshBridge
    bridge=P.__new__(P);bridge.current=c
    if "adc2_profile.py" in release:
        need(server.adc2_profile.match(cfg)==617 and server.adc2_profile.match({**cfg,
             "steps":[{**cfg["steps"][0],"adc_channel":3},cfg["steps"][1]]}) is None,
             "generic stock ADC3 is not qualified ADC2")
    retired=[]
    bridge.close=lambda : (retired.append("stock-invalidated"),setattr(bridge,"current",None))
    instance=SimpleNamespace(fresh=bridge,lesson=SimpleNamespace(close=lambda:retired.append("lesson-invalidated")),
                             host="127.0.0.1:8765",token="Q"*43)
    out=[]
    def post(name, body):
        h=server.Handler.__new__(server.Handler)
        h.path="/api/mvp03/"+name
        h.server=instance;h.client_address=("127.0.0.1",43210)
        raw=json.dumps(body,allow_nan=False).encode("ascii")
        h.rfile=io.BytesIO(raw);h.headers=Message()
        for k,v in {"Host":instance.host,"Origin":"http://"+instance.host,"X-Bench-Token":instance.token,
                    "Sec-Fetch-Site":"same-origin","Content-Type":"application/json","Content-Length":str(len(raw))}.items():
            h.headers.add_header(k,v)
        res=[];h.send_data=lambda status, data,*a:res.append((status,ordered_json(data)))
        h.do_POST()
        need(len(res)==1,"in-process handler response")
        return res[0]
    with patch("socket.socket",side_effect=AssertionError("unexpected socket")), \
         patch.object(B.subprocess,"run",side_effect=AssertionError("unexpected worker")), \
         patch.object(B.tempfile,"TemporaryDirectory",side_effect=AssertionError("unexpected temp job")):
        status, snap=post("event",{**pin,"seq":seq})
        need(status==200 and snap["event"]==journal[seq] and all(snap[k]==pin[k] for k in IDENT),"exact current source event")
        if "adc2_profile.py" in release:
            q={**pin,"start":0,"end":4_900_000,"series":SERIES,"limit":64}
            status,err=post("window",{**q,"run_id":foreign["run_id"]})
            need(status==409 and err["error"]=="STALE_OR_FOREIGN_RUN","cross-run ADC2 graph")
            out.append({"case":"reuse prior run ID for ADC2 graph","status":status,"reason":err["error"]})
            # Same current identity on a capture without the new profile evidence must still deny.
            status,err=post("window",q)
            need(status==409 and err["error"]=="ADC2_WINDOW_NOT_QUALIFIED","unqualified current graph")
            out.append({"case":"current active receipt alone does not qualify ADC2 graph","status":status,"reason":err["error"]})
        for case, endpoint, query, why in (
             ("whole foreign receipt","event",{**foreign,"seq":seq},"STALE_OR_FOREIGN_RUN"),
             ("splice old run ID with current job/nonce","event",{**pin,"run_id":foreign["run_id"],"seq":seq},"STALE_OR_FOREIGN_RUN"),
             ("export under prior run","export",foreign,"STALE_OR_FOREIGN_RUN"),
             ("unsupported ADC8","run",{**cfg,"steps":[{**cfg["steps"][0],"adc_channel":8},cfg["steps"][1]]},"ADC channel: expected integer 0..7"),
             ("string ADC2 alias","run",{**cfg,"steps":[{**cfg["steps"][0],"adc_channel":"2"},cfg["steps"][1]]},"ADC channel: expected integer 0..7")):
            status, err=post(endpoint,query)
            need(status==409 and err["error"]==why,"unrelated/absent rejection: "+case)
            out.append({"case":case,"status":status,"reason":why})
        try:
            B.verify_bundle(capture,old)
        except ValueError as e:
            need(str(e)=="TRUSTED_EXPORT_SHA_MISMATCH","foreign receipt unrelated error")
            out.append({"case":"authentic different detached receipt","reason":str(e)})
        else: raise ValueError("accepted foreign detached receipt")
        pos=B.verify_bundle(capture,receipt)
        need(pos["status"]=="VERIFIED_HOST_ARCHIVE_REOPENED" and pos["fresh_run"] is False,
             "production verify cannot recreate freshness")
    return {"no_vm_spawn":True,"no_socket":True,"positives":2,"rejections":out,
            "cross_run_did_not_use_event_from_other_run":True,"production_reopens_as_archive":pos["status"],
            "tested_release":scripts}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("capture_dir",type=Path)
    ap.add_argument("exact_combined_package",type=Path)
    ap.add_argument("other_receipt",type=Path)
    ap.add_argument("--rom",type=Path,required=True)
    ap.add_argument("--mask",type=Path,required=True)
    ap.add_argument("--release",type=Path,required=True,help="Trusted exact SHA map of final server/UI/profile")
    ap.add_argument("--graph",type=Path,required=True,help="Previously captured exact ADC2 window response")
    ap.add_argument("--capture-sha",required=True)
    ap.add_argument("--receipt-sha",required=True)
    a=ap.parse_args()
    cap=a.capture_dir/"capture.zip"
    rc,m,f,c=inspect_bundle(cap,a.capture_dir/"launcher_receipt.json",a.capture_sha,a.receipt_sha)
    expected,edges,kinds=tape_and_terminal(f,m,c)
    raw,j=native_rows(f,m,rc)
    stages,periodic,counts,high_seqs=adc2_stages(f,m,raw,expected,edges)
    proof_graph=check_graph(a.graph,rc,m,j,high_seqs)
    returned_graph=check_graph(a.capture_dir/"return_window_response.json",rc,m,j,high_seqs)
    detail_path=a.capture_dir/"event_response.json"
    detail=ordered_json(detail_path.read_bytes())
    target=detail["event"]["seq"]
    visit=j[target]
    need(all(detail[k]==rc[k] for k in (*IDENT,"schema","manifest_sha256","export_sha256")) and
         target in high_seqs and detail["event"]==ordered_json(detail["line"])==visit
         and visit["value_raw"]==154 and visit["pc_hex"]=="dae4" and visit["source_line"]==9046
         and target in [w["seq"] for w in ordered_json(a.graph.read_bytes())["result"]["series"][SERIES]["points"]],
         "actual saved UI detail must reference an exact visible source point")
    rom=check_rom_route(a.rom,a.mask)
    api=test_exact_api(a.exact_combined_package.resolve(),c,rc,ordered_json(a.other_receipt.read_bytes()),
                       j,int(stages[1]["stock_high_read"]["raw"]["seq"]),cap,ordered_json(a.release.read_bytes()))
    print(json.dumps({
        "scope":"ACTUAL SEALED MODEL-ONLY BACKEND CAPTURE; THIS INDEPENDENT REPLAY DID NOT RUN VM OR NETWORK",
         "general_ADC2_or_other_input_UI":"NOT CLAIMED; one fixed profile", "exact_adc2_graph":{"step_up":proof_graph,"step_down":returned_graph,
                              "selected_event_sha256":sha(detail_path.read_bytes()),"source_detail":visit},
        "stock_rom_scan_route":rom,
        "ids":{k:rc[k] for k in IDENT},"sha256":{**m["files"],"outer_capture":a.capture_sha,"external_receipt":a.receipt_sha},
        "profile":{"rom":ROM,"mask":MASK,"worker":OBSERVER,"source":NATIVE_SRC,"transport":"NONE",
                   "clock":"MODEL_CYCLES","RAW_only":True,"physical_conversion":"UNKNOWN",
                   "engine_effect_causal_claim":"NONE; 463F is separately sampled; no pulse, temperature, volts or physical RPM implication"},
        "stock_scenario":c,"native_terminal":m["terminal"],"tape_counts":kinds,"verified_native_source_rows":len(j),
        "adc2_generation_native_chain":stages,"adc2_sample_generations":counts,"periodic_463f_raw":periodic,
        "api_checks":api,
    },indent=2,sort_keys=True))
if __name__=="__main__":main()
