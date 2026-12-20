"""Guarded child for one explicitly approved stock B25 operator window; JSONL, no sockets."""
import importlib.util, json, os, re, select, sys, time
from pathlib import Path
from preflight import BOOT_SHA, require, sha, verify_sources
from stock_r3_model_controls import Controls, Mailbox, candidate_plant
from stock_r3_stderr_join import Lane, Join, PrivateStderr

WINDOW_SLOT=12
WINDOW_WALL_S=5.0
B25="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
SAME="STOCK_B25_R3_VERIFIED_NATIVE"
def causal_bounds(applied_tick,planned_rx_start,first_ecu_complement,ecu_response_tick):
 lower=planned_rx_start+3040
 require(applied_tick<planned_rx_start<lower<=first_ecu_complement<ecu_response_tick,"NOT_STRICT_CAUSAL_INTERVAL")
 return lower,first_ecu_complement
def emit(kind,**d):print(json.dumps({"kind":kind,**d},ensure_ascii=True,separators=(",",":")),flush=True)
def exact_json(raw):
 def obj(items):
  x={}
  for k,v in items:
   if k in x:raise ValueError("DUPLICATE_KEY")
   x[k]=v
  return x
 return json.loads(raw,object_pairs_hook=obj)

class TraceTail(PrivateStderr):
 def __init__(self,w,p):
  super().__init__(w,p)
  self.lines=0;self.proof={}
 def read_complete(self):
  rows=super().read_complete()
  for row in rows:
   self.lines+=1
   if row.startswith(b"PLANT_APPLIED,"):
    i=int(row.split(b",",2)[1])
    self.proof[i]={"source_line":self.lines,"evidence_sha256":sha(row+b"\n")}
  return rows

