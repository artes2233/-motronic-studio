#!/usr/bin/env python3
"""R3 -> P01 plant packaging regression at 70f2305, Python 3.10+, stdlib only.

Run: python3 -I -B test_p01_r3_model_migration.py /path/to/exact/checkout
Never mutates the checkout. No guest, socket, serial, replay, or firmware needed.
"""
import argparse
import ast
from dataclasses import asdict
from hashlib import sha256
import inspect
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

P01 = "studio/p01_session"
R3 = "studio/r3/tools/engine_physics.py"
VENDORED = P01 + "/model/engine_physics.py"
LEGACY = "research/Virtual_ECU_405_Workbench/engine_physics.py"
IMPORTED = "imports/workbench/engine_physics.py"
SHA = {
    R3: "4e99909f7adb90b305fbcc6de963439c8bc7df7b49d828e93d1b7d7c24299532",
    VENDORED: "4e99909f7adb90b305fbcc6de963439c8bc7df7b49d828e93d1b7d7c24299532",
    IMPORTED: "0fe18201d46ed5f0823850ada8d2d0ff4dbe9608407a0158cbc6b29859eff53c",
    LEGACY: "f22f53d2268e86fa23df4dc15ed8d9897639d6480b9309794867c23f967ee298",
}
P01_FILES = (
    "controller.py", "cpu_adapter.py", "p02_adapter.py",
    "model/plant_core.py", "model/run_plant.py", "model/normal_dme31.json",
)
INPUTS = (
    ("BASE", None, None, 0, 20),
    ("LOAD_B", "load_pct", 25, 25, 20),
    ("LOAD_A", "load_pct", 0, 0, 20),
    ("AIR_B", "air_c", -10, 0, -10),
    ("AIR_A", "air_c", 20, 0, 20),
)


def require(ok, why):
    if not ok:
        raise AssertionError(why)


def model_profile(p01):
    """Drive the real P02 worker one tick at a time through the P01 API controller."""
    sys.path.insert(0, str(p01))
    from controller import Studio
    from engine_physics import temp_to_mux_raw
    from run_plant import STEP_TICKS, SCOPE

    studio = Studio()
    status, blocked = studio.handle("open", {"profile": "native"})
    require((status, blocked["status"], blocked["sample"], blocked["native_started"]) ==
            (409, "BLOCKED_NATIVE_PROFILE", None, False), "native not fenced")
    # Only replace scheduling. Data, computations, API gates and receipts are original.
    with patch("run_plant.threading.Thread.start", autospec=True) as starts:
        status, opened = studio.handle("open", {"profile": "model"})
        require(status == 201 and starts.call_count == 1, "model did not open")
    run, rev, trace = opened["run_id"], 0, []
    try:
        for label, field, value, load, air in INPUTS:
            q = None
            if field is not None:
                status, queued = studio.handle("input", {
                    "run_id": run, "revision": rev, "field": field, "value": value,
                })
                q = queued["queue"]
                rev += 1
                require(status == 202 and q["applied"] is False and q["sequence"] == rev,
                        "input was not staged first")
                state = studio.device.learner.engine.s
                require(getattr(state, "load_pct" if field == "load_pct" else "ambient_c") != value,
                        "input applied at preparation")
            require(studio.device.step(), "did not reach next applied slot")
            state = studio.device.learner.engine.s
            require((state.load_pct, state.ambient_c, state.tps_pct, state.starter_on) ==
                    (load, air, 0, False), "model took wrong inputs")
            cursor = {"run_id": run, "revision": rev}
            receipt = None
            if field:
                status, applied = studio.handle("applied", cursor)
                receipt = applied["receipt"]
                require(status == 200 and applied["status"] == "APPLIED" and not applied["fresh"],
                        "application receipt carried a reading")
                require((receipt["run_id"], receipt["field"], receipt["value"], receipt["sequence"],
                         receipt["apply_model_tick"]) ==
                        (run, field, value, rev, q["apply_model_tick"]), "wrong receipt")
            status, ready = studio.handle("next", cursor)
            r = ready["sample"]
            require(status == 200 and ready["status"] == "FRESH_MODEL" and r is not None,
                    "missing modeled observation")
            require((r["run_id"], r["input_rev"], r["source"], r["native_ecu"], r["last_apply"]) ==
                    (run, rev, SCOPE, False, receipt), "wrong sample provenance")
            if receipt:
                require(r["model_input_tick"] == receipt["apply_model_tick"], "not applied in slot")
            require(r["model_sample_tick"] == r["model_input_tick"] + STEP_TICKS,
                    "wrong model window")
            v = r["readings"]
            require(v["intake_air_model_c"] == air and
                    v["intake_mux0_raw10"] == temp_to_mux_raw(state.ambient_c), "wrong intake channel")
            require(v["coolant_model_c"] == round(state.ect_c, 3) and
                    v["coolant_mux1_raw10"] == temp_to_mux_raw(state.ect_c), "wrong coolant channel")
            require(v["intake_mux0_raw10"] != v["coolant_mux1_raw10"], "temperature alias")
            trace.append(dict(phase=label, revision=rev, applied_tick=r["model_input_tick"],
                              model_load_pct=state.load_pct, model_air_c=state.ambient_c,
                              snapshot=v, full_model_state=asdict(state),
                              adc_and_mux=studio.device.learner.engine.to_vm_raw()))
            # Consume the first exposed observation only. Then age the modeled plant,
            # not the host clock; the same controls must hold across every step.
            for _ in range(3):
                require(studio.device.step(), "hold did not step")
                state = studio.device.learner.engine.s
                require((state.load_pct, state.ambient_c, state.tps_pct, state.starter_on) ==
                        (load, air, 0, False), "knobs did not hold")
        a, b, returned, cold, recovered = trace
        mux = lambda row: row["snapshot"]["intake_mux0_raw10"]
        require(mux(a) == mux(b) == mux(returned) == mux(recovered) != mux(cold),
                "intake raw changed during load or did not return")
    finally:
        status, closed = studio.handle("close", {"run_id": run})
        require(status == 200 and closed["sample"] is None and closed["fresh"] is False,
                "close retained a sample")
    return trace


