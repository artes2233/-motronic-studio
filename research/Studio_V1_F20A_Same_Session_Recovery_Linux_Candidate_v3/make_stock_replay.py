"""Derive test-only stock responses from the previous exact RAW603 export, no VM."""
import argparse
import gzip
import io
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import fresh_bridge as F

CAPTURE="f77990238a916d6f3eae2bc22be5c5f8bf3c2a4279d90c07ac453602792734aa"
TERMINAL=41139


def make(zpath,receipt_path):
    expected=json.loads(receipt_path.read_bytes())
    if expected["export_sha256"]!=CAPTURE:
        raise ValueError("must use prior approved RAW603 export")
    verified=F.verify_bundle(zpath,expected)
    if verified["fresh_run"] is not False:
        raise ValueError("expected historical capture provenance")
    files,m=F.read_bundle(zpath,expected)
    cfg=json.loads(files["scenario.json"])
    t=m["terminal"]
    first=next(x["apply_tick"] for x in m["native_observations"]["adc0_step_receipts"] if x["target_tick"]>0)
    start,end=max(0,first-50_000),min(t["terminal_tick"],first+200_000)
    ids={k:expected[k] for k in F.TOKEN_KEYS}
    need=t["observer_events"]==TERMINAL and any(s=={"cycle":2711359,"adc_channel":0,"raw10":603} for s in cfg["steps"])
    if not need:
        raise ValueError("wrong prior stock capture")
    with TemporaryDirectory(prefix="m405-stock-replay-") as tmp:
        p=Path(tmp)/"native_full_export.jsonl.gz"
        p.write_bytes(files[p.name])
        windows=F.windows._window_trusted(p,json.loads(files["native_full_summary.json"]),start,end,
                  ["adc0_sample"],400,F.EXTRA_PINS)
    point,=(r for r in windows["series"]["adc0_sample"]["points"] if r["plot_raw"]==603 and r["seq"]==10840)
    with gzip.GzipFile(fileobj=io.BytesIO(files["native_full_export.jsonl.gz"])) as gz:
        for i,line in enumerate(gz,1):
            if i==point["seq"]:
                exact=line.decode().rstrip("\n")
                break
        else:
            raise ValueError("point absent")
    row=json.loads(exact)
    if row["seq"]!=10840 or row["value_raw"]!=603 or row["run_id"]!=ids["run_id"] or row.get("partner_seq"):
        raise ValueError("stale previous capture point")
    return {"scope":"TEST_FIXTURE_ONLY_FROM_ARCHIVE; NEVER_NEW_STOCK_VM","source_capture_sha256":CAPTURE,
            "ids":ids,"scenario":cfg,
            "run_response":{**expected,"mode":F.MODE,"manifest":m,"manifest_canonical":F.canonical(m).decode()},
            "window_request":{**ids,"start":start,"end":end,"series":"adc0_sample","limit":400},
            "window_response":{**expected,"result":windows},
            "event_response":{**expected,"event":row,"partner":None,"line":exact,"partnerLine":None}}


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for key in ("capture","receipt","out"):
        p.add_argument("--"+key,type=Path,required=True)
    a=p.parse_args()
    result=F.canonical(make(a.capture,a.receipt))
    with a.out.open("xb") as f:f.write(result)
    print("PASS prior stock replay fixture",sha256(result).hexdigest(),"verified by reconstruction, no VM")
