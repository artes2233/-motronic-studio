"""Private typed host-input adapter; no transport or native launcher."""
from aba_gate import (Aba, Case, PROFILE, ROM, MASK, WORKER, GUARD, coord, LEAD, B_START, A_RETURN, RPM, TPS, require)
from time import monotonic
OPERATOR_WALL_SECONDS=5.0
class WarmPort:
    def __init__(self,gate,mailbox,producer,pins,clock=monotonic):
        require(isinstance(gate,Aba) and producer is gate.token and pins==(ROM,MASK,WORKER,GUARD) and
           mailbox.run_id==gate.run,"NEED_FRESH_EXACT_WARM_ABA_RUNTIME")
        self.gate=gate;self.mailbox=mailbox;self.producer=producer;self.clock=clock;self.deadline=None
    def warm_plant(self,base):
        lane=self
        class FixedWarmPlant(base):
            def __init__(self):
                super().__init__(True,"idle")
                require(self.scenario=="idle" and self.engine.s.rpm==850 and self.engine.s.ect_c==88,"EXACT_WARM_IDLE_B25_SEED_REQUIRED")
                self.live_controls=None
            def phase(self,i):
                if self.live_controls is None:
                    return ("MODEL_WARM_IDLE_ABA_ONLY",0,0,20,False)
                c=self.live_controls
                return ("MODEL_WARM_IDLE_ABA_ONLY",c["throttle_percent"],0,c["intake_ambient_model_c"],False)
            def advance(self,i,t):
                def step(c):
                    require(c["load_percent"]==0 and c["intake_ambient_model_c"]==20 and c["starter"] is False and
                       c["throttle_percent"] in (0,15),"UNEXPECTED_A_B_A_CONTROL")
                    self.live_controls=c
                    try:return super(FixedWarmPlant,self).advance(i,t)
                    finally:self.live_controls=None
                return lane.mailbox.apply_host(i,t,step)
        return FixedWarmPlant()
    def boundary(self,i,request_schedule_t):
        require(self.deadline is None and request_schedule_t==coord(i)+LEAD,"BOUNDARY_OR_PREVIOUS_OPERATOR_TIMEOUT")
        x=self.gate.before_boundary(i,request_schedule_t-LEAD,self.producer)
        if x:self.deadline=self.clock()+OPERATOR_WALL_SECONDS
        return x
    def submit(self,x):
        if self.deadline is None or self.clock()>=self.deadline:
            return self.gate.hold("BOUND_OPERATOR_TIMEOUT_NO_AUTOMATIC_PEDAL")
        a=self.gate.operator(x);self.deadline=None
        v={"run_id":a["run_id"],"seq":a["seq"],"target_tick":a["target_tick"],"controls":a["model_controls"]}
        try:
            b=self.mailbox.stage(v)
            require((b["run_id"],b["seq"],b["target_tick"],b["state"],b["native_applied"])==
               (v["run_id"],v["seq"],v["target_tick"],"STAGED",False),"WRONG_MAILBOX_ACK")
        except (ValueError,KeyError,TypeError):return self.gate.hold("PRIVATE_MODEL_CONTROL_NOT_STAGED")
        return {"scope":PROFILE,"phase":"STAGED_NOT_APPLIED","run_id":v["run_id"],"seq":v["seq"],"native_applied":False}
