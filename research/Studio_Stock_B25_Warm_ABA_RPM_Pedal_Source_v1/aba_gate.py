"""Pure, separate A/B/A evidence gate. No transport, launch, files, client writes or EMA."""
from statistics import median
from dataclasses import dataclass
import re
PROFILE="B25_R3_WARM_FIXED_LOAD_TRANSIENT_ABA_15"
B_START=36;A_RETURN=60
WINDOWS={"A1":(16,24,32),"B":(40,48,56),"A2":(88,96,104,112)}
TPS="STATUS_DKP_VOLT";RPM="STATUS_MOTORDREHZAHL"
QUANTUM=40
LIMIT_RAW=100
HORIZON=120
MIN_B_GAIN_RAW=3
MAX_PLATEAU_SPREAD_RAW=2
NATIVE_IAT_RAW10=728
MAX_RETURN_OFFSET_RAW=3
FIRST_T=19_680_000
STEP_T=2_000_000
LEAD=320_000
MODEL_HZ=8_000_000
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
WORKER="2f889d0325915c2ea4fbf6604d969195119a40015cceb815c7d6dcf50bd3b403"
GUARD="32fe6322fa9334ad9fe117cab1f721e75191071da6f940bd2184fd3ff50b0db3"
def require(b,msg):
    if not b:raise ValueError(msg)
def coord(i):return FIRST_T+i*STEP_T
def integer(x):return type(x) is int
def sha(x):return type(x) is str and re.fullmatch(r"[0-9a-f]{64}",x)
def fields(q,x):return type(q) is dict and set(q)==set(x.split())
@dataclass(frozen=True)
class Case:
    b_pedal_permille:int
    brake_permille:int
    ambient_deci_c:int=200
    def __post_init__(self):
        require(all(integer(x) for x in (self.b_pedal_permille,self.brake_permille,self.ambient_deci_c)) and
          (self.b_pedal_permille,self.brake_permille,self.ambient_deci_c)==(150,0,200),"ONLY_PREREGISTERED_15_PCT_FIXED_WARM_TRANSIENT")
