"""CLI tests: all recordings below are invented fixtures, not engine evidence."""
import copy, csv, hashlib, io, json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent
NS="m50-reference-intake/1"
CHANNELS={
    "rpm":("rpm","observed_speed"),
    "iat":("degC","intake_air_temperature"),
    "ect":("degC","coolant_temperature"),
    "load":("Nm","measured_load_torque"),
    "pedal":("pct","measured_pedal_position"),
}
def hash_(b):return hashlib.sha256(b).hexdigest()
def key(x):return hash_(json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode())
def put(p,x):p.write_text(json.dumps(x),encoding="utf-8")
def capture(i):
    c=dict(run=f"fixture-{i}",acquisition=f"source-{i}",split=("calibration","holdout")[i],
           engine="M50B25", engine_id="synthetic-only",origin="physical_stock_reference",firmware_sha256="8"*64,
           instrument="test fixture only",mode="warm_idle_load_step",clock=f"time-{i}",
           timebase="monotonic_elapsed_s",csv=f"{i}.csv",channels={},
           events=dict(step_s=1,release_s=2,definition="observed_load_edges"))
    rows=[["clock","t_s","channel","value","start_s","end_s"]]
    for k,(unit,quantity) in CHANNELS.items():
        c["channels"][k]=dict(source_channel=k,clock=c["clock"],unit=unit,source_unit=unit,
                              conversion="identity",quantity=quantity,nominal_hz=4)
    for j in range(13):
        v={"rpm":800+i*10+{4:-20,5:-65-i*5,6:-30,7:-20,8:-12}.get(j,0),
           "iat":23, "ect":86, "load":18 if 4<=j<8 else 4,"pedal":0}
        for k in CHANNELS:rows.append([c["clock"],str(j/4),k,str(v[k]),"",""])
    if i==0:
        for k,time,val,a,b,e in (("injector_pulse","1.25","3333","1.246667","1.25",["injector_open","injector_close"]),
                                 ("coil_dwell","1.4","2000","1.398","1.4",["dwell_start","dwell_end"])):
            c["channels"][k]=dict(source_channel=k,clock=c["clock"],unit="ms",source_unit="us",
                                  conversion="us_to_ms_exact",quantity="measured_edge_pair",edges=e)
            rows.append([c["clock"],time,k,val,a,b])
    return c,rows

