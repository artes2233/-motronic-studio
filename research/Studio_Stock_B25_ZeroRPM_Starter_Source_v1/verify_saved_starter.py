"""Offline acceptance of the one archived stock B25 start from rest. No execution or sockets."""
from pathlib import Path
import csv,hashlib,json,re,sys
def digest(x):return hashlib.sha256(x).hexdigest()
root=Path(sys.argv[1]);dr=root/"starter"
def js(p):return json.loads(p.read_bytes())
def jl(p):return [json.loads(x) for x in p.read_bytes().splitlines()]
p=js(root/"Starter_Final_Proof.json");n=js(dr/"run.json")
ui=js(root.with_name(root.name+"-UI_Result.json"))
dom=jl(root.with_name(root.name+"-capture.jsonl"));ct=jl(root/"starter_guarded_child_primary.jsonl");ev=jl(root/"starter_host_events.jsonl")
native=(dr/"native.log").read_bytes().splitlines(keepends=True)
native_aps=[(i,l) for i,l in enumerate(native,1) if l.startswith(b"PLANT_APPLIED,")]
with (dr/"native_wire.csv").open(newline="") as f:
 rd=csv.reader(f);assert next(rd)==["model_tick","ecu_byte","client_byte_or_none","schedule_delay_ticks"]
 wire=[tuple(map(int,r)) for r in rd]
rid=p["run_id"];assert re.fullmatch(r"[0-9a-f]{32}",rid)
assert p["starter_gate"]=="CLOSED" and p["fresh_after_close"] is False and p["exact_RX_tick"] is None and p["exact_first_HSI_tick"] is None
assert p["ROM"]=="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
assert p["mask"]=="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
assert p["worker"]=="2f889d0325915c2ea4fbf6604d969195119a40015cceb815c7d6dcf50bd3b403"
assert p["guard"]=="32fe6322fa9334ad9fe117cab1f721e75191071da6f940bd2184fd3ff50b0db3"
assert p["registration_sha256"]=="31bccdeb9f9ad67385e539e7c282a1d8e7566cad73aa65f402150345fb658a25"
assert n["status"]=="PASS" and n["failure"] is None and n["wire_sha256"]==digest((dr/"native_wire.csv").read_bytes())
assert n["native_end"].startswith("MODEL_END,120,") and n["native_end"].endswith(",ROM_UNCHANGED,MASK_UNCHANGED")
assert n["native_end"].encode()+b"\n"==native[-1]
assert n["virtual_input_tape_sha256"]==digest((dr/"fixed_boot_input.csv").read_bytes())=="3e591827f5f14e0150ccb7c0b29a5163e334f24a8c056924bd3125bfd71038c6"
assert all(o["run_id"]==rid for o in ct+ev)
g,= [x for x in ct if x["kind"]=="GUARD_ATTESTED"]
assert (g["seccomp"],g["no_new_privileges"],g["stock_af_inet_probe"],g["guard_sha256"],g["worker_sha256"])==(2,1,"DENIED",p["guard"],p["worker"])
assert [a for a in ui["actions"] if a["route"]=="/start"]==[{"route":"/start","body":{}}]
assert [a["body"] for a in ui["actions"] if a["route"]=="/starter"]==p["commands"]
assert len(ui["actions"])==3==len([x for x in dom if x["type"]=="USER_PAGE_POST"])
assert len([x for x in ev if x["kind"]=="UI_IGNITION_LAUNCH"])==1
assert [x["request"] for x in ev if x["kind"]=="UI_STARTER_MODEL_REQUEST"]==p["commands"]
assert [x["starter"] for x in p["commands"]]==[True,False]
assert all(x["run_id"]==rid and x["epoch"]==1 for x in p["commands"])
assert [x["target_tick"] for x in p["commands"]]==[21680000,37680000]
obs=n["dme31_status_observations"];ap=n["native_sensor_APPLIED"];cpu=n["native_cpu_windows"];plant=n["model_input_producer"]
assert len(obs)==len(ap)==len(plant)==len(native_aps)==120 and len(cpu)==121
assert all(not any(x[k] for k in ("reset","watchdog","hsi_drops","overruns","collisions")) for x in cpu)
assert len([x for x in wire if x[3]>3200])==121
fields=["ADC0","ADC2","ADC3","ADC6","MUX0","MUX1"]
for i,(o,a,u,(_,line)) in enumerate(zip(obs,ap,plant,native_aps)):
 k,scheduled,t,rpm,half,phase,ref,*v=map(int,line.strip().split(b",")[1:])
 assert k==o["slot"]==a["slot"]==u["slot"]==i
 assert scheduled==a["scheduled_model_input_tick"]==u["scheduled_model_input_tick"]==19680000+2000000*i
 assert t==a["applied_tick"] and scheduled<=t<=scheduled+255 and t<o["request_tick"]<o["response_tick"]
 assert (phase,ref)==(1,0) and half==a["crank_model_halfslot_ticks"] and rpm==a["rpm_milli"]==u["model_rpm_milli_to_crank"]
 assert dict(zip(fields,v))==a["values"]==u["raw_virtual_analog_inputs"]
 assert u["model_controls"]["starter"] is (1<=i<=8)
 st,en=(o["wire_csv_"+x+"_line"]-2 for x in ("first","last"))
 assert wire[st][0]+wire[st][3]==o["request_tick"] and wire[en][0]==o["response_tick"]
 request=bytes(z[2] for z in wire[st:en-5]); answer=bytes(z[1] for z in wire[en-5:en+1])
 assert request.hex()==o["raw_request_hex"] and answer.hex()==o["raw_response_hex"]
 assert all(wire[st+j+1][1]==255-x for j,x in enumerate(request[:-1]))
 assert all(wire[en-5+j][2]==255-x for j,x in enumerate(answer[:-1]))
 if o["job"]=="STATUS_MOTORDREHZAHL":assert i%8==0 and len(answer)==6 and answer[3]==o["raw"]
