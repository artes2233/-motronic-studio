"""Run-bound app-side integration only. Deliberately no native launcher or generic dispatcher."""
from dataclasses import dataclass
from combined_engine_gate import PROFILE, PEDAL, EngineGate
from starter_evidence_gate import Key, ROM, MASK, WORKER, GUARD, integer, require

ROOT="/m31-engine/"
START="/m31-engine/start"
INPUT="/m31-engine/model-input"
STATUS="/m31-engine/status"
EXACT_START={"profile":PROFILE}
R3_NATIVE_SCOPE="QUALIFIED_STOCK_B25_R3_NATIVE"
PROFILE_PINS=(ROM,MASK,WORKER,GUARD)

@dataclass
class Integration:
    """Internal candidate assembly with no implicit or external start permission."""
    engine:EngineGate
    token:object
    def __post_init__(self):
        require(isinstance(self.engine,EngineGate) and self.token is self.engine._token,"UNQUALIFIED_ENGINE_INTEGRATION")
    def current_model_action(self):
        g=self.engine
        if g.state=="PEDAL_OPERATOR_WINDOW":
            return g.value()["pedal_offer"]
        s=g.starter
        if g.state=="STARTER_SEQUENCE" and s.state in ("READY_STOPPED","READY_RELEASE"):
            on=s.state=="READY_STOPPED"
            from starter_evidence_gate import scheduled
            return {"profile":PROFILE,"run_id":g.key.run_id,"epoch":1,"kind":"MODEL_STARTER_ONLY","seq":1 if on else 2,
                    "target_tick":scheduled(1 if on else 9),"starter":on}
        return None
    def admit_action(self,body):
        expected=self.current_model_action()
        require(expected is not None and type(body) is dict and set(body)==set(expected) and
            all(type(body[k]) is type(expected[k]) and body[k]==expected[k] for k in expected),
            "UNKNOWN_OR_STALE_TYPED_ENGINE_ACTION")
        if body["kind"]=="MODEL_STARTER_ONLY":
            inner={k:body[k] for k in ("run_id","epoch","seq","target_tick","starter")}
            result=self.engine.starter_action(inner)
            t={"pedal_permille":0,"brake_permille":0,"ambient_deci_c":200,"starter":body["starter"]}
        else:
            result=self.engine.pedal_action(body)
            t={"pedal_permille":PEDAL,"brake_permille":0,"ambient_deci_c":200,"starter":False}
        require(result["native_applied"] is False,"STAGING_IS_NOT_NATIVE")
        return {"private_typed_model_tuple":{"run_id":body["run_id"],"seq":body["seq"],"target_tick":body["target_tick"],"controls":t},
                 "status":"STAGED_NOT_APPLIED","native_applied":False}
    def accept_joined_input(self,source,applied):
        g=self.engine
        require(type(source) is dict and source.get("run_id")==g.key.run_id and source.get("epoch")==g.key.epoch and
            source.get("state")=="NATIVE_SAMPLE" and
            (source.get("rom_sha256"),source.get("mask_sha256"),source.get("worker_sha256"))==PROFILE_PINS[:3] and
            source["slot"]==applied["slot"] and source["input_seq"]==applied["seq"] and
            source["actual_native_tick"]==applied["native_applied_tick"] and
            source["model_rpm_milli"]==applied["model_rpm_milli"] and
            source.get("phase_input_enabled") is True and source.get("reference_phase_clock_fixture") is False,
            "NEEDS_MATCHING_PRIMARY_MODEL_APPLIED_JOIN")
        return g.join_input(applied,source["raw_virtual_analog_inputs"]["ADC2"],self.token)

def preflight_route(route,body):
    """Exact routing contract. No endpoint in this preflight can spawn a guest."""
    if route==START and type(body) is dict and body==EXACT_START:
        return {"status":"BLOCKED_PENDING_SEPARATE_RUNTIME_REGISTRATION","guest_started":False,"run_id":None}
    return {"status":"UNSUPPORTED_ENGINE_PROFILE_ROUTE_OR_ACTION","guest_started":False,"run_id":None}
