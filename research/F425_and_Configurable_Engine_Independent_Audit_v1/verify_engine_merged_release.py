#!/usr/bin/env python3
"""Check final released application/archive unchanged after recorded combined engine test."""
import argparse,json
from pathlib import Path
from verify_raw_release import checked
from verify_f425_native import pin
from native_adc_same_run import H,need
CAP_ROLES=("capture.zip","exact_request.json","launcher_receipt.json","request_response.json",
            "window_response.json","process_observation.json")
REPORTS=("engine_prelaunch_result.json","engine_native_result.json","engine_cross_mode_ui_result.json")
def run(a):
    result=json.loads((a.audit/REPORTS[1]).read_bytes())
    pre=json.loads((a.audit/REPORTS[0]).read_bytes())
    u=json.loads((a.audit/REPORTS[2]).read_bytes())
    need(result["app_sha256"]=={k:pre["pins"][k] for k in ("START_RU.html","serve.py","fresh_bridge.py")} and
      u["html_sha256"]==pre["pins"]["START_RU.html"] and u["engine_run_id"]==result["run_id"],
      "reports refer to one exact assembled HTML and runtime")
    pkg=a.package;d={**pre["pins"],**pre["prior_component_sha256"]}
    raw=pin(a.release,a.sha,8*1024*1024)
    z,sm=checked(raw,a.entries,64*1024*1024)
    with z:
        need(all(H((pkg/n).read_bytes())==h and z.read(n)==(pkg/n).read_bytes() for n,h in d.items()),
             "released one shell and legacy worker/control options unchanged after acceptance")
        ps={}
        for n in CAP_ROLES:
            data=(a.proof/n).read_bytes()
            hits=[p for p,h in sm.items() if h==H(data) and p.startswith("proof/")]
            need(len(hits)==1 and z.read(hits[0])==data,"exact durable fresh worker proof role in app: "+n)
            ps[n]=hits[0]
        rs={}
        for n in REPORTS:
            data=(a.audit/n).read_bytes()
            hits=[p for p,h in sm.items() if h==H(data) and p.startswith("proof/")]
            need(len(hits)<=1,"one embedded audit result unchanged")
            if hits:rs[n]=hits[0]
    need(H((a.proof/"capture.zip").read_bytes())==result["capture_sha256"] and
         H((a.proof/"launcher_receipt.json").read_bytes())==result["detached_receipt_sha256"],
         "app's native proof has audited external IDs and hashes")
    return {"archive_sha256":a.sha,"archive_bytes":len(raw),"CRC_entries":a.entries,"SHA_entries":len(sm),
      "exact_runtime_and_preserved_source_roles":len(d),"engine_actual_proof_roles":ps,"included_exact_independent_reports":rs,
      "fresh_process_rerun_by_auditor":0}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("release","package","proof","audit"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--sha",required=True)
    p.add_argument("--entries",type=int,required=True)
    print(json.dumps(run(p.parse_args()),indent=2,sort_keys=True))
if __name__=="__main__":main()
