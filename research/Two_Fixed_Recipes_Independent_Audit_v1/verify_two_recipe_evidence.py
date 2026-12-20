#!/usr/bin/env python3
"""Independent archive/live-at-capture verifier for the exact second fixed recipe. No VM/network."""
import argparse, csv, datetime, hashlib, io, json, re, sys, tempfile, types, zipfile
from pathlib import Path
from unittest.mock import patch

OLD08="b28849479a23b99c734a998658d496b5fc37af6df525e3b8584b7e1df58dbab8"
OLD08_REC="671fb3a28b8c78cf5481bab0d455a28e900835eceedb3f5445a81ac2b614d29d"
AUDIT08="dd9d4c0c557f91b917f818becdaed56b6246d635e0051c4116b76fe3bf405292"
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
WORKER="d1e086eacdf974ee1c032e0d2908d95d8449b1e926119367073a33959c93486a"
TAPE="8c68b6caeb9afcd67b4daacebca1e3602f65203ad78bbd6a3f867be791ee2098"
SCENE="813a9ee06c980d51a2dd8e4d65b61332a67bd8c52c25639a1ae78b5d04b03040"
OLD_F20A_MOD="fd916af8d4adbc3caa8de0d7e602e12ebceb046023e3cd16914220939f193bce"
RECIPE="F8CA_C9_3_READ_VIEW_V1"
PROFILE="B25_7951_F8CA_CALL3_READ_VIEW_VM_ONLY"
MODE="FRESH_F8CA_VM_LESSON"
BASELINE="ARCHIVED_F8CA_QUALIFICATION_CONTROL"
BASE={"schema":"motronic405-f8ca-lesson-request.v1","recipe_id":RECIPE,"profile":PROFILE,
      "map_id":"F8C4","cell_index":0,"expected_old_raw":37,"new_raw":38}
IDS=("job_id","run_id","launcher_nonce")
REC_KEYS={"schema","recipe_id","profile","mode",*IDS,"request_nonce","manifest_sha256","graph_sha256","export_sha256"}
ID_RX=dict(zip(IDS,(r"f8cajob-[a-f0-9]{32}",r"f8carun-[a-f0-9]{32}",r"[a-f0-9]{48}")))
SESSION_SOURCE={"f8c4_access.csv","f8c4_phases.csv","f8c4_view.csv"}

def need(v,why):
    if not v:raise ValueError(why)

def sha(b):return hashlib.sha256(b).hexdigest()
def desc(b):return {"bytes":len(b),"sha256":sha(b)}
def json_strict(x):
    def d(f):
        a=dict(f);need(len(a)==len(f),"duplicate JSON key")
        return a
    return json.loads(x,object_pairs_hook=d,parse_constant=lambda _:need(False,"nonfinite JSON"))
def pin(p,h,cap=8*1024*1024):
    with p.open("rb") as f: b=f.read(cap+1)
    need(0<len(b)<=cap and sha(b)==h,"mismatch/outside trusted SHA "+p.name)
    return b
def readonly_zip(b):
    z=zipfile.ZipFile(io.BytesIO(b))
    need(z.testzip() is None and len(z.namelist())==len(set(z.namelist()))
         and sum(x.file_size for x in z.infolist())<=32*1024*1024,"trusted ZIP boundaries/CRC")
    return z
def rows(b):
    return list(csv.DictReader(io.StringIO(b.decode("ascii")),delimiter=";"))
def valid_receipt(r):
    need(set(r)==REC_KEYS and r["schema"]=="motronic405-f8ca-lesson-receipt.v1" and
         (r["recipe_id"],r["profile"],r["mode"])==(RECIPE,PROFILE,MODE) and
         all(isinstance(r[k],str) and re.fullmatch(rx,r[k]) for k,rx in ID_RX.items()) and
         re.fullmatch(r"[a-f0-9]{32}",r["request_nonce"]) and all(re.fullmatch(r"[a-f0-9]{64}",r[k])
         for k in ("manifest_sha256","graph_sha256","export_sha256")),"trusted F8CA recipe/receipt shape")
