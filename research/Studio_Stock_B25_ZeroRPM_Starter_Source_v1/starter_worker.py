"""Separate verified stock B25 host for a qualified starter test; no physical transport."""
from pathlib import Path
import hashlib,importlib.util,json,os,re,select,sys,time
from starter_evidence_gate import *
BASE=Path(__file__).resolve().parent
STOCK=BASE/"stock"
REGISTRATION_SHA="31bccdeb9f9ad67385e539e7c282a1d8e7566cad73aa65f402150345fb658a25"
STOCK_PRE="2f6f5e5facc8e1ba9cc142322dea609ca732afafaaca79891ed2b8ee84aa1cac"
MATRIX="b23f7b7919959330cc9d405a494cbde6deb833bc4cdbed1756d0b7a12882528a"
BOOT="3e591827f5f14e0150ccb7c0b29a5163e334f24a8c056924bd3125bfd71038c6"
def sha(b):return hashlib.sha256(b).hexdigest()
def decode(b):
 def unique(items):
  d=dict(items);require(len(d)==len(items),"DUPLICATE_JSON_MEMBER");return d
 return json.loads(b,object_pairs_hook=unique)
def j(x):return (json.dumps(x,sort_keys=True,allow_nan=False,ensure_ascii=False,separators=(",",":"))+"\n").encode()
def pinned_read(p,d,limit=2**22):
 require(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=limit,"EXPECTED_PRIVATE_PINNED_FILE")
 b=p.read_bytes();require(sha(b)==d,"BAD_PIN:"+p.name);return b
def load_from_file(name,p,d):
 b=pinned_read(p,d)
 from types import ModuleType
 m=ModuleType(name);m.__file__=str(p);sys.modules[name]=m
 exec(compile(b,str(p),"exec"),m.__dict__)
 return m
def trusted_inputs(matrix,case,manifest,seal):
 require(case.resolve()==(STOCK/"case-final").resolve(),"FIXED_PRIVATE_STOCK_CASE")
 reg=decode(pinned_read(BASE/"Starter_Exact_Registration_Preflight.json",REGISTRATION_SHA))
 require(reg["profile"]==PROFILE and reg["ROM"]==ROM and reg["MASK"]==MASK and reg["worker"]==WORKER and reg["guard"]==GUARD and
         reg["guest_started"] is False and reg["native_registered_and_launched"] is False and reg["window_slots"]==MILESTONES,
         "NO_OTHER_CASE_ALLOWED")
 proof=decode(pinned_read(case/"PREFLIGHT.json",STOCK_PRE))
 pinned_read(matrix,MATRIX)
 require(proof["guard_changed"] is False and proof["worker_source_changed"] is False and proof["worker_sha256"]==WORKER and
     proof["warm_boot_sha256"]==BOOT and proof["stock_members"]["7951.bin"]==ROM and proof["stock_members"]["mask.bin"]==MASK and
     proof["stock_members"]["guard_offline.py"]==GUARD,"ONLY_EXACT_STOCK_PRIMARY")
 for n,d in proof["stock_members"].items():pinned_read(case/n,d)
 for n,d in proof["candidate_members"].items():pinned_read(STOCK/n,d)
 pinned_read(case/"stock_r3_worker",WORKER);pinned_read(case/"derived_bridge.py",proof["derived_sha256"])
 mf=decode(pinned_read(manifest,seal))
 require(mf["registration_sha256"]==REGISTRATION_SHA and mf["stock_preflight_sha256"]==STOCK_PRE and
         mf["guest_started"] is False and set(mf["application_sources"])=={"starter_worker.py","starter_service.py",
           "starter_panel.html","starter_panel.js","starter_evidence_gate.py"},"UNAPPROVED_RUNTIME_SOURCE_MANIFEST")
 for n,d in mf["application_sources"].items():pinned_read(BASE/n,d)
 require(mf["application_sources"]["starter_evidence_gate.py"]==reg["gate_code_sha256"],"UNCHANGED_STARTER_GATE_SOURCE")
 return proof,mf
