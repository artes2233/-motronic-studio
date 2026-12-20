"""Pure future-producer qualification contract. It has no runtime/IO/start function."""
from dataclasses import dataclass
import re
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
WORKER="2f889d0325915c2ea4fbf6604d969195119a40015cceb815c7d6dcf50bd3b403"
GUARD="32fe6322fa9334ad9fe117cab1f721e75191071da6f940bd2184fd3ff50b0db3"
PROFILE="SEPARATE_EXACT_STOCK_B25_ZERO_RPM_STARTER"
RATE=8000000
FIRST=19680000
MODEL_STEP=2000000
RPM_SLOT_STEP=8
MIN_SUSTAIN_TICKS=2*RPM_SLOT_STEP*MODEL_STEP
READ_LEAD=320000
TRUSTED_APPLIED_WINDOW=255
MILESTONES={"baseline":0,"starter_on":1,"running_first":8,"starter_off":9,"sustain":[16,24,32]}
def require(ok,msg):
 if not ok:raise ValueError(msg)
def integer(x):return type(x) is int
def scheduled(slot):return FIRST+MODEL_STEP*slot
@dataclass(frozen=True)
class Key:
 run_id:str
 epoch:int
 profile:str=PROFILE
 rom:str=ROM
 mask:str=MASK
 worker:str=WORKER
 guard:str=GUARD
