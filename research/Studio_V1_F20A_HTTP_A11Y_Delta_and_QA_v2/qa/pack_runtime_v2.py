#!/usr/bin/env python3
"""Create/verify a new complete Studio archive. The original release is opened read-only."""
from argparse import ArgumentParser
from copy import copy
from pathlib import Path
import json,stat
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED
from build_aria_overlay import build,dig,enc,pin,require

NAME="Motronic_Studio_V1_F20A_HTTP_A11Y_Linux_v2.zip"
PREFIX="evidence/f20a_http_a11y_v2/"
MODIFIED={"START_RU.html","editor_ui.js","serve.py","README_RU.md","Build_Receipt.json","Release_Verification.json","SHA256SUMS.txt"}

def checked_cases(root,expected):
    redp=root/"aria_red"/"F20A_Real_HTTP_QA_Report.json"
    greenp=root/"aria_green"/"F20A_Real_HTTP_QA_Report.json"
    red=json.loads(redp.read_bytes())
    green=json.loads(greenp.read_bytes())
    require(red["tested_variant"]["name"]=="http01_reference" and red["cases"][0]["dropped_responses"]==1,
            "RED_FROM_EXACT_PRIOR_DELTA_WITH_SOCKET_LOSS")
    require(green["tested_variant"]["name"]=="a11y_candidate" and
            green["tested_variant"]["overlay_sha256"]==expected,"ONLY_EXACT_TESTED_RELEASE_UI")
    require(green["result"]["matches_expectation"]==green["result"]["scenario_count"]==9 and
            green["result"]["actual_POST_dispatch"]==52 and green["result"]["actual_http_GET"]==9 and
            green["result"]["socket_losses"]==2 and green["result"]["findings"]==[],"CANDIDATE_NETWORK_REGRESSION_INCOMPLETE")
    def client(which,case="drop_restore"):
        return json.loads((root/which/f"{case}_http_client.json").read_bytes())
    a,b=client("aria_red"),client("aria_green")
    simple=lambda x:[(k["op"],k.get("http_status"),k.get("transport_error")) for k in x["traffic"]]
    require(simple(a)==simple(b),"SAME_EXACT_APP_ROUTE_AND_SOCKET_LOSS_CASE")
    snapshots=lambda x:{y["label"]:y for y in x["snapshots"]}
    o,n=snapshots(a),snapshots(b)
    def tiny(x):
        return {k:x[k] for k in ("phase","cell_text","cell_aria_label","cell_title","observed_raw","export_enabled","evidence_hidden")}
    oa,ou,na,nu=(tiny(q[t]) for q,t in ((o,"new_http_status_independent_test_store_read"),(o,"drop_restore"),
                                       (n,"new_http_status_independent_test_store_read"),(n,"drop_restore")))
    require(oa["cell_text"]==na["cell_text"]=="86" and ou["cell_text"]==nu["cell_text"]=="?" and
            all(x["cell_aria_label"].endswith("RAW 85") for x in (oa,ou)) and
            "RAW 86" in na["cell_aria_label"] and "RAW" not in nu["cell_aria_label"] and
            "неизвестно" in nu["cell_aria_label"] and not nu["export_enabled"] and nu["observed_raw"]==[],
            "A11Y_FORENSIC_MISMATCH")
    for kind in ("success","context_switch","info_failure"):
        q=client("aria_green",kind)
        require(all(x["accepted"] for x in q["accessibility_states"]) and not q["findings"],"MISSING_UI_BRANCH:"+kind)
    comparison={"schema":"motronicstudio.f20a.http_a11y.red_green.v2",
       "previous_build":"EXACT_HTTP01_OVERLAY_FROM_0D5","current_build":"PINNED_0D4_PLUS_0D5_PLUS_A11Y",
       "same_http_route_status_and_error":True,"both_use_model_memory":True,"socket_loss_after_actual_model_restore":True,
       "red":{"strict_exit":2,"active":oa,"unknown":ou,"qa_sha256":dig(redp.read_bytes())},
       "green":{"strict_exit":0,"active":na,"unknown":nu,"qa_sha256":dig(greenp.read_bytes())},
       "scope":"ARIA_DOM_ATTRIBUTES_ONLY; GUI_AND_NATIVE_NOT_RUN"}
    return comparison,green

def new_info(n,mode=0o100644):
    x=ZipInfo(n,(2026,12,18,0,0,0));x.create_system=3;x.external_attr=mode<<16;x.compress_type=ZIP_DEFLATED
    return x

