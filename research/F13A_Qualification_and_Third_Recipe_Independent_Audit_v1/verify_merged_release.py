#!/usr/bin/env python3
"""Read the frozen integrated archive in memory and compare already verified exact roles."""
import argparse, json
from pathlib import Path
from f13a_oracle import H, need, read_json, REQUIRED
from verify_f13a_qualification import pin
from verify_f13a_release import checksummed_zip

LIVE_PROOF=("capture.zip","launcher_receipt.json","exact_request.json","graph.json","graph_response.json",
     "request_response.json","test_summary.json")
AUDITS=("live_f13a_result.json","live_f13a_routes_result.json","live_f13a_ui_replay.json")
def run(a):
    raw=pin(a.release,a.sha,8*1024*1024)
    p=a.package
    proven=read_json((a.audit/AUDITS[0]).read_bytes())
    verified_routes=read_json((a.audit/AUDITS[1]).read_bytes())
    need(H((p/"START_RU.html").read_bytes())==proven["app_html_sha256"]==verified_routes["html_sha256"]
       and H((p/"serve.py").read_bytes())==proven["app_host_sha256"]==verified_routes["host_sha256"]
       and H((p/"f13a_lesson.py").read_bytes())==proven["module_sha256"]==verified_routes["module_sha256"],
       "the exact runtime tested by the independent audit")
    need(H((a.proof/"capture.zip").read_bytes())==proven["native_B_capture_sha256"] and
       H((a.proof/"launcher_receipt.json").read_bytes())==proven["detached_receipt_sha256"],
       "local live proof points to actual independent previously accepted evidence")
    z,pins=checksummed_zip(raw,a.entries,48*1024*1024)
    with z:
        names=set(z.namelist())
        known=("START_RU.html","serve.py","f13a_lesson.py",*list(verified_routes["preserved_prior_exact_component_files"]))
        assets=[f"f13a_material/{n}" for n in ("qualification_receipt.json","qualified_native_checker.py","f13a_observer","input_tape.csv",
              *("archived_control/"+j for j in sorted(REQUIRED)))]
        need({n for n in names if n.startswith("f13a_material/")}==set(assets) and all(z.read(n)==(p/n).read_bytes() for n in (*known,*assets)),
             "byte-exact one app shell, 12 preserved modules/tapes, 14 fixed lesson assets")
        proof_sources={}
        for n in LIVE_PROOF:
            b=(a.proof/n).read_bytes()
            matches=[x for x in names if x.startswith("proof/") and pins.get(x)==H(b)]
            need(len(matches)==1 and z.read(matches[0])==b,"one live proof role in final archive: "+n)
            proof_sources[n]=matches[0]
        included={}
        for n in AUDITS:
            rawsrc=(a.audit/n).read_bytes()
            hits=[x for x in names if x.startswith("proof/") and pins.get(x)==H(rawsrc)]
            need(len(hits)<=1,"avoid ambiguous duplicate audit presentation")
            if hits:included[n]=hits[0]
            if a.require_audits:need(bool(hits),"expected exact embedded independent assessment "+n)
    return {"final_app_zip_sha256":a.sha,"bytes":len(raw),"crc_verified_entries":a.entries,"sha_entries":len(pins),
      "exact_app_files":len(known),"exact_f13a_asset_files":len(assets),"exact_new_B_proof_roles":proof_sources,
      "included_independent_reports":included,"runtime_modifications_after_independent_acceptance":False,"audit_worker_spawns":0}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("release","package","proof","audit"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--entries",type=int,required=True);p.add_argument("--sha",required=True)
    p.add_argument("--require-audits",action="store_true")
    print(json.dumps(run(p.parse_args()),indent=2,sort_keys=True))
if __name__=="__main__":main()
