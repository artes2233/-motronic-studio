#!/usr/bin/env python3
"""Package exact pre-existing Linux Studio components without launching drivers or guests."""
import hashlib
import io
import json
import re
import sys
from pathlib import Path, PurePosixPath
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo
import argparse

PIN={
 "base_zip":"9e5647247899b61d3f1bbfdcbe46018f48e048ec3dffc6593c7ad481ca36a1aa",
 "base_entry":"87127946d0a82051a9ba94f819661285b73d4fa029d79423d05775fc10918e6d",
 "active_archive":"9293d8a21e580a4c54e8716fb8fe0164b69875dd5b2503e6576b13807574c967",
 "active_entry":"f63af16611f1ad17fb46d4a07ecbb77112f1f9d39ef5c1c8c632c3c0e7fd5ec3",
 "old_gate":"626430953b217aa35b7eeadf2dac9d59f2eb5e02fd943ac8fe5a86e52e0f6573",
 "active_serve":"dd7dcbcc5dfc45b3783c0c192c9eaccbc48b05720bbf9cfd9de42df668ac2622",
 "candidate_zip":"b4806709c9a90c8d10b1aa09a7e6d07fc6f9e0006ec1ac8948938fb3130c0d23",
 "candidate_gate":"6d6cdc6b9ebbf322864ece2aac6e87ade49b4f5e4a1636cbbb0937546fba62fd",
 "candidate_qa":"dcfcf04e8210ecaacaae39db5792895fd98b5b1fdf22895f5b2cab8b43bfe649",
}
GATE_LIBRARY_ID="libfile_fde3_f-a0020799ed308191a1a55dfc426fd321_95bc02ee52f081919164aa33f980b9a6"
OVERLAY=tuple("overlay/"+x for x in ("START_RU.html","editor_ui.js","editor_panel.html","serve.py",
 "live_f20a.py","editor_vm/guard_offline.py","editor_vm/input_tape.csv","editor_vm/studio_one_actor"))
EXEC={"observer","f20a_material/map_qualified","editor_vm/studio_one_actor"}
EMPTY={"editor_vm/B25_STOCK.bin","editor_vm/mask.bin"}

def need(x,why):
    if not x:raise ValueError(why)
def h(b):return hashlib.sha256(b).hexdigest()
def pretty(a):return (json.dumps(a,ensure_ascii=False,indent=2,sort_keys=True)+"\n").encode("utf-8")
def checksum(d,own):
    return ("".join(h(b)+"  "+n+"\n" for n,b in sorted(d.items()) if n!=own)).encode("ascii")
def zip_in(p,expected,manifest):
    b=Path(p).read_bytes()
    need(h(b)==expected,"INPUT_ZIP_PIN:"+Path(p).name)
    with ZipFile(io.BytesIO(b)) as z:
        names=z.namelist()
        need(len(names)==len(set(names)) and len(names)<150 and z.testzip() is None and
             sum(v.file_size for v in z.infolist())<16<<20,"ZIP_MEMBER_LIST_OR_CRC")
        for n in names:
            a=PurePosixPath(n)
            need(not a.is_absolute() and ".." not in a.parts and not n.endswith("/") and "\\" not in n,"REJECT_MEMBER_PATH")
        data={n:z.read(n) for n in names}
    need(data[manifest]==checksum(data,manifest),"ALL_INPUT_MEMBER_SHA_MATCH")
    return data
def change(old,from_,to,tag):
    need(old.count(from_)==1,"STRICT_SINGLE_CHANGE_"+tag)
    return old.replace(from_,to,1)