def main():
    ap=ArgumentParser(description=__doc__)
    for key in ("runtime","http01","integration","evidence","readme","out"):
        ap.add_argument("--"+key,type=Path,required=True)
    a=ap.parse_args()
    pin(a.integration,"integration")
    base,ref,files,build_rec,panel,parser_for_qa=build(a.runtime,a.http01)
    expected={k:dig(v) for k,v in files.items()}
    require((a.evidence/"prepared/app/Build_Receipt.json").read_bytes()==enc(build_rec),"TESTED_PREPARATION_CHANGED")
    comp,loop=checked_cases(a.evidence,expected)
    evidence={PREFIX+"HTTP_Loopback_Regression.json":(a.evidence/"aria_green/F20A_Real_HTTP_QA_Report.json").read_bytes(),
              PREFIX+"ARIA_Red_Green.json":enc(comp)}
    for i,path,n in (
     ("Entry_Handler_Regression.json","offline/Entry_Handler_Regression.json",15),
     ("UI_Full_Entry_Regression.json","offline/UI_Full_Entry_Regression.json",18),
     ("Integrated_Gate_Regression.json","gate/UI_Gate_Regression.json",14)):
        data=(a.evidence/path).read_bytes()
        rec=json.loads(data)
        require(rec["passed"]==n and rec["failed"]==0,"MISSING_INTEGRATION_SUITE:"+i)
        entry=rec.get("checked_entry_sha256",rec.get("entry_sha256",rec.get("patch_pins",{}).get("entry_sha256")))
        gate=rec.get("exact_gate_sha256",rec.get("gate_sha256",rec.get("patch_pins",{}).get("new_editor_js_sha256")))
        require(entry==expected["START_RU.html"] and gate==expected["editor_ui.js"],"INTEGRATION_WRONG_ENTRY:"+i)
        evidence[PREFIX+i]=data
    release={"schema":"motronicstudio.v1.f20a_http_a11y_release.v2",
      "entry_sha256":expected["START_RU.html"],"editor_sha256":expected["editor_ui.js"],"serve_sha256":expected["serve.py"],
      "parent_members":build_rec["inputs_library_v0"],"only_http_launcher_change":"declared HTML_SHA",
      "modified_existing_members":sorted(MODIFIED),"new_evidence_members_sha256":{n:dig(b) for n,b in evidence.items()},
      "counts":{"real_loopback":9,"http_get":9,"http_post":52,"socket_losses":2,"full_entry_DOM":18,"handler_model":15,"inline_gate_model":14},
      "positive":{"application_test_memory":[85,86,85],"separate_reads":True},
      "aria_red_green":True,"http01_recheck_green":True,
      "graphical_or_screen_reader":"NOT_RUN","production_backend":"NOT_RUN","VM_or_device_or_firmware":"NOT_RUN",
      "base_replaced":False}
    replace={**files,"README_RU.md":a.readme.read_bytes(),"Build_Receipt.json":enc(build_rec),"Release_Verification.json":enc(release)}
    a.out.mkdir(exist_ok=False)
    out=a.out/NAME
    with ZipFile(a.runtime) as orig:
        info={i.filename:i for i in orig.infolist()}
        require(len(info)==60 and orig.testzip() is None,"BASE_ARCHIVE_DIRECTORY_AND_CRC")
        require(set(replace)==MODIFIED-{"SHA256SUMS.txt"} and not(set(evidence)&set(info)),"NO_OTHER_RUNTIME_CHANGES")
        original={n:orig.read(n) for n in info}
        for n in info:
            require(not n.startswith("/") and ".." not in Path(n).parts and not stat.S_ISLNK(info[n].external_attr>>16),"NONREGULAR_RELEASE_MEMBER")
        raw={**original,**replace,**evidence}
        raw["SHA256SUMS.txt"]="".join(dig(b)+"  "+n+"\n" for n,b in sorted(raw.items()) if n!="SHA256SUMS.txt").encode()
        with ZipFile(out,"x",compression=ZIP_DEFLATED,compresslevel=9) as dest:
            for n,b in sorted(raw.items()):
                meta=copy(info[n]) if n in info else new_info(n)
                dest.writestr(meta,b,compress_type=ZIP_DEFLATED,compresslevel=9)
        with ZipFile(out) as z:
            require(z.testzip() is None and set(z.namelist())==set(raw),"ARCHIVE_INTEGRITY")
            require(all(z.read(n)==b for n,b in raw.items()),"ROUND_TRIP_ARCHIVE_BYTES")
            changed={n for n,b in original.items() if z.read(n)!=b}
            require(changed==MODIFIED,"UNEXPECTED_WORLD_DIFF:"+str(changed))
            expected_modes={n:info[n].external_attr for n in info}
            require(all(z.getinfo(n).external_attr==m for n,m in expected_modes.items()),"PACKAGED_OLD_EXECUTABLE_MODES_CHANGED")
            for n,h in build_rec["preexisting_executable_components_exact_sha256"].items():
                require(dig(z.read(n))==h==dig(original[n]),"PREEXISTING_EXECUTABLE_CONTENT_CHANGED")
            for n in build_rec["empty_bind_mount_targets"]:
                require(z.getinfo(n).file_size==0,"NO_BUNDLED_ROMS")
    rece={"result":"PACKAGED_SEPARATE_UI_ONLY","path":str(out.resolve()),"file_name":out.name,"sha256":dig(out.read_bytes()),
          "bytes":out.stat().st_size,"archive_members":len(raw),"old_members":len(original),
          "modified_old_members":sorted(changed),"unchanged_old_members":len(original)-len(changed),
          "evidence_members":len(evidence),"entry_sha256":expected["START_RU.html"],"editor_sha256":expected["editor_ui.js"],
          "serve_sha256":expected["serve.py"],"staged_report_sha256":dig(evidence[PREFIX+"HTTP_Loopback_Regression.json"])}
    (a.out/"Runtime_Package_Receipt.json").write_bytes(enc(rece))
    print(json.dumps(rece,ensure_ascii=False))

if __name__=="__main__":
    main()
