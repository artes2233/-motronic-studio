"""A distinct guarded R3 virtual host of one starter→pedal session. Not a physical transport."""
import os,re,select,sys
from pathlib import Path
from runtime_trust import BASE,CASE,OLD,ROM,MASK,WORKER,GUARD,j,dec,sha,validate,from_pinned,require
from starter_evidence_gate import Key,scheduled,READ_LEAD
from combined_engine_gate import EngineGate,PROFILE,TPS_JOB
from engine_integration import Integration
from native_host_handoff import NativeHostHandoff,OPERATOR_WALL_LIMIT_S
def main():
 require(len(sys.argv)==6 and sys.argv[1]=="--guarded-composed-child","NO_GENERIC_RUNTIME_PATH")
 matrix,manifest,out=map(lambda x:Path(x).resolve(),sys.argv[2:5]); seal=sys.argv[5]
 m,_,proof=validate(matrix,manifest,seal)
 require(str(BASE)=="/m31_exact" and os.statvfs(BASE).f_flag&os.ST_RDONLY,"TRUSTED_READ_ONLY_AT_USE_MOUNT_REQUIRED")
 sys.path.insert(0,str(CASE))
 b=from_pinned("engine_combined_exact_R3_bridge",CASE/"derived_bridge.py",proof["derived_sha256"])
 c=from_pinned("engine_combined_exact_mailbox",OLD/"stock/stock_r3_model_controls.py",proof["candidate_members"]["stock_r3_model_controls.py"])
 q=from_pinned("engine_combined_exact_observer",OLD/"stock/stock_r3_stderr_join.py",proof["candidate_members"]["stock_r3_stderr_join.py"])
 b.install_probe()
 security=dict(a.split(":",1) for a in Path("/proc/self/status").read_text().splitlines() if ":" in a)
 require(security.get("NoNewPrivs","").strip()=="1" and security.get("Seccomp","").strip()=="2","UNCHANGED_STOCK_OFFLINE_GUARD_DID_NOT_APPLY")
 require(select.select([sys.stdin],[],[],2.0)[0],"MISSING_EXACT_PRIVATE_RUN_BINDING")
 msg=dec(sys.stdin.buffer.readline(2049))
 require(type(msg) is dict and set(msg)=={"run_id","registration_sha256"} and msg["registration_sha256"]==seal and
         isinstance(msg["run_id"],str) and re.fullmatch(r"[a-f0-9]{32}",msg["run_id"]),"INVALID_EXACT_PRIVATE_RUN")
 rid=msg["run_id"]
 def emit(kind,**v):
  sys.stdout.buffer.write(j({"kind":kind,"run_id":rid,**v}));sys.stdout.buffer.flush()
 def record(kind,**v):
  with (out/"composed_primary_events.jsonl").open("ab") as f:f.write(j({"kind":kind,"run_id":rid,**v}))
 emit("GUARD_ATTESTED",seccomp=2,no_new_privileges=1,stock_af_inet_probe="DENIED",registration_sha256=seal,
      rom_sha256=ROM,mask_sha256=MASK,worker_sha256=WORKER,guard_sha256=GUARD)
 class Tail(q.PrivateStderr):
  def __init__(self,w,p):super().__init__(w,p);self.line=0;self.ap={}
  def read_complete(self):
   rows=super().read_complete()
   for row in rows:
    self.line+=1
    if row.startswith(b"PLANT_APPLIED,"):
     v=row.split(b",");require(len(v)==14,"INVALID_APPLIED_RECORD")
     i,s,t,rpm,half,*_=map(int,v[1:]);require(i not in self.ap,"DUPLICATE_NATIVE_APPLIED")
     self.ap[i]=(t,rpm,half,self.line,sha(row+b"\n"))
   return rows
 class Host:
  def __init__(self):
   self.token=object();self.g=EngineGate(Key(rid,1),self.token);self.box=c.Mailbox(rid)
   self.glue=NativeHostHandoff(Integration(self.g,self.token),self.box,{"scope":"PRIVATE_NATIVE_STOCK_CASE","profile":PROFILE,
    "run_id":rid,"epoch":1,"rom_sha256":ROM,"mask_sha256":MASK,"worker_sha256":WORKER,"guard_sha256":GUARD},b.ORDER,self.token)
   self.tail=None;self.join=None;self.end=None
  def new_plant(self,cls):
   p=c.candidate_plant(cls)(self.box,feedback=True)
   require(p.engine.s.rpm==0 and self.box.controls.starter is False,"NO_NEUTRAL_BOOT")
   return p
  def private_stderr(self,p):return os.fdopen(os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_CLOEXEC,0o600),"wb",buffering=0)
  def configure(self,p,w,tape,worker):
   require(worker==WORKER and tape==proof["warm_boot_sha256"],"UNCHANGED_R3_STOPPED_BOOT_REQUIRED")
   self.tail=Tail(w,p);self.join=q.Join(q.Lane(rid,1,worker,tape,rom_sha256=ROM,mask_sha256=MASK),self.tail,{x:b.SPEC[x][-1] for x in b.ORDER})
  def before_boundary(self,i,t):
   require(t==scheduled(i)+READ_LEAD,"UNCHANGED_R3_CLOCK")
   offer=self.glue.open_boundary(i,t-READ_LEAD)
   if self.g.state=="HOLD":raise ValueError(self.g.terminal["reason"])
   if offer is None:return
   emit("OPERATOR_WINDOW",view=self.g.value(),offer=offer)
   require(select.select([sys.stdin],[],[],OPERATOR_WALL_LIMIT_S)[0],"FIVE_SECOND_OPERATOR_WINDOW_EXPIRED")
   data=dec(sys.stdin.buffer.readline(2049));result=self.glue.user_model_input(data)
   record("USER_MODEL_STAGED",input=data,staging=result);emit("STAGED",result=result,view=self.g.value())
  def plant_step(self):self.join.arm(self.box.host)
  def receive(self,row,wire,last,client):
   merged=self.join.received(row,committed_now=row["response_tick"],complete_and_fresh=True)
   require(merged["state"]=="NATIVE_SAMPLE","NO_LIVE_NATIVE_JOIN:"+merged.get("blocker","UNKNOWN"))
   i=row["slot"];starts=[k for k,v in enumerate(wire) if v[3]>3200];require(len(starts)==i+1,"STOCK_WIRE_SEQUENCE")
   a=starts[-1];z=len(wire);qq=client.queries[row["job"]]
   req=bytes(x[2] for x in wire[a:z-5]);ans=bytes(x[1] for x in wire[z-5:z])+bytes([last])
   require(wire[a][0]+wire[a][3]==row["request_tick"] and req==bytes(b.client_frame(qq,i)) and
      ans==bytes((5,i*2+3,qq.reply))+bytes.fromhex(row["payload_hex"])+b"\3" and
      all(wire[a+k+1][1]==(x^255) for k,x in enumerate(req[:-1])) and
      all(wire[z-5+k][2]==(x^255) for k,x in enumerate(ans[:-1])),"AUTHENTIC_STOCK_TRANSACTION_NOT_COMPLETE")
   t,rpm,half,line,src=self.tail.ap[i];lo=row["request_tick"]+3040;hi=wire[a+1][0]
   require(t==merged["actual_native_tick"] and rpm==merged["model_rpm_milli"] and
        t<row["request_tick"]<lo<=hi<row["response_tick"],"STRICT_NATIVE_APPLIED_THEN_RX")
   e={"run_id":rid,"epoch":1,"kind":"PRIMARY_PLANT_APPLIED","slot":i,"seq":merged["input_seq"],"planned_tick":scheduled(i),
      "native_applied_tick":t,"crank_halfslot_ticks":half,"model_rpm_milli":rpm,"host_starter_effective":self.box.host["effective"]["starter"],
      "primary_source_sha256":src,"source_line":line}
   the_rpm=row["job"]=="STATUS_MOTORDREHZAHL"
   the_tps=row["job"]==TPS_JOB and self.g.pedal is not None and i==self.g.pedal["slot"]
   sample=None
   if the_rpm or the_tps:
    packet=j({"complete_native_response_hex":ans.hex(),"source_slot":i,"request_scheduled_tick":row["request_tick"],
     "actual_RX_tick":None,"receiver_interval":[lo,hi],"response_tick":row["response_tick"],"applied":e,
     "native_wire_primary":[*wire[a:],[row["response_tick"],last]]})
    with (out/("named_primary_slot_"+str(i)+".json")).open("xb") as f:f.write(packet)
    sample={"run_id":rid,"epoch":1,"kind":"PRIMARY_COMPLETE_FRESH_NATIVE_RPM" if the_rpm else "PRIMARY_COMPLETE_FRESH_NATIVE_TPS",
      "job":row["job"],"slot":i,"raw":row["raw"],"actual_rx_tick":None,"rx_lower":lo,"rx_upper":hi,
      "response_tick":row["response_tick"],"primary_source_sha256":sha(packet),"source_line":1}
   v=self.glue.verified_observation(merged,e,rpm=sample if the_rpm else None,tps=sample if the_tps else None)
   record("JOINED_PRIMARY",applied=e,native_adc2=merged["raw_virtual_analog_inputs"]["ADC2"],sample=sample,state=v["state"])
   if v["state"]=="HOLD":raise ValueError(self.g.terminal["reason"])
   if sample is not None:emit("NATIVE_OBSERVATION",view=v,observed=sample)
  def native_end(self,t):
   self.end=t;emit("NATIVE_CLOSE_PENDING",native_close_tick=t,view=self.g.value(),fresh_data=False)
  def abort_or_close(self):
   self.box.close()
   if self.join:self.join.terminate()
   if self.tail:self.tail.close()
 h=Host();result=b.capture(out,"composed",CASE/"stock_r3_worker",b.pins(),"warm_start",hook=h)
 if result["status"]!="PASS" or h.end is None:
  why=result.get("failure") or h.g.terminal or "NO_QUALIFIED_CLOSE"
  h.g.fence(why);emit("HOLD",view=h.g.value(),reason=why);return 6
 cpu=result["native_cpu_windows"]
 end={"run_id":rid,"epoch":1,"kind":"PRIMARY_NATIVE_CLOSED","close_tick":h.end,"resets":sum(r["reset"] for r in cpu),
      "watchdog":sum(r["watchdog"] for r in cpu),"immutable_ROM_mask":result["native_end"].endswith(",ROM_UNCHANGED,MASK_UNCHANGED")}
 final=h.glue.verified_close(end)
 outp={"run_id":rid,"profile":PROFILE,"registration_sha256":seal,"ROM":ROM,"mask":MASK,"worker":WORKER,"guard":GUARD,
   "starter_zero":h.g.starter.zero,"starter_first_positive":h.g.starter.first,"starter_applied_ON":h.g.starter.on_applied,
   "starter_applied_OFF":h.g.starter.off_applied,"verified_post_off_before_pedal":h.g.starter.sustain,"post_release_pedal":h.g.pedal,
   "native_pedal_APPLIED":h.g.applied,"later_TPS":h.g.tps,"operator_actions":h.g.turns,
   "n_response":len(result["dme31_status_observations"]),"n_applied":len(result["native_sensor_APPLIED"]),
   "terminal_native":end,"terminal_quality":"NO_FRESH","restarts":0,"exact_RX_tick":None,"exact_first_DPKV_edge":None,"ordinary_GUI":"NOT_RUN"}
 with (out/"Composed_Engine_Actual_Proof.json").open("xb") as f:f.write(j(outp))
 emit("CLOSED",view=final,proof=outp);return 0
if __name__=="__main__":sys.exit(main())
