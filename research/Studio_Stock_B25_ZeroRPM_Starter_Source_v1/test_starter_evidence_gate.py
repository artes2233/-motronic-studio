"""Deterministic contract tests only; synthetic events cannot qualify the VM."""
import json
from starter_evidence_gate import *
RUN="a"*32;TOKEN=object();P="b"*64
def new():return StarterGate(Key(RUN,1),TOKEN)
def apply(g,slot,seq,active,rpm=0,half=0,**x):
 d={"run_id":RUN,"epoch":1,"kind":"PRIMARY_PLANT_APPLIED","slot":slot,"seq":seq,
    "planned_tick":scheduled(slot),"native_applied_tick":scheduled(slot)+12,"crank_halfslot_ticks":half,
    "model_rpm_milli":rpm,"host_starter_effective":active,"primary_source_sha256":P,"source_line":2*slot+1}
 return g.input({**d,**x},TOKEN)
def sample(g,slot,value,**x):
 t=scheduled(slot);d={"run_id":RUN,"epoch":1,"kind":"PRIMARY_COMPLETE_FRESH_NATIVE_RPM","slot":slot,
   "job":"STATUS_MOTORDREHZAHL","raw":value,"actual_rx_tick":None,"rx_lower":t+323040,"rx_upper":t+352500,
   "response_tick":t+1223000,"primary_source_sha256":P,"source_line":30+slot}
 return g.rpm({**d,**x},TOKEN)
def press(g,v=True,**x):
 d={"run_id":RUN,"epoch":1,"seq":1 if v else 2,"starter":v,"target_tick":scheduled(1 if v else 9)}
 return g.operator({**d,**x})
def close(g,**x):
 d={"run_id":RUN,"epoch":1,"kind":"PRIMARY_NATIVE_CLOSED","close_tick":260379556,"resets":0,"watchdog":0,"immutable_ROM_mask":True}
 return g.terminal({**d,**x},TOKEN)
def bad(fun,msg):
 try:fun()
 except ValueError as ex:assert str(ex)==msg,(str(ex),msg);return
 raise AssertionError(msg)
def ready():
 g=new();apply(g,0,0,False);assert sample(g,0,0)=="READY_STOPPED";return g
def on():
 g=ready();assert press(g)["native_applied"] is False
 for slot in range(1,9):apply(g,slot,1,True,580000+40000*slot,6500)
 assert sample(g,8,22)=="READY_RELEASE"
 return g
def after(n=32):
 g=on();assert press(g,False)["native_applied"] is False
 for slot in range(9,n+1):
  assert apply(g,slot,2,False,840000,4762)!="HOLD"
  if slot%8==0:sample(g,slot,21)
 return g
passed=[]
g=after();assert g.state=="SUSTAINED_AWAIT_CLOSE" and len(g.sustain)==3 and close(g)=="CLOSED" and g.current is None and g.no_fresh
passed.append("synthetic ordered zero→ON→observed→OFF→three later→close")
bad(lambda:press(new()),"OPERATOR_OUTSIDE_QUALIFIED_WINDOW");passed.append("no click before native READY")
g=new();assert apply(g,0,0,False,571371,7001)=="HOLD";passed.append("real warm bootstrap shape never accepted as stopped")
g=new();apply(g,0,0,False);assert sample(g,0,14)=="HOLD";passed.append("nonzero primary cannot arm starter")
g=new();bad(lambda:g.input({"run_id":RUN,"epoch":1,"kind":"HOST_PLANT_STEP"},TOKEN),"NO_VERIFIED_NATIVE_APPLIED")
passed.append("host-only input evidence rejected")
g=ready();bad(lambda:press(g,False),"STALE_OR_WRONG_STARTER_CONTROL")
bad(lambda:press(g,run_id="f"*32),"OPERATOR_OUTSIDE_QUALIFIED_WINDOW");passed.append("early release and wrong run rejected")
g=ready();press(g);bad(lambda:apply(g,2,1,True,610000,6300),"GAP_DUPLICATE_OR_BACKDATED_APPLIED")
passed.append("gap before native APPLIED rejected")
g=ready();press(g)
for slot in range(1,9):apply(g,slot,1,True,650000,6210)
bad(lambda:sample(g,8,20,rx_lower=scheduled(8)),"UNQUALIFIED_OR_STALE_NATIVE_RPM")
passed.append("response whose lower RX predates input rejected")
bad(lambda:sample(g,8,20,actual_rx_tick=1),"UNQUALIFIED_OR_STALE_NATIVE_RPM")
passed.append("no fabricated exact RX tick")
g=on();press(g,False);apply(g,9,2,False,810000,4900)
assert apply(g,10,2,False,0,0)=="HOLD" and g.no_fresh;passed.append("RPM/crank gap after release fail closed")
g=after(24);assert len(g.sustain)==2 and close(g)=="HOLD" and g.current is None;passed.append("two OK reads cannot qualify sustained")
g=after();assert close(g,watchdog=1)=="HOLD";passed.append("CLOSE with watchdog cannot qualify")
bad(lambda:StarterGate(Key(RUN,1,rom="c"*64),TOKEN),"EXACT_SEPARATE_REGISTRATION_REQUIRED");passed.append("foreign ROM rejected")
bad(lambda:StarterGate(Key(RUN,1,guard="c"*64),TOKEN),"EXACT_SEPARATE_REGISTRATION_REQUIRED");passed.append("changed guard rejected")
g=new();bad(lambda:g.input({"run_id":RUN,"epoch":1},object()),"UNBOUND_PRIMARY_OR_CLOSED")
passed.append("untrusted emitter cannot present native proof")
print(json.dumps({"status":"PASS_OFFLINE_TEST_BARRIER_ONLY","count":len(passed),"checks":passed,"guest_started":False,
    "synthetic_events_are_not_native_acceptance":True,"ordinary_GUI_NOT_RUN":True},ensure_ascii=False,indent=2))
