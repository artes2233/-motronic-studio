#!/usr/bin/env python3
"""Independently bind both native ADC channels + native E05B to one recorded stock process."""
import argparse,copy,gzip,hashlib,importlib,io,json,re,stat,sys,zipfile
from pathlib import Path
from unittest.mock import patch
from engine_plan_oracle import rendered,qualify_speed,canonical,STAGES,SPEED
from native_adc_same_run import H,need,eligible_reads
from verify_f425_native import pin,ROM,MASK
from verify_engine_prelaunch import WORKER

IDS=("job_id","run_id","launcher_nonce")
REC={"schema",*IDS,"manifest_sha256","export_sha256"}
PROFILE="B25_ADC0_ADC2_RPM_BOUNDED_PRELAUNCH_V1"
MODE="FRESH_STOCK_B25_VM"
PROJ="engine_projection.json"
SERIES=("adc0_sample_raw10","adc2_sample_raw10","rpm_4472_word_raw")
NATIVE=("adc_conversions.csv","adc_lifecycle.csv","adc_ram_access.csv","adc_result_reads.csv",
 "bus_outputs.csv","diagnostics.csv","engine_status.csv","exchange.csv","maps.csv","speed.csv","summary.txt","trace.csv")
MEMBERS={"manifest.json","scenario.json","input_tape.csv",PROJ,"source_manifest.json",
 "native_full_export.jsonl.gz","native_full_summary.json",*("observed/"+n for n in NATIVE)}
BRIDGE_SHA="0ec6a363e5236a7382e174cc8b8f86e960214cae3e254fc2d1328ceaf170bd53"
LIVE_HTML="467e226de83f4ae07c9347dd0a59bea53fce3d25db6ab2feeb7d0e2549db8830"
LIVE_HOST="7aa85b15bd0a2a6f4e27326d63786e0ce4c644784c02b9e7db20fa7c9ada33c1"
OLD_EXPORT="8de88c81ce7d034dc76b1473cb1d0889405f6f703bb9abfb0e0399cf03166137"
NATIVE_CLASS={"STEADY_A_INITIAL":"STEADY_A_INITIAL","STEADY_B_MIDDLE":"STEADY_B_MIDDLE","STEADY_A_RETURN":"STEADY_A_RETURN",
 "INITIAL_UNPAIRED":"INITIAL_UNPAIRED","MIXED_A_TO_B":"MIXED_A_INITIAL_TO_B_MIDDLE",
 "MIXED_B_TO_A":"MIXED_B_MIDDLE_TO_A_RETURN"}
def ordered(x):
    def pairs(z):
        y=dict(z);need(len(y)==len(z),"duplicate JSON member");return y
    return json.loads(x,object_pairs_hook=pairs,parse_constant=lambda n:need(False,"nonfinite JSON field "+n))
def ids(q):return {k:q[k] for k in IDS}
def desc(b):return {"bytes":len(b),"sha256":H(b)}
def short(q):return q
def external_bind(z,rec):
    need(set(rec)==REC and rec["schema"]=="motronic405-fresh-receipt.v1" and
       re.fullmatch(r"job-[0-9a-f]{32}",rec["job_id"]) and re.fullmatch(r"run-[0-9a-f]{32}",rec["run_id"]) and
       re.fullmatch(r"[0-9a-f]{48}",rec["launcher_nonce"]),"separate exact detached launcher receipt and identity")
    need(H(z)==rec["export_sha256"],"external trusted export digest")
    with zipfile.ZipFile(io.BytesIO(z)) as f:
        need(set(f.namelist())==MEMBERS and len(f.namelist())==len(MEMBERS) and f.testzip() is None and
          sum(i.file_size for i in f.infolist())<40*1024*1024 and
          not any(stat.S_ISLNK(i.external_attr>>16) for i in f.infolist()),"exact native, request, projection and trace roles")
        data={n:f.read(n) for n in MEMBERS}
    manifest=ordered(data["manifest.json"]);source=ordered(data["source_manifest.json"])
    need(H(data["manifest.json"])==rec["manifest_sha256"] and
         manifest["files"]=={n:desc(b) for n,b in data.items() if n!="manifest.json"} and
         ids(source)==ids(manifest)==ids(rec) and H(data["source_manifest.json"])==manifest["source_manifest_sha256"] and
         source["files"]=={n:desc(data[n]) for n in data if n.startswith("observed/")},
         "external manifest and complete observed-source role ownership")
    return data,manifest
def actual_adc_source(s,q):
    w={"seq":q["seq"],"cycles":q["cycle"],"pc_hex":q["pc"],"native_kind":q["kind"],
       "address_hex":f'{q["address"]:x}',"value_raw":q["value"],"aux":q["aux"],"source_line":q["source_line"],
       "source_member":q["source_member"],"source_member_sha256":q["source_sha256"]}
    need(all(s.get(k)==v and k in s for k,v in w.items()),"projection references a shifted or foreign ADC native source row")