def independent_physics(directory):
    """Compare API/behavior without legacy workbench scripts or transport."""
    sys.path.insert(0, str(directory))
    from engine_physics import M50B25Physics
    m = M50B25Physics(20.0)
    m.s.rpm, m.s.ect_c = 850.0, 88.0
    trace = []
    for _, _, _, load, air in INPUTS:
        m.set_controls(tps_pct=0, load_pct=load, ambient_c=air,
                       ignition_on=True, starter_on=False)
        for _ in range(25):
            m.step(.01)
        trace.append([asdict(m.s), m.to_vm_raw()])
    signature = inspect.signature(m.step)
    supported = "modeled_spark_override" in signature.parameters
    if supported:
        require(m.step(.01, modeled_spark_override=24.0).spark_deg == 24.0, "override ignored")
        try:
            m.step(.01, modeled_spark_override=46.0)
        except ValueError:
            pass
        else:
            raise AssertionError("override violated model range")
    return {"has_modeled_spark_override": supported, "trace_without_override": trace}


def child(which, path):
    args = [sys.executable, "-I", "-B", str(Path(__file__).resolve()), which, str(path)]
    return json.loads(subprocess.check_output(args, text=True))


def compare(checkout):
    sources = {k: (checkout / k).read_bytes() for k in SHA}
    for k, v in sources.items():
        require(sha256(v).hexdigest() == SHA[k], "unexpected engine source " + k)
        print(SHA[k], len(v), k)
    require(sources[R3] == sources[VENDORED], "R3/P01 source drift")
    require(sources[R3] == sources[IMPORTED] + b"\n", "import is not the final-LF-only variant")
    require(ast.dump(ast.parse(sources[R3])) == ast.dump(ast.parse(sources[IMPORTED])),
            "R3/import executable syntax differs")
    with tempfile.TemporaryDirectory(prefix="p01-r3-migration-", dir="/tmp") as tmp:
        root = Path(tmp)
        runs = {}
        for case, source in (("P01", VENDORED), ("R3_PACKAGED", R3)):
            path = root / case
            optional = ("native_join.py",) if (checkout / P01 / "native_join.py").is_file() else ()
            for rel in P01_FILES + optional:
                dst = path / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(checkout / P01 / rel, dst)
            (path / "model/engine_physics.py").write_bytes(sources[source])
            runs[case] = child("--model-entry", path)
        require(runs["P01"] == runs["R3_PACKAGED"], "P01 behavior changed during repackaging")
        for row in runs["P01"]:
            v = row["snapshot"]
            print("{phase} rev={revision} applied_tick={applied_tick} "
                  "load={model_load_pct}% IAT={model_air_c}C".format(**row),
                  "model RPM=%s ECT=%sC MUX0=%s MUX1=%s" %
                  (v["engine_rpm_model"], v["coolant_model_c"],
                   v["intake_mux0_raw10"], v["coolant_mux1_raw10"]))
        print("P01/R3: equal complete state, raw signals and API delivery in 5 windows")
        legacy = {}
        for i, source in enumerate((R3, IMPORTED, LEGACY)):
            path = root / str(i)
            path.mkdir()
            (path / "engine_physics.py").write_bytes(sources[source])
            shutil.copyfile(checkout / P01 / "model/normal_dme31.json", path / "normal_dme31.json")
            legacy[source] = child("--physics-entry", path)
        require(legacy[R3] == legacy[IMPORTED], "import behavior differs")
        require(not legacy[LEGACY]["has_modeled_spark_override"], "legacy API assumption changed")
        require(legacy[LEGACY]["trace_without_override"] == legacy[R3]["trace_without_override"],
                "legacy default trace changed for tested windows")
        print("Legacy default trace equal in 5 windows with common pinned NTC; legacy API lacks override.")
    print("PASS | HOST_PLANT_MODEL_ONLY | NOT_RUN_NATIVE_ECU | NOT_PHYSICAL_CALIBRATION")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] in ("--model-entry", "--physics-entry"):
        f = model_profile if sys.argv[1] == "--model-entry" else independent_physics
        print(json.dumps(f(Path(sys.argv[2]).resolve()), allow_nan=False))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("checkout", type=Path)
        compare(parser.parse_args().checkout.resolve())