class Aba:
    def __init__(self,case,run,token,pins=(ROM,MASK,WORKER,GUARD)):
        require(isinstance(case,Case) and type(run) is str and re.fullmatch(r"[0-9a-f]{32}",run) and
            pins==(ROM,MASK,WORKER,GUARD) and token is not None,"UNPINNED_WARM_ABA_CASE")
        self.case=case;self.run=run;self.token=token;self.phase="A1";self.slot=0
        self.offer=None;self.commands=[];self.input_state={};self.rpm={};self.tps={}
        self.last_frame=None;self.outcome=None
    def live(self,token):
        require(token is self.token and self.phase not in ("HOLD","CLOSED"),"UNTRUSTED_OR_CLOSED_ABA")
    def bound(self,x):
        return type(x) is dict and x.get("run_id")==self.run and type(x.get("epoch")) is int and x["epoch"]==1
    def hold(self,r):
        self.phase="HOLD";self.offer=None;self.outcome={"outcome":"UNKNOWN","reason":r,"fresh":False};return self.outcome
    def summary(self,k):
        seq=[self.rpm.get(i) for i in WINDOWS[k]]
        if any(x is None for x in seq):return None
        v=[x["raw"] for x in seq]
        return {"n":len(v),"slots":list(WINDOWS[k]),"raw_values":v,"raw_median":median(v),
           "raw_spread":max(v)-min(v),"span_model_ticks":seq[-1]["response_tick"]-seq[0]["response_tick"],
           "model_rpm_display_quantum":QUANTUM,"actual_response_ticks":[x["response_tick"] for x in seq]}
    def before_boundary(self,slot,target,token):
        self.live(token)
        require(integer(slot) and slot==self.slot and 0<=slot<HORIZON and target==coord(slot) and
          self.offer is None,"DUPLICATE_OR_STALE_OPERATOR_BOUNDARY")
        if slot not in (B_START,A_RETURN):return None
        if slot==B_START:
            w=self.summary("A1")
            if not w or w["raw_spread"]>MAX_PLATEAU_SPREAD_RAW or self.input_state[slot-1]["adc2_raw10"]!=0:
                self.hold("NO_QUALIFIED_NATIVE_IDLE_BASELINE");return None
        else:
            require(self.input_state[B_START]["adc2_raw10"]==self.case.b_pedal_permille and len(self.commands)==1,
                "NO_PROVEN_SAME_RUN_B_TO_RETURN")
            # Explicit return remains available for a weak but bounded B.
            # Its lack of gain cannot be upgraded to a causal success.
        seq=1 if slot==B_START else 2
        self.offer={"profile":PROFILE,"run_id":self.run,"epoch":1,"seq":seq,"slot":slot,"target_tick":target,
          "pedal_permille":self.case.b_pedal_permille if seq==1 else 0}
        return dict(self.offer)
    def operator(self,x):
        require(self.phase not in ("HOLD","CLOSED") and self.offer is not None and self.bound(x) and x==self.offer and
            all(type(v) is type(x[k]) for k,v in self.offer.items()) and x["seq"]==len(self.commands)+1,
            "NOT_CURRENT_TYPED_ABA_ACTION")
        self.commands.append(dict(x));self.offer=None
        return {"scope":PROFILE,"state":"STAGED_NOT_APPLIED","native_applied":False,"run_id":self.run,"seq":x["seq"],
          "target_tick":x["target_tick"],"model_controls":{"pedal_permille":x["pedal_permille"],"brake_permille":self.case.brake_permille,
          "ambient_deci_c":self.case.ambient_deci_c,"starter":False}}
    def applied(self,x,token):
        self.live(token)
        require(self.bound(x) and fields(x,"run_id epoch kind seq slot due_tick applied_tick crank_halfslot_ticks native_model_rpm_milli adc2_raw10 mux0_iat_raw10 model_fuel_cut verified_controls primary_sha256") and
          x["kind"]=="PRIMARY_PLANT_APPLIED_AND_LINKED_TYPED_INPUT" and integer(x["slot"]) and x["slot"]==self.slot and 0<=self.slot<HORIZON and
          integer(x["seq"]) and integer(x["due_tick"]) and x["due_tick"]==coord(self.slot) and integer(x["applied_tick"]) and 0<=x["applied_tick"]-x["due_tick"]<=255 and
          integer(x["crank_halfslot_ticks"]) and x["crank_halfslot_ticks"]>0 and integer(x["adc2_raw10"]) and sha(x["primary_sha256"]) and
          integer(x["native_model_rpm_milli"]) and integer(x["mux0_iat_raw10"]) and type(x["model_fuel_cut"]) is bool,
          "NOT_FRESH_STOCK_NATIVE_APPLIED")
        if self.offer is not None:return self.hold("OPERATOR_WINDOW_EXPIRED")
        seq=0 if self.slot<B_START else 1 if self.slot<A_RETURN else 2
        pedal=self.case.b_pedal_permille if seq==1 else 0
        if x["mux0_iat_raw10"]!=NATIVE_IAT_RAW10:
            return self.hold("NOT_THE_FIXED_ACTUAL_IAT_RAW")
        if not 0<x["native_model_rpm_milli"]<=LIMIT_RAW*QUANTUM*1000 or (seq==1 and x["model_fuel_cut"]):
            return self.hold("UNBOUNDED_OR_MODEL_FUEL_CUT_TRANSIENT")
        if len(self.commands)<seq or x["seq"]!=seq or x["adc2_raw10"]!=pedal:
            return self.hold("PENDING_STAGED_OR_NO_APPLIED_PEDAL")
        z=x["verified_controls"]
        require(fields(z,"pedal_permille brake_permille ambient_deci_c starter") and z["starter"] is False and
          all(integer(z[y]) for y in ("pedal_permille","brake_permille","ambient_deci_c")) and
          (z["pedal_permille"],z["brake_permille"],z["ambient_deci_c"])==(pedal,self.case.brake_permille,self.case.ambient_deci_c),
          "OTHER_INPUTS_WERE_NOT_FIXED_OR_STARTER_ON")
        self.phase=("A1","B","A2")[seq]
        self.input_state[self.slot]=dict(x);self.slot+=1
        return self.phase
    def observation(self,o,token):
        self.live(token)
        require(self.bound(o) and fields(o,"run_id epoch kind slot job raw rx_lower rx_upper actual_exact_RX_tick response_tick primary_sha256") and
            o["kind"]=="PRIMARY_COMPLETE_FRESH_NAMED_NATIVE" and integer(o["slot"]) and o["slot"]==self.slot-1 and o["slot"] in self.input_state and
            o["slot"] not in self.rpm and o["slot"] not in self.tps and integer(o["raw"]) and o["actual_exact_RX_tick"] is None and sha(o["primary_sha256"]) and
            all(integer(o[k]) for k in ("rx_lower","rx_upper","response_tick")) and
            self.input_state[o["slot"]]["applied_tick"]<coord(o["slot"])+LEAD<o["rx_lower"]<=o["rx_upper"]<o["response_tick"] and
            (self.last_frame is None or self.last_frame<o["rx_lower"]),"OLD_FOREIGN_OR_DISCONNECTED_NATIVE_DIAGNOSTIC")
        if o["job"]==RPM and o["slot"]%8==0:
            require(0<=o["raw"]<=255,"UNKNOWN_RPM_SCALE")
            self.rpm[o["slot"]]=dict(o)
            if o["raw"]==0 or o["raw"]>LIMIT_RAW:return self.hold("ZERO_RPM_OR_EXCEEDS_PREREGISTERED_MODEL_CEILING")
        elif o["job"]==TPS and o["slot"] in (B_START,A_RETURN):
            require(o["raw"]==self.input_state[o["slot"]]["adc2_raw10"],"TPS_DID_NOT_REJOIN_ACTUAL_ADC2")
            self.tps[o["slot"]]=dict(o)
        else:raise ValueError("OUTSIDE_EXISTING_NAMED_ABA_CHANNELS")
        self.last_frame=o["response_tick"]
        return self.phase
    def close(self,o,token):
        self.live(token)
        require(self.bound(o) and fields(o,"run_id epoch kind end_tick native_applied native_diagnostic all_faults_zero immutable_worker_ROM_mask") and
          o["kind"]=="PRIMARY_NATIVE_CLOSE" and o["native_applied"]==o["native_diagnostic"]==self.slot==HORIZON and
          integer(o["end_tick"]) and o["end_tick"]>self.last_frame and o["all_faults_zero"] is True and o["immutable_worker_ROM_mask"] is True and
          len(self.commands)==2 and set(self.tps)=={B_START,A_RETURN} and set(self.rpm)==set(range(0,HORIZON,8)),
          "NO_SINGLE_COMPLETE_NATIVE_ABA")
        ss={k:self.summary(k) for k in WINDOWS}
        reasons=[]
        if any(x is None for x in ss.values()):reasons.append("MISSING_PREDECLARED_RPM_WINDOW")
        else:
            base=ss["A1"]["raw_median"]
            if ss["A1"]["raw_spread"]>MAX_PLATEAU_SPREAD_RAW or any(x["span_model_ticks"]<31_600_000 for x in ss.values()):
                reasons.append("BASELINE_UNSTABLE_OR_PREDECLARED_WINDOW_TOO_SHORT")
            q=ss["B"]["raw_values"]
            if sum(raw>=base+MIN_B_GAIN_RAW for raw in q)<2 or min(q)<base or q[-1]-q[0]<2:
                reasons.append("BOUNDED_B_TRANSIENT_GAIN_NOT_SUPPORTED")
            if any(abs(w-base)>MAX_RETURN_OFFSET_RAW for w in ss["A2"]["raw_values"]):
                reasons.append("RETURN_TO_WARM_IDLE_NOT_SUPPORTED")
        self.phase="CLOSED"
        self.outcome={"run_id":self.run,"phase":"CLOSED","outcome":"UNKNOWN" if reasons else "QUALIFIED_VIRTUAL_RPM_ABA_TRANSIENT",
           "reasons":reasons,"windows":ss,"fresh":False,"B_plateau_not_claimed":True,"physical_calibration":False}
        return self.outcome
