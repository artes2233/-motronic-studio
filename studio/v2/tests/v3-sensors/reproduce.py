#!/usr/bin/env python3
"""One 30-frame, model-only witness; supply authorized local V3 source and DME31 metadata."""
import argparse
import hashlib
import importlib
import json
import struct
import sys
from pathlib import Path

BUILTIN_DME31_JSON_SHA = "fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def temp_report(v3dir, profile):
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(v3dir.resolve()))
    ntc = importlib.import_module("ntc_lookup")
    payload = profile.read_bytes()
    if sha(payload) != BUILTIN_DME31_JSON_SHA:
        raise ValueError("Only the recorded normal DME31 metadata revision qualifies")
    table = tuple(json.loads(payload)["ntc"])
    assert len(table) == 1024 and table == ntc.T_NTC_1024
    assert all(x >= y for x, y in zip(table, table[1:]))
    def host_code(degrees):
        # C# ApproxM50: first round °C to even, then find nearest, first tie.
        return min(range(1024), key=lambda k: abs(table[k] - round(degrees)))
    rows = []
    for c in (-20, 0, 20, 50, 82, 100, 101, 110, 20.5, 82.5):
        a, b = ntc.c_to_adc10(c), host_code(c)
        if isinstance(c, int):
            assert a == b
        rows.append(dict(degreesC=c, codeV3=a, decodedV3C=table[a], codeHostFunction=b, decodedHostC=table[b],
            admittedCoolant=isinstance(c, int) and 0 <= c <= 100,
            admittedIntake=isinstance(c, int) and 0 <= c <= 50))
    assert [(r["codeV3"],r["codeHostFunction"]) for r in rows[-2:]] == [(720,728),(236,240)]
    return dict(profileSha=sha(payload),signedInt16LeTableSha=sha(struct.pack("<1024h", *table)),matching=len(table),
        rises=0,falls=sum(x>y for x,y in zip(table,table[1:])),samples=rows)

def private_v3_witness(v3dir):
    v3 = importlib.import_module("m50b25_plant_v3")
    p = v3.M50B25PlantV3(ambient_c=20);p.ect_c=82;p.exhaust_c=410
    readings = []
    for k in range(30):
        # Explicit injection/shaft fixture, not an attempt to run a motor.
        p.rpm=850;p.p_map_kpa=45
        ctrl=v3.PlantControls(tps_pct=1 if k<12 else 0, ambient_c=20, ect_override_c=82)
        cmd=v3.ActuatorCommand(fuel_gs_injected=.45 if k<12 else .85, spark_deg=16, iacv_duty=.30)
        before=len(p._lambda_pipe)
        result=p.step(.04,ctrl,cmd)
        readings.append(dict(t=round(result.time_s,6),delayS=round(result.o2_delay_s,6),
            cylinderLambda=round(result.lambda_cyl,6),exhaustLambda=round(result.lambda_exhaust,6),
            narrowbandV=round(result.o2_v,6),arrivals=before+1-len(p._lambda_pipe)))
    bias, last, step, actual = (readings[k] for k in (0,11,12,27))
    assert bias["arrivals"] == 0 and bias["exhaustLambda"] == bias["cylinderLambda"]
    assert last["arrivals"] == 1 and last["exhaustLambda"] != last["cylinderLambda"]
    assert step["arrivals"] == 0 and step["exhaustLambda"] == step["cylinderLambda"]
    assert step["narrowbandV"] - last["narrowbandV"] > .4
    assert actual["arrivals"] == 1 and actual["exhaustLambda"] == step["cylinderLambda"]
    return dict(v3SourceSha=sha((v3dir/"m50b25_plant_v3.py").read_bytes()),
        source="PRIVATE_V3_SOFTWARE_FIXTURE_ONLY",initial=bias,lastArrived=last,premature=step,matureArrival=actual)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--v3-dir", type=Path, required=True)
    p.add_argument("--dme31-profile", type=Path, required=True)
    a = p.parse_args()
    print(json.dumps(dict(ntc=temp_report(a.v3_dir,a.dme31_profile), legacyLambda=private_v3_witness(a.v3_dir)),indent=2))
if __name__=="__main__":
    main()