def stage(a):
    base=zip_in(a.base,PIN["base_zip"],"SHA256SUMS.txt")
    exact=zip_in(a.active,PIN["active_archive"],"SHA256SUMS")
    gate=zip_in(a.candidate,PIN["candidate_zip"],"SHA256SUMS.txt")
    need(h(base["START_RU.html"])==PIN["base_entry"] and h(exact["overlay/START_RU.html"])==PIN["active_entry"] and
         h(exact["overlay/serve.py"])==PIN["active_serve"] and h(exact["overlay/editor_ui.js"])==PIN["old_gate"] and
         h(gate["editor_ui.js"])==PIN["candidate_gate"] and h(gate["evidence/UI_Gate_Regression.json"])==PIN["candidate_qa"],"MATCHED_EDITOR_LINE")
    qa=json.loads(gate["evidence/UI_Gate_Regression.json"])
    sp=json.loads(gate["Source_Revision.json"])
    need(qa["passed"]==14 and qa["failed"]==0 and qa["new_requests"]==0 and qa["patch_pins"]==sp and
         sp["base_editor_js_sha256"]==PIN["old_gate"] and sp["new_editor_js_sha256"]==PIN["candidate_gate"] and
         sp["input_checkpoint"]==PIN["active_archive"] and gate["panel.html"]==exact["overlay/editor_panel.html"],
         "INPUT_UI_EVIDENCE_GATE_CONTRACT")
    old=exact["overlay/START_RU.html"]
    editor=exact["overlay/editor_ui.js"]
    # A prior bundle may have one more trailing newline in its loose JS than in the inline block.
    need(b'<section id="oneCellEditor"' in old and exact["overlay/editor_panel.html"].strip() in old and
         old.count(editor.strip())==1 and old.count(b'/*M405_STUDIO_ONE_CELL_V1*/')==1,"EXACT_EMBEDDED_STUDIO_USER_ENTRY")
    new=change(old,editor.strip(),gate["editor_ui.js"].strip(),"EXACT_EDITOR_INLINE")
    need(change(new,gate["editor_ui.js"].strip(),editor.strip(),"REVERSE_HTML")==old,"HTML_ONLY_EXACT_SOURCE_REPLACEMENT")
    src=exact["overlay/serve.py"]
    serving=change(src,b'HTML_SHA="'+PIN["active_entry"].encode()+b'"',b'HTML_SHA="'+h(new).encode()+b'"',"HTML_SHA")
    need(change(serving,b'HTML_SHA="'+h(new).encode()+b'"',b'HTML_SHA="'+PIN["active_entry"].encode()+b'"',"REVERSE_SERVE")==src,"SERVE_PIN_ONLY")
    # Rebuild a fresh application copy. Never unpack or execute the other private checkpoint members.
    work=dict(base)
    work.pop("SHA256SUMS.txt")
    work["BASELINE_README_RU.md"]=work.pop("README_RU.md")
    work["README_RU.md"]=Path(a.readme).read_bytes()
    before={n[8:]:exact[n] for n in OVERLAY}
    work.update(before)
    work["START_RU.html"]=new;work["editor_ui.js"]=gate["editor_ui.js"];work["serve.py"]=serving
    work.update({n:b"" for n in EMPTY})
    need(all(n in work and work[n].startswith(b"\x7fELF") for n in EXEC),"PREEXISTING_ELF_COMPONENTS_ONLY")
    need(not [n for n,b in work.items() if n.lower().endswith((".bin",".rom",".exe",".hex",".dat")) and (n not in EMPTY or len(b)>0)],
         "DO_NOT_PACKAGE_FIRMWARE_OR_NEW_EXECUTABLES")
    embedded=[m.group(2) for m in re.finditer(rb'<script([^>]*)>(.*?)</script>',new,re.S)]
    original=[m.group(2) for m in re.finditer(rb'<script([^>]*)>(.*?)</script>',old,re.S)]
    need(len(embedded)==len(original)==10 and [i for i,(x,y) in enumerate(zip(original,embedded),1) if x!=y]==[10],
         "OTHER_FULL_UI_SCRIPTS_BYTE_IDENTICAL")
    unit={n:sha for n,sha in ((n,h(b)) for n,b in before.items() if n not in {"START_RU.html","editor_ui.js","serve.py"})}
    report={
        "schema":"motronicstudio.v1.f20a_integrated_copy.v1",
        "edition":"STUDIO_V1_LINUX_F20A_UI_EVIDENCE_GATE_2026",
        "lineage":PIN,"gate_library_file_id":GATE_LIBRARY_ID,
        "full_active_entry_sha256":h(new),"baseline_active_entry_sha256":h(old),
        "runtime_serving_source_sha256":h(serving),"unchanged_backend_except_entry_pin":True,
        "editor_gate_sha256":h(work["editor_ui.js"]),"round_trip_reverse_changes_match_exact_original":True,
        "untouched_inline_blocks":9,"total_inline_blocks":10,"preexisting_overlay_member_sha256":unit,
        "preexisting_executable_components_exact_sha256":{n:h(work[n]) for n in sorted(EXEC)},
        "asset_never_executed_for_this_build":True,
        "rom_and_mask_not_bundled":True,"empty_bind_mount_targets":sorted(EMPTY),
        "physical_transport_added":False,"guest_firmware_modified":False,
        "author_sources_from_checkpoint_not_executed":True,
        "scope":"FULL_NEW_LINUX_COPY; EXACT_BASE_AND_ACTIVE_LINE; STRICT_BUILD_PIN; NO REPLACEMENT OF M19 OR LIVE ECU CLAIM"}
    out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    for n,data in work.items():
        f=out/n;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(data)
        f.chmod(0o500 if n in EXEC else 0o400)
    (out/"Build_Receipt.json").write_bytes(pretty(report))
    print(pretty(report).decode())
