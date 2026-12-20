#!/usr/bin/env python3
"""Read-only acceptance checks on derived, actual captures, no VM restart."""
import argparse
import csv
import gzip
import io
import json
import sys
import tempfile
from pathlib import Path
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parent/"backend"))
import fresh_bridge as b

def csv_native(files,name):
    return list(csv.DictReader(io.StringIO(files["observed/"+name+".csv"].decode()),delimiter=";"))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("evidence",type=Path)
    a=p.parse_args()
    tx=a.evidence/"treatment"
    tc=a.evidence/"control_reference"
    receipt=b.parse((tx/"launcher_receipt.json").read_bytes())
    ctrl_receipt=b.parse((tc/"launcher_receipt.json").read_bytes())
    bp=tx/"capture.zip"
    original=b.verify_bundle(bp,receipt)
    assert original["fresh_run"] is False
    d,m=b.read_bundle(bp,receipt)
    c,cm=b.read_bundle(tc/"capture.zip",ctrl_receipt)
    actual_ctrl=b.parse((tx/"control_response.json").read_bytes())["manifest"]
    assert cm["run_id"]!=actual_ctrl["run_id"] and cm["terminal"]==actual_ctrl["terminal"]
    assert all(cm["files"][k]==actual_ctrl["files"][k] for k in c if k.startswith("observed/"))
    tests=0
    def ok(x):
        nonlocal tests
        print("PASS",x)
        tests+=1
    ok("UI-issued treatment export checked against independent launcher's digest; input/observer/trace totals")
    ok("same stimulus control reference (separate run ID) matched all native bytes against UI control response")
    cfg=b.parse(d["scenario.json"])
    step=cfg["steps"][0]["cycle"]
    for n,counts in [("adc_lifecycle",2094),("adc_result_reads",8328),("adc_ram_access",416),("trace",170)]:
        a,c1=csv_native(c,n),csv_native(d,n)
        clock="cycles" if n=="trace" else "cycle"
        x=[r for r in a if int(r[clock])<step];y=[r for r in c1 if int(r[clock])<step]
        assert len(x)==counts and x==y and a!=c1
    ok("four input/observer/passive streams exact pre-change; post-change distinct")
    audit=m["native_observations"]["adc0_step_receipts"]
    assert [(r["target_tick"],r["apply_tick"],r["sample_tick"],r["raw10"]) for r in audit]==[(0,0,47432,400),(2711359,2711360,2711442,681),(6381125,6381126,6383442,400)]
    seq=10840;selected=json.loads((tx/"selected_event.jsonl").read_text())
    draw=json.loads((tx/"graph_points.json").read_text())
    assert any(p["seq"]==seq and p["plot_raw"]==681 and p["cycles"]==2711442 for p in draw)
    with gzip.GzipFile(fileobj=io.BytesIO(d["native_full_export.jsonl.gz"])) as g:
        for i,line in enumerate(g,1):
            if i==seq:
                assert json.loads(line)==selected and (tx/"selected_event.jsonl").read_bytes()==line
                break
        else:raise AssertionError("no selected seq")
    ok("graph point -> exact native event -> identical JSONL source line and ADC0 witness")
    with tempfile.TemporaryDirectory(prefix="fresh-archive-negative-") as tmp:
        p=Path(tmp)
        def attempt(name,mutated,m2,want1=None,rebind=False):
            m2=dict(m2);m2["files"]=b.descriptor(mutated)
            out=p/(name+".zip")
            mb=b.canonical(m2);b.zip_out(out,mutated,mb)
            e=(b.receipt({k:receipt[k] for k in b.TOKEN_KEYS},mb,out.read_bytes()) if rebind else receipt)
            try:b.verify_bundle(out,e)
            except ValueError as why:
                if want1:assert want1 in str(why),str(why)
                ok(name+": "+str(why))
            else:raise AssertionError("accepted "+name)
        # Change normalized payload AND its mirrored raw.value, and recompute advertised file hashes.
        changed_a=dict(d)
        gl=gzip.decompress(changed_a["native_full_export.jsonl.gz"]).splitlines(keepends=True)
        item=json.loads(gl[seq-1]);item["value_raw"]^=1;item["raw"]["value"]=str(item["value_raw"]);gl[seq-1]=b.canonical(item)
        changed_a["native_full_export.jsonl.gz"]=gzip.compress(b"".join(gl),mtime=0)
        sm=b.parse(d["native_full_summary.json"])
        sm.update(jsonl_sha256=b.sha(b"".join(gl)),gzip_sha256=b.sha(changed_a["native_full_export.jsonl.gz"]))
        changed_a["native_full_summary.json"]=b.canonical(sm)
        attempt("corrupt_raw_rehashed_keeps_genuine_receipt",changed_a,m,"TRUSTED_EXPORT_SHA_MISMATCH")
        attempt("corrupt_raw_rehashed_rebound_receiver_simulation",changed_a,m,"JOURNAL_SUMMARY_MISMATCH",True)
        bad=dict(d);bad["observed/summary.txt"]=bad["observed/summary.txt"].replace(b"events=4891/4891",b"events=41133/41133")
        attempt("observer_count_substituted_for_input",bad,m,"DEC_RANGE",True)
        bad=dict(d);bad["observed/summary.txt"]=bad["observed/summary.txt"].replace(b"events=4891/4891",b"events=4890/4891")
        attempt("false_tape_consumption",bad,m,"INPUT_TAPE_COUNTER",True)
        bad=dict(d);bad["observed/summary.txt"]=bad["observed/summary.txt"].replace(b"model_cycles=10123472",b"model_cycles=10123459")
        attempt("requested_horizon_substituted_for_terminal",bad,m,None,True)
        bad=dict(d);name="observed/adc_result_reads.csv"
        ll=bad[name].splitlines(keepends=True);bad[name]=b"".join(ll[:4]+ll[5:])
        attempt("native_seq_removed",bad,m,"NATIVE_SEQUENCE_COVERAGE",True)
        try:b.verify_bundle(bp,ctrl_receipt)
        except ValueError as exc:
            assert "TRUSTED_EXPORT_SHA" in str(exc)
            ok("foreign run receipt rejected")
        else:raise AssertionError("foreign receipt accepted")
    print("PASS groups",tests)

if __name__=="__main__":main()