def patch_module(path,mdigest):
    b=pin(path,mdigest)
    sys.path.insert(0,str(path.parent.resolve()))
    spec=types.ModuleType(path.stem)
    spec.__file__=str(path.resolve())
    sys.modules[spec.__name__]=spec
    exec(compile(b,str(path.resolve()),"exec"),spec.__dict__)
    return spec

def archive_material(m8):
    z=readonly_zip(pin(m8,OLD08))
    rec=z.read("capture/receipt.json")
    need(sha(rec)==OLD08_REC,"exact archived stock control original receipt")
    ledger=json_strict(rec)
    r=next(x for x in ledger["runs"] if x["case"]=="A")
    other=next(x for x in ledger["runs"] if x["case"]=="B")
    before={n:z.read("capture/A/"+n) for n in r["members"]}
    need({n:desc(b) for n,b in before.items()}==r["members"] and
         r["worker_sha256"]==WORKER and r["mode"]=="stock" and r["physical"] is False and r["exit"]==0,
         "exact qualified historical A lane")
    original_b={n:z.read("capture/B/"+n) for n in other["members"]}
    need({n:desc(b) for n,b in original_b.items()}==other["members"],"exact older B key bytes for deterministic comparison")
    sources={"capture/"+label+"/"+n:z.read("capture/"+label+"/"+n) for label in ("A","B") for n in SESSION_SOURCE}
    sources.update({"capture/receipt.json":rec,"witness_report.json":z.read("witness_report.json")})
    return {"A":r,"B":other,"Abytes":before,"Bbytes":original_b,"source_assets":sources,
            "source_receipt":json_strict(rec),"proof_sha256":OLD08}

def scope_oracle(audit8,b0,new,original_rom):
    # Reuse already proven transition arithmetic/classification, but replay ONLY the archived A and newly
    # captured treatment from the final recipe, not the old matrix of 5 processes.
    z=readonly_zip(pin(audit8,AUDIT08))
    b=z.read("verify_f8ca_view.py")
    s=types.ModuleType("verified_previous_independent_oracle")
    exec(compile(b,"previous_independent_oracle.py","exec"),s.__dict__)
    args=lambda o:[rows(o[n]) for n in ("f8c4_phases.csv","f8c4_access.csv","f8c4_view.csv")]
    a0=s.time_and_scope(*args(b0),original_rom,False)
    b1=s.time_and_scope(*args(new),original_rom,True)
    return a0,b1

def validate_card(card,arc):
    need(card["mode"]=="ARCHIVED_MODEL_EVIDENCE_ONLY" and card["qualification_zip_sha256"]==OLD08 and
         card["receipt_sha256"]==OLD08_REC and card["whole_state_rollback"] is False and
         card["modified_rom_bytes"]==0 and card["transport"]=="NONE","evidence-only card cannot imply current process or write")
    cx=card["context"]
    need(cx["map_id"]==ROM+":99" and
         (cx["header_cpu"],cx["cell_cpu"],cx["descriptor_cpu"],cx["slot_cpu"],cx["c9_raw"],cx["physical_units"])==
         ("F8C4","F8CA","82CA","F994",3,"UNKNOWN"),"fixed context, never F8CB/F8CC")
    ph=card["phases"]
    need([(x["role"],x["run_id"],x["call"],x["cell_raw"],x["r54_q8_8"],x["filter_w4526_u32"]) for x in ph]==
         [("ARCHIVED_BASELINE",arc["A"]["run_id"],3,37,9472,6257908),
          ("ARCHIVED_TREATMENT",arc["B"]["run_id"],3,38,9728,6313716),
          ("POST_RESTORE_IN_ARCHIVED_TREATMENT",arc["B"]["run_id"],4,37,9472,10450702)] and
         card["stock_later_filter_w4526_u32"]==10395112,"baseline, archived treatment and read-restore explicitly scoped")
    selected=[*card["markers"],*[q for x in ph for q in (x["read"],x["publish"],x["normalize"],*x["filter_word_byte_writes"])]]
    for q in selected:
        b=arc["source_assets"][q["source_member"]]
        need(sha(b)==q["source_sha256"] and rows(b)[q["source_line"]-2]==q["row"],"exact original archived witness row")
    return {"rows_with_original_csv":len(selected),"all_lanes_archived":True,
            "archived_stock_fourth_accumulator":10395112,"archived_treatment_fourth_accumulator":10450702}