class AssessmentCLI(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);d=Path(tmp.name)
        self.b=d/"bundle";self.b.mkdir();self.path=self.b/"manifest.json";self.index=d/"index.json"
        self.cs,self.rows=map(list,zip(capture(0),capture(1)))
        self.study=dict(id="fixture-scope",rpm_metrics=dict(period=.25,jitter=.03,baseline=.75,load=1,
               recovery=1,band=5,onset=40,settle=.5),window_guards=dict(min_load_step_Nm=10,
               rest_load_band_Nm=.5,pedal_spread_pct=1,iat_spread_degC=1,ect_spread_degC=1))
        self.save(update_index=True)
    def save(self,update_index=True):
        for i,r in enumerate(self.rows):
            with (self.b/f"{i}.csv").open("w",newline="",encoding="utf-8") as f:csv.writer(f).writerows(r)
        put(self.path,dict(schema=NS,assessment=self.study,captures=self.cs))
        if update_index:
            put(self.index,dict(schema="m50-independent-index/1",
                assessment=dict(study_id=self.study["id"],sha256=key(self.study)),
                receipts=[dict(acquisition=c["acquisition"],run=c["run"],split=c["split"],
                 source_record=f"fixture-input-{i}",original_sha256=hash_((self.b/c["csv"]).read_bytes()),
                 descriptor_sha256=key({k:v for k,v in c.items() if k!="csv"}))
                 for i,c in enumerate(self.cs)]))
    def runcli(self, fmt="json"):
        return subprocess.run([sys.executable,str(HERE/"assess_reference.py"),str(self.path),
              "--trusted-index",str(self.index),"--format",fmt],text=True,capture_output=True)
    def result(self):
        r=self.runcli();self.assertEqual(r.returncode,0,r.stderr);return json.loads(r.stdout)
    def reject(self,reason,update_index=True):
        self.save(update_index);r=self.runcli("csv")
        self.assertEqual(r.returncode,2)
        self.assertEqual(r.stdout,"");self.assertEqual(json.loads(r.stderr)["reason"],reason)
    def setvals(self,i,k,t0,t1,value):
        for r in self.rows[i][1:]:
            if r[2]==k and t0<=float(r[1])<=t1:r[3]=str(value)
    def test_exact_upstream_and_both_roles(self):
        q=self.result();r0,r1=q["rows"];self.assertEqual(q["status"],"REFERENCE_METRICS_ONLY")
        self.assertEqual((r0["split"],r0["idle_rpm"],r0["drop_rpm"],r0["onset_s"],r0["return_s"]),
                         ("calibration",800,65,.25,.25))
        self.assertEqual((r1["split"],r1["idle_rpm"],r1["drop_rpm"]),("holdout",810,70))
        self.assertEqual(q["source_commit"],"70f23055d0b7d2329079bcda3956cd8ccc26c70f")
        self.assertFalse(q["physical_model_match_established"])
    def test_csv_and_json_tie_to_identical_inputs(self):
        q=self.result();r=self.runcli("csv");self.assertEqual(r.returncode,0,r.stderr)
        rows=list(csv.DictReader(io.StringIO(r.stdout)))
        self.assertEqual([x["assessment_sha256"] for x in rows],[q["assessment_sha256"]]*2)
        self.assertEqual([x["original_sha256"] for x in rows],[x["original_sha256"] for x in q["rows"]])
        self.assertEqual([float(x["drop_rpm"]) for x in rows],[x["drop_rpm"] for x in q["rows"]])
        self.assertEqual(self.result(),q)
    def test_missing_holdout(self):
        self.cs.pop();self.reject("MANIFEST_SCHEMA")
    def test_holdout_identity_leak(self):
        self.cs[1]["acquisition"]=self.cs[0]["acquisition"];self.reject("SPLIT_LEAK_ACQUISITION")
    def test_payload_edit_after_receipt(self):
        self.setvals(1,"rpm",1.25,1.25,200);self.reject("RECEIPT_MISMATCH",False)
    def test_policy_tuned_after_receipt(self):
        self.study["rpm_metrics"]["onset"]=45;self.reject("ASSESSMENT_NOT_PREAGREED",False)
    def test_no_source_receipt_for_holdout(self):
        obj=json.loads(self.index.read_text());obj["receipts"].pop();put(self.index,obj)
        self.reject("INDEPENDENT_RECEIPT_MISSING_OR_AMBIGUOUS",False)
    def test_calculated_ti_is_rejected(self):
        self.cs[0]["channels"]["injector_pulse"]["quantity"]="calculated_Ti"
        self.reject("QUANTITY")
    def test_marker_has_to_be_an_actual_load_sample(self):
        self.cs[0]["events"]["step_s"]="0.99";self.reject("LOAD_EDGE_NOT_AT_OBSERVED_SAMPLE")
    def test_command_marker_is_not_observed_load(self):
        self.cs[0]["events"]["definition"]="command_time";self.reject("MISSING_OBSERVED_LOAD_EDGES")
    def test_unsupported_relative_load(self):
        self.cs[0]["channels"]["load"]["unit"]="pct";self.reject("UNIT")
    def test_missing_load_step(self):
        self.setvals(0,"load",1,1.75,4);self.reject("LOAD_STEP_UNCONFIRMED")
    def test_pedal_confounder(self):
        self.setvals(0,"pedal",1,1.75,4);self.reject("WINDOW_DRIFT_PEDAL")
    def test_ecu_temperature_drift(self):
        self.setvals(0,"ect",2,2.5,89);self.reject("WINDOW_DRIFT_ECT")
    def test_holdout_timing_rejected_by_upstream(self):
        for r in self.rows[1][1:]:
            if r[2]=="rpm" and r[1]=="1.25":r[1]="1.32"
        self.reject("INSUFFICIENT_TIMING_HOLDOUT")
    def test_freshness_at_window_boundary_for_aux(self):
        q=self.result();a,b=q["rows"]
        self.assertEqual((a["injector_interval_median_ms"],a["coil_interval_median_ms"]), (3.333,2))
        self.assertIsNone(b["injector_interval_median_ms"])
        self.rows[0][-2][1]="0.25"; self.rows[0][-2][4]="0.246667"; self.rows[0][-2][5]="0.25"
        self.save();self.assertEqual(self.result()["rows"][0]["injector_interval_status"],"NOT_OBSERVED_IN_WINDOW")
    def test_csv_formula_like_run_is_literal(self):
        self.cs[0]["run"]="=1+2"; self.save();r=self.runcli("csv")
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(list(csv.DictReader(io.StringIO(r.stdout)))[0]["run"],"'=1+2")

if __name__=="__main__":unittest.main(verbosity=2)
