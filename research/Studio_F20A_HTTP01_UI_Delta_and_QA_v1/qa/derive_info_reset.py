#!/usr/bin/env python3
"""Materialize only the F20A UI delta from the exact v0 release. No code from it is run."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

BASE_ZIP_SHA="54b3beab4ca57c2d23daedd29a1ac727471cc00d0fa347260d48a890709b490e"
BASE={"START_RU.html":"81f84d2dc95f9729f1ab0e5333d76a8ee7c4e1c1842f2dddc4ab5e35f1d6d7f6",
      "editor_ui.js":"6d6cdc6b9ebbf322864ece2aac6e87ade49b4f5e4a1636cbbb0937546fba62fd",
      "serve.py":"72157e480b3feba0c6bde167309aa8df466f8ceac6efc0edec2b39ff17f8f7dc"}
SCHEMA="m31.studio.f20a.info-reset-overlay.v1"

def sha(b):
    return hashlib.sha256(b).hexdigest()

def change(b,from_,to):
    if isinstance(from_,str):from_=from_.encode("utf-8")
    if isinstance(to,str):to=to.encode("utf-8")
    if b.count(from_)!=1:raise ValueError("UNEXPECTED_EXACT_SOURCE_ANCHOR")
    return b.replace(from_,to,1)

def output_from(runtime):
    if runtime.stat().st_size!=990172 or sha(runtime.read_bytes())!=BASE_ZIP_SHA:
        raise ValueError("EXACT_RELEASE_PIN_REQUIRED")
    with ZipFile(runtime) as az:
        src={n:az.read(n) for n in BASE}
    if {k:sha(v) for k,v in src.items()} != BASE:
        raise ValueError("EXACT_SOURCE_PINS_REQUIRED")
    old=src["editor_ui.js"]
    new=change(old,
'''function show(newState,op,args){''',
'''// Opening a new map retires any previous editor receipt before the HTTP request.
function startMapOpen(){
 context++;run=null;profile=null;cellButton=null;stamps=[];
 $('oneGrid').hidden=true;$('oneGrid').replaceChildren();
 $('oneEvidence').hidden=true;$('oneRows').replaceChildren();$('oneActions').hidden=true;
 set('oneIdentity','');set('oneChoice','Откройте карту и выберите выделенную ячейку F22C.');
 set('oneNote','');
 setState('LOADING','Открываю таблицу F20A…');
}
function show(newState,op,args){''')
    new=change(new,
'''async function perform(op,args){
 if(waiting)return;
 const c=context;waiting=true;update();''',
'''async function perform(op,args){
 if(waiting||(op==='info'&&isActive()))return;
 if(op==='info')startMapOpen();
 const c=context;waiting=true;update();''')
    new=change(new,
'''   if(op!=='info')noEvidence(e.message);
   else setState('UNKNOWN',e.message);''',
'''   if(op!=='info')noEvidence(e.message);
   else {
      set('oneNote','Новая таблица не открылась. Данные прежнего сеанса сняты.');
      setState('UNKNOWN',states.UNKNOWN+' '+e.message);
   }''')
    new=change(new,
'''    setState('UNKNOWN','Контекст сменился. Управление снято; при активной правке VM автоматически вернёт исходное значение.');
 }
 update();
}''',
'''    setState('UNKNOWN','Контекст сменился. Управление снято; при активной правке VM автоматически вернёт исходное значение.');
 }else if($('oneState').dataset.phase==='LOADING'){
    setState('UNKNOWN','Контекст сменился. Новая карта не открыта.');
 }
 update();
}''')
    new=change(new,
''' if(!run||!['RESTORED','CANCELLED'].includes(run.phase))return;
 try{
   const id=run.run_id, own=context;
   const x=await ask('receipt',{run_id:id});''',
''' if(waiting||!run||!['RESTORED','CANCELLED'].includes(run.phase))return;
 const id=run.run_id, own=context;
 try{
   const x=await ask('receipt',{run_id:id});''')
    new=change(new,
'''}catch(e){set('oneNote','Квитанция не сохранена: '+e.message);}''',
'''}catch(e){if(own===context&&run?.run_id===id)set('oneNote','Квитанция не сохранена: '+e.message);}''')
    html=change(src["START_RU.html"],old.strip(),new.strip())
    serve=change(src["serve.py"],BASE["START_RU.html"],sha(html))
    if change(html,new.strip(),old.strip())!=src["START_RU.html"]:
        raise ValueError("PAGE_CHANGED_OUTSIDE_SINGLE_EDITOR_BLOCK")
    if change(serve,sha(html),BASE["START_RU.html"])!=src["serve.py"]:
        raise ValueError("SERVING_CODE_CHANGED_OUTSIDE_DECLARED_PAGE_HASH")
    data={"START_RU.html":html,"editor_ui.js":new,"serve.py":serve}
    rec={"schema":SCHEMA,"base_zip_sha256":BASE_ZIP_SHA,"base_members":BASE,
         "overlay_members":{k:sha(v) for k,v in data.items()},"single_inline_editor_block":True,
         "serve_metadata_only":"HTML_SHA","transport_changed":False,"guest_executed":False}
    return data, rec, src

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--runtime",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    data,rec,_=output_from(a.runtime)
    a.out.mkdir()
    for k,v in data.items():
        with (a.out/k).open("xb") as f:f.write(v)
    with (a.out/"Candidate_Receipt.json").open("x",encoding="utf-8") as f:
        json.dump(rec,f,ensure_ascii=False,indent=2,sort_keys=True);f.write("\n")
    print(json.dumps(rec,ensure_ascii=False))

if __name__=="__main__":
    main()