def live_capture(folder,cap_pin,rec_pin,arc,original_rom,old_audit):
    r=json_strict(pin(folder/"launcher_receipt.json",rec_pin,8192));valid_receipt(r)
    b=pin(folder/"capture.zip",cap_pin)
    need(sha(b)==r["export_sha256"],"separate live-at-capture export trusted digest")
    z=readonly_zip(b)
    roles=z.namelist()
    need("manifest.json" in roles and "graph.json" in roles and "request.json" in roles and
         all(not n.lower().endswith((".bin",".rom",".exe")) and ".." not in n for n in roles),"no input ROM/executable in export")
    files={n:z.read(n) for n in roles if n!="manifest.json"}
    raw=z.read("manifest.json");gb=files["graph.json"]
    need(sha(raw)==r["manifest_sha256"] and sha(gb)==r["graph_sha256"],"exact manifest and graph match detached receipt")
    m=json_strict(raw);graph=json_strict(gb)
    need({n:desc(b) for n,b in files.items()}==m["files"],"exact executable-evidence export members")
    req=json_strict(files["request.json"])
    need(req=={**BASE,"request_nonce":r["request_nonce"]} and all(type(req[k]) is type(v) for k,v in BASE.items()) and
         m["request"]==req and m["request_sha256"]==sha(files["request.json"]),"fixed tuple cannot specify another cell/address/tape")
    need(all(r[k]==m[k] for k in IDS) and m["transport"]=="NONE" and m["whole_state_rollback"] is False and
         m["physical_measurement"] is False and ("export_contains_rom" not in m or m["export_contains_rom"] is False),
         "fresh label phase/profile does not enable writes or hide whole state residual")
    pins=m["pins"]
    need(all(pins[k]==val for k,val in {"rom_sha256":ROM,"mask_sha256":MASK,"worker_sha256":WORKER,
         "input_tape_sha256":TAPE,"scenario_sha256":SCENE,"qualification_zip_sha256":OLD08}.items()),
         "exact original firmware, fixed worker, tape, qualification pins")
    proc=m["process"]
    need(proc["pid"]>0 and proc["exit"]==0 and proc["stdout_sha256"]==sha(files["worker.stdout"]) and
         files["worker.stdout"]==files["observed/summary.txt"] and
         datetime.datetime.fromisoformat(proc["start_utc"])<datetime.datetime.fromisoformat(proc["end_utc"]),
         "native process externally bounded and stdout bound")
    need(sha(files["input_tape.csv"])==TAPE and sha(files["scenario.json"])==SCENE and
         files["input_tape.csv"].count(b"\n")==1346,"sealed render and terminal input plan")
    native={n.removeprefix("observed/"):b for n,b in files.items() if n.startswith("observed/")}
    need(set(native)==set(arc["Abytes"]) and b"ROM_check=PASS" in native["summary.txt"] and
         b"events=1346/1346" in native["summary.txt"],"native outputs complete with exact starting firmware")
    need(r["run_id"] not in {arc["A"]["run_id"],arc["B"]["run_id"]},"fresh typed identity separate from archived certification A/B")
    x,y=scope_oracle(old_audit,arc["Abytes"],native,original_rom)
    need((x["computed_and_observed_full_w4526"],y["computed_and_observed_full_w4526"],
          x["later_w4526"],y["later_w4526"])==(6257908,6313716,10395112,10450702),"actual fresh effect and residual")
    return r,m,graph,native,x,y,{"sha256":cap_pin,"separate_receipt_sha256":rec_pin,"capture_entries":len(roles),
           "identical_bytes_to_prequalified_deterministic_B":native==arc["Bbytes"],
           "identity_not_proven_by_deterministic_CSV_alone":True,"external_observed_run_id":r["run_id"]}