summary=[]
for w in [p["baseline"],p["first_nonzero"],*p["sustained"]]:
 x=w["slot"];o=obs[x];a=ap[x]
 b=(root/("rpm_primary_slot_"+str(x)+".json")).read_bytes();q=json.loads(b)
 assert o["job"]==w["job"] and w["primary_source_sha256"]==digest(b) and q["complete_native_response_hex"]==o["raw_response_hex"]
 assert (w["run_id"],w["epoch"],w["raw"],w["response_tick"],w["actual_rx_tick"])==(rid,1,o["raw"],o["response_tick"],None)
 z=q["applied"];assert (z["source_line"],z["primary_source_sha256"])==(native_aps[x][0],digest(native_aps[x][1]))
 assert (z["native_applied_tick"],z["crank_halfslot_ticks"])==(a["applied_tick"],a["crank_model_halfslot_ticks"])
 assert a["applied_tick"]<w["rx_lower"]<=w["rx_upper"]<w["response_tick"]
 assert q["receiver_interval"]==[w["rx_lower"],w["rx_upper"]]==[o["request_tick"]+3040,wire[o["wire_csv_first_line"]-1][0]]
 summary.append({"slot":x,"raw_native_rpm":o["raw"],"dme31_rpm":int(o["diagnostic_display"]),"response_model_tick":o["response_tick"],
    "known_rx_bounds_model_ticks":q["receiver_interval"],"actual_receiver_tick":None,"applied_model_tick":a["applied_tick"],
    "crank_halfslot_ticks":a["crank_model_halfslot_ticks"],"native_applied_line":z["source_line"],
    "native_applied_line_sha256":z["primary_source_sha256"],"native_transaction_sha256":digest(b)})
for q,a in ((p["applied_ON"],ap[1]),(p["applied_OFF"],ap[9])):
 assert q["native_applied_tick"]==a["applied_tick"] and q["crank_halfslot_ticks"]==a["crank_model_halfslot_ticks"]>0
 assert q["source_line"]==native_aps[q["slot"]][0] and q["primary_source_sha256"]==digest(native_aps[q["slot"]][1])
