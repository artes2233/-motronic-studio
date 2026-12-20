#!/usr/bin/env python3
"""Independently reopen the actual UI-origin F13A export. No model execution."""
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
           "REOPEN_NOT_FRESH_OR_WORKER_COUNT")
    F.need(len(native)==16 and manifest["file_roles"]["archived_control_exported"] is False and
           not any(x.startswith("capture/A/") or x.endswith(".bin") for x in native),"EXPECTED_EXPORT_ONLY_FRESH")
    A,B=graph["lanes"]
    F.need((A["role"],A["fresh_run"],B["role"],B["fresh_run"])==(F.OLD_MODE,False,F.MODE,True) and
           A["lane_id"]!=B["lane_id"]==rec["run_id"],"SEPARATE_ARCHIVED_A_AND_FRESH_B")
    F.need([[p["raw"] for p in v["series"]["cell"]] for v in (A,B)]==[[129,129],[130,130]] and
           all(z["call_id"]==132 for lane in (A,B) for z in lane["series"]["cell"]) and
           [z["view_read_source"]["native_row"]["pc"] for z in B["series"]["cell"]]==["3703","3710"] and
           all(z["view_read_source"] is None for z in A["series"]["cell"]),"EXACT_TWO_B_ONLY_VIEW_WITNESSES")
    pairs={"q8":[[32933,32768],[33098,32768]],"product":[[1328714818,1240825856],[1335371908,1240825856]],
           "published44d4":[[40549,37867],[40752,37867]]}
    for k,expected in pairs.items():
        F.need([[p["raw"] for p in v["series"][k]] for v in (A,B)]==expected and
          all([(r["call_id"],r["axis_d2"]) for r in v["series"][k]]==[(132,97),(133,12)] for v in (A,B)),
          "ACTUAL_TARGET_AND_LATER_DIFFERENT_AXIS:"+k)
    F.need(not A["markers"] and [(m["cycle"],m["before_raw"],m["after_raw"]) for m in B["markers"]]==
           [(18313652,129,130),(18313792,130,129)] and
           B["series"]["q8"][0]["cycle"]>B["markers"][1]["cycle"],"RESTORED_BEFORE_Q_CONSUMPTION")
    if a.response:
        raw=F.parse(F.sealed(a.response,256*1024))
        F.need({k:raw[k] for k in F.REC_KEYS}==rec and raw["manifest"]==manifest and
          raw["scope"]=="ONE_FIXED_PRIVATE_DATA_READ_VIEW; NO_ECU; NEVER_EXPORT_ROM" and
          raw["manifest_canonical"].encode("ascii")==native["manifest.json"],"ACTUAL_RUN_HTTP_BINDING")
    if a.graph:
        g=F.parse(F.sealed(a.graph,256*1024))
        if "graph_canonical" in g:
            F.need({k:g[k] for k in F.REC_KEYS}==rec and g["graph_canonical"].encode("ascii")==native["graph.json"],
                "ACTUAL_GRAPH_HTTP_BINDING")
        else:F.need(g==graph,"GRAPH_HTTP_PROJECTION_BINDING")
    def fake(files,external,reason,own_hashes=False,original=False):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"fake.zip"
            if original:p.write_bytes(cap)
            else:
                with zipfile.ZipFile(p,"x",compression=zipfile.ZIP_DEFLATED) as z:
                    for k,v in files.items():z.writestr(k,v)
            exp=copy.deepcopy(external)
            if own_hashes:
                exp.update(export_sha256=F.sha(p.read_bytes()),manifest_sha256=F.sha(files["manifest.json"]),
                           graph_sha256=F.sha(files["graph.json"]))
            try:F.verify_bundle(p,exp,a.rom,a.mask)
            except ValueError as exc:
                F.need(reason in str(exc),"Unexpected refusal:"+str(exc))
                return str(exc)
            raise ValueError("F13A_EXPECTED_REFUSAL_NOT_SEEN:"+reason)
    def alter(update):
        payload={**native,**update}
        m=copy.deepcopy(manifest)
        m["files"]=F.describe({k:v for k,v in payload.items() if k!="manifest.json"})
        payload["manifest.json"]=F.canon(m)
        return payload
    x=native["observed/view_reads.csv"]
    wrong=alter({"observed/view_reads.csv":x.replace(b"3703;f13a;f13a;129;130",b"3703;f146;f146;129;130",1)})
    missing=alter({"observed/view_reads.csv":b"".join(x.splitlines(keepends=True)[:-1])})
    history=copy.deepcopy(graph);history["lanes"][1]["series"]["published44d4"][1]["axis_d2"]=97
    falselater=alter({"graph.json":F.canon(history)})
    forced={}
    forced["reshuffled_bytes_with_true_receipt"]=fake(wrong,rec,"F13A_EXTERNAL_EXPORT_SHA_MISMATCH")
    forced["wrong_cell_even_with_recomputed_self_hashes"]=fake(wrong,rec,"PRIVATE_READ_VIEW_NATIVE_SOURCE",True)
    forced["one_guarded_read_removed"]=fake(missing,rec,"EXACT_TWO_NATIVE_READ_HITS",True)
    forced["wrong_old_axis_label_at_later_store"]=fake(falselater,rec,"F13A_NATIVE_GRAPH_RECONSTRUCTION",True)
    forced["extra_archived_blob"]=fake(dict(native,**{"capture/A/summary.txt":native["worker.stdout"]}),rec,
                                       "F13A_EXACT_EXPORT_ROLES",True)
    forced["cross_f8ca_run_id"]=fake(native,{**rec,"run_id":"f8carun-"+"0"*32},"F13A_EXACT_RECIPE_IDS_REQUIRED",original=True)
    return {"reopened_result":out,"external_receipt_file_sha256":F.sha(a.receipt.read_bytes()),
            "actual_run_http_compared":bool(a.response),"actual_graph_http_compared":bool(a.graph),
            "native_fresh_members":10,"fresh_export_members":16,"negative_checks":forced,
            "new_vm_runs_in_check":0}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("installed","capture","receipt","rom","mask"):p.add_argument("--"+n,type=Path,required=True)
    for n in ("response","graph"):p.add_argument("--"+n,type=Path)
    a=p.parse_args()
    sys.path.insert(0,str(a.installed.resolve()))
    import f13a_lesson as F
    print(json.dumps(check(a,F),ensure_ascii=True,sort_keys=True,indent=2))
