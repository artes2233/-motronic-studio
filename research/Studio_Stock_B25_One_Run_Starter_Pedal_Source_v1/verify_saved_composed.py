"""Rejoin the single already-recorded native/UI evidence, with no VM or sockets."""
from pathlib import Path
import csv,hashlib,json,re,sys
p=Path(sys.argv[1]);root=p.parent;r=p/"composed"
S=lambda b:hashlib.sha256(b).hexdigest()
J=lambda f:json.loads(f.read_bytes())
L=lambda f:[json.loads(line) for line in f.read_bytes().splitlines()]
proof=J(p/"Composed_Engine_Actual_Proof.json");nr=J(r/"run.json")
reg=J(root/"COMPOSED_RUNTIME_REGISTRATION.json")
ui=J(p.with_name(p.name+"-UI_Actual.json"))
trace=L(p.with_name(p.name+"-loopback-ui.jsonl"));host=L(p/"studio_host.jsonl");stream=L(p/"guarded_child_stream.jsonl")
joined=L(p/"composed_primary_events.jsonl")
native=(r/"native.log").read_bytes().splitlines(keepends=True)
natives=[(i,x) for i,x in enumerate(native,1) if x.startswith(b"PLANT_APPLIED,")]
with (r/"native_wire.csv").open(newline="") as f:
 w=csv.reader(f);assert next(w)==["model_tick","ecu_byte","client_byte_or_none","schedule_delay_ticks"]
 wire=[tuple(map(int,line)) for line in w]
rid=proof["run_id"];assert re.fullmatch(r"[a-f0-9]{32}",rid)
assert proof["profile"]==ui["final"]["proof"]["profile"]==reg["profile"]=="STOCK_B25_R3_ZERO_START_THEN_PEDAL"
assert proof["registration_sha256"]==ui["seal"]==S((root/"COMPOSED_RUNTIME_REGISTRATION.json").read_bytes())
assert all(proof[n]==expected for n,expected in reg["stock"].items())
assert all(x["run_id"]==rid for x in host+stream+joined)
assert nr["wire_sha256"]==S((r/"native_wire.csv").read_bytes()) and nr["status"]=="PASS" and nr["failure"] is None
assert nr["native_end"].encode()+b"\n"==native[-1] and nr["native_end"].endswith(",ROM_UNCHANGED,MASK_UNCHANGED")
pvo=[x for x in joined if x["kind"]=="JOINED_PRIMARY"]
assert len(pvo)==proof["n_response"]==proof["n_applied"]==len(natives)==120
act=[x for x in joined if x["kind"]=="USER_MODEL_STAGED"]
assert len(act)==3 and [x["input"] for x in act]==[x["action"] for x in host if x["kind"]=="STUDIO_OPERATOR_ACTION"]==[x["body"] for x in ui["driver_posts"][1:]]
assert all(x["staging"]["state"]=="STAGED_NOT_APPLIED" and not x["staging"]["fresh_data"] for x in act)
assert [x["input"]["seq"] for x in act]==[1,2,3]
assert [x["input"]["starter"] for x in act[:2]]==[True,False]
assert act[2]["input"]["pedal_permille"]==210
assert len([x for x in host if x["kind"]=="STUDIO_ENGINE_UI_IGNITION"])==1 and len([x for x in stream if x["kind"]=="GUARD_ATTESTED"])==1
cpu=nr["native_cpu_windows"];assert len(cpu)==121
cc={n:sum(x[n] for x in cpu) for n in ("reset","watchdog","hsi_drops","overruns","collisions")}
assert all(v==0 for v in cc.values())
checks=[]
for i,(z,n,o,(line,b)) in enumerate(zip(pvo,nr["native_sensor_APPLIED"],nr["dme31_status_observations"],natives)):
 a=z["applied"];rawslot,due,t,rpm,h,phase,reference,*v=map(int,b.strip().split(b",")[1:])
 assert rawslot==a["slot"]==n["slot"]==o["slot"]==i and due==n["scheduled_model_input_tick"] and t==n["applied_tick"]
 assert a["source_line"]==line and a["primary_source_sha256"]==S(b) and a["crank_halfslot_ticks"]==h and a["model_rpm_milli"]==rpm
 assert a["native_applied_tick"]==t<o["request_tick"]<o["response_tick"] and (phase,reference)==(1,0)
 assert a["host_starter_effective"] is (1<=i<=8)
 assert v[1]==z["native_adc2"]==n["values"]["ADC2"]==(0 if i<36 else 210)
 x,y=(o["wire_csv_"+j+"_line"]-2 for j in ("first","last"))
 rq=bytes(q[2] for q in wire[x:y-5]);rx=bytes(q[1] for q in wire[y-5:y+1])
 assert rq.hex()==o["raw_request_hex"] and rx.hex()==o["raw_response_hex"] and wire[y][0]==o["response_tick"] and wire[x][0]+wire[x][3]==o["request_tick"]
 assert all(wire[x+k+1][1]==255-u for k,u in enumerate(rq[:-1])) and all(wire[y-5+k][2]==255-u for k,u in enumerate(rx[:-1]))
 if z["sample"]:
  q=z["sample"];assert (q["run_id"],q["slot"],q["job"],q["raw"],q["response_tick"])==(rid,i,o["job"],o["raw"],o["response_tick"])
  pack=p/("named_primary_slot_"+str(i)+".json");assert q["primary_source_sha256"]==S(pack.read_bytes())
  u=J(pack);assert u["applied"]==a and u["complete_native_response_hex"]==rx.hex() and u["native_wire_primary"][-1]==[q["response_tick"],wire[y][1]]
  assert [q["rx_lower"],q["rx_upper"]]==u["receiver_interval"]==[o["request_tick"]+3040,wire[x+1][0]]
  assert a["native_applied_tick"]<q["rx_lower"]<=q["rx_upper"]<q["response_tick"] and q["actual_rx_tick"] is None
  checks.append({"slot":i,"job":o["job"],"raw":o["raw"],"model_tick":o["response_tick"],"display_by_DME31":o["diagnostic_display"],
   "unit":o["diagnostic_unit"],"primary_sha256":q["primary_source_sha256"]})