assert p["baseline"]["raw"]==ap[0]["rpm_milli"]==ap[0]["crank_model_halfslot_ticks"]==0
assert p["baseline"]["response_tick"]<p["applied_ON"]["native_applied_tick"]<p["first_nonzero"]["rx_lower"]<p["first_nonzero"]["response_tick"]<p["applied_OFF"]["native_applied_tick"]
assert p["first_nonzero"]["raw"]>0 and len(p["sustained"])==13 and all(0<w["raw"] and p["applied_OFF"]["native_applied_tick"]<w["rx_lower"] for w in p["sustained"])
span=p["sustained"][-1]["response_tick"]-p["sustained"][0]["response_tick"];assert span>=32000000
t=p["close"]["close_tick"];assert t==n["native_close_tick"] and t>wire[-1][0] and p["close"]["immutable_ROM_mask"]
ended,=[x["host_monotonic_ns"] for x in ev if x.get("type")=="NATIVE_CLOSE_PENDING_ASSERT"]
seen={}
for w in dom:
 if w["type"]=="VISIBLE_UI":
  z=w["data"]
  assert z["run_id"]==rid
  if z["rpm"]=="UNKNOWN":continue
  view=re.fullmatch(r"(\d+) об/мин по DME31 · RAW (\d+) · такт (\d+)",z["rpm"])
  assert view is not None
  rpm,raw,tick=map(int,view.groups());assert any(y["dme31_rpm"]==rpm and y["raw_native_rpm"]==raw and y["response_model_tick"]==tick for y in summary)
  assert w["host_monotonic_ms"]*1000000<ended
  seen[tick]={"host_observed_ms":w["host_monotonic_ms"],"phase":z["phase"],"model_tick":tick,"raw":raw}
assert all(y["response_model_tick"] in seen for y in summary)
f=ui["terminal"];assert (f["run_id"],f["phase"],f["quality"],f["latest"],f["terminal"])==(rid,"CLOSED","NO_FRESH",None,p)
assert [x for x in dom if x["type"]=="VISIBLE_UI"][-1]["data"]["rpm"]=="UNKNOWN"
assert ui["ordinary_browser"]=="NOT_RUN"
files=[root/"Starter_Final_Proof.json",root/"starter_guarded_child_primary.jsonl",root/"starter_host_events.jsonl",
 root/"starter_gate_primary_events.jsonl",dr/"native.log",dr/"native_wire.csv",dr/"diagnostic.csv",dr/"plant_inputs.csv",dr/"run.json",
 root.with_name(root.name+"-UI_Result.json"),root.with_name(root.name+"-capture.jsonl")]
res={"schema":"m31.starter.saved_evidence.v1","status":"PASS","scope":"FRESH_GUARDED_STOCK_VM_LAB_LOCAL_PAGE_REAL_LOOPBACK_TRUE_RUN_NODE_DOM",
 "run_id":rid,"profile":"SEPARATE_EXACT_STOCK_B25_ZERO_RPM_STARTER","rom_sha256":p["ROM"],"mask_sha256":p["mask"],
 "stock_worker_sha256":p["worker"],"unchanged_guard_sha256":p["guard"],"runtime_manifest_sha256":g["runtime_seal"],
 "native_sessions":1,"ui_ignitions":1,"ui_starter_actions":2,"actually_applied":len(ap),"verified_native_responses":len(obs),
 "ui_fresh_native_rpm_witnesses_before_host_observed_native_close":list(seen.values()),"readout":summary,"native_close_model_tick":t,
 "post_release_rpm_count":len(p["sustained"]),"first_to_last_post_release_model_ticks":span,
 "first_to_last_post_release_model_s":span/8000000,"nominal_model_clock_hz":8000000,
 "post_close_quality":"NO_FRESH","resets":0,"watchdog":0,"hsi_drops":0,"overruns":0,"collisions":0,
 "first_exact_DPKV_edge":None,"actual_exact_RX_tick":None,"ordinary_browser":"NOT_RUN","physical_vehicle_ecu":"NOT_RUN",
 "plant_temperature_at_boot":"WARM_82_C_MODEL_INPUT_NOT_COLD_SOAK",
 "boundary":"Plant model torque after button release; native stock diagnostic RPM independently observed; not native ECU torque/combustion/physical measured results.",
 "evidence_sha256":{x.name:digest(x.read_bytes()) for x in files}}
print(json.dumps(res,indent=2,ensure_ascii=False,sort_keys=True))
