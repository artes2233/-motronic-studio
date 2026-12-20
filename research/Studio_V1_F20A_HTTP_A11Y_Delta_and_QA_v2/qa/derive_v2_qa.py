#!/usr/bin/env python3
"""Derive the deterministic QA harness only from pinned, previously tested source ZIPs."""
from argparse import ArgumentParser
import json
from pathlib import Path
from zipfile import ZipFile
from build_aria_overlay import pin,put,require

def apply_path(source, edits):
    text=source.decode()
    for old,new in edits:
        require(text.count(old)==1,"QA_EXACT_PATCH_ANCHOR:"+old[:100])
        text=text.replace(old,new,1)
    return text.encode()

def main():
    p=ArgumentParser(description=__doc__)
    for n in ("http01","integration","app","out"):
        p.add_argument("--"+n,required=True,type=Path)
    a=p.parse_args()
    pin(a.http01,"http01");pin(a.integration,"integration")
    build=json.loads((a.app/"Build_Receipt.json").read_bytes())
    a11y=build["a11y_member_sha256"]
    a.out.mkdir(exist_ok=False)
    with ZipFile(a.http01) as z:
        server=z.read("qa/memory_http_server.py")
        node=z.read("qa/user_entry_http.cjs")
        run=z.read("qa/run_loopback_qa.py")
    with ZipFile(a.integration) as z:
        for name in ("test_entry_handler_memory.py","test_full_studio_entry.cjs","test_ui_gate.cjs"):
            put(a.out/name,z.read(name))
    server=apply_path(server,[
      ('ROM_ID = "57302','A11Y_FILES = '+repr(a11y)+'\nROM_ID = "57302'),
      ('"incomplete_receipt","info_failure")','"incomplete_receipt","info_failure","context_switch")'),
      ('def pinned_members(path, candidate=None):','def pinned_members(path, candidate=None, release=None, release_sha=None):'),
      ('''    if candidate is not None:
        files={k:(candidate/k).read_bytes() for k in OVERLAY_FILES}
        need({k:sha(v) for k,v in files.items()}==OVERLAY_FILES,"UNKNOWN_UI_OVERLAY")
        need(files["serve.py"].replace(OVERLAY_FILES["START_RU.html"].encode(),MEMBERS["START_RU.html"].encode(),1)
             ==out["serve.py"],"NON_UI_TRANSPORT_DIFF")
        need(files["START_RU.html"].replace(files["editor_ui.js"].strip(),out["editor_ui.js"].strip(),1)
             ==out["START_RU.html"],"NON_EDITOR_PAGE_DIFF")
        out.update(files)
    need(out["START_RU.html"].count(out["editor_ui.js"].strip())==1,"INLINE_EDITOR_PIN")
    return out''',
'''    need((release is None)==(release_sha is None) and not (release and candidate),"CHOOSE_ONE_UI_SOURCE")
    variant="release_v0"
    files=None
    if candidate is not None:
        files={k:(candidate/k).read_bytes() for k in OVERLAY_FILES}
        keys={k:sha(v) for k,v in files.items()}
        need(keys==OVERLAY_FILES or keys==A11Y_FILES,"UNKNOWN_UI_OVERLAY")
        variant="http01_reference" if keys==OVERLAY_FILES else "a11y_candidate"
    if release is not None:
        need(sha(release.read_bytes())==release_sha,"PACKAGED_RELEASE_CHANGED")
        with ZipFile(release) as z:
            f={n:z.read(n) for n in MEMBERS}
        need({k:sha(f[k]) for k in A11Y_FILES}==A11Y_FILES,"PACKAGED_RELEASE_UI_PIN")
        need(all(f[k]==out[k] for k in MEMBERS if k not in A11Y_FILES),"PACKAGED_RELEASE_NON_UI_PIN")
        files={k:f[k] for k in A11Y_FILES}
        variant="a11y_release"
    if files is not None:
        need(files["serve.py"].replace(sha(files["START_RU.html"]).encode(),MEMBERS["START_RU.html"].encode(),1)
             ==out["serve.py"],"NON_UI_TRANSPORT_DIFF")
        need(files["START_RU.html"].replace(files["editor_ui.js"].strip(),out["editor_ui.js"].strip(),1)
             ==out["START_RU.html"],"NON_EDITOR_PAGE_DIFF")
        out.update(files)
    need(out["START_RU.html"].count(out["editor_ui.js"].strip())==1,"INLINE_EDITOR_PIN")
    return out, variant'''),
      ('''        elif op=="restore":
            need(self.phase=="ACTIVE","QA_CANNOT_RESTORE_IN_PHASE")
            self.cell.store(86,85,"EXPLICIT_RESTORE_FIXTURE")''',
'''        elif op in ("restore","loss"):
            need(self.phase=="ACTIVE" and (op=="restore" or self.case=="context_switch"),"QA_CANNOT_RESTORE_IN_PHASE")
            why="EXPLICIT_RESTORE" if op=="restore" else "CONTROL_LOST"
            self.cell.store(86,85,"EXPLICIT_RESTORE_FIXTURE" if op=="restore" else "QA_CONTEXT_LOSS_IN_MEMORY_ONLY")'''),
      ('''"why":"EXPLICIT_RESTORE"},''','''"why":why},'''),
      ('''"applied":True,"rollback_reason":"EXPLICIT_RESTORE",''','''"applied":True,"rollback_reason":why,'''),
      ('''            # Cleanup/loss transport is not part of this harness.''','''            # There is no device transport, even for the application's loss endpoint.'''),
      ('''    p.add_argument("--candidate",type=Path)
    a=p.parse_args()
    members=pinned_members(a.runtime,a.candidate)''',
'''    p.add_argument("--candidate",type=Path)
    p.add_argument("--release",type=Path)
    p.add_argument("--release-sha")
    a=p.parse_args()
    members,variant=pinned_members(a.runtime,a.candidate,a.release,a.release_sha)'''),
      ('''             variant="ui_overlay" if a.candidate else "release_v0")''','''             variant=variant,packaged_release_sha256=a.release_sha)''')
    ])
    jpins=repr(a11y["START_RU.html"])+","+repr(a11y["editor_ui.js"])
    node=apply_path(node,[
      (''' ui_overlay:['0f633cbdd45cfb3207504b8ca6be7e75087d3cd2161bd43bef127fc33f99fa1f','55e50d24afc8b1966090e25a0b04004767ba6ba8598ba8020080f6ba6c72a024']''',
       ''' http01_reference:['0f633cbdd45cfb3207504b8ca6be7e75087d3cd2161bd43bef127fc33f99fa1f','55e50d24afc8b1966090e25a0b04004767ba6ba8598ba8020080f6ba6c72a024'],
 a11y_candidate:['''+jpins+'''],
 a11y_release:['''+jpins+''']'''),
      ("const paths=new Set(['info','read','stage','apply','status','restore','receipt']);","const paths=new Set(['info','read','stage','apply','status','restore','receipt','loss']);"),
      ("return {$,saved,timers,globals:{document,window,Event","return {$,saved,timers,window,Event,globals:{document,window,Event"),
      ('''     grid_hidden:grid.hidden,actions_hidden:$('oneActions').hidden,
     evidence_hidden''',
'''     cell_title:b?.title??null,cell_observation:b?.dataset.observation??null,note:$('oneNote').textContent,
     grid_hidden:grid.hidden,actions_hidden:$('oneActions').hidden,
     evidence_hidden'''),
      ('''  A(!v.export_enabled&&!v.apply_enabled&&!v.restore_enabled,'unconfirmed proof controls left enabled');
  return capture(label);''',
'''  A(!v.export_enabled&&!v.apply_enabled&&!v.restore_enabled,'unconfirmed proof controls left enabled');
  A.equal(d.saved.length,0,'unconfirmed data was saved');
  return capture(label);'''),
      (''' A.equal($('oneState').dataset.phase,'MAP');A.equal($('oneCellF22C').textContent,'85');
 await click('oneCellF22C');''',
''' A.equal($('oneState').dataset.phase,'MAP');A.equal($('oneCellF22C').textContent,'85');capture('opened_static_table_before_read');
 await click('oneCellF22C');'''),
      ('''  if(['foreign','expired','mismatch'].includes(mode)){''',
'''  if(mode==='context_switch'){
    await period('ACTIVE');capture('before_context_switch');
    activeContext='existing_m405_lesson_starting_listener';
    d.window.dispatchEvent(new d.Event('m405-lesson-starting'));
    unknown('context_switch_immediate');
    A.match(readView().note,/нет подтверждённого/i);
    await until(()=>traffic.at(-1)?.op==='loss'&&traffic.at(-1).http_status===200,'local loss callback did not return');
    await wait(10);
    A.equal(traffic.at(-1).response_phase,'RESTORED'); // Model API only: must not reapply stale UI.
    unknown('context_switch_after_late_terminal_reply');
    A.deepEqual(route(),['info','read','stage','apply','status','loss']);
  }else if(['foreign','expired','mismatch'].includes(mode)){'''),
      (''' for(const v of snapshots){
   if((v.phase==='UNKNOWN'||v.phase==='ACTIVE')&&v.cell_aria_label?.endsWith('RAW 85'))
     if(!finding.some(f=>f.id==='F20A-HTTP-A11Y-01'))
       finding.push({id:'F20A-HTTP-A11Y-01',status:'CONFIRMED_DOM_ATTRIBUTE',
          defect:'Cell accessible name contains constant RAW 85 while numeric cell shows 86 or ?.',
          at_phase:v.phase,visible_cell:v.cell_text,aria_label:v.cell_aria_label});
 }''',
''' const access=snapshots.filter(v=>v.cell_text!==null).map(v=>{
   const getRaws=s=>[...String(s??'').matchAll(/(?:^|\\s)RAW\\s+(\\d+)/ig)].map(x=>x[1]);
   const all=[v.cell_aria_label,v.cell_title];
   const observed=v.phase==='UNKNOWN'?null:v.cell_text;
   const meaning=v.phase==='UNKNOWN'?/значение неизвестно/i:v.phase==='MAP'?/значение таблицы/i:/подтверждено RAW/i;
   const accepted=all.every(s=>typeof s==='string'&&meaning.test(s)&&
       (observed===null ? getRaws(s).length===0 : getRaws(s).length===1&&getRaws(s)[0]===observed))&&
       v.cell_observation===v.cell_text;
   return {label:v.label,phase:v.phase,visible:v.cell_text,aria:v.cell_aria_label,title:v.cell_title,
           expected_raw:observed,cell_observation:v.cell_observation,accepted};
 });
 if(access.some(v=>!v.accepted)){
   finding.push({id:'F20A-HTTP-A11Y-01',status:'CONFIRMED_DOM_ATTRIBUTE',
      defect:'Accessible name/tooltip does not track the observed value and its source.',
      failed:access.filter(v=>!v.accepted)});
 }'''),
      ("token_redacted:true,traffic,snapshots,findings:finding}","token_redacted:true,traffic,snapshots,accessibility_states:access,findings:finding}")
    ])
    run=apply_path(run,[
      ("import CASES, MODE, MEMBERS, OVERLAY_FILES, RUNTIME_ID, RUNTIME_SHA",
       "import CASES, MODE, MEMBERS, OVERLAY_FILES, A11Y_FILES, RUNTIME_ID, RUNTIME_SHA"),
      ('''CONTRACT="m31.studio.active_f20a.loopback_application_qa.v1"''','''CONTRACT="m31.studio.active_f20a.loopback_application_qa.v2"'''),
      ('''              "incomplete_receipt":86,"info_failure":85}[case]''','''              "incomplete_receipt":86,"info_failure":85,"context_switch":85}[case]'''),
      ('''    if case in ("success","drop_restore","info_failure"):''','''    if case in ("success","drop_restore","info_failure","context_switch"):'''),
      ('''        if case!="drop_restore":''','''        if case in ("success","info_failure"):'''),
      ('''    return {"case":case,"status":"DEFECT_REPRODUCED" if any(x["id"]=="F20A-HTTP-01" for x in ui["findings"]) else "PASS",''',
'''    return {"case":case,"status":"DEFECT_REPRODUCED" if ui["findings"] else "PASS",'''),
      ('''    p.add_argument("--candidate",type=Path,help="verified UI overlay only")''',
'''    p.add_argument("--candidate",type=Path,help="verified UI overlay only")
    p.add_argument("--release",type=Path,help="exact packed UI release, separate from the required legacy ZIP")
    p.add_argument("--release-sha")
    p.add_argument("--strict-aria",action="store_true",help="exit 2 after evidence if stale aria/title is observed")'''),
      ('''    cases=[]
    for case in (a.case,) if a.case else CASES:''','''    cases=[]
    need((a.release is None)==(a.release_sha is None) and not (a.release and a.candidate),"CHOOSE_ONE_UI_SOURCE")
    observed_build=None
    for case in (a.case,) if a.case else CASES:'''),
      ('''        if a.candidate:argv.extend(["--candidate",str(a.candidate.resolve(strict=True))])''',
'''        if a.candidate:argv.extend(["--candidate",str(a.candidate.resolve(strict=True))])
        if a.release:argv.extend(["--release",str(a.release.resolve(strict=True)),"--release-sha",a.release_sha])'''),
      ('''            c=audit_case(case,ui,trace)
            cases.append(c)''',
'''            c=audit_case(case,ui,trace)
            need(observed_build in (None,ui["build"]),"cross-suite source identity changed")
            observed_build=ui["build"]
            cases.append(c)'''),
      ('''      "tested_variant":{"name":"ui_overlay" if a.candidate else "release_v0",
                          "overlay_sha256":OVERLAY_FILES if a.candidate else None},''',
'''      "tested_variant":{"name":observed_build,"packaged_release_sha256":a.release_sha,
                         "overlay_sha256":OVERLAY_FILES if observed_build=="http01_reference"
                                          else A11Y_FILES if observed_build in ("a11y_candidate","a11y_release") else None},'''),
      ('''"graphical_browser":"NOT_RUN (direct cloud Chrome navigation returned net::ERR_CONNECTION_REFUSED; no proxy/external listen)",''',
''' "graphical_browser":"NOT_RUN (separate ordinary-browser QA not performed; earlier direct cloud loopback was unavailable)",'''),
      ('''    if a.strict_info and "F20A-HTTP-01" in findings:''',
'''    if a.strict_aria:
        checked=[c for c in cases if c["case"]=="drop_restore"]
        need(len(checked)==1 and checked[0]["dropped_responses"]==1 and checked[0]["ui_final"]=="UNKNOWN",
             "active/transport-loss aria scenario not executed")
        if "F20A-HTTP-A11Y-01" in findings:
            print("F20A-HTTP-A11Y-01: RED",flush=True)
            return 2
        print("F20A-HTTP-A11Y-01: GREEN",flush=True)
    if a.strict_info and "F20A-HTTP-01" in findings:''')
    ])
    for n,b in (("memory_http_server.py",server),("run_loopback_qa.py",run),("user_entry_http.cjs",node)):
        put(a.out/n,b)

if __name__=="__main__":
    main()