assert len(checks)==16
q=proof["starter_zero"];ap=pvo[0]["applied"];assert (q["raw"],ap["crank_halfslot_ticks"],ap["model_rpm_milli"])==(0,0,0)
assert proof["starter_first_positive"]["raw"]>0
s=proof["verified_post_off_before_pedal"];a=proof["native_pedal_APPLIED"]["event"];t=proof["later_TPS"]
span=s[-1]["response_tick"]-s[0]["response_tick"]
assert len(s)==3 and span>=32000000 and all(x["raw"]>0 for x in s)
assert q["response_tick"]<proof["starter_applied_ON"]["native_applied_tick"]<proof["starter_first_positive"]["rx_lower"]
assert proof["starter_first_positive"]["response_tick"]<proof["starter_applied_OFF"]["native_applied_tick"]<s[0]["rx_lower"]
assert s[-1]["response_tick"]<a["native_applied_tick"]<t["rx_lower"]<=t["rx_upper"]<t["response_tick"]<proof["terminal_native"]["close_tick"]==nr["native_close_tick"]
assert t["raw"]==proof["native_pedal_APPLIED"]["adc2_raw10"]==210
end,=[x for x in host if x.get("event")=="NATIVE_CLOSE_PENDING"]
shown,=([x for x in trace if x["kind"]=="VISIBLE_DOM" and "RAW 210" in x["tps"]][:1])
assert "92991408" in shown["tps"] and shown["run_id"]==rid
delta=(end["host_monotonic_ns"]-shown["host_mono_ms"]*1000000)
assert delta>0 and ui["final"]["view"]["state"]=="CLOSED" and ui["final"]["view"]["current_rpm"] is None and ui["final"]["view"]["current_tps"] is None
assert ui["visible"][-1]["rpm"]==ui["visible"][-1]["tps"]=="UNKNOWN"
tps_click,=[x for x in trace if x["kind"]=="UI_BUTTON_REQUEST" and type(x["body"]) is dict and x["body"].get("seq")==3]
verified_before,=[x for x in trace if x["kind"]=="HTTP_LIVE_STATUS" and x["data"]["offer"] and x["data"]["offer"].get("seq")==3]
assert verified_before["data"]["view"]["current_rpm"]["response_tick"]==s[-1]["response_tick"]
assert verified_before["host_mono_ms"]<tps_click["host_mono_ms"]<shown["host_mono_ms"]
paths=[p/"Composed_Engine_Actual_Proof.json",p/"composed_primary_events.jsonl",p/"studio_host.jsonl",p/"guarded_child_stream.jsonl",
 r/"native.log",r/"native_wire.csv",r/"diagnostic.csv",r/"run.json",p/"named_primary_slot_36.json",p.with_name(p.name+"-UI_Actual.json"),
 p.with_name(p.name+"-loopback-ui.jsonl")]
out={"status":"PASS_SAVED_EVIDENCE_REJOIN","scope":"ONE_NEW_GUARDED_EXACT_STOCK_B25_NODE_DOM_AND_REAL_HTTP_NO_GUI",
 "run_id":rid,"registration_sha256":proof["registration_sha256"],"prior_programs_preserved":True,"native_restarts":0,
 "post_off_sustain_nominal_model_s":span/8000000,"individually_qualified_native_reads":checks,
 "matched_native_inputs":120,"matched_native_wire_responses":120,"native_error_counters":cc,
 "ui_native_tps_before_host_seen_native_close_s":delta/1e9,"native_close_model_tick":nr["native_close_tick"],
 "post_close":"NO_FRESH","no_new_guest_during_rejoin":True,"sha256":{x.name:S(x.read_bytes()) for x in paths}}
print(json.dumps(out,ensure_ascii=False,indent=2,sort_keys=True))
