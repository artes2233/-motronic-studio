#!/usr/bin/env python3
"""Build an isolated F20A UI reconciliation candidate from the exact published v2 ZIP."""
from argparse import ArgumentParser
from hashlib import sha256
import json,re
from pathlib import Path
from zipfile import ZipFile

BASE_ID="libfile_fde3_f-80131af7944481918b9bbcba59a089c6_95bc02ee52f081919164aa33f980b9a6"
BASE_SHA="2299f3d5adf8d5fdf8367fed1ffbf85a61623bf7b1374750011cf424a82c7387"
QA_SHA="faa43469feed887677bdad3bd12d8aeda71d8fadbfcb3566635a2f2fc71c23cb"
BASE_KNOWN={
 "START_RU.html":"65ab18f33ba95778b8bfda378dfb1c8c258b83321368c04cb45fc4b3d7f194e9",
 "editor_ui.js":"2d434bba9c9f08ffea8e28a6a2f66e529e5678ba59e342e7cfb81eb22db5fe08",
 "serve.py":"2fb7bf61d28f9b9144d5ab09fe87d55ee75b30d3f5757f0e639e12e9fd3f52e6",
 "live_f20a.py":"f458d0d98ec6efba12ef78d589443c3662c9b672c324172ff2bc82c7afeeb0d8",
}
NAMES=("START_RU.html","editor_ui.js","editor_panel.html","serve.py")
def digest(b):return sha256(b).hexdigest()
def enc(x):return (json.dumps(x,ensure_ascii=False,indent=2,sort_keys=True)+"\n").encode()
def require(x,why):
    if not x:raise ValueError(why)
def pin(path,expected):
    require(path.is_file() and digest(path.read_bytes())==expected,"EXACT_ZIP_REQUIRED")
def patch(b,old,new):
    old=old.encode() if isinstance(old,str) else old
    new=new.encode() if isinstance(new,str) else new
    require(b.count(old)==1,"PATCH_EXACT_ANCHOR:"+str(old[:82]))
    return b.replace(old,new,1)
def write(path,b):
    with path.open("xb") as f:f.write(b)

