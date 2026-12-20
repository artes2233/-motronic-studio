"""Pure one-run stock B25 integration gate. No launch, files, transport or ECU commands."""
from starter_evidence_gate import Key, StarterGate, require, integer, scheduled, READ_LEAD, MIN_SUSTAIN_TICKS
import re

PROFILE="STOCK_B25_R3_ZERO_START_THEN_PEDAL"
TPS_JOB="STATUS_DKP_VOLT"
PEDAL=210
PEDAL_SLOTS=(36,44)
MAX_SLOT=119
def sha(x):return type(x) is str and re.fullmatch(r"[a-f0-9]{64}",x)
def fieldset(d,keys):return type(d) is dict and set(d)==set(keys.split())
class EngineGate:
    """Trusted native source only; staging never qualifies actuation.
    
    Existing StarterGate is used unchanged through verified persistence and
    pedal handoff. No second run, or frozen data from another stage.
    """
    def __init__(self,key,native_authority):
        self.key=key
        self._token=native_authority
        self.starter=StarterGate(key,native_authority)
        self.joined={};self.pedal=None;self.applied=None;self.tps=None
        self._offer=None;self._seen=set();self._latest_rpm=None
        self.terminal=None;self.state="STARTER_SEQUENCE";self.last_response=None
        self.turns=[]
    def _live(self):require(self.state not in ("HOLD","CLOSED"),"ENGINE_RUN_NOT_CURRENT")
    def _same(self,x):
        return type(x) is dict and x.get("run_id")==self.key.run_id and type(x.get("epoch")) is int and x["epoch"]==self.key.epoch
    def _trust(self,token):
        self._live()
        require(token is self._token,"UNTRUSTED_NATIVE_SOURCE")
    def fence(self,reason):
        self._offer=self._latest_rpm=None
        self.state="HOLD";self.terminal={"status":"HOLD","reason":str(reason),"fresh_data":False}
        return self.state
    def before_boundary(self,slot,scheduled_apply,token):
        self._trust(token)
        require(integer(slot) and 0<=slot<=MAX_SLOT and slot==len(self.joined) and
                integer(scheduled_apply) and scheduled_apply==scheduled(slot),"ENGINE_NOT_NEXT_SLOT")
        if self.pedal is not None:return None
        if slot not in PEDAL_SLOTS:return None
        if self.starter.state!="SUSTAINED_AWAIT_CLOSE":
            if slot==PEDAL_SLOTS[-1]:self.fence("NO_SUSTAINED_STARTER_BEFORE_LAST_PEDAL_SLOT")
            return None
        s=self.starter.sustain
        require(len(s)>=3 and s[-1]["response_tick"]-s[0]["response_tick"]>=MIN_SUSTAIN_TICKS and
                self.starter.off_applied is not None and max(self.joined)==slot-1 and
                self.joined[slot-1]["adc2_raw10"]==0,"UNQUALIFIED_BASELINE_FOR_PEDAL")
        require(s[-1]["response_tick"]<scheduled_apply and self._offer is None,"MULTIPLE_OR_BACKDATED_PEDAL_WINDOW")
        self._offer={"profile":PROFILE,"run_id":self.key.run_id,"epoch":self.key.epoch,
             "kind":"MODEL_PEDAL_ONLY","seq":3,"slot":slot,"target_tick":scheduled_apply,"pedal_permille":PEDAL}
        self.state="PEDAL_OPERATOR_WINDOW"
        return dict(self._offer)
    def starter_action(self,d):
        self._live()
        require(self.state=="STARTER_SEQUENCE" and self.pedal is None,"STARTER_ACTION_AFTER_HANDOFF")
        x=self.starter.operator(d)
        self.turns.append(dict(d))
        return x
    def pedal_action(self,d):
        self._live()
        require(self.state=="PEDAL_OPERATOR_WINDOW" and self._offer is not None and self._same(d) and
          d==self._offer and integer(d["pedal_permille"]) and integer(d["target_tick"]) and
          integer(d["seq"]) and integer(d["slot"]) and len(self.turns)==2,
          "UNQUALIFIED_STALE_OR_OTHER_ENGINE_PEDAL_INPUT")
        self.pedal=dict(d);self.turns.append(dict(d));self._offer=None
        self._latest_rpm=None;self.state="PEDAL_STAGED_NOT_APPLIED"
        return {"status":self.state,"native_applied":False,"fresh_native_tps":False,"run_id":self.key.run_id,"seq":3}
    def join_input(self,applied,adc2,token):
        self._trust(token)
        require(self._same(applied) and fieldset(applied,"run_id epoch kind slot seq planned_tick native_applied_tick crank_halfslot_ticks model_rpm_milli host_starter_effective primary_source_sha256 source_line") and
                applied["kind"]=="PRIMARY_PLANT_APPLIED" and sha(applied["primary_source_sha256"]) and
                integer(applied["source_line"]) and applied["source_line"]>0 and
                integer(applied["slot"]) and applied["slot"]==len(self.joined) and 0<=applied["slot"]<=MAX_SLOT and
                integer(applied["seq"]) and integer(applied["planned_tick"]) and
                integer(applied["native_applied_tick"]) and 0<=applied["native_applied_tick"]-applied["planned_tick"]<=255 and
                applied["planned_tick"]==scheduled(applied["slot"]) and
                type(applied["host_starter_effective"]) is bool and integer(applied["model_rpm_milli"]) and
                integer(applied["crank_halfslot_ticks"]) and integer(adc2) and 0<=adc2<=1023,"INVALID_PRIMARY_JOIN")
        i=applied["slot"]
        if self.pedal is None:
            if self._offer is not None:return self.fence("OPERATOR_WINDOW_EXPIRED_WITHOUT_ACTION")
            if adc2!=0:return self.fence("PEDAL_CHANNEL_CHANGED_BEFORE_EXPLICIT_POST_RELEASE_ACTION")
            if self.starter.input(applied,token)=="HOLD":return self.fence(self.starter.reason)
        else:
            if not(applied["seq"]==3 and i>=self.pedal["slot"] and not applied["host_starter_effective"] and
                   applied["model_rpm_milli"]>0 and applied["crank_halfslot_ticks"]>0 and adc2==PEDAL):
                return self.fence("PEDAL_NOT_APPLIED_OR_STARTER_WAS_REASSERTED")
            if i==self.pedal["slot"]:
                require(self.applied is None and self.state=="PEDAL_STAGED_NOT_APPLIED" and
                  applied["planned_tick"]==self.pedal["target_tick"] and self.joined[i-1]["adc2_raw10"]==0,
                  "UNEXPECTED_PEDAL_APPLIED_ORDER")
                self.applied={"event":dict(applied),"adc2_before_raw10":0,"adc2_raw10":adc2};self.state="WAIT_FRESH_NATIVE_TPS"
        self.joined[i]={"event":dict(applied),"adc2_raw10":adc2}
        return self.state
    def _observation(self,o,job):
        require(self._same(o) and o["job"]==job and integer(o["slot"]) and o["slot"] in self.joined and
                o["slot"] not in self._seen and integer(o["raw"]) and
                all(integer(o[k]) for k in ("rx_lower","rx_upper","response_tick")) and o["actual_rx_tick"] is None and
                self.joined[o["slot"]]["event"]["native_applied_tick"]<scheduled(o["slot"])+READ_LEAD<o["rx_lower"]<=o["rx_upper"]<o["response_tick"] and
                (self.last_response is None or self.last_response<o["rx_lower"]) and sha(o["primary_source_sha256"]) and
                integer(o["source_line"]) and o["source_line"]>0,"STALE_OR_UNMATCHED_PRIMARY_FRAME")
    def rpm(self,o,token):
        self._trust(token)
        require(fieldset(o,"run_id epoch kind slot job raw actual_rx_tick rx_lower rx_upper response_tick primary_source_sha256 source_line") and
                o["kind"]=="PRIMARY_COMPLETE_FRESH_NATIVE_RPM" and integer(o["raw"]) and 0<=o["raw"]<=255 and
                integer(o["slot"]) and o["slot"]%8==0,"NOT_NAMED_NATIVE_RPM")
        self._observation(o,"STATUS_MOTORDREHZAHL")
        if self.pedal is None:
            q=self.starter.rpm(o,token)
            if q=="HOLD":return self.fence(self.starter.reason)
        elif o["raw"]==0:
            return self.fence("NATIVE_RPM_STOPPED_AFTER_PEDAL")
        self._latest_rpm=dict(o);self._seen.add(o["slot"]);self.last_response=o["response_tick"]
        return self.state
    def tps_observation(self,o,token):
        self._trust(token)
        require(fieldset(o,"run_id epoch kind slot job raw actual_rx_tick rx_lower rx_upper response_tick primary_source_sha256 source_line") and
            o["kind"]=="PRIMARY_COMPLETE_FRESH_NATIVE_TPS" and self.state=="WAIT_FRESH_NATIVE_TPS" and self.pedal and
            self.applied and o["slot"]==self.pedal["slot"] and o["slot"]%8==4 and o["raw"]==PEDAL and
            o["raw"]==self.applied["adc2_raw10"],"NO_MATCHING_NAMED_TPS_TO_PROVE_PEDAL")
        self._observation(o,TPS_JOB)
        self._seen.add(o["slot"]);self.last_response=o["response_tick"]
        self.tps=dict(o);self.state="PEDAL_PROVEN_AWAIT_CLOSE"
        return self.state
    def value(self):
        return {"run_id":self.key.run_id,"profile":PROFILE,"epoch":self.key.epoch,"state":self.state,
            "starter_state":self.starter.state,
            "current_rpm":None if self.state in ("CLOSED","HOLD") else self._latest_rpm,
            "current_tps":None if self.state in ("CLOSED","HOLD") else self.tps,
            "pedal_offer":dict(self._offer) if self._offer else None,
            "terminal":self.terminal}
    def close(self,d,token):
        self._trust(token)
        require(self._same(d) and fieldset(d,"run_id epoch kind close_tick resets watchdog immutable_ROM_mask") and
                self.state=="PEDAL_PROVEN_AWAIT_CLOSE" and len(self.joined)==120 and len(self.turns)==3 and
                self.applied is not None and self.tps is not None and integer(d["close_tick"]) and
                self.last_response<d["close_tick"] and self.tps["response_tick"]<d["close_tick"] and
                all(self.joined[i]["event"]["host_starter_effective"] is False for i in range(9,120)),
                "NO_FULL_SAME_RUN_ENGINE_AND_PEDAL_PROOF")
        require(self.starter.terminal(d,token)=="CLOSED","FAILED_NATIVE_CLOSURE")
        self._latest_rpm=self._offer=None;self.terminal={"status":"CLOSED","close_model_tick":d["close_tick"],"fresh_data":False}
        self.state="CLOSED"
        return self.state