def finalize(a):
    app=Path(a.app)
    report=json.loads((app/"Build_Receipt.json").read_bytes())
    ui=Path(a.ui).read_bytes(); handler=Path(a.entry).read_bytes(); cand=Path(a.gate).read_bytes()
    q=json.loads(ui); tr=json.loads(handler); c=json.loads(cand)
    need(q["status"]=="PASS_FULL_ENTRY_APPLICATION_MODEL" and q["passed"]>=16 and
         tr["status"]=="PASS_ENTRY_HANDLER_DIRECT_NO_NETWORK" and tr["passed"]>=8 and c["passed"]==14,
         "FULL_AVAILABLE_EVIDENCE_REQUIRED")
    need(q["entry_sha256"]==tr["checked_entry_sha256"]==report["full_active_entry_sha256"]==h((app/"START_RU.html").read_bytes()) and
         q["gate_sha256"]==c["integrated_script_sha256"]==report["editor_gate_sha256"]==h((app/"editor_ui.js").read_bytes()),"TEST_BUILD_IDENTITY")
    need(tr["checked_serve_sha256"]==report["runtime_serving_source_sha256"]==h((app/"serve.py").read_bytes()),"SERVE_PIN_REAL_ENTRY")
    need(all(h((app/n).read_bytes())==sha for n,sha in report["preexisting_executable_components_exact_sha256"].items()),"NATIVE_DEPENDENCIES_UNCHANGED")
    pack={f.relative_to(app).as_posix():f.read_bytes() for f in app.rglob("*") if f.is_file()}
    need(not set(pack)&{"motronic.bin","mask.bin","B25_STOCK.bin"} and not [n for n,b in pack.items() if n.endswith(".bin") and b],
         "NO_FIRMWARE_INCLUDED")
    report2={"schema":"motronicstudio.v1.integrated.full_application_offline_qa.v1",
             "full_entry_ui_count":q["passed"],"strict_entry_handler_count":tr["passed"],"integrated_gate_count":c["passed"],
             "evidence_sha256":{"ui":h(ui),"handler":h(handler),"gate":h(cand)},
             "pretend_browser_or_guest":False,"normal_GUI":"NOT_RUN","runtime_actuator_or_ECU":"NOT_RUN",
             "scope":"Host UI through assembled entry used in launcher, pure return routing doubles and synthetic data. Existing VM, filesystem capabilities and checksum guards unchanged. No physical execution."}
    pack.update({"evidence/UI_Full_Entry_Regression.json":ui,"evidence/Entry_Handler_Regression.json":handler,
                 "evidence/Integrated_Gate_Regression.json":cand,"Release_Verification.json":pretty(report2)})
    pack["SHA256SUMS.txt"]=checksum(pack,"SHA256SUMS.txt")
    put_zip(a.output,pack,EXEC)
    print(pretty({"path":str(a.output),"bytes":Path(a.output).stat().st_size,"sha256":h(Path(a.output).read_bytes()),
                  "entry_sha256":report["full_active_entry_sha256"],"count":len(pack),"verify":report2}).decode())

def put_zip(path,contents,execute=()):
    with ZipFile(path,"x",compression=ZIP_DEFLATED,compresslevel=9) as z:
        for n,b in sorted(contents.items()):
            f=ZipInfo(n,(1980,1,1,0,0,0));f.compress_type=ZIP_DEFLATED;f.create_system=3
            f.external_attr=(0o100500 if n in execute else 0o100644)<<16;z.writestr(f,b)
    with ZipFile(path) as z:
        need(z.namelist()==sorted(contents) and z.testzip() is None and
             all(z.read(n)==b for n,b in contents.items()),"REOPEN_RELEASE_MATCH")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    g=p.add_subparsers(required=True)
    s=g.add_parser("stage")
    for k in ("base","active","candidate","readme","output"):s.add_argument("--"+k,required=True)
    s.set_defaults(run=stage)
    s=g.add_parser("finalize")
    for k in ("app","ui","entry","gate","output"):s.add_argument("--"+k,required=True)
    s.set_defaults(run=finalize)
    args=p.parse_args()
    args.run(args)