class Host:
 def __init__(self,bridge,run_id,worker_pin,case_dir):
  self.b=bridge;self.run_id=run_id;self.worker_pin=worker_pin;self.case_dir=case_dir
  self.box=Mailbox(run_id);self.tail=self.gate=self.plant=None
  self.rpm_running=False;self.close_seen=False;self.input_bound=False;self.operator_pass=False
  self.window_line_read=False;self.publication=None
 def new_plant(self,base):
  C=candidate_plant(base)
  self.plant=C(self.box,feedback=True)
  return self.plant
 def private_stderr(self,path):return os.fdopen(os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_CLOEXEC,0o600),"wb",buffering=0)
 def configure(self,path,w,tape,worker):
  require(worker==self.worker_pin and tape==BOOT_SHA,"WORKER_OR_WARM_BOOT_PIN_CHANGED")
  self.tail=TraceTail(w,path)
  lane=Lane(self.run_id,1,worker,tape,rom_sha256=self.b.ROM,mask_sha256=self.b.MASK)
  self.gate=Join(lane,self.tail,{name:self.b.SPEC[name][-1] for name in self.b.ORDER})
 def state(self):
  s=self.box.status(self.run_id);s["controls"]=dict(vars(self.box.controls));return s
 def before_boundary(self,slot,request_tick):
  if slot<7:
   # The seven bounded original warm-start steps: no operator starter ingress.
   self.box.controls=Controls(starter=True)
  elif slot==7:self.box.controls=Controls()
  if slot!=WINDOW_SLOT:return
  require(self.rpm_running and not self.gate.closed,"NO_VERIFIED_RUNNING_BEFORE_WINDOW")
  require(request_tick==self.box.next_tick()+self.b.LEAD,"WINDOW_BOUNDARY")
  emit("RUNNING_OPERATOR_WINDOW",run_id=self.run_id,rom_sha256=B25,ui_epoch=1,
       model_window_s=WINDOW_WALL_S,status=self.state(),native_capabilities={
          "order":"APPLIED_BEFORE_PROVEN_REQUEST_RX_INTERVAL","rx_tick":"UNKNOWN",
          "commands":["pedal_permille","brake_permille"],"starter":"FIXED_BOOTSTRAP_ONLY","temperature":"READOUT_ONLY"})
  ready,_,_=select.select([sys.stdin],[],[],WINDOW_WALL_S)
  require(bool(ready),"OPERATOR_WINDOW_EXPIRED")
  req=exact_json(sys.stdin.buffer.readline(2049));self.window_line_read=True
  require(type(req) is dict and type(req.get("controls")) is dict,"CONTROL_TYPE")
  c=Controls.parse(req["controls"])
  require(c.ambient_deci_c==200 and c.starter is False and 0<=c.pedal_permille<=250 and 0<=c.brake_permille<=400
          and bool(c.pedal_permille or c.brake_permille),"FIRST_STOCK_WINDOW_PEDAL_BRAKE_ONLY")
  ack=self.box.stage(req);self.input_bound=True;emit("STAGED",ack=ack)
 def plant_step(self):
  self.gate.arm(self.box.host)
  if self.box.host["slot"]==WINDOW_SLOT:
   require(self.input_bound,"UNBOUND_OPERATOR_STEP")
   self.publication=self.state()
   emit("HOST_STEP",status=self.publication)
 def receive(self,row,wire,val,client):
  merged=self.gate.received(row,committed_now=row["response_tick"],complete_and_fresh=True)
  require(merged["state"]=="NATIVE_SAMPLE","OBSERVER_"+merged.get("blocker","UNKNOWN"))
  # Recheck primary response frame and the preceding request's matched complements, not UART guesses.
  starts=[i for i,x in enumerate(wire) if x[3]>3200]
  require(len(starts)==row["slot"]+1,"REQUEST_MARKER")
  a=starts[-1]; z=len(wire); q=client.queries[row["job"]]
  req=bytes(x[2] for x in wire[a:z-5]); ans=bytes(x[1] for x in wire[z-5:z])+bytes([val])
  require(wire[a][0]+wire[a][3]==row["request_tick"] and req==bytes(self.b.client_frame(q,row["slot"]))
     and ans==bytes((5,row["slot"]*2+3,q.reply))+bytes.fromhex(row["payload_hex"])+b"\3"
     and all(wire[a+j+1][1]==(v^255) for j,v in enumerate(req[:-1]))
     and all(wire[z-5+j][2]==(v^255) for j,v in enumerate(ans[:-1])),"UNJOINED_NATIVE_FRAME")
  lower,upper=causal_bounds(merged["actual_native_tick"],row["request_tick"],wire[a+1][0],row["response_tick"])
  if row["job"]=="STATUS_MOTORDREHZAHL" and row["slot"]>=8 and row["raw"]>=18 and self.plant.tokens[-1]["plant_estimates"]["running_formula"]:
   self.rpm_running=True
  if row["slot"]!=WINDOW_SLOT:return
  require(row["job"]=="STATUS_DKP_VOLT" and merged["input_seq"]==1 and self.publication is not None,"CONTROLLED_WITNESS_WRONG_SLOT")
  plant={"slot":row["slot"],"scheduled_model_input_tick":merged["scheduled_model_input_tick"],
         "rpm_milli":merged["model_rpm_milli"],"crank_model_halfslot_ticks":(4000000000+merged["model_rpm_milli"]//2)//merged["model_rpm_milli"]
         if merged["model_rpm_milli"]>=40000 else 0,"phase_input_enabled":True,"reference_phase_clock_fixture":False,
         "values":merged["raw_virtual_analog_inputs"]}
  base={"scope":SAME,"run_id":self.run_id,"ui_epoch":1,"wire_epoch":1,"seq":1}
  applied={**base,"kind":"PLANT_APPLIED","plant":plant,"applied_tick":merged["actual_native_tick"],**self.tail.proof[row["slot"]]}
  witness={"run_id":self.run_id,"wire_epoch":1,"worker_sha256":self.worker_pin,"request_window_model_ticks":[lower,upper],
      "actual_rx_tick":None,"scheduled_rx_start":row["request_tick"],"response_tick":row["response_tick"],
      "raw_response_observed_hex":ans.hex(),"source_event":"joined primary native stdout transaction and private stderr",
      "applied":applied,"wire_primary":[*wire[a:],[row["response_tick"],val]]}
  record=(json.dumps(witness,sort_keys=True,separators=(",",":"))+"\n").encode()
  dest=self.case_dir/"candidate"/"live_first_witness.json"
  with dest.open("xb") as fd:fd.write(record)
  frame={**base,"kind":"NATIVE_SAMPLE","quality":"FRESH","slot":row["slot"],"channel":row["job"],
       "request_tick":lower,"native_rx_interval":[lower,upper],"actual_native_rx_tick":None,"scheduled_request_tick":row["request_tick"],
       "response_tick":row["response_tick"],"raw":row["raw"],"encoding":row["raw_encoding"],
       "frame_hex":ans.hex(),"source_line":1,"evidence_sha256":sha(record)}
  self.operator_pass=True;emit("BOUND_PROOF",applied=applied,frame=frame,
      pedal_changed_adc2=row["raw"]!=0,only_model_load_if_no_pedal=row["raw"]==0)
  # Local bounded presentation window; no model-clock or existing worker deadline change.
  time.sleep(1.2)
 def native_end(self,t):
  self.close_seen=True
  self.box.close();self.gate.terminate()
  emit("CLOSED",status=self.state(),native_end_tick=t)
 def abort_or_close(self):
  self.box.close()
  if self.gate is not None:self.gate.terminate()
  if self.tail is not None:self.tail.close()
  if not self.close_seen:emit("UNKNOWN",status=self.state())

def main():
 if len(sys.argv)!=6 or sys.argv[1]!="--approved-guarded-child":raise SystemExit("No direct unapproved launch")
 case,matrix,out=map(lambda x:Path(x).resolve(),sys.argv[2:5]);pin=sys.argv[5]
 rfile=case/"PREFLIGHT.json"; require(sha(rfile.read_bytes())==pin,"BOSS_APPROVED_PREFLIGHT_PIN")
 original=json.loads(rfile.read_text()); verify_sources(case,matrix,original)
 # Exact prior guard must remain effective (runtime bridge's same probe).
 sys.path.insert(0,str(case))
 spec=importlib.util.spec_from_file_location("derived_stock_r3",case/"derived_bridge.py")
 b=importlib.util.module_from_spec(spec); spec.loader.exec_module(b);b.install_probe()
 scale=b.pins()
 ready,_,_=select.select([sys.stdin],[],[],2.0);require(bool(ready),"NO_PRIVATE_PARENT_BINDING")
 launch=exact_json(sys.stdin.buffer.readline(1025))
 require(set(launch)=={"run_id","preflight_sha256"} and launch["preflight_sha256"]==pin
         and type(launch["run_id"]) is str and re.fullmatch(r"[0-9a-f]{32}",launch["run_id"]),"NO_PRIVATE_PARENT_BINDING")
 run_id=launch["run_id"]
 result=b.capture(out,"candidate",case/"stock_r3_worker",scale,"warm_start",hook=Host(b,run_id,original["worker_sha256"],out))
 emit("TERMINAL",run_id=run_id,status=result["status"],fault=result["failure"])
 if result["status"]!="PASS":raise SystemExit(1)
if __name__=="__main__":main()