def graph_check(g,rec,arc,native):
    need(g["schema"]=="motronic405-f8ca-lesson-graph.v1" and
         g["recipe_id"]==RECIPE and g["profile"]==PROFILE and all(g[k]==rec[k] for k in IDS) and
         g["time_basis"]=="MODEL_CYCLES" and g["plot_policy"]=="SEPARATE_RUN_LANES_NO_CROSS_JOIN" and
         all(g[k] is False for k in ("whole_state_rollback","physical_measurement","guest_rom_changed")),
         "strict graph identity and nonphysical RAW scope")
    low,high=g["lanes"]
    need((low["role"],low["fresh_run"],low["lane_id"],high["role"],high["fresh_run"],high["lane_id"])==
         (BASELINE,False,arc["A"]["run_id"],MODE,True,rec["run_id"]) and
         low["qualification_zip_sha256"]==OLD08 and low["qualification_receipt_sha256"]==OLD08_REC and
         not low["markers"] and len(high["markers"])==2,"A is only an archived independent lane")
    wanted=[{"cell":[37,37],"q8":[9472,9472],"filter_input":[4178842,6257908],"filter_out":[6257908,10395112]},
            {"cell":[38,37],"q8":[9728,9472],"filter_input":[4178842,6313716],"filter_out":[6313716,10450702]}]
    byte_count=0;points=0
    decod={
      "q8":("54","55"),"filter_input":("4526","4527","4528","4529"),
      "filter_out":("4526","4527","4528","4529"),
    }
    for lane,values,root,data in ((low,wanted[0],"capture/A/",arc["Abytes"]),(high,wanted[1],"observed/",native)):
        def source(p):
            n=p["source_member"];i=p["source_line"]
            need(n.startswith(root) and "/" not in n.removeprefix(root),
                 "cross-lane original source member")
            b=data[n.removeprefix(root)]
            r=rows(b)
            need(2<=i<=len(r)+1 and sha(b)==p["source_sha256"] and r[i-2]==p["native_row"],
                 "exact native row and digest")
            return p["native_row"]
        series=lane["series"]
        need(set(series)==set(values) and all([p["raw"] for p in series[k]]==v for k,v in values.items()),
             "correct target and residual in each exact lane")
        for k,arr in series.items():
            for call,q in zip((3,4),arr):
                p=source(q);points+=1
                need(q["source_role"]==lane["role"] and q["units"]=="RAW" and
                     q["cycle"]==int(p.get("tick_before",p.get("cycle"))) and q["pc"]==p["pc"].upper() and
                     q["call_id"]==int(p["call_id"])==call,"graph point PC/cycle/call")
                if k=="cell":
                    need(p["cpu_addr"]=="f8ca" and q["pc"]=="36F0" and p["stock_raw"]=="37" and
                         int(p["effective_raw"])==q["raw"] and "native_byte_sources" not in q,
                         "exact same RAW neighbor not blended into F8CA cell")
                    continue
                xs=[source(n) for n in q["native_byte_sources"]];byte_count+=len(xs)
                need(tuple(r["cpu_addr"] for r in xs)==decod[k] and
                     all(int(x["call_id"])==call for x in xs) and
                     int.from_bytes(bytes(int(r["effective_raw"]) for r in xs),"little")==q["raw"] and
                     q["multi_byte_atomicity"]=="NOT_CLAIMED","paired source evidence isn't an atomicity claim")
        for q in lane["markers"]:
            r=source(q);points+=1
            need((q["cycle"],q["pc"],q["role"],q["before_raw"],q["after_raw"],q["guest_rom_differences"])==
                 (int(r["cycle"]),r["pc"].upper(),r["event"],int(r["old_effective"]),int(r["new_effective"]),0)
                 and r["cpu_addr"]=="f8ca" and r["guest_rom_differences"]=="0","exact view markers, not guest ROM edits")
    need([p["cycle"] for p in high["markers"]]==[571280,578348],"exact application/release epochs in active B")
    return {"trusted_graph_points":points,"underlying_native_byte_source_rows":byte_count,
            "independent_lanes":wanted,"new_B_residual_after_restore":high["series"]["filter_out"][1]["raw"],
            "archived_A_residual_after_restore":low["series"]["filter_out"][1]["raw"]}