def child(case,matrix,out,manifest,seal):
 proof,mf=trusted_inputs(matrix,case,manifest,seal)
 sys.path.insert(0,str(case));sys.path.insert(0,str(STOCK))
 c=load_from_file("starter_typed_controls",STOCK/"stock_r3_model_controls.py",proof["candidate_members"]["stock_r3_model_controls.py"])
 q=load_from_file("starter_private_read_observer",STOCK/"stock_r3_stderr_join.py",proof["candidate_members"]["stock_r3_stderr_join.py"])
 b=load_from_file("starter_stock_r3_host_bridge",case/"derived_bridge.py",proof["derived_sha256"])
 b.install_probe();scale=b.pins()
 ready,_,_=select.select([sys.stdin],[],[],2.0);require(ready,"NO_PRIVATE_PARENT_STARTER_BINDING")
 launch=decode(sys.stdin.buffer.readline(1025))
 require(type(launch) is dict and set(launch)=={"run_id","runtime_seal"} and launch["runtime_seal"]==seal and isinstance(launch["run_id"],str)
         and re.fullmatch(r"[0-9a-f]{32}",launch["run_id"]),"MISSING_RUNTIME_SEAL_OR_RUN_ID")
 rid=launch["run_id"]
 def emit(kind,**values):
  sys.stdout.buffer.write(j({"kind":kind,"run_id":rid,**values}));sys.stdout.buffer.flush()
 security={q.split(":",1)[0]:q.split(":",1)[1].strip() for q in Path("/proc/self/status").read_text().splitlines() if ":" in q}
 require(security.get("Seccomp")=="2" and security.get("NoNewPrivs")=="1","NATIVE_OFFLINE_GUARD_ATTESTATION_FAILED")
 emit("GUARD_ATTESTED",seccomp=2,no_new_privileges=1,stock_af_inet_probe="DENIED",guard_sha256=GUARD,
      worker_sha256=WORKER,rom_sha256=ROM,mask_sha256=MASK,runtime_seal=seal)

 class Tail(q.PrivateStderr):
  def __init__(self,w,p):
   super().__init__(w,p);self.line=0;self.edges={}
  def read_complete(self):
   rows=super().read_complete()
   for row in rows:
    self.line+=1
    if row.startswith(b"PLANT_APPLIED,"):
     xs=row.split(b",")
     require(len(xs)==14,"NATIVE_ECHO_FORMAT")
     ix,st,t,rpm,half,*_=map(int,xs[1:]);require(ix not in self.edges,"REPEATED_APPLIED")
     self.edges[ix]={"slot":ix,"schedule":st,"input_tick":t,"model_rpm":rpm,"half":half,
         "line":self.line,"source_sha":sha(row+b"\n")}
   return rows

 class StarterHost:
  def __init__(self):
   self.box=c.Mailbox(rid);self.permit=object();self.guard=StarterGate(Key(rid,1),self.permit)
   self.bridge_join=self.tail=self.plant=None;self.close_tick=None
   self.events=[];self.out=out/"starter_gate_primary_events.jsonl"
  def record(self,k,o):
   rec={"kind":k,"run_id":rid,**o}
   self.events.append(rec)
   with self.out.open("ab") as f:f.write(j(rec))
  def new_plant(self,base):
   P=c.candidate_plant(base);self.plant=P(self.box,feedback=True)
   require(self.plant.engine.s.rpm==0 and self.box.controls.starter is False,"INITIAL_MODEL_WAS_NOT_NEUTRAL")
   return self.plant
  def private_stderr(self,path):return os.fdopen(os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_CLOEXEC,0o600),"wb",buffering=0)
  def configure(self,path,w,tape,worker):
   require(worker==WORKER and tape==BOOT,"WRONG_STOCK_WORKER_OR_STOPPED_BOOT_TAPE")
   self.tail=Tail(w,path);self.bridge_join=q.Join(q.Lane(rid,1,worker,tape,rom_sha256=ROM,mask_sha256=MASK),
       self.tail,{name:b.SPEC[name][-1] for name in b.ORDER})
  def before_boundary(self,slot,target):
   require(target==scheduled(slot)+READ_LEAD,"FOREIGN_MODEL_BOUNDARY")
   target-=READ_LEAD
   if slot not in (1,9):return
   on=slot==1;phase="READY_STOPPED" if on else "READY_RELEASE"
   require(self.guard.state==phase,"NO_QUALIFIED_CURRENT_NATIVE_RPM_FOR_CONTROL")
   require(self.box.controls.starter is not on,"HOST_CONTROL_ALREADY_CHANGED")
   emit(phase,target_tick=target,epoch=1,seq=1 if on else 2,only_starter=on,current=self.guard.current,
        native_applied=self.guard.inputs[0 if on else 8])
   ready,_,_=select.select([sys.stdin],[],[],5.0)
   require(ready,"STARTER_OPERATOR_WINDOW_EXPIRED")
   data=decode(sys.stdin.buffer.readline(2049));reply=self.guard.operator(data)
   req={"run_id":rid,"seq":1 if on else 2,"target_tick":target,
        "controls":{"pedal_permille":0,"brake_permille":0,"starter":on,"ambient_deci_c":200}}
   ack=self.box.stage(req)
   self.record("OPERATOR_INPUT_STAGED",{"input":data,"host_only":reply["host_staged_only"],"ack":ack})
   emit("STAGED",ack=ack,controls=req["controls"])
  def plant_step(self):
   self.bridge_join.arm(self.box.host)
  def receive(self,row,wire,val,client):
   joined=self.bridge_join.received(row,committed_now=row["response_tick"],complete_and_fresh=True)
   require(joined["state"]=="NATIVE_SAMPLE","OBSERVER_"+joined.get("blocker","UNKNOWN"))
   i=row["slot"];starts=[n for n,x in enumerate(wire) if x[3]>3200];require(len(starts)==i+1,"PRIMARY_REQUEST_MARKER")
   a=starts[-1];z=len(wire);query=client.queries[row["job"]]
   request=bytes(x[2] for x in wire[a:z-5]);ans=bytes(x[1] for x in wire[z-5:z])+bytes([val])
   require(wire[a][0]+wire[a][3]==row["request_tick"] and request==bytes(b.client_frame(query,i)) and
       ans==bytes((5,i*2+3,query.reply))+bytes.fromhex(row["payload_hex"])+b"\3" and
       all(wire[a+s+1][1]==(v^255) for s,v in enumerate(request[:-1])) and
       all(wire[z-5+s][2]==(v^255) for s,v in enumerate(ans[:-1])),"R3_REQUEST_FRAME_AND_COMPLEMENT_JOIN")
   n=self.tail.edges[i];require(n["input_tick"]==joined["actual_native_tick"] and n["model_rpm"]==joined["model_rpm_milli"],"PRIMARY_ECHO_COORDINATES")
   end=row["response_tick"];lo=row["request_tick"]+3040;hi=wire[a+1][0]
   require(n["input_tick"]<row["request_tick"]<lo<=hi<end,"RX_INTERVAL_MUST_BE_AFTER_APPLIED")
   event={"run_id":rid,"epoch":1,"kind":"PRIMARY_PLANT_APPLIED","slot":i,"seq":joined["input_seq"],
      "planned_tick":row["request_tick"]-READ_LEAD,"native_applied_tick":n["input_tick"],"crank_halfslot_ticks":n["half"],
      "model_rpm_milli":n["model_rpm"],"host_starter_effective":self.box.host["effective"]["starter"],
      "primary_source_sha256":n["source_sha"],"source_line":n["line"]}
   state=self.guard.input(event,self.permit)
   require(state!="HOLD",self.guard.reason)
   if i in (0,1,8,9,16,24,32,40):self.record("QUALIFIED_APPLIED",{"event":event})
   if i in (1,9):emit("STARTER_MODEL_APPLIED",event=event,state=state)
   if row["job"]!="STATUS_MOTORDREHZAHL":return
   line={"complete_native_response_hex":ans.hex(),"source_slot":i,"request_scheduled_tick":row["request_tick"],
     "actual_RX_tick":None,"receiver_interval":[lo,hi],"response_tick":end,"applied":event,
     "native_wire_primary":[*wire[a:],[end,val]]}
   raw=j(line)
   f=out/("rpm_primary_slot_"+str(i)+".json")
   with f.open("xb") as g:g.write(raw)
   sample={"run_id":rid,"epoch":1,"kind":"PRIMARY_COMPLETE_FRESH_NATIVE_RPM","slot":i,"job":row["job"],"raw":row["raw"],
     "actual_rx_tick":None,"rx_lower":lo,"rx_upper":hi,"response_tick":end,"primary_source_sha256":sha(raw),"source_line":1}
   state=self.guard.rpm(sample,self.permit)
   self.record("R3_RPM",{"sample":sample,"state":state,"model_display":row["diagnostic_display"],"exact_rx_tick":None})
   require(state!="HOLD",self.guard.reason)
   emit("RPM_OBSERVED",sample=sample,state=state,display=row["diagnostic_display"],
     exact_rx_tick=None,sustain_count=len(self.guard.sustain),model_torque_is_not_native=True)
  def native_end(self,t):
   self.close_tick=t
   emit("NATIVE_CLOSE_PENDING_ASSERT",native_close_tick=t,fresh_data=False)
  def abort_or_close(self):
   self.box.close()
   if self.bridge_join is not None:self.bridge_join.terminate()
   if self.tail is not None:self.tail.close()

 harness=StarterHost()
 result=b.capture(out,"starter",case/"stock_r3_worker",scale,"warm_start",hook=harness)
 if result["status"]!="PASS" or not harness.close_tick:
  why=harness.guard.reason or result.get("failure") or "NO_COMPLETE_PRIMARY"
  emit("HOLD",reason=why,state=harness.guard.state,fresh_data=False)
  return 6
 cpu=result["native_cpu_windows"]
 res={"run_id":rid,"epoch":1,"kind":"PRIMARY_NATIVE_CLOSED","close_tick":harness.close_tick,
      "resets":sum(x["reset"] for x in cpu),"watchdog":sum(x["watchdog"] for x in cpu),
      "immutable_ROM_mask":result["native_end"].endswith(",ROM_UNCHANGED,MASK_UNCHANGED")}
 s=harness.guard.terminal(res,harness.permit)
 report={"starter_gate":s,"baseline":harness.guard.zero,"first_nonzero":harness.guard.first,
    "applied_ON":harness.guard.on_applied,"applied_OFF":harness.guard.off_applied,"sustained":harness.guard.sustain,
    "commands":harness.guard.commands,"close":res,"exact_RX_tick":None,"exact_first_HSI_tick":None,
    "ROM":ROM,"mask":MASK,"guard":GUARD,"worker":WORKER,"registration_sha256":REGISTRATION_SHA,
    "scope":"operator-controlled virtual model only; ECU RPM is native, self-sustain torque estimated by Plant",
    "fresh_after_close":False,"run_id":rid}
 with (out/"Starter_Final_Proof.json").open("xb") as f:f.write(j(report))
 require(s=="CLOSED","STOCK_STARTER_GATE_DID_NOT_CLOSE")
 emit("CLOSED",proof=report,fresh_data=False)
 return 0
if __name__=="__main__":
 if len(sys.argv)!=7 or sys.argv[1]!="--guarded-starter-child":raise SystemExit("No unregistered native path")
 c,m,out,manifest=map(lambda x:Path(x).resolve(),sys.argv[2:6]);seal=sys.argv[6]
 require(isinstance(seal,str) and re.fullmatch(r"[a-f0-9]{64}",seal),"BAD_SEPARATE_RUNTIME_SEAL")
 sys.exit(child(c,m,out,manifest,seal))
