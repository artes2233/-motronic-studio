#!/usr/bin/env python3
"""Reopen the actual F8CA export under the independent detached HTTP receipt; no worker."""
import argparse,copy,io,json,sys,tempfile,zipfile
from pathlib import Path

def check(a,F):
    rec=F.parse(F.sealed(a.receipt,16384))
    cap=F.sealed(a.capture,F.ZIP_CAP)
    out=F.verify_bundle(a.capture,rec,a.rom,a.mask)
    with zipfile.ZipFile(io.BytesIO(cap)) as z:
        native={n:z.read(n) for n in z.namelist()}
    manifest=F.parse(native["manifest.json"])
    graph=F.parse(native["graph.json"])
    F.need(out["new_run"] is False and out["fresh_run"] is False and manifest["worker_executions"]==1,
           "REOPEN_NOT_NEW_NATIVE_RUN")
    F.need(manifest["file_roles"]["archived_control_exported"] is False and len(native)==21
           and "capture/A/summary.txt" not in native and not any(x.endswith(".bin") for x in native),"EXACT_FRESH_EXPORT_ROLES")
    archived,new=graph["lanes"]
    F.need((archived["role"],archived["fresh_run"],new["role"],new["fresh_run"])==
           (F.OLD_MODE,False,F.MODE,True) and archived["lane_id"]!=new["lane_id"]==rec["run_id"],
           "SEPARATE_ARCHIVED_A_AND_LIVE_B")
    F.need([[p["raw"] for p in lane["series"]["cell"]] for lane in graph["lanes"]]==[[37,37],[38,37]]
           and [[p["raw"] for p in lane["series"]["q8"]] for lane in graph["lanes"]]==[[9472,9472],[9728,9472]]
           and [[p["raw"] for p in lane["series"]["filter_out"]] for lane in graph["lanes"]]==
              [[6257908,10395112],[6313716,10450702]],"GRAPH_VALUES_NATIVE_DIFF_AND_RESTORE")
    F.need(not archived["markers"] and [(m["cycle"],m["before_raw"],m["after_raw"]) for m in new["markers"]]==
           [(571280,37,38),(578348,38,37)],"PRIVATE_VIEW_ONLY_MARKERS")
    if a.response:
        response=F.parse(F.sealed(a.response,256*1024))
        F.need({k:response[k] for k in F.REC_KEYS}==rec and
               response["manifest_canonical"].encode("ascii")==native["manifest.json"] and response["manifest"]==manifest
               and response["scope"]=="ONE_FIXED_PRIVATE_DATA_READ_VIEW; NO_ECU; NEVER_EXPORT_ROM",
               "HTTP_RUN_RESPONSE_CAPTURE_BINDING")
    if a.graph:
        raw=F.parse(F.sealed(a.graph,256*1024))
        if "graph_canonical" in raw:
            F.need({k:raw[k] for k in F.REC_KEYS}==rec and raw["graph_canonical"].encode("ascii")==native["graph.json"],
                "HTTP_GRAPH_RESPONSE_CAPTURE_BINDING")
        else:F.need(raw==graph,"HTTP_GRAPH_PROJECTION_BINDING")

    def fake(file,recp,reason,repack=True):
        with tempfile.TemporaryDirectory() as td:
            zpath=Path(td)/"forgery.zip"
            if repack:
                with zipfile.ZipFile(zpath,"x",compression=zipfile.ZIP_DEFLATED) as z:
                    for k,v in file.items():z.writestr(k,v)
            else:zpath.write_bytes(cap)
            then=copy.deepcopy(recp)
            if isinstance(reason,tuple):
                reason,approve_fake=reason
                if approve_fake:
                    then["export_sha256"]=F.sha(zpath.read_bytes())
                    if "manifest.json" in file:then["manifest_sha256"]=F.sha(file["manifest.json"])
                    if "graph.json" in file:then["graph_sha256"]=F.sha(file["graph.json"])
            try:F.verify_bundle(zpath,then,a.rom,a.mask)
            except ValueError as e:
                F.need(reason in str(e),"WRONG_REFUSAL:"+str(e))
                return str(e)
            raise ValueError("EXPECTED_REFUSAL_NOT_SEEN:"+reason)
    wrong=copy.deepcopy(native)
    b=wrong["observed/f8c4_access.csv"]
    row=b"3;R;36f0;f8ca;37;38;1"
    F.need(b.count(row)==1,"ACTUAL_EXACT_B_READ")
    wrong["observed/f8c4_access.csv"]=b.replace(row,b"3;R;36f0;f8cb;37;38;1",1)
    # Attacker also rewrote its own member and outer digests; genuine detached hash remains independent.
    m=copy.deepcopy(manifest);m["files"]=F.describe({k:v for k,v in wrong.items() if k!="manifest.json"})
    wrong["manifest.json"]=F.canon(m)
    bad_archive={**native,"capture/A/summary.txt":native["observed/summary.txt"]}
    changed_graph=copy.deepcopy(graph);changed_graph["lanes"][0]["fresh_run"]=True
    mislabeled={**native,"graph.json":F.canon(changed_graph)}
    mislabeled_manifest=copy.deepcopy(manifest)
    mislabeled_manifest["files"]=F.describe({k:v for k,v in mislabeled.items() if k!="manifest.json"})
    mislabeled["manifest.json"]=F.canon(mislabeled_manifest)
    oracle={
        "same_raw_address_forgery_while_external_fixed":fake(wrong,rec,"F8CA_EXTERNAL_EXPORT_SHA_MISMATCH"),
        "same_raw_wrong_cell_even_with_self_rehash":fake(wrong,rec,("ONLY_FIXED_CELL_DELTA",True)),
        "archive_role_in_live_export":fake(bad_archive,rec,("F8CA_EXACT_EXPORT_ROLES",True)),
        "mislabeled_archived_A_even_with_self_rehash":fake(mislabeled,rec,("F8CA_NATIVE_GRAPH_RECONSTRUCTION",True)),
        "cross_recipe_run_id":fake(native,{**rec,"run_id":"f20arun-"+"0"*32},"F8CA_EXACT_RECIPE_IDS_REQUIRED",False),
        "wrong_recipe_authority":fake(native,{**rec,"recipe_id":"F20A_EDIT"},"F8CA_DETACHED_RECIPE_RECEIPT_REQUIRED",False),
    }
    return {"independently_reopened":out,"external_receipt_document_sha256":F.sha(a.receipt.read_bytes()),
         "actual_http_run_body_rebound":bool(a.response),"actual_http_graph_body_rebound":bool(a.graph),
         "fresh_native_members":15,"fresh_export_members":21,"negative_cases":oracle,"vm_launches_in_checker":0}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("installed","capture","receipt","rom","mask"):p.add_argument("--"+name,required=True,type=Path)
    for name in ("response","graph"):p.add_argument("--"+name,type=Path)
    a=p.parse_args()
    sys.path.insert(0,str(a.installed.resolve()))
    import f8ca_lesson as F
    print(json.dumps(check(a,F),ensure_ascii=True,sort_keys=True,indent=2))
