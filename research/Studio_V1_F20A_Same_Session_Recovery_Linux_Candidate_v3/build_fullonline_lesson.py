"""One release from exact semantic UI and fixed F20A adapter. No VM run during build."""
import argparse
import io
import json
import os
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import f20a_lesson as lesson
import install_f20a_lesson as installer

HERE=Path(__file__).resolve().parent
SEM_UI_SHA="22978ff60c566394b4562b6b5193c062405529d2db5932f51a830361e3f66d63"
SEM_HTML="84f4f817588f39364d9c72a0d5c0e8dd8f9f32d22f7e9f2dd4919e68f357f8a4"
SEM_HOST="7e9ce614c45467ea70330d88c9c26e579ad713856d5ee48f321d57c4278f69dd"
ADAPTER_ZIP="29973ee4c79b3d06891d3341d03c1c43bffbea47f9f329a52f08a4894d4068b2"
ADAPTER_HOST="2fa50db3109ad94edc12d063e31fe368a7dcd8b9128d3147912fdb5cbb26bbb6"
INSTALLER_SHA="a22685f079e62614caeb61e58e7d43c7b5bd66e57da9bbc11719d2c213f486b8"
SEM_NONCE="""        page=page.replace('<script id="fullOnlineSemanticData"', '<script nonce="'+nonce+'" id="fullOnlineSemanticData"')\n"""
RUNTIME={
 "observer":"ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416",
 "fresh_bridge.py":"2a223eec873f9fb393201a05a0449848e49d4cc0b12b6c153367f212ba11fe32",
 "run405.py":"79115fe2045997a4b84b51b675c076e816194e2e08bf215efd8cb2e776488af7",
 "full_journal_shared.py":"4334871d0734791ab87616bf4e66897a1ad9a0d449353ecb241f3ad48dcb52e1",
 "native_ui_window_shared.py":"31bc2508f9637563de98dd89db96a40eb3d85dccea5bb66dc3cf3d2033c49224",
}


def sha(b):
    return sha256(b).hexdigest()


def need(ok,msg):
    if not ok:raise ValueError(msg)


def pinned(b,d,name):
    need(sha(b)==d,"wrong provenance SHA-256: "+name)
    return b


def once(s,x,y):
    need(s.count(x)==1,"cannot apply patch to this input: "+repr(x[:120]))
    return s.replace(x,y,1)


def opened(path,pin):
    raw=lesson.sealed(path,4*1024*1024,pin)
    z=ZipFile(io.BytesIO(raw))
    need(len(set(z.namelist()))==len(z.namelist()),"duplicate published archive member")
    return z


def prefix(z):
    meta={}
    for n,h in (("verify_experiment.py",lesson.AUDITOR_SHA),("scenario.json",lesson.SCENARIO_SHA),
                ("input_tape.csv",lesson.TAPE_SHA),("map_qualified",lesson.WORKER_SHA)):
        meta[n]=pinned(installer.read_member(z,n),h,n)
    n="evidence/launch_receipts.json"
    raw=pinned(installer.read_member(z,n),lesson.ARCHIVE_RECEIPT_SHA,n)
    meta["qualification_launch_receipts.json"]=raw
    q=lesson.parse(raw)
    a,=(r for r in q["runs"] if r["label"]=="A")
    need(a["mode"]=="read_only" and a["exit"]==0 and a["worker_sha256"]==lesson.WORKER_SHA
         and set(a["files"])==lesson.NATIVE_FILES,"unexpected control receipt")
    for n in sorted(lesson.NATIVE_FILES):
        b=pinned(installer.read_member(z,"evidence/A/"+n),a["files"][n]["sha256"],n)
        need(len(b)==a["files"][n]["bytes"],"unexpected control CSV length")
        meta["archived_control/"+n]=b
    return {"f20a_material/"+n:b for n,b in meta.items()},a


def build(semantic_path,adapter_path,proof_path):
    with opened(semantic_path,SEM_UI_SHA) as z:
        html=pinned(z.read("START_RU.html"),SEM_HTML,"semantic START_RU").decode()
        server=pinned(z.read("serve.py"),SEM_HOST,"semantic local host").decode()
        runtime={n:pinned(z.read(n),v,n) for n,v in RUNTIME.items()}
    with opened(adapter_path,ADAPTER_ZIP) as z:
        for n,h in (("f20a_lesson.py",installer.ADAPTER_SHA),("install_f20a_lesson.py",INSTALLER_SHA)):
            orig=pinned(z.read(n),h,n)
            need((HERE/n).read_bytes()==orig,"build-time exact module not the published file "+n)
        adapter=z.read("f20a_lesson.py")
    with opened(proof_path,lesson.PROOF_SHA) as z:
        assets,old=prefix(z)
    pins={"manifestPins":lesson.info_pins(),"archiveLane":"archived-control-"+old["launcher_nonce"],
          "archiveReceiptSha":lesson.ARCHIVE_RECEIPT_SHA,"archiveMembers":old["files"],
          "archiveLibrary":lesson.ARCHIVE_LIBFILE,"archiveEnd":8164540}
    begin="  globalThis.MotronicNativeFresh.begin();\n  busy=true;"
    html=once(html,begin,"  window.dispatchEvent(new Event('m405-stock-starting'));\n"+begin)
    event="window.addEventListener('m405-archive-selected',()=>{"
    html=once(html,event,
        """window.addEventListener('m405-lesson-starting',()=>{
 if(busy||active){invalidate(false);txt('freshRunStatus','Штатный сеанс снят: выбран фиксированный урок F20A.');}
});
"""+event)
    marker='<details id="rawDemo">'
    html=once(html,marker,(HERE/"lesson_panel.html").read_text(encoding="utf-8")+marker)
    contract=once((HERE/"lesson_contract.js").read_text(encoding="utf-8"),"__COMPILED_F20A_PINS__",
                  json.dumps(pins,ensure_ascii=True,separators=(",",":"),sort_keys=True))
    ui=(HERE/"lesson_ui.js").read_text(encoding="utf-8")
    need("</script" not in (contract+ui).lower(),"unexpected code terminator")
    html=once(html,"</html>","<script>\n"+contract+"\n"+ui+"\n</script>\n</html>").encode()
    orig=once(once(server,SEM_NONCE,""),'HTML_SHA="'+SEM_HTML+'"','HTML_SHA="'+installer.PAGE_SHA+'"')
    base_host=pinned(installer.wiring(pinned(orig.encode(),installer.SERVE_SHA,"exact host preimage")),
                     ADAPTER_HOST,"exact released lesson host").decode()
    final_host=once(base_host,'HTML_SHA="'+installer.PAGE_SHA+'"','HTML_SHA="'+sha(html)+'"')
    final_host=once(final_host,"        page=page.replace('NAME_LOCAL_TOKEN_VALUE',self.server.token)",
                    SEM_NONCE+"        page=page.replace('NAME_LOCAL_TOKEN_VALUE',self.server.token)")
    return {"START_RU.html":html,"serve.py":final_host.encode(),**runtime,
            "f20a_lesson.py":adapter,**assets}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("semantic","adapter","proof","out"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    sources=build(a.semantic,a.adapter,a.proof)
    a.out.mkdir(mode=0o700)
    for n,raw in sources.items():
        f=a.out/n;f.parent.mkdir(exist_ok=True,parents=True)
        with f.open("xb") as h:h.write(raw)
        if f.name in ("observer","map_qualified"):os.chmod(f,0o500)
        print(sha(raw),n)


if __name__=="__main__":
    main()
