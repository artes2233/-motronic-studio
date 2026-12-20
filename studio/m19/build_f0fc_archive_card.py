"""Add only a read-only M10 F0FC card to the exact RPM A/B/A Full Online panel."""
from pathlib import Path
import argparse,json,zipfile
from f0fc_archive import H,load,canon

BASE="4f220c4b0649b497b3d439e264df88e732ca1234f66cb83ecc411c43b49476f1"
HTML="b14e4f63d589f479bf856335b7d82d1d6e9f65473d4ec6be8c6b5e555d122079"
HOST="b7a0bb338efd38189af7077050334362c7838b33d9be6382bacdb07e56dc56c4"
ROOT=Path(__file__).resolve().parent
KEEP=("observer","run405.py","full_journal_shared.py","native_ui_window_shared.py","f20a_lesson.py","f8ca_lesson.py",
      "adc2_profile.py","adc2_bench_v1.json","rpm_profile.py","rpm2500_bench_v1.json","rpm_aba_profile.py",
      "rpm_aba_plan.py","rpm_aba_config.json","rpm_aba_input_tape.csv","rpm_aba_schedule_audit.json",
      "fresh_bridge.py","input_capabilities.json","audit_input_capabilities.py","f8ca_install_receipt.json")
MATERIAL=("f20a_material/","f8ca_material/","f8ca_archive/","rpm_reference_2000/")

def one(s,b,a):
    if s.count(b)!=1:raise ValueError("NONUNIQUE_PATCH_ANCHOR:"+repr(b[:80]))
    return s.replace(b,a,1)

def evidence_html(blob,d):
    if H(blob)!=HTML:raise ValueError("EXACT_RPM_ABA_PAGE_REQUIRED")
    h=blob.decode("utf-8")
    x='<option value="F8CA">F8C4 / F8CA · закреплённый опыт чтения</option>'
    h=one(h,x,x+'\n<option value="F0FC">F0FC / F13A · архив M10, только чтение</option>')
    h=one(h,"<summary>F8CA: A / B / после снятия (архив)</summary>",
      '<summary id="lessonArchiveCaption">Архивное доказательство</summary>')
    js=one((ROOT/"f0fc_archive_card.js").read_text(encoding="utf-8"),"__COMPILED_F0FC_ARCHIVE__",
           canon(d).decode("ascii").strip())
    h=one(h,"const ExperimentEvidence=(()=>{",js+"\nconst ExperimentEvidence=(()=>{")
    x="F8CA:Object.freeze({id:'F8CA',tag:'ARCHIVED_MODEL_EVIDENCE_ONLY',index:99,header:'F8C4',body:'F8CA',slot:'F994'})"
    h=one(h,x,x+",\n   F0FC:Object.freeze({id:'F0FC',tag:'ARCHIVED_M10_NATIVE_READ_ONLY',index:27,header:'F0FC',body:'F11C',slot:'F904'})")
    x="    F8CA:Object.freeze({key:'F8CA',name:'F8C4 / F8CA',contract:F8CALessonContract,"
    h=one(h,x,"    F0FC:Object.freeze({key:'F0FC',name:'F0FC / F13A',contract:null,\n"
      "      scope:'M10: архивный нативный путь B25, только чтение. F13A [2,6] у F0FC при CD33 / D2=97, вызов 132. Новый B и возврат ещё не квалифицированы.'}),\n"+x)
    h=one(h,"return allowLocal&&!!recipe&&ExperimentEvidence.bound(","return allowLocal&&!!recipe?.contract&&ExperimentEvidence.bound(")
    h=one(h,"    if(!driver)return 'Опыт вне закреплённого списка. Запуск запрещён.';",
      """    if(!driver)return 'Опыт вне закреплённого списка. Запуск запрещён.';
    if(!driver.contract)return 'F0FC / F13A открыт только как архив M10. Новый запуск недоступен.';""")
    h=one(h,"    $('lessonRun').hidden=!driver;","    $('lessonRun').hidden=!driver?.contract;")
    h=one(h,"    $('lessonRelease').hidden=!driver;","    $('lessonRelease').hidden=!driver?.contract;")
    h=one(h,"""    const f=driver?.key==='F8CA';
    $('lessonArchiveCard').hidden=!f;$('lessonArchiveCard').open=!!f;
    text('lessonArchiveEvidence',f?ExperimentEvidence.show():'');""",
      """    const f=driver?.key==='F8CA',m10=driver?.key==='F0FC';
    $('lessonArchiveCard').hidden=!f&&!m10;$('lessonArchiveCard').open=!!(f||m10);
    text('lessonArchiveCaption',m10?'F0FC / F13A: архивный нативный путь M10':'F8CA: A / B / после снятия (архив)');
    text('lessonArchiveEvidence',m10?F0FCArchiveCard.show():f?ExperimentEvidence.show():'');""")
    h=one(h,"    if(driver){\n      for(const key of [...driver.contract.SERIES,'markers']){",
      "    if(driver?.contract){\n      for(const key of [...driver.contract.SERIES,'markers']){")
    return h.encode("utf-8")

def take(base,proof):
    if base.stat().st_size>3*1024*1024 or H(base.read_bytes())!=BASE:raise ValueError("EXACT_RPM_ABA_ZIP_REQUIRED")
    d,assets=load(proof)
    with zipfile.ZipFile(base) as z:
        host=z.read("serve.py")
        if H(host)!=HOST:raise ValueError("EXACT_RPM_ABA_HOST_REQUIRED")
        h=evidence_html(z.read("START_RU.html"),d)
        files={k:z.read(k) for k in (*KEEP,*(n for n in z.namelist() if n.startswith(MATERIAL)))}
    return d,assets,h,host,files

def write(out,files):
    out.mkdir(exist_ok=False)
    for n,v in files.items():
        file=out/n;file.parent.mkdir(exist_ok=True,parents=True);file.write_bytes(v)
        if n in ("observer","f20a_material/map_qualified","f8ca_material/f8ca_vm_fixed","f13a_material/f13a_observer"):
            file.chmod(0o755)
    print(json.dumps({"runtime_members":len(files),"sha256":{k:H(v) for k,v in sorted(files.items())}},indent=2))

def build(base,proof,out):
    d,a,h,host,p=take(base,proof)
    s=one(host.decode("utf-8"),f'HTML_SHA="{HTML}"',f'HTML_SHA="{H(h)}"').encode()
    p.update({"START_RU.html":h,"serve.py":s,"f0fc_archive/evidence.json":canon(d)})
    p.update({"f0fc_archive/"+k:b for k,b in a.items()})
    for k in ("build_f0fc_archive_card.py","f0fc_archive.py","f0fc_archive_card.js"):
        p[k]=(ROOT/k).read_bytes()
    write(out,p)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("base","proof","destination"):p.add_argument(n,type=Path)
    a=p.parse_args();build(a.base,a.proof,a.destination)
