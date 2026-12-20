"""Offline rejoin of one saved native A/B/A and actual user entry logs. No process, socket or replay."""
from pathlib import Path
from statistics import median
import csv,hashlib,json,re,sys
p=Path(sys.argv[1]);b=p.parent;n=p/"warm_aba"
S=lambda e:hashlib.sha256(e).hexdigest()
J=lambda f:json.loads(f.read_bytes())
L=lambda f:[json.loads(x) for x in f.read_bytes().splitlines()]
proof=J(p/"Warm_ABA_Proof.json");meta=J(n/"run.json");reg=J(b/"ABA_RUNTIME_REGISTRATION.json")
pre=J(b/"B25_Warm_ABA_Exact_Preflight.json")
host=L(p/"aba_studio_host.jsonl");child=L(p/"aba_guarded_stream.jsonl");app=L(p/"aba_primary.jsonl")
uis=p.with_name(p.name+"-ABA_UI_Actual.json");ud=p.with_name(p.name+"-actual-ui.jsonl")
ui=J(uis);dom=L(ud);native=(n/"native.log").read_bytes().splitlines(keepends=True)
native_a=[(i,x) for i,x in enumerate(native,1) if x.startswith(b"PLANT_APPLIED,")]
with (n/"native_wire.csv").open(newline="") as f:
    q=csv.reader(f);assert next(q)==["model_tick","ecu_byte","client_byte_or_none","schedule_delay_ticks"]
    wire=[tuple(map(int,x)) for x in q]
