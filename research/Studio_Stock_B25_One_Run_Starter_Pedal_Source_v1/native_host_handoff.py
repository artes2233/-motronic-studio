"""Narrow host glue between existing R3 observer/mailbox and combined gate; no launcher.
The registration must supply one verified, newly live stock provider. Cannot replay.
"""
from combined_engine_gate import PROFILE, TPS_JOB
from engine_integration import Integration, PROFILE_PINS
from starter_evidence_gate import require, integer
from time import monotonic

OPERATOR_WALL_LIMIT_S=5.0

class NativeHostHandoff:
    def __init__(self, integration, mailbox, engine_lane, ordinary_read_order, authority, wall_clock=monotonic):
        require(isinstance(integration,Integration) and authority is integration.token and
                type(engine_lane) is dict and engine_lane.get("scope")=="PRIVATE_NATIVE_STOCK_CASE" and
                engine_lane.get("run_id")==integration.engine.key.run_id and engine_lane.get("profile")==PROFILE and
                engine_lane.get("epoch")==integration.engine.key.epoch and
                tuple(engine_lane.get(k) for k in ("rom_sha256","mask_sha256","worker_sha256","guard_sha256"))==PROFILE_PINS and
                hasattr(mailbox,"stage") and mailbox.run_id==engine_lane["run_id"],
                "NO_SAME_LIVE_EXACT_STOCK_PROVIDER")
        require(type(ordinary_read_order) is tuple and len(ordinary_read_order)==8 and
                ordinary_read_order[0]=="STATUS_MOTORDREHZAHL" and ordinary_read_order[4]==TPS_JOB,
                "WRONG_EXISTING_R3_NAMED_READ_ORDER")
        self.i=integration;self.g=integration.engine;self.token=authority;self.mb=mailbox
        self.read_order=ordinary_read_order
        self.clock=wall_clock;self._offer=None;self._expires=None
    def open_boundary(self,slot,native_apply_tick):
        require(self._offer is None,"PREVIOUS_OPERATOR_WINDOW_NOT_SETTLED")
        self.g.before_boundary(slot,native_apply_tick,self.token)
        action=self.i.current_model_action()
        if action is not None:
            self._offer=dict(action);self._expires=self.clock()+OPERATOR_WALL_LIMIT_S
        return action
    def user_model_input(self,body):
        require(self._offer is not None,"NO_CURRENT_HOST_OPERATOR_WINDOW")
        if self.clock()>=self._expires:
            self._offer=self._expires=None
            self.g.fence("BOUNDED_OPERATOR_WINDOW_EXPIRED")
            raise ValueError("BOUNDED_OPERATOR_WINDOW_EXPIRED")
        require(type(body) is dict and body==self._offer,"OTHER_HOST_OPERATOR_WINDOW")
        accepted=self.i.admit_action(body)
        self._offer=self._expires=None
        q=accepted["private_typed_model_tuple"]
        try:
            ack=self.mb.stage(q)
            require(type(ack) is dict and ack.get("run_id")==q["run_id"] and ack.get("seq")==q["seq"] and
                ack.get("target_tick")==q["target_tick"] and ack.get("native_applied") is False and ack.get("state")=="STAGED",
                "WRONG_PRIVATE_MODEL_ACK")
        except (ValueError,TypeError,KeyError) as e:
            self.g.fence("PRIVATE_HOST_MAILBOX_REFUSED_OR_WRONG_ACK")
            raise e
        return {"state":"STAGED_NOT_APPLIED","run_id":q["run_id"],"seq":q["seq"],"fresh_data":False}
    def verified_observation(self,source,applied,rpm=None,tps=None):
        """Called only from already joined R3 private native callback, not a request route."""
        require(self._offer is None and type(source) is dict and integer(source.get("slot")) and
          source.get("job")==self.read_order[source["slot"]%8] and not(rpm is not None and tps is not None),
          "NOT_THE_ORDINARY_R3_NATIVE_JOB")
        phase=self.i.accept_joined_input(source,applied)
        if phase=="HOLD":return self.g.value()
        if rpm is not None:
            self._frame(source,rpm,"STATUS_MOTORDREHZAHL")
            self.g.rpm(rpm,self.token)
        elif tps is not None:
            self._frame(source,tps,TPS_JOB)
            self.g.tps_observation(tps,self.token)
        return self.g.value()
    def _frame(self,n,r,job):
        require(n["run_id"]==r.get("run_id") and n["epoch"]==r.get("epoch") and n["slot"]==r.get("slot") and
          n["job"]==r.get("job")==job and n["raw"]==r.get("raw") and n["response_tick"]==r.get("response_tick"),
          "NOT_THE_SAME_PRIMARY_NATIVE_RESPONSE")
    def verified_close(self,terminal):
        self.g.close(terminal,self.token)
        return self.g.value()