def edge(x,w):
    expected={**w,"kind":"HSI1"}
    need(x==expected,"projection HSI1 must refer to same actual trace's source tape edge, with ordinal and line")
def graph_check(j,rec,c,m,tape,highs,speed):
    need(j["schema"]=="motronic405-engine-native-projection.v1" and j["profile"]==PROFILE and
         ids(j)==ids(rec) and j["request_nonce"]==c["request_nonce"] and j["time_basis"]=="MODEL_CYCLES" and
         j["physical_measurement"] is False and j["physical_units"]=="UNKNOWN" and j["transport"]=="NONE" and
         j["interpolation"]=="NONE" and j["terminal_tick"]==m["terminal"]["terminal_tick"] and
         j["scenario_sha256"]==m["scenario_sha256"] and j["input_tape_sha256"]==H(tape) and
         all(j[k]==m[k] for k in ("worker_sha256","rom_sha256","mask_sha256")),
         "projection bound to correct host run ID, nonce, exact inputs and project profile")
    needles={"adc0_sample_raw10":len(highs[0]),"adc2_sample_raw10":len(highs[2]),"rpm_4472_word_raw":len(speed)}
    d=j["series"]
    need(set(d)==set(SERIES) and j["row_counts"]==needles=={k:len(v) for k,v in d.items()},
         "closed bounded plots must preserve all proven points")
    for ch,name in zip((0,2),SERIES[:2]):
        for p,x in zip(d[name],highs[ch]):
            e=x["input"]
            need((p["channel"],p["plot_raw"],p["classification"],p["input_tape_line"],p["input_requested_tick"])==
                (ch,e["value"],STAGES[x["ordinal"]],e["input_tape_line"],e["tick"]),
                "ADC exact input epoch, not other channel at similar time or raw value")
            actual_adc_source(p,x["sample"])
            for kind in ("apply","busy","complete","high_read"):
                actual_adc_source(p[kind],x["observed_consumer" if kind=="high_read" else kind])
    for p,(n,x) in zip(d[SERIES[2]],speed.items()):
        need((p["source_line"],p["source_member_sha256"],p["source_raw_csv"],p["cycles"],p["post_instruction_tick"],
             p["pc_hex"],p["address_hex"],p["value_raw"],p["plot_raw"],p["cd_raw"],p["timer1_raw"],p["timer2_raw"])==
            (n,x["source_sha256"],x["source_raw_csv"],x["cycle"],x["post_cycle"],x["pc"],"4472",x["word"],x["word"],x["cd"],x["t1"],x["t2"])
            and p["source_member"]==SPEED and "source_seq" in p and p["source_seq"] is None and "seq" not in p,
            "RPM point exact native row, never make up sequence from ADC or tape")
        need(p["classification"]==NATIVE_CLASS[x["classification"]],"point cannot convert mixed sector to steady by value or latest edge")
        edge(p["latest_hsi"],x["tape_edge"])
        ip=p["interval"]
        if x["previous_source_line"] is None:need(ip is None,"unpaired first native speed point")
        else:
            before=speed[x["previous_source_line"]]
            need(ip=={"previous_speed_source_line":before["source_line"],"previous_speed_cycle":before["cycle"],
               "previous_hsi":{**x["from_tape"],"kind":"HSI1"},"duration_model_ticks":x["elapsed_model_ticks"],
               "nominal_positions":40,"real_hsi_edges":x["actual_hsi_edges"],"derived_t1_ticks":x["native_period_derived_divisor"],
               "t1_low_wrap":x["t1_wrap"],"expected_4472_raw":x["word"]},"exact previous interval and same run HSI edges")
    return needles,5*(len(highs[0])+len(highs[2]))+len(speed)
def joint_summary(counts,speed,e,cfg):
    ss=[120000,*[k["boundary_tick"] for k in cfg["rpm_boundaries"]],cfg["horizon"]];out=[]
    for i,stage in enumerate(STAGES):
        start=max(ss[i],*(v[i]["applied"]["cycle"] for v in e["per_channel_proven_epochs"].values()))
        stop=min(ss[i+1],*(v[i+1]["applied"]["cycle"] for v in e["per_channel_proven_epochs"].values())) if i<2 else ss[-1]
        lower={ch:sum(o["ordinal"]==i and start<=o["sample"]["cycle"]<stop for o in counts[ch]) for ch in (0,2)}
        rpm=sum(x["classification"]=="STEADY_"+stage and start<=x["cycle"]<stop for x in speed.values())
        need(start<stop and min(*list(lower.values()),rpm)>=2,"same-receipt same-clock stable overlap, not cause or simultaneous event")
        out.append({"phase":stage,"start_tick":start,"end_tick_exclusive":stop,"adc0_samples":lower[0],"adc2_samples":lower[2],"rpm_steady_4472":rpm})
    return out