rid=proof["run_id"];assert re.fullmatch(r"[a-f0-9]{32}",rid)
assert all(x["run_id"]==rid for x in host+child+app)
assert proof["registration_sha256"]==ui["registration_sha256"]==S((b/"ABA_RUNTIME_REGISTRATION.json").read_bytes())
assert proof["profile"]==reg["profile"]==pre["profile"]=="B25_R3_WARM_FIXED_LOAD_TRANSIENT_ABA_15"
assert proof["run_id"]==ui["run_id"]==ui["terminal"]["terminal"]["run_id"]
assert all(proof[k]==reg["stock"][k] for k in ("ROM","mask","worker","guard"))
assert S((b/"B25_Warm_ABA_Exact_Preflight.json").read_bytes())==reg["preflight_sha256"]
assert meta["wire_sha256"]==S((n/"native_wire.csv").read_bytes()) and meta["status"]=="PASS" and meta["scenario"]=="idle"
assert native[-1]==meta["native_end"].encode()+b"\n" and meta["native_end"].endswith(",ROM_UNCHANGED,MASK_UNCHANGED")
assert meta["virtual_input_tape_sha256"]==pre["stock_pins"]["warm_idle_fixed_boot_sha256"]==S((n/"fixed_boot_input.csv").read_bytes())
assert proof["terminal"]["native_diagnostic"]==proof["terminal"]["native_applied"]==120
assert len(meta["native_cpu_windows"])==121 and all(sum(x[k] for x in meta["native_cpu_windows"])==proof["health"][k]==0 for k in proof["health"])
assert len([i for i in host if i["kind"]=="ACTUAL_UI_START_ABA"])==len([i for i in child if i["kind"]=="GUARD_ATTESTED"])==1
assert len([i for i in host if i["kind"]=="ONLY_CHILD_EXIT" and i["status"]==0])==1
cmd=[x["input"] for x in host if x["kind"]=="ACTUAL_TYPED_UI_ABA_ACTION"]
assert cmd==proof["operator_actions"]==[x["action"] for x in app if x["kind"]=="OPERATOR_MODEL_STAGED"]
pub=[x for x in dom if x["kind"]=="ACTUAL_UI_BUTTON_HTTP_REQUEST"]
assert len(pub)==3 and [x["payload"] for x in pub[1:]]==cmd
assert [(x["seq"],x["slot"],x["pedal_permille"],x["target_tick"]) for x in cmd]==[(1,36,150,91680000),(2,60,0,139680000)]
a=[x for x in app if x["kind"]=="NATIVE_APPLIED"];o={x["sample"]["slot"]:x["sample"] for x in app if x["kind"]=="NATIVE_READ"}
assert len(a)==len(native_a)==120 and len(o)==17
for i,(u,raw,ob,inp) in enumerate(zip(a,native_a,meta["dme31_status_observations"],meta["native_sensor_APPLIED"])):
    e=u["event"];line,text=raw;s,due,actual,rpm,half,phase,ref,*vals=map(int,text.strip().split(b",")[1:])
    assert s==e["slot"]==ob["slot"]==inp["slot"]==i and u["source_line"]==line and e["primary_sha256"]==S(text)
    assert due==e["due_tick"]==19680000+2000000*i and actual==e["applied_tick"]==inp["applied_tick"]<ob["request_tick"]<ob["response_tick"]
    assert (rpm,half)==(e["native_model_rpm_milli"],e["crank_halfslot_ticks"]) and (phase,ref)==(1,0)
    pedal=150 if 36<=i<60 else 0
    assert e["adc2_raw10"]==vals[1]==inp["values"]["ADC2"]==pedal and e["mux0_iat_raw10"]==vals[4]==inp["values"]["MUX0"]==728
    assert e["verified_controls"]=={"pedal_permille":pedal,"brake_permille":0,"ambient_deci_c":200,"starter":False}
    assert e["seq"]==(0 if i<36 else 1 if i<60 else 2)
    assert u["ect_raw_MUX1"]==vals[5]==inp["values"]["MUX1"]
    x,y=(ob["wire_csv_"+z+"_line"]-2 for z in ("first","last"))
    rq=bytes(v[2] for v in wire[x:y-5]);ans=bytes(v[1] for v in wire[y-5:y+1])
    assert rq.hex()==ob["raw_request_hex"] and ans.hex()==ob["raw_response_hex"]
    assert wire[x][0]+wire[x][3]==ob["request_tick"] and wire[y][0]==ob["response_tick"]
    assert all(wire[x+z+1][1]==255-t for z,t in enumerate(rq[:-1])) and all(wire[y-5+z][2]==255-t for z,t in enumerate(ans[:-1]))
    if i in o:
        q=o[i];path=p/("named_primary_slot_"+str(i)+".json")
        packet=J(path)
        assert q["primary_sha256"]==S(path.read_bytes()) and (q["raw"],q["job"],q["response_tick"])==(ob["raw"],ob["job"],ob["response_tick"])
        assert packet["applied"]==e and packet["native_wire_primary"][-1]==[q["response_tick"],wire[y][1]]
        assert packet["qualified_RX_interval"]==[q["rx_lower"],q["rx_upper"]]==[ob["request_tick"]+3040,wire[x+1][0]]
        assert q["actual_exact_RX_tick"] is None and e["applied_tick"]<q["rx_lower"]<=q["rx_upper"]<q["response_tick"]
assert [o[i]["raw"] for i in (36,60)]==[150,0]
w={"A1":[16,24,32],"B":[40,48,56],"A2":[88,96,104,112]};x={}
for q,slots in w.items():
    vals=[o[i]["raw"] for i in slots];ticks=[o[i]["response_tick"] for i in slots];qv=proof["qualification"]["windows"][q]
    assert slots==qv["slots"] and vals==qv["raw_values"] and ticks==qv["actual_response_ticks"]
    assert qv["span_model_ticks"]==ticks[-1]-ticks[0]>=31_600_000
    assert qv["raw_median"]==median(vals)
    x[q]={"slots":slots,"native_raw":vals,"display_rpm":[40*v for v in vals],"median_display_RPM":40*median(vals),
       "range_display_RPM":[40*min(vals),40*max(vals)],"response_model_ticks":ticks,
       "measured_model_s_first_to_last":(ticks[-1]-ticks[0])/8_000_000}