class StarterGate:
 """Backend-only admission of already verified primary events, never advertised to UI."""
 def __init__(self,key,observer_authority):
  require(isinstance(key,Key) and re.fullmatch(r"[a-f0-9]{32}",key.run_id) and
      integer(key.epoch) and key.epoch==1 and (key.profile,key.rom,key.mask,key.worker,key.guard)==(PROFILE,ROM,MASK,WORKER,GUARD)
      and observer_authority is not None,"EXACT_SEPARATE_REGISTRATION_REQUIRED")
  self.key=key;self._authority=observer_authority;self.state="WAIT_NATIVE_ZERO"
  self.zero=None;self.first=None;self.on_applied=None;self.off_applied=None;self.current=None
  self.sustain=[];self.commands=[];self.inputs={};self.prior_rsp=None
  self.no_fresh=False;self.reason=None
 def _bound(self,d):
  return type(d) is dict and d.get("run_id")==self.key.run_id and d.get("epoch")==self.key.epoch
 def _observe(self,d,token):
  require(self.state not in ("HOLD","CLOSED") and token is self._authority and self._bound(d),"UNBOUND_PRIMARY_OR_CLOSED")
 def _hold(self,reason):
  self.state="HOLD";self.reason=reason;self.current=None;self.no_fresh=True
  return self.state
 def input(self,d,token):
  self._observe(d,token)
  require(set(d)=={"run_id","epoch","kind","slot","seq","planned_tick","native_applied_tick","crank_halfslot_ticks",
                  "model_rpm_milli","host_starter_effective","primary_source_sha256","source_line"} and
          d["kind"]=="PRIMARY_PLANT_APPLIED" and integer(d["slot"]) and 0<=d["slot"]<120 and integer(d["seq"]) and
          integer(d["planned_tick"]) and d["planned_tick"]==scheduled(d["slot"]) and integer(d["native_applied_tick"]) and
          0<=d["native_applied_tick"]-d["planned_tick"]<=TRUSTED_APPLIED_WINDOW and
          integer(d["crank_halfslot_ticks"]) and d["crank_halfslot_ticks"]>=0 and integer(d["model_rpm_milli"]) and
          d["model_rpm_milli"]>=0 and type(d["host_starter_effective"]) is bool and
          isinstance(d["primary_source_sha256"],str) and re.fullmatch(r"[a-f0-9]{64}",d["primary_source_sha256"]) and
          integer(d["source_line"]) and d["source_line"]>0,"NO_VERIFIED_NATIVE_APPLIED")
  slot=d["slot"];require(slot not in self.inputs and (slot==0 if not self.inputs else slot==max(self.inputs)+1),"GAP_DUPLICATE_OR_BACKDATED_APPLIED")
  zero=(d["model_rpm_milli"],d["crank_halfslot_ticks"])==(0,0)
  if slot==0 and self.state=="WAIT_NATIVE_ZERO":
   if d["seq"]!=0 or d["host_starter_effective"] or not zero:return self._hold("INITIAL_NATIVE_INPUT_NOT_STOPPED")
  elif slot==1 and self.state=="STARTER_ON_SENT":
   if d["seq"]!=1 or not d["host_starter_effective"]:return self._hold("NO_NATIVE_EFFECTIVE_STARTER_ON")
   # A 250-ms batch can obscure early cranking. APPLIED records an input; the
   # later native RPM read, not this row, is the earliest confirmed RPM result.
   self.on_applied=dict(d);self.state="WAIT_NATIVE_NONZERO"
  elif slot==9 and self.state=="STARTER_OFF_SENT":
   if d["seq"]!=2 or d["host_starter_effective"] or zero:return self._hold("NO_OBSERVED_RELEASE_WITH_CRANK")
   self.off_applied=dict(d);self.current=None;self.state="WAIT_SUSTAINED_RPM"
  elif self.off_applied is not None:
   if d["seq"]!=2 or d["host_starter_effective"]:return self._hold("STARTER_REASSERTED_OR_NEW_INPUT")
   if d["crank_halfslot_ticks"]<=0 or d["model_rpm_milli"]<=0:return self._hold("CRANK_LOST_AFTER_RELEASE")
  elif self.on_applied is not None:
   if d["seq"]!=1 or not d["host_starter_effective"]:return self._hold("STARTER_PHASE_CHANGED_BEFORE_VERIFIED_RELEASE")
   if slot>=9:return self._hold("STARTER_ON_WINDOW_EXHAUSTED")
  else:
   return self._hold("INPUT_BEFORE_EXPECTED_ACTION")
  self.inputs[slot]=dict(d)
  return self.state
 def rpm(self,d,token):
  self._observe(d,token)
  require(set(d)=={"run_id","epoch","kind","slot","job","raw","actual_rx_tick","rx_lower","rx_upper",
                   "response_tick","primary_source_sha256","source_line"} and
          d["kind"]=="PRIMARY_COMPLETE_FRESH_NATIVE_RPM" and d["job"]=="STATUS_MOTORDREHZAHL" and
          integer(d["slot"]) and d["slot"]%RPM_SLOT_STEP==0 and d["slot"] in self.inputs and
          integer(d["raw"]) and 0<=d["raw"]<=255 and d["actual_rx_tick"] is None and
          all(integer(d[k]) for k in ("rx_lower","rx_upper","response_tick")) and
          scheduled(d["slot"])+READ_LEAD<d["rx_lower"]<=d["rx_upper"]<d["response_tick"] and
          self.inputs[d["slot"]]["native_applied_tick"]<d["rx_lower"] and
          (self.prior_rsp is None or self.prior_rsp<d["rx_lower"]) and
          isinstance(d["primary_source_sha256"],str) and re.fullmatch(r"[a-f0-9]{64}",d["primary_source_sha256"]) and
          integer(d["source_line"]) and d["source_line"]>0,"UNQUALIFIED_OR_STALE_NATIVE_RPM")
  self.prior_rsp=d["response_tick"];curr=dict(d);stage=d["slot"];raw=d["raw"]
  if self.state=="WAIT_NATIVE_ZERO":
   if stage!=0 or raw!=0:return self._hold("NO_FRESH_ZERO_RPM_BEFORE_UI_STARTER")
   self.zero=curr;self.current=curr;self.state="READY_STOPPED"
  elif self.state=="WAIT_NATIVE_NONZERO":
   require(self.on_applied is not None and self.on_applied["native_applied_tick"]<d["rx_lower"],"READ_MIGHT_PREDATE_STARTER")
   if stage!=8 or raw==0 or self.inputs[stage]["crank_halfslot_ticks"]<=0:return self._hold("NO_FIRST_POSITIVE_NATIVE_RPM")
   self.first=curr;self.current=curr;self.state="READY_RELEASE"
  elif self.state in ("WAIT_SUSTAINED_RPM","SUSTAINED_AWAIT_CLOSE"):
   require(self.off_applied is not None and self.off_applied["native_applied_tick"]<d["rx_lower"],"READ_MIGHT_PREDATE_RELEASE")
   if raw==0 or self.inputs[stage]["crank_halfslot_ticks"]<=0:return self._hold("POST_RELEASE_RPM_STOPPED")
   require(stage==16+len(self.sustain)*RPM_SLOT_STEP,"MISSING_OR_REPEATED_RPM_AFTER_RELEASE")
   self.sustain.append(curr);self.current=curr
   if len(self.sustain)>=3 and self.sustain[-1]["response_tick"]-self.sustain[0]["response_tick"]>=MIN_SUSTAIN_TICKS:
    self.state="SUSTAINED_AWAIT_CLOSE"
  else:require(False,"RPM_NOT_IN_EXPECTED_PHASE")
  return self.state
 def operator(self,d):
  require(self.state in ("READY_STOPPED","READY_RELEASE") and self._bound(d) and
          set(d)=={"run_id","epoch","seq","starter","target_tick"} and
          integer(d["seq"]) and type(d["starter"]) is bool and integer(d["target_tick"]),"OPERATOR_OUTSIDE_QUALIFIED_WINDOW")
  on=self.state=="READY_STOPPED";key=1 if on else 2
  require(d["seq"]==key and d["starter"] is on and d["target_tick"]==scheduled(1 if on else 9) and
          d["target_tick"]>self.prior_rsp and len(self.commands)==key-1,"STALE_OR_WRONG_STARTER_CONTROL")
  self.commands.append(dict(d));self.state="STARTER_ON_SENT" if on else "STARTER_OFF_SENT"
  return {"state":self.state,"host_staged_only":True,"native_applied":False,"current":None}
 def terminal(self,d,token):
  self._observe(d,token)
  require(set(d)=={"run_id","epoch","kind","close_tick","resets","watchdog","immutable_ROM_mask"} and
          d["kind"]=="PRIMARY_NATIVE_CLOSED" and integer(d["close_tick"]) and d["immutable_ROM_mask"] is True and
          type(d["resets"]) is int and type(d["watchdog"]) is int,"UNQUALIFIED_NATIVE_CLOSE")
  if self.state!="SUSTAINED_AWAIT_CLOSE" or d["resets"] or d["watchdog"] or d["close_tick"]<=self.prior_rsp:
   return self._hold("NATIVE_CLOSE_BEFORE_PROVEN_SUSTAIN_OR_FAULT")
  self.current=None;self.no_fresh=True;self.state="CLOSED";return self.state