def mode_archive(p,arc):
    entry=p/"START_RU.html"
    b=entry.read_bytes()
    matches=re.findall(rb"const data=(\{[^\n]+\});\n const fixed=Object\.freeze",b)
    need(len(matches)==1,"one actual readonly F8CA evidence card block")
    card=json_strict(matches[0]);out=validate_card(card,arc)
    need(b"/api/mvp03/f8ca-lesson/" not in b and b"FRESH_F8CA_VM_LESSON" not in b and
         b"/api/mvp03/f8ca-lesson/" not in (p/"serve.py").read_bytes(),
         "readonly evidence build must not expose active F8CA runtime")
    return {**out,"cooldown_scope":"archived card, not live adapter","html_sha256":sha(b),
            "serve_sha256":sha((p/"serve.py").read_bytes())}

def run_cli():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--package",type=Path,required=True)
    ap.add_argument("--m8",type=Path,required=True)
    ap.add_argument("--old-audit",type=Path)
    ap.add_argument("--rom",type=Path)
    ap.add_argument("--mask",type=Path)
    mode=ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--archive-only",action="store_true")
    mode.add_argument("--live",type=Path)
    ap.add_argument("--prior-f20a-receipt",type=Path)
    ap.add_argument("--prior-stock-receipt",type=Path)
    ap.add_argument("--module-sha")
    ap.add_argument("--cap-sha")
    ap.add_argument("--receipt-sha")
    a=ap.parse_args();p=a.package.resolve();arc=archive_material(a.m8)
    if a.archive_only:
        out=mode_archive(p,arc)
    else:
        rb=pin(a.rom,ROM,32768);mb=pin(a.mask,MASK,8192)
        r,m,g,f,x,y,brief=live_capture(a.live,a.cap_sha,a.receipt_sha,arc,rb,a.old_audit)
        plots=graph_check(g,r,arc,f)
        need(all(m[k] is False for k in ("guest_rom_changed","guest_mask_changed","catalog_editable","allowed_device_write",
                                        "export_contains_rom")) and m["original_files_verified_unchanged_after"] is True
             and m["worker_executions"]==1 and m["control_origin"]==BASELINE and m["fresh_run"] is True and
             m["file_roles"]=={"archived_control_exported":False,"fresh_native_prefix":"observed/"},
             "allowlist capabilities not broadened")
        need(m["evidence"]["old_new_restored_effective_raw"]==[37,38,37] and
             m["evidence"]["retained_filter_history_delta"]==55590 and
             m["evidence"]["filter_out_delta"]==55808 and m["evidence"]["target_call_id"]==3,
             "derived manifest summary corroborates independent native wire")
        for n in ("graph_response.json","request_response.json"):
            fpath=a.live/n
            if fpath.exists():
                xtra=json_strict(fpath.read_bytes())
                need(all(xtra[k]==r[k] for k in r),"live HTTP result and detached receipt belong to same run")
                if n.startswith("graph"):
                    need(sha(xtra["graph_canonical"].encode())==r["graph_sha256"],"served exact graph bytes")
                else:
                    need(sha(xtra["manifest_canonical"].encode())==r["manifest_sha256"],"served exact run manifest bytes")
        mod=patch_module(p/"f8ca_lesson.py",a.module_sha)
        other=[json_strict(x.read_bytes()) for x in (a.prior_f20a_receipt,a.prior_stock_receipt) if x]
        denied=[]
        with patch("socket.socket",side_effect=AssertionError("unexpected socket")), \
             patch("subprocess.Popen",side_effect=AssertionError("unexpected new VM")):
            result=mod.verify_bundle(a.live/"capture.zip",r,a.rom,a.mask,mod.ASSETS)
            need("ARCHIVE_REOPENED" in result["status"] and result["new_run"] is False,"reopen cannot claim another launch")
            for k in other:
                try:mod.verify_bundle(a.live/"capture.zip",k,a.rom,a.mask,mod.ASSETS)
                except ValueError as e:denied.append(str(e))
                else:raise ValueError("F8CA import accepted another profile's detached receipt")
        out={"contract":BASE,"sealed_capture":brief,"exact_worker_sha256":WORKER,"inputs_original":[ROM,MASK],
             "graph":plots,"receipt_reopened":result["status"],"wrong_profile_receipts_denied":denied,
             "selected_new_cell":y["lookup_cell"],"native_phase_values":{"archived_A":x,"fresh_at_capture_B":y},
             "scope":"exact detached witness from real previous capture; this audit does not run VM"}
    print(json.dumps(out,indent=2,sort_keys=True))
if __name__=="__main__":run_cli()