def verify(a):
    who=a.proof;pkg=a.package.resolve()
    pin(pkg/"START_RU.html",LIVE_HTML);pin(pkg/"serve.py",LIVE_HOST);pin(pkg/"fresh_bridge.py",BRIDGE_SHA);pin(pkg/"observer",WORKER)
    raw=pin(who/"capture.zip",a.capture_sha,16*1024*1024)
    rec=ordered(pin(who/"launcher_receipt.json",a.receipt_sha,32*1024));d,m=external_bind(raw,rec)
    tb=d["input_tape.csv"];cfg=ordered(d["scenario.json"]);out,edges,plan=rendered(cfg)
    need(d["scenario.json"]==canonical(cfg) and ordered((who/"exact_request.json").read_bytes())==cfg and tb==out and
         H(tb)==m["input_tape_sha256"]=="99adfe082fa8c76d7d944a0bf57caae63e10edf4eee37869e8d8bd9a30e09ad8" and
         H(d["scenario.json"])==m["scenario_sha256"] and ids(m)==ids(rec) and m["source_mode"]==MODE and
         (m["worker_sha256"],m["rom_sha256"],m["mask_sha256"])==(WORKER,ROM,MASK) and m["physical_measurement"] is False,
         "actual user-edited bounded plan, byte-exact independent tape, original fixed worker/profile")
    pin(a.rom,ROM,32768);pin(a.mask,MASK,8192)
    ops={0xda4e:"b10802",0xdabb:"ac0346",0xdabe:"b04402",0xdae4:"c64403",0xe052:"8c3c40",0xe05b:"c301724440"}
    rom=a.rom.read_bytes();need(all(rom[k-32768:k-32768+len(v)//2].hex()==v for k,v in ops.items()),"exact stock execution sites, not external graph inference")
    answer=ordered((who/"request_response.json").read_bytes());w=ordered(pin(who/"window_response.json","7fb521395276a2f2ccdced34294b742bb81f0a6a57f33bf1309fd721149a9976"))
    need({k:answer[k] for k in REC}=={k:w[k] for k in REC}==rec and answer["manifest"]==m and
         answer["manifest_canonical"].encode()==d["manifest.json"] and w["projection_canonical"].encode()==d[PROJ] and
         H(d[PROJ])==w["projection_sha256"],"actual browser-code request/window response binds exact external launcher receipt")
    launch=ordered((who/"process_observation.json").read_bytes())
    need(launch["positive_ui_posts"]==1 and launch["pinned_executables"]==[] and launch["served_csp_self"] is True,
         "exact observed one positive UI request and empty optional supplemental PID sample")
    child=None  # Do not fill this from manifest labels, nonce, or an assertion that never completed.
    term=m["terminal"];summary=dict(k.split("=",1) for k in d["observed/summary.txt"].decode("ascii").split())
    need(summary["events"]=="4226/4226" and summary["offline_no_uart_client"]=="1" and summary["ROM_check"]=="PASS" and
         int(summary["model_cycles"])==term["terminal_tick"] and int(summary["steps"])==term["steps"] and
         all(summary[k]=="0" for k in ("overruns","collisions")),
         "stock native worker terminal and no reported writer/I/O")
    ae,high=eligible_reads(d,tb,term,minimum_epochs=3)
    sr,speed=qualify_speed(d[SPEED],tb,plan,edges,term)
    er=m["native_observations"]["combined_engine"]
    high_values={str(ch):[p["proof"]["observed_consumer"]["value"] for p in ae["per_channel_proven_epochs"][str(ch)]] for ch in (0,2)}
    need(high_values=={"0":[105,171,105],"2":[84,157,84]} and sr["raw_plateaus"]==[8000,10000,8000] and
         er["profile"]==PROFILE and er["physical_measurement"] is False and er["runtime_input_updates"] is False and
         er["arbitrary_device_io"] is False and er["phase_lock"]=="NOT_QUALIFIED" and ids(er)==ids(rec) and
         er["projection"]=={"member":PROJ,**desc(d[PROJ])},"three original native producer chains from one process")
    graph=ordered(d[PROJ]);s_rows,source_joins=graph_check(graph,rec,cfg,m,tb,high,speed)
    joint=joint_summary(high,speed,ae,plan)
    need(joint==er["joint"],"exact same model-clock overlap counts, not independent tapes combined")
    # The original UI driver hit the supplemental PID assertion before point clicks.
    # Source anchors exist in the exact sealed canonical graph and independently parsed native records.
    points={str(ch):[p["proof"]["sample"]["seq"] for p in ae["per_channel_proven_epochs"][str(ch)]] for ch in (0,2)}
    errors={}
    def deny(label,fn,why):
        try:fn()
        except ValueError as e:need(why in str(e),"unexpected refusal "+label);errors[label]=str(e)
        else:raise ValueError("should reject "+label)
    foreign={**graph,"run_id":"run-"+"9"*32}
    deny("same content but stale run",lambda:graph_check(foreign,rec,cfg,m,tb,high,speed),"correct host run")
    bad=copy.deepcopy(graph);bad["series"][SERIES[1]][0]["high_read"]["source_line"]+=1
    deny("same raw reported with wrong ADC source line",lambda:graph_check(bad,rec,cfg,m,tb,high,speed),"foreign ADC native source")
    bad=copy.deepcopy(graph);part=next(x for x in bad["series"][SERIES[2]] if x["classification"].startswith("MIXED"))
    part["classification"]="STEADY_B_MIDDLE"
    deny("mixed RPM relabeled using its current phase",lambda:graph_check(bad,rec,cfg,m,tb,high,speed),"mixed sector")
    bad=copy.deepcopy(graph);bad["series"][SERIES[2]][0]["seq"]=42
    deny("fabricated ADC sequence on RPM detail",lambda:graph_check(bad,rec,cfg,m,tb,high,speed),"make up sequence")
    bad_data={**d,PROJ:canonical(bad)}
    forged={**m,"files":{n:desc(b) for n,b in bad_data.items() if n!="manifest.json"}}
    bad_data["manifest.json"]=canonical(forged)
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,"w",zipfile.ZIP_DEFLATED) as tmp:
        for n,b in bad_data.items():tmp.writestr(n,b)
    deny("graph and manifest rehashed but original external receipt unchanged",lambda:external_bind(stream.getvalue(),rec),"external trusted export")
    sys.path.insert(0,str(pkg));api=importlib.import_module("fresh_bridge")
    need(Path(api.__file__).resolve()==pkg/"fresh_bridge.py","same exact production reopen validator")
    with patch("subprocess.Popen",side_effect=AssertionError("no native child")),patch("socket.socket",side_effect=AssertionError("no socket")):
        result=api.verify_bundle(who/"capture.zip",rec,rom=a.rom)
        need(result["status"]=="VERIFIED_HOST_ARCHIVE_REOPENED" and result["fresh_run"] is False and result["engine"]==er,
             "reopening actual previous capture cannot be relabeled as fresh")
        if a.old_receipt:
            old=ordered(a.old_receipt.read_bytes())
            need(old["export_sha256"]==OLD_EXPORT and old["run_id"]!=rec["run_id"],"earlier RPM proof separate")
            deny("old stock RPM A/B/A receipt on current combined plot",lambda:api.verify_bundle(who/"capture.zip",old,rom=a.rom),
                 "TRUSTED_EXPORT_SHA_MISMATCH")
    return {"capture_sha256":a.capture_sha,"detached_receipt_sha256":a.receipt_sha,"projection_sha256":w["projection_sha256"],
      "run_id":rec["run_id"],"launcher_nonce":rec["launcher_nonce"],"truthful_scope":"mock DOM + actual loopback + one accepted fresh original B25 run from one valid POST; no supplemental PID, graphical or physical qualification",
      "actual_qualified_capture_role_count":len(MEMBERS),"manifest_native_worker_pid_is_not_claimed":True,"external_child_process":child,"actual_positive_POSTs":launch["positive_ui_posts"],
      "app_sha256":{"START_RU.html":LIVE_HTML,"serve.py":LIVE_HOST,"fresh_bridge.py":BRIDGE_SHA},
      "archive_test":result["status"],"archive_is_fresh":False,"request_config":cfg,"terminal":term,"plan":plan,
      "native_adc_evidence":ae,"native_adc_high":high_values,"native_speed_evidence":sr,"three_plot_counts":s_rows,"exact_source_roles_checked":source_joins,
      "simultaneous_covered_stage_intersections":joint,"exact_first_sample_source_seqs":points,"live_detail_clicks_completed":False,
      "rejections":errors,"new_vm_runs_by_auditor":0}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("proof","package","rom","mask","old-receipt"):p.add_argument("--"+k,type=Path,required=k!="old-receipt")
    for k in ("capture-sha","receipt-sha"):p.add_argument("--"+k,required=True)
    print(json.dumps(verify(p.parse_args()),indent=2,sort_keys=True))
if __name__=="__main__":main()
