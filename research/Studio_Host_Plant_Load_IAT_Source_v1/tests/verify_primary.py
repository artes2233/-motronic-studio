#!/usr/bin/env python3
"""Read-only, independent math rejoin of one already captured host-model session."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
from engine_physics import M50B25Physics

SCOPE = "HOST_PLANT_MODEL_ONLY"
STEP = 2_000_000
sha = lambda b: hashlib.sha256(b).hexdigest()

def integrate(m, brake, air):
    m.set_controls(tps_pct=0, load_pct=brake, ignition_on=True, starter_on=False, ambient_c=air)
    for _ in range(25):
        m.step(.01)
    r = m.to_vm_raw()
    s = m.s
    return {"engine_rpm_model":round(s.rpm,3), "intake_air_model_c":s.ambient_c,
            "intake_mux0_raw10":r["mux0_iat"], "coolant_model_c":round(s.ect_c,3),
            "coolant_mux1_raw10":r["mux1_raw"], "throttle_adc2_raw10":r["adc2_tps"],
            "running_model":s.running}

def verify(root):
    path = root / "HTTP_Primary.jsonl"
    logs = [json.loads(x) for x in path.read_text(encoding="utf8").splitlines()]
    run = json.loads((root/"Fresh_Host_Model_UI_Proof.json").read_text(encoding="utf8"))
    pins = json.loads((APP/"SOURCE_PROVENANCE.json").read_text())
    for name, digest in pins["derived_files"].items():
        assert sha((APP/name).read_bytes()) == digest
    assert run["evidence_scope"] == SCOPE and run["native_started"] is False
    runid = run["run_id"]
    accepted = [x for x in logs if x["path"]=="/app/plant/model-input" and x["status"]==200]
    assert [(x["body"]["field"],x["body"]["value"]) for x in accepted] == [("load_pct",25),("air_c",-10)]
    transitions = {x["body"]["apply_model_tick"]//STEP:x["body"] for x in accepted}
    denied = [x["body"]["error"] for x in logs if x["purpose"]=="negative"]
    assert denied == ["NO_CURRENT_MODEL_WINDOW","MODEL_INPUT_RANGE_OR_FIELD","MODEL_INPUT_RANGE_OR_FIELD"]
    assert sum(x["path"]=="/app/plant/start" for x in logs)==1
    assert sum(x["path"]=="/app/plant/close" for x in logs)==1

    by_slot = {}
    for x in logs:
        if not (x["path"]=="/app/plant/status" and x["status"]==200 and x["body"]["fresh"]):
            continue
        row = x["body"]["sample"]
        assert row["run_id"]==runid and row["source"]==SCOPE and row["native_ecu"] is False
        i = row["slot"]
        assert row["model_input_tick"]==i*STEP and row["model_sample_tick"]==(i+1)*STEP
        assert by_slot.setdefault(i,row)==row, "a model sample changed retroactively"

    assert len(by_slot)==run["model_records"] and len(by_slot)>=20
    b,a,rev = 0,20,0
    model = M50B25Physics(20)
    model.s.rpm, model.s.ect_c = 850,88
    last_trans = None
    ctr = None
    for i in range(max(by_slot)+1):
        if i in transitions:
            event = transitions[i]
            assert event["applied"] is False and event["status"]=="QUEUED"
            if event["field"]=="load_pct":
                assert ctr is None
                ctr=integrate(copy.deepcopy(model),b,a)["engine_rpm_model"]
                b=event["value"]
            else:
                a=event["value"]
            rev += 1
            last_trans = event
        expected = integrate(model,b,a)
        if i not in by_slot:
            continue
        row = by_slot[i]
        assert row["readings"]==expected, (i,row["readings"],expected)
        assert row["readings"]["running_model"] is True
        assert row["controls"]=={"load_pct":b,"air_c":a,"throttle_pct":0,"starter_on":False,"ignition_on":True}
        assert row["input_rev"]==rev
        expected_ctrl = None if last_trans is None else {
            k:last_trans[k] for k in ("run_id","sequence","field","value","apply_model_tick","accepted_monotonic_ns")}
        if expected_ctrl is None:
            assert row["last_apply"] is None
        else:
            actual = row["last_apply"]
            assert all(actual[k]==v for k,v in expected_ctrl.items())
            assert last_trans["accepted_monotonic_ns"] < actual["applied_monotonic_ns"] < row["observed_monotonic_ns"]

    for x in run["checkpoints"]:
        proof, dom = x["snapshot"], x["dom"]
        if x["name"]=="end":
            assert proof["run_id"]==runid and proof["phase"]=="CLOSED" and proof["sample"] is None and not proof["fresh"]
            assert all(y=="—" for n,y in dom.items() if n.startswith("reading-"))
        else:
            assert by_slot[proof["slot"]]==proof
            assert int(dom["reading-tick"])==proof["model_sample_tick"]
            assert dom["plant-run"]==runid and "Модель двигателя работает" in dom["plant-state"]
            assert dom["reading-load"]==str(proof["controls"]["load_pct"])+" %"
            assert dom["reading-air"]==str(proof["readings"]["intake_air_model_c"])+" °C · MUX0 RAW "+str(proof["readings"]["intake_mux0_raw10"])

    p=run["load_first"]["readings"]["engine_rpm_model"]
    assert p < ctr-15
    frames = [run[k] for k in ("before","load_first","air_first","last")]
    return {"schema":"m31.fresh.host-plant.math-rejoin.v1", "status":"PASS", "source":SCOPE,"run_id":runid,
            "linked_model_samples":len(by_slot), "exact_raw_and_rpm_matches":len(by_slot),
            "typed_changes":list(transitions.values()),"trace_sha256":sha(path.read_bytes()),
            "dom_checkpoints":len(run["checkpoints"]), "http_requests":len(logs),
            "negative_results":denied, "precomputation_counterexample": {
                "kind":"PURE_MATH_ZERO_BRAKE_COUNTERFACTUAL_FROM_SAME_PRESTEP_STATE_NOT_ANOTHER_APP_RUN",
                "model_tick":run["load_first"]["model_sample_tick"],"without_change_model_rpm":ctr,
                "observed_changed_model_rpm":p,"delta_model_rpm":round(p-ctr,3)},
            "measurements":frames,"physical_or_native":False,"ordinary_browser":"NOT_RUN"}

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("evidence",type=Path)
    print(json.dumps(verify(ap.parse_args().evidence),ensure_ascii=False,sort_keys=True,indent=2))