def build(path):
    pin(path,BASE_SHA)
    with ZipFile(path) as z:
        require(z.testzip() is None and all(digest(z.read(k))==h for k,h in BASE_KNOWN.items()),"BASE_MEMBERS")
        d={k:z.read(k) for k in NAMES}
        parents=json.loads(z.read("Build_Receipt.json"))
        protected={k:digest(z.read(k)) for k in ("live_f20a.py","fresh_bridge.py","f20a_lesson.py",
                      "editor_vm/guard_offline.py","editor_vm/input_tape.csv","editor_vm/studio_one_actor")}
    base=d["editor_ui.js"]
    j=patch(base,
'''let run=null,profile=null,waiting=false,cellButton=null,context=0,stamps=[];''',
'''let run=null,profile=null,waiting=false,cellButton=null,context=0,stamps=[],recovery=null;
class MissingHttpReply extends Error {}
const recoveryCurrent=owner=>owner&&recovery===owner&&owner.epoch===context&&
    run?.phase==='UNKNOWN'&&run.run_id===owner.run_id;''')
    j=patch(j,
''' const src=await fetch('/api/f20a-edit/'+op,{
   method:'POST',mode:'same-origin',credentials:'omit',cache:'no-store',redirect:'error',
   headers:{'Content-Type':'application/json','X-Bench-Token':token},body:JSON.stringify(obj),...extra
 });
 const b=await src.text();''',
''' let src,b;
 try{
    src=await fetch('/api/f20a-edit/'+op,{
      method:'POST',mode:'same-origin',credentials:'omit',cache:'no-store',redirect:'error',
      headers:{'Content-Type':'application/json','X-Bench-Token':token},body:JSON.stringify(obj),...extra
    });
    b=await src.text();
 }catch{
    throw new MissingHttpReply('HTTP-ответ не получен.');
 }''')
    j=patch(j,
''' $('oneExport').disabled=waiting||!['RESTORED','CANCELLED'].includes(phase);''',
''' $('oneExport').disabled=waiting||!['RESTORED','CANCELLED'].includes(phase);
 const current=!!recoveryCurrent(recovery);
 $('oneRecover').hidden=!current;
 $('oneRecover').disabled=!current||waiting||!!recovery?.busy;''')
    j=patch(j,
''' context++;run=null;profile=null;cellButton=null;stamps=[];''',
''' context++;run=null;profile=null;cellButton=null;stamps=[];recovery=null;''')
    j=patch(j,
'''async function perform(op,args){
 if(waiting||(op==='info'&&isActive()))return;
 if(op==='info')startMapOpen();
 const c=context;waiting=true;update();''',
'''// Only an explicit read-only status query, never the lost operation, resumes display.
async function checkLostReply(){
 const owner=recovery;
 if(!recoveryCurrent(owner)||owner.busy||waiting)return;
 owner.busy=true;update();
 try{
    const args={run_id:owner.run_id};
    const next=await ask('status',args);
    if(!recoveryCurrent(owner))return;
    admitView(next,'status',args);
    if(!['RESTORED','CANCELLED'].includes(next.phase)){
       set('oneNote','Итоговой квитанции этого сеанса пока нет. Статус не подтверждает возврат.');
       return;
    }
    if(!owner.evidence.every((old,i)=>old===JSON.stringify(next.events[i])))
       throw Error('Не совпала подтверждённая история этого сеанса.');
    show(next,'status',args);
    recovery=null;
    set('oneNote','Получена итоговая квитанция прежнего сеанса. Запрос статуса не повторял правку или возврат. '+$('oneNote').textContent);
 }catch(e){
    if(recoveryCurrent(owner))noEvidence(e.message);
 }finally{
    if(recovery===owner)owner.busy=false;
    if(context===owner.epoch)update();
 }
}
async function perform(op,args){
 if(waiting||(op==='info'&&isActive()))return;
 if(op==='info')startMapOpen();
 if(op==='read'&&recovery){context++;recovery=null;}
 const c=context;waiting=true;update();
 const eligible=(op==='apply'&&run?.phase==='STAGED')||(op==='restore'&&run?.phase==='ACTIVE');
 const lost=(eligible&&run?.run_id===args?.run_id)?
    {epoch:c,run_id:run.run_id,evidence:run.events.map(row=>JSON.stringify(row)),busy:false}:null;''')
    j=patch(j,
'''   if(op!=='info')noEvidence(e.message);
   else {''',
'''   if(op!=='info'){
      noEvidence(e.message);
      if(lost&&e instanceof MissingHttpReply){
         recovery=lost;
         set('oneNote','Неясно, завершилось ли действие. Можно проверить только итог прежнего сеанса, без повтора.');
      }
   }else {''')
    j=patch(j,
'''function releaseContext(){
 context++;
 if(isActive()){''',
'''function releaseContext(){
 const oldRecovery=!!recovery;
 context++;recovery=null;
 if(isActive()){''')
    j=patch(j,
''' }else if($('oneState').dataset.phase==='LOADING'){
    setState('UNKNOWN','Контекст сменился. Новая карта не открыта.');
 }''',
''' }else if(oldRecovery){
    run=null;$('oneActions').hidden=true;
    set('oneChoice','F22C · контекст сменился');
    noEvidence('Квитанция прежнего сеанса больше не отображается.');
 }else if($('oneState').dataset.phase==='LOADING'){
    setState('UNKNOWN','Контекст сменился. Новая карта не открыта.');
 }''')
    j=patch(j,"$('oneExport').onclick=async()=>{",
              "$('oneRecover').onclick=checkLostReply;\n$('oneExport').onclick=async()=>{")
    node='''<button id="oneRecover" aria-describedby="oneNote" type="button" hidden disabled>Проверить завершение сеанса</button>'''
    anchor='''<p id="oneState" role="status" aria-live="polite">Виртуальный сеанс ещё не запущен.</p>'''
    panel=patch(d["editor_panel.html"],anchor,anchor+"\n"+node)
    html=patch(d["START_RU.html"],d["editor_panel.html"].strip(),panel.strip())
    html=patch(html,base.strip(),j.strip())
    host=patch(d["serve.py"],digest(d["START_RU.html"]),digest(html))
    candidate={"START_RU.html":html,"editor_ui.js":j,"editor_panel.html":panel,"serve.py":host}
    reverse=patch(patch(html,j.strip(),base.strip()),panel.strip(),d["editor_panel.html"].strip())
    require(reverse==d["START_RU.html"],"UNRELATED_PAGE_DIFF")
    require(patch(host,digest(html),digest(d["START_RU.html"]))==d["serve.py"],"SERVING_SOURCE_METADATA_ONLY")
    scripts=lambda x:re.findall(rb"<script([^>]*)>(.*?)</script>",x,re.S)
    require(len(scripts(html))==10 and scripts(html)[:9]==scripts(d["START_RU.html"])[:9] and
          scripts(html)[-1][1].strip()==j.strip(),"EXACT_INLINE_EDITOR")
    r={"schema":"m31.studio.f20a.same_session_status_candidate.v1","base_library_id":BASE_ID,"base_zip_sha256":BASE_SHA,
       "base_members":{k:digest(v) for k,v in d.items()},
       "candidate_members":{k:digest(v) for k,v in candidate.items()},"pinned_read_only_protected_members":protected,
       "only_original_host_diff":"HTML_SHA literal metadata","unchanged_other_inline_blocks":9,
       "new_recovery_app_operation":"status (existing JSON request; run_id only)","candidate_not_stable_release":True,
       "no_firmware_no_ECU_no_real_backend_executed":True,"source_prior_build_schema":parents["schema"]}
    return candidate,r,d

def main():
    ap=ArgumentParser(description=__doc__)
    ap.add_argument("--base",required=True,type=Path);ap.add_argument("--out",required=True,type=Path)
    a=ap.parse_args()
    d,r,_=build(a.base)
    a.out.mkdir()
    for n,b in d.items():write(a.out/n,b)
    write(a.out/"Candidate_Receipt.json",enc(r))
    print(json.dumps(r,ensure_ascii=False))

if __name__=="__main__":
    main()
