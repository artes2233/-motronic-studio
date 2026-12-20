"""One freshly bound warm stock B25 virtual diagnostic case after immutable admission."""
from pathlib import Path
import errno,os,re,select,sys,types
from aba_runtime_guard import BASE,CASE,ROM,MASK,WORKER,GUARD,PROFILE,verify,pinned,dec,j,sha,require
from aba_gate import Aba,Case,RPM,TPS,B_START,A_RETURN,WINDOWS,coord,LEAD
from aba_host_port import WarmPort,OPERATOR_WALL_SECONDS
def load(n,p,h):
 b=pinned(p,h);m=types.ModuleType(n);m.__file__=str(p);sys.modules[n]=m;exec(compile(b,str(p),"exec"),m.__dict__);return m
def main():
 require(len(sys.argv)==6 and sys.argv[1]=="--guarded-exact-aba" and
     str(BASE)=="/m31_exact" and os.statvfs(BASE).f_flag&os.ST_RDONLY,"NEED_EXACT_IMMUTABLE_ABA_CASE")
 matrix,reg,o=map(lambda x:Path(x).resolve(),sys.argv[2:5]);seal=sys.argv[5]
 m,pr,old,_=verify(matrix,reg,seal)
 sys.path.insert(0,str(CASE))
 b=load("warm_ABA_exact_R3_idle",CASE/"aba_idle_bridge.py",m["derived_distinct_idle_bridge"])
 c=load("warm_ABA_private_mailbox",BASE/"stock/stock_r3_model_controls.py",old["candidate_members"]["stock_r3_model_controls.py"])
 q=load("warm_ABA_primary_join",BASE/"stock/stock_r3_stderr_join.py",old["candidate_members"]["stock_r3_stderr_join.py"])
 require(tuple(pr["exact_changed_scope"]["source_of_ordinary_R3_named_jobs_unmodified"])==b.ORDER,"NO_NEW_DME31_JOBS")
 b.install_probe()
 require(select.select([sys.stdin],[],[],2)[0],"MISSING_SEALED_PRIVATE_RUN_ID")
 u=dec(sys.stdin.buffer.readline(2049));require(set(u)=={"run_id","registration_sha256"} and isinstance(u["run_id"],str) and
          re.fullmatch(r"[a-f0-9]{32}",u["run_id"]) and u["registration_sha256"]==seal,"UNQUALIFIED_ABA_RUN")
 rid=u["run_id"]
 def emit(kind,**fields):
  sys.stdout.buffer.write(j({"kind":kind,"run_id":rid,**fields}));sys.stdout.buffer.flush()
 def record(kind,**fields):
  with (o/"aba_primary.jsonl").open("ab") as f:f.write(j({"kind":kind,"run_id":rid,**fields}))
 emit("GUARD_ATTESTED",seccomp=2,no_new_privileges=1,ro_at_use=True,stock_af_inet_probe="DENIED",registration_sha256=seal,
      rom_sha256=ROM,mask_sha256=MASK,worker_sha256=WORKER,guard_sha256=GUARD)
 class Tail(q.PrivateStderr):
  def __init__(self,w,p):super().__init__(w,p);self.line=0;self.ap={}
  def read_complete(self):
   rows=super().read_complete()
   for v in rows:
    self.line+=1
    if v.startswith(b"PLANT_APPLIED,"):
     fields=v.split(b",");require(len(fields)==14,"BAD_APPLIED_ECHO")
     i,due,ap,rpm,half,phase,ref,*adc=map(int,fields[1:]);require(i not in self.ap and (phase,ref)==(1,0),"DUPLICATE_OR_WRONG_APPLIED")
     self.ap[i]=(due,ap,rpm,half,adc,self.line,sha(v+b"\n"))
   return rows
 class Host:
  def __init__(self):
   self.token=object();self.g=Aba(Case(150,0),rid,self.token);self.mb=c.Mailbox(rid)
   self.port=WarmPort(self.g,self.mb,self.token,(ROM,MASK,WORKER,GUARD))
   self.tail=self.join=self.plant=self.native_last=None
   self.rpm_current=self.tps_current=None
  def snapshot(self):
   v=self.g.phase
   return {"profile":PROFILE,"epoch":1,"run_id":rid,"phase":v,"current_rpm":None if v in ("HOLD","CLOSED") else self.rpm_current,
        "current_tps":None if v in ("HOLD","CLOSED") else self.tps_current,"operator_actions":len(self.g.commands),
        "windows":{s:self.g.summary(s) for s in WINDOWS}}
  def new_plant(self,base):
   self.plant=self.port.warm_plant(base);return self.plant
  def private_stderr(self,p):return os.fdopen(os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_CLOEXEC,0o600),"wb",buffering=0)
  def configure(self,p,w,tape,worker):
   require(worker==WORKER and tape==pr["stock_pins"]["warm_idle_fixed_boot_sha256"],"UNEXPECTED_WARM_IDLE_BASE_TAPE")
   self.tail=Tail(w,p);self.join=q.Join(q.Lane(rid,1,worker,tape,rom_sha256=ROM,mask_sha256=MASK),self.tail,{x:b.SPEC[x][-1] for x in b.ORDER})
  def before_boundary(self,i,t):
   offer=self.port.boundary(i,t)
   require(self.g.phase!="HOLD","BASELINE_OR_VIRTUAL_LIMIT_NOT_QUALIFIED")
   if offer is None:return
   if i==A_RETURN:require(self.g.tps.get(B_START,{}).get("raw")==150,"NO_PRIOR_FRESH_TPS_FOR_B")
   emit("OPERATOR_WINDOW",state=self.snapshot(),offer=offer,deadline_ns=int(self.port.deadline*1_000_000_000))
   require(select.select([sys.stdin],[],[],OPERATOR_WALL_SECONDS)[0],"FIVE_SECOND_OPERATOR_WINDOW_EXPIRED")
   cmd=dec(sys.stdin.buffer.readline(2049));ack=self.port.submit(cmd)
   require(ack.get("phase")=="STAGED_NOT_APPLIED" and ack["native_applied"] is False,"PRIVATE_TYPED_CONTROL_DENIED")
   record("OPERATOR_MODEL_STAGED",action=cmd,result=ack)
   self.rpm_current=self.tps_current=None
   emit("STAGED",state=self.snapshot(),result=ack)
  def plant_step(self):self.join.arm(self.mb.host)
  def receive(self,row,wire,last,client):
   joined=self.join.received(row,committed_now=row["response_tick"],complete_and_fresh=True)
   require(joined["state"]=="NATIVE_SAMPLE","NO_SAME_RUN_NATIVE_JOIN")
   i=row["slot"];due,ap,rpm,half,adc,n,src=self.tail.ap[i]
   require((due,ap,rpm)==(coord(i),joined["actual_native_tick"],joined["model_rpm_milli"]) and
    joined["raw_virtual_analog_inputs"]["ADC2"]==adc[1] and joined["raw_virtual_analog_inputs"]["MUX0"]==adc[4],"PRIMARY_SENSOR_AND_TIME_JOIN")
   cc=self.mb.host
   x={"run_id":rid,"epoch":1,"kind":"PRIMARY_PLANT_APPLIED_AND_LINKED_TYPED_INPUT","seq":joined["input_seq"],
      "slot":i,"due_tick":due,"applied_tick":ap,"crank_halfslot_ticks":half,"native_model_rpm_milli":rpm,
      "adc2_raw10":adc[1],"mux0_iat_raw10":adc[4],"model_fuel_cut":self.plant.tokens[-1]["plant_estimates"]["fuel_cut_formula"],
      "verified_controls":dict(cc["requested"]),"primary_sha256":src}
   v=self.g.applied(x,self.token)
   record("NATIVE_APPLIED",event=x,source_line=n,model_feedback=self.plant.tokens[-1]["feedback"],
        ect_raw_MUX1=adc[5],adc6_raw_o2=adc[3],battery_raw_adc3=adc[2],maf_raw_adc0=adc[0])
   require(self.g.phase!="HOLD",self.g.outcome["reason"] if self.g.outcome else "UNQUALIFIED_BOUNDED_INPUT")
   relevant=row["job"]==RPM or (row["job"]==TPS and i in (B_START,A_RETURN))
   if not relevant:return
   starts=[k for k,a in enumerate(wire) if a[3]>3200];require(len(starts)==i+1,"EXACT_NATIVE_TX_START")
   a=starts[-1];z=len(wire);qy=client.queries[row["job"]]
   req=bytes(r[2] for r in wire[a:z-5]);ans=bytes(r[1] for r in wire[z-5:z])+bytes([last])
   require(wire[a][0]+wire[a][3]==row["request_tick"] and req==bytes(b.client_frame(qy,i)) and
     ans==bytes((5,i*2+3,qy.reply))+bytes.fromhex(row["payload_hex"])+b"\3" and
     all(wire[a+k+1][1]==(n^255) for k,n in enumerate(req[:-1])) and
     all(wire[z-5+k][2]==(n^255) for k,n in enumerate(ans[:-1])),"INCOMPLETE_STOCK_WIRE_RESPONSE")
   lo=row["request_tick"]+3040;hi=wire[a+1][0]
   body=j({"run_id":rid,"slot":i,"job":row["job"],"response_tick":row["response_tick"],"applied":x,"actual_RX_tick":None,
      "qualified_RX_interval":[lo,hi],"native_wire_primary":[*wire[a:],[row["response_tick"],last]]})
   with (o/("named_primary_slot_"+str(i)+".json")).open("xb") as f:f.write(body)
   s={"run_id":rid,"epoch":1,"kind":"PRIMARY_COMPLETE_FRESH_NAMED_NATIVE","slot":i,"job":row["job"],"raw":row["raw"],
      "rx_lower":lo,"rx_upper":hi,"actual_exact_RX_tick":None,"response_tick":row["response_tick"],"primary_sha256":sha(body)}
   self.g.observation(s,self.token)
   record("NATIVE_READ",sample=s,display_by_DME31=row["diagnostic_display"],unit=row["diagnostic_unit"])
   require(self.g.phase!="HOLD",self.g.outcome["reason"] if self.g.outcome else "NATIVE_MODEL_LIMIT")
   if row["job"]==RPM:self.rpm_current=s
   else:self.tps_current=s
   emit("NATIVE_OBSERVATION",state=self.snapshot(),observed=s)
  def native_end(self,t):
   self.native_last=t;self.rpm_current=self.tps_current=None;emit("NATIVE_CLOSE_PENDING",state=self.snapshot(),native_close_tick=t)
  def abort_or_close(self):
   self.mb.close()
   if self.join:self.join.terminate()
   if self.tail:self.tail.close()
 host=Host()
 r=b.capture(o,"warm_aba",CASE/"stock_r3_worker",b.pins(),"idle",hook=host)
 if r["status"]!="PASS" or host.native_last is None:
  why=host.g.outcome or r.get("failure") or "NO_NATIVE_CLOSE"
  host.g.hold(str(why));emit("HOLD",state=host.snapshot(),reason=why);return 6
 health={k:sum(x[k] for x in r["native_cpu_windows"]) for k in ("reset","watchdog","hsi_drops","overruns","collisions")}
 terminal={"run_id":rid,"epoch":1,"kind":"PRIMARY_NATIVE_CLOSE","end_tick":host.native_last,
     "native_applied":len(r["native_sensor_APPLIED"]),"native_diagnostic":len(r["dme31_status_observations"]),
     "all_faults_zero":not any(health.values()),"immutable_worker_ROM_mask":r["native_end"].endswith(",ROM_UNCHANGED,MASK_UNCHANGED")}
 result=host.g.close(terminal,host.token)
 x={"run_id":rid,"profile":PROFILE,"registration_sha256":seal,"qualification":result,"terminal":terminal,"health":health,
   "operator_actions":host.g.commands,"native_named_TPS":host.g.tps,"native_named_RPM":host.g.rpm,"ROM":ROM,"mask":MASK,"worker":WORKER,"guard":GUARD,
   "post_close":"NO_FRESH","exact_RX_tick":None,"host_plant_is_not_physical":True,"ordinary_GUI":"NOT_RUN",
   "scope":"FRESH_STOCK_WARM_MODEL_FIXED_INPUTS_SINGLE_NATIVE_R3_READ_ONLY_ABA"}
 with (o/"Warm_ABA_Proof.json").open("xb") as f:f.write(j(x))
 emit("CLOSED",state=host.snapshot(),proof=x);return 0
if __name__=="__main__":sys.exit(main())
