"""Check intake and agreed windows, then run the pinned M50B25 RPM metrics."""
import argparse, csv, json, re, statistics, subprocess, sys
from pathlib import Path
import intake

SOURCE_COMMIT = "70f23055d0b7d2329079bcda3956cd8ccc26c70f"
SOURCE_BLOB = "39f8681acb1b092009e8f97f3c0f641114e4028b"
SOURCE_SHA256 = "1bbefbdb7c5ef7b76be416cdd4799b04084efb85b19df911a1f473a366260128"
SPEC = "period jitter baseline load recovery band onset settle".split()
GUARDS = "min_load_step_Nm rest_load_band_Nm pedal_spread_pct iat_spread_degC ect_spread_degC".split()
CHANNELS = ("rpm", "iat", "ect", "load", "pedal")
HERE = Path(__file__).resolve().parent
check, num = intake.check, intake.num

def digest(d):
    return intake.sha(json.dumps(d,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode())

def study_get(snapshot):
    m = snapshot["manifest"]; reg = snapshot["registry"]
    study=m.get("assessment")
    check(isinstance(study,dict) and set(study)=={"id","rpm_metrics","window_guards"}
          and isinstance(study.get("id"),str) and re.fullmatch(r"[A-Za-z0-9_.-]+",study["id"]),
          "ASSESSMENT_MISSING")
    fingerprint=digest(study)
    a=reg.get("assessment")
    check(isinstance(a,dict) and a.get("study_id")==study["id"] and a.get("sha256")==fingerprint,
          "ASSESSMENT_NOT_PREAGREED")
    spec,guards=study["rpm_metrics"],study["window_guards"]
    check(isinstance(spec,dict) and set(spec)==set(SPEC) and
          isinstance(guards,dict) and set(guards)==set(GUARDS), "ASSESSMENT_FIELDS")
    spec={k:num(v) for k,v in spec.items()}; guards={k:num(v) for k,v in guards.items()}
    check(all(v>0 for v in spec.values()) and spec["jitter"]<spec["period"]
          and spec["baseline"]>=3*spec["period"] and spec["load"]>=3*spec["period"]
          and spec["recovery"]>=spec["settle"], "INVALID_SPEC")
    check(all(v>=0 for v in guards.values()) and
          guards["min_load_step_Nm"]>guards["rest_load_band_Nm"],"INVALID_GUARDS")
    return fingerprint,study["id"],spec,guards

def as_run(entry,observation,spec,guards):
    c,series,hz=observation
    check(c["mode"]=="warm_idle_load_step","MODE_NOT_WARM_IDLE_LOAD_STEP")
    check(set(CHANNELS)<=series.keys(),"MISSING_MEASURED_LOAD_OR_PEDAL")
    event=c.get("events")
    check(isinstance(event,dict) and set(event)=={"definition","step_s","release_s"}
          and event["definition"]=="observed_load_edges", "MISSING_OBSERVED_LOAD_EDGES")
    step,release=num(event["step_s"]),num(event["release_s"])
    check(step>=spec["baseline"] and release-step>=spec["load"],"INVALID_EVENT_WINDOW")
    times=(step-spec["baseline"],step,release,release+spec["recovery"])
    start,stop=times[0],times[-1]
    split={}
    for k in CHANNELS:
        x=[(t,v) for t,v in series[k] if start<=t<=stop]
        check(len(x)>=3,"WINDOW_TOO_SHORT_"+k.upper())
        check(x[0][0]-start <= 1/hz[k] and stop-x[-1][0] <= 1/hz[k],
              "WINDOW_COVERAGE_"+k.upper())
        check(all((b[0]-a[0])*hz[k] < num("1.5") for a,b in zip(x,x[1:])),
              "WINDOW_GAP_"+k.upper())
        windows=([v for t,v in x if t<step],[v for t,v in x if step<=t<release],
                 [v for t,v in x if t>=release])
        check(all(windows),"EMPTY_PHASE_"+k.upper())
        split[k]=windows
    load_a,load_b,load_c=split["load"]
    baseline=statistics.median(load_a)
    check(all(abs(v-baseline)<=guards["rest_load_band_Nm"] for v in load_a+load_c),
          "LOAD_BASELINE_OR_RECOVERY")
    check(all(v-baseline>=guards["min_load_step_Nm"] for v in load_b),"LOAD_STEP_UNCONFIRMED")
    observed=dict(series["load"])
    check(step in observed and observed[step]-baseline>=guards["min_load_step_Nm"] and
          release in observed and abs(observed[release]-baseline)<=guards["rest_load_band_Nm"],
          "LOAD_EDGE_NOT_AT_OBSERVED_SAMPLE")
    for k,bound in (("pedal","pedal_spread_pct"),("iat","iat_spread_degC"),("ect","ect_spread_degC")):
        vals=sum(split[k],[])
        check(max(vals)-min(vals)<=guards[bound], "WINDOW_DRIFT_"+k.upper())

    # Only physical RPM units cross the assess() boundary. Auxiliary channels
    # qualify the comparison; no calculation register appears as pulse length.
    samples=[dict(t=float(t),rpm=float(v)) for t,v in series["rpm"] if start<=t<=stop]
    r=dict(engine=c["engine"], firmware=c["firmware_sha256"],run=c["run"],
           capture=entry["original_sha256"],split=c["split"],receipt=entry["descriptor_sha256"],
           channel="RPM_ACTUAL_MEASURED",timebase=c["timebase"],units="rpm",
           step=float(step),release=float(release),samples=samples)
    aux={}
    for k in intake.EVENT:
        x=series.get(k)
        # End-of-pulse inclusion is insufficient: the whole interval must be in the comparison window.
        vals=[v for t,v in x if start<=t-v/1000 and t<=stop] if x else []
        aux[k]=dict(status="OBSERVED_ELECTRICAL_INTERVALS" if vals else "NOT_OBSERVED_IN_WINDOW",
                    n=len(vals),median_ms=float(statistics.median(vals)) if vals else None)
    return r,aux

def perform(manifest,index):
    snapshot={}
    accepted=intake.validate(manifest,index,snapshot)
    check(accepted["status"]=="READY_FOR_SOURCE_REVIEW","INTAKE_NOT_READY")
    fingerprint,study_id,spec,guards=study_get(snapshot)
    groups={}
    for e in accepted["captures"]:
        run,aux=as_run(e,snapshot["observations"][e["run"]],spec,guards)
        groups[e["split"]]=(e,run,aux)
    ordered=[groups["calibration"],groups["holdout"]]
    check(intake.sha((HERE/"pinned-assess.mjs").read_bytes())==SOURCE_SHA256,"UPSTREAM_SOURCE_MISMATCH")
    payload=dict(spec={k:float(v) for k,v in spec.items()},runs=[r for _,r,_ in ordered],
                 acceptedRuns=[e["run"] for e,_,_ in ordered])
    try:
        node=subprocess.run(["node",str(HERE/"run_pinned_assess.mjs")],text=True,capture_output=True,
                            input=json.dumps(payload,allow_nan=False),timeout=60)
    except FileNotFoundError:
        raise intake.Refusal("NODE_UNAVAILABLE") from None
    except subprocess.TimeoutExpired:
        raise intake.Refusal("METRIC_ENGINE_TIMEOUT") from None
    try: output=json.loads(node.stdout)
    except json.JSONDecodeError: raise intake.Refusal("METRIC_ENGINE_INVALID_OUTPUT") from None
    check(node.returncode==0,"UPSTREAM_"+str(output.get("error","FAILED")))
    metrics=output.get("result")
    check(isinstance(metrics,list) and len(metrics)==2,"METRIC_ENGINE_INCOMPLETE")
    rows=[]
    for (e,_,aux),metric in zip(ordered,metrics):
        check(metric["run"]==e["run"] and metric["split"]==e["split"],"METRIC_RUN_MISMATCH")
        check(metric["status"]=="METRICS_ONLY",metric["status"]+"_"+e["split"].upper())
        rows.append(dict(metric,original_sha256=e["original_sha256"],descriptor_sha256=e["descriptor_sha256"],
                         injector_interval_status=aux["injector_pulse"]["status"],
                         injector_interval_n=aux["injector_pulse"]["n"],
                         injector_interval_median_ms=aux["injector_pulse"]["median_ms"],
                         coil_interval_status=aux["coil_dwell"]["status"],
                         coil_interval_n=aux["coil_dwell"]["n"],
                         coil_interval_median_ms=aux["coil_dwell"]["median_ms"],
                         assessment_sha256=fingerprint,source_commit=SOURCE_COMMIT,
                         injector_coil_role="electrical_observations_only",physical_model_match_established=False))
    return dict(status="REFERENCE_METRICS_ONLY",study_id=study_id,assessment_sha256=fingerprint,
                source_commit=SOURCE_COMMIT,source_blob=SOURCE_BLOB,
                physical_model_match_established=False,rows=rows)

def safe_cell(v):
    # A run ID can come from a CSV manifest; do not turn it into a spreadsheet formula.
    return "'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest",type=Path);p.add_argument("--trusted-index",type=Path,required=True)
    p.add_argument("--format",choices=("json","csv"),default="json")
    a=p.parse_args()
    try:
        ans=perform(a.manifest,a.trusted_index)
    except (ValueError,OSError,TypeError,KeyError,ArithmeticError,csv.Error) as e:
        print(json.dumps(dict(status="REJECTED",reason=str(e)),ensure_ascii=False),file=sys.stderr)
        return 2
    if a.format=="json":print(json.dumps(ans,ensure_ascii=False,indent=2,allow_nan=False))
    else:
        rows=ans["rows"]; w=csv.DictWriter(sys.stdout,fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader(); w.writerows({k:safe_cell(v) for k,v in r.items()} for r in rows)
    return 0
if __name__=="__main__":sys.exit(main())