am=x["A1"]["median_display_RPM"];bb=x["B"]["display_rpm"]
assert sum(v>=am+120 for v in bb)>=2 and min(bb)>=am and bb[-1]-bb[0]>=80 and all(abs(v-am)<=120 for v in x["A2"]["display_rpm"])
assert proof["qualification"]["outcome"]=="QUALIFIED_VIRTUAL_RPM_ABA_TRANSIENT" and proof["qualification"]["B_plateau_not_claimed"]
assert not any(z["event"]["model_fuel_cut"] for z in a[36:60])
peak=max(z["event"]["native_model_rpm_milli"] for z in a[36:60]);assert peak<4_000_000
end,=[x["host_monotonic_ns"] for x in host if x.get("event")=="NATIVE_CLOSE_PENDING"]
shown={}
for i,post in enumerate(pub[1:],1):
    q=cmd[i-1];i_num=q["slot"];d=o[i_num]
    forecast=[v for v in dom if v["kind"]=="ACTUAL_HTTP_PRIMARY_STATE" and v["state"]["offer"]==q]
    assert forecast and forecast[-1]["host_monotonic_ms"]<=post["host_monotonic_ms"]
    window=["A1","B"][i-1];assert forecast[-1]["state"]["state"]["windows"][window]["actual_response_ticks"]==x[window]["response_model_ticks"]
    bval="RAW "+str(d["raw"])+" · такт "+str(d["response_tick"])
    seen=next(j for j in dom if j["kind"]=="ACTUAL_DOM" and j["view"]["tps"]==bval)
    delta=(end-1_000_000*seen["host_monotonic_ms"])/1e9;assert delta>0
    shown[i_num]={"before_host_observed_native_CLOSE_s":delta,"native_tps_raw":d["raw"],"actual_applied_model_tick":a[i_num]["event"]["applied_tick"],
         "response_model_tick":d["response_tick"],"actual_actor_click_host_monotonic_ms":post["host_monotonic_ms"]}
assert ui["visited"][-1]["rpm"]==ui["visited"][-1]["tps"]=="UNKNOWN" and ui["terminal"]["state"]["phase"]=="CLOSED"
assert proof["terminal"]["end_tick"]==meta["native_close_tick"]>wire[-1][0] and proof["post_close"]=="NO_FRESH"
assert J(b/"ABA_RED_BEFORE_NATIVE.json")["one_claim_consumed"] is False and J(b/"ABA_OFFLINE_DOM_GREEN.json")["guest_started"] is False
files=[p/"Warm_ABA_Proof.json",p/"aba_primary.jsonl",p/"aba_guarded_stream.jsonl",p/"aba_studio_host.jsonl",
 n/"native.log",n/"native_wire.csv",n/"diagnostic.csv",n/"run.json",uis,ud]
print(json.dumps({"schema":"m31.saved.separate.warm_ABA_one_run_evidence.v1","scope":"ONE_NATIVE_WARM_B25_AND_REAL_LOOPBACK_ACTUAL_PAGE_JS",
 "run_id":rid,"preflight_sha256":reg["preflight_sha256"],"data_only_recheck":True,"applied":120,"read_responses":120,
 "model_scheduled_hz":8_000_000,"A_B_A_fixed_windows":x,"B_slotted_crank_peak_model_RPM":peak/1000,"B_model_fuel_cut":False,
 "IAT_RAW10":[728],"ECT_RAW10_changed":sorted({z["ect_raw_MUX1"] for z in a}),"brake_permille":0,"starter":False,
 "DOM_TPS_live_witnesses":shown,"native_end_model_tick":proof["terminal"]["end_tick"],"post_close":"NO_FRESH",
 "result":proof["qualification"]["outcome"],"B_plateau_not_claimed":True,"native_rerun":False,
 "ordinary_browser":"NOT_RUN","physical_hardware":"NOT_RUN","exact_receiver_tick":None,
 "sha256":{f.name:S(f.read_bytes()) for f in files}},sort_keys=True,indent=2))
