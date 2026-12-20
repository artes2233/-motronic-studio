/*M405_STUDIO_ONE_CELL_V1*/
'use strict';
(()=>{
const $=id=>document.getElementById(id);
const token=document.querySelector('meta[name="m405-local-token"]')?.content;
const cell={'map':'F20A','cell':'F22C','row0':2,'col0':3,
            'rom_sha256':M405.ROM,'mask_sha256':M405.MASK};
const labels={BASE_NATIVE:'До правки',APPLIED_NATIVE:'После применения',RESTORED_NATIVE:'После восстановления'};
const states={
 READY:'Считано из виртуального ЭБУ. Модель ждёт на контрольной точке.',
 STAGED:'Черновик 85 → 86 подготовлен. В модели всё ещё 85.',
 ACTIVE:'Применено: гость прочёл 86 и рассчитал новый результат. Можно вернуть 85.',
 RESTORED:'Модель снова прочла 85. Результат карты восстановлен.',
 CANCELLED:'Правка не применялась.',
 UNKNOWN:'Состояние не подтверждено. Старый результат не считается текущим.'
};
let run=null,profile=null,waiting=false,cellButton=null,context=0,stamps=[],recovery=null;
class MissingHttpReply extends Error {}
const recoveryCurrent=owner=>owner&&recovery===owner&&owner.epoch===context&&
    run?.phase==='UNKNOWN'&&run.run_id===owner.run_id;
const isActive=()=>run&&['READY','STAGED','ACTIVE'].includes(run.phase);
const set=(id,x)=>{$(id).textContent=x;};
const setState=(phase,msg)=>{$('oneState').dataset.phase=phase;set('oneState',msg||states[phase]||phase);};
async function ask(op,obj,extra={}){
 let src,b;
 try{
    src=await fetch('/api/f20a-edit/'+op,{
      method:'POST',mode:'same-origin',credentials:'omit',cache:'no-store',redirect:'error',
      headers:{'Content-Type':'application/json','X-Bench-Token':token},body:JSON.stringify(obj),...extra
    });
    b=await src.text();
 }catch{
    throw new MissingHttpReply('HTTP-ответ не получен.');
 }
 if(b.length>1024*64)throw Error('Слишком большой ответ.');
 const ret=M405.parse(b);
 if(!src.ok)throw Error(ret.error||'Запрос не подтверждён.');
 return ret;
}
function update(){
 const phase=run?.phase;
 $('oneOpen').disabled=waiting||!!isActive();
 if(cellButton){
   cellButton.disabled=waiting||!!isActive();
   const unknown=phase==='UNKNOWN'||$('oneState').dataset.phase==='UNKNOWN';
   const visible=unknown?'?':phase==='ACTIVE'?'86':'85';
   const confirmed=['READY','STAGED','ACTIVE','RESTORED','CANCELLED'].includes(phase);
   const evidence=unknown?'текущее значение неизвестно':(confirmed?'подтверждено RAW ':'исходное значение таблицы RAW ')+visible;
   const hint=cellButton.disabled?'':'. Начать чтение в VM';
   cellButton.textContent=visible;cellButton.dataset.observation=visible;
   cellButton.setAttribute('aria-label','F22C: '+evidence+hint);
   cellButton.title='CPU F22C · CD 45 / CB 32 · '+evidence+hint;
 }
 $('oneDraft').disabled=waiting||phase!=='READY';
 $('oneStage').disabled=waiting||phase!=='READY';
 $('oneApply').disabled=waiting||phase!=='STAGED';
 $('oneRestore').disabled=waiting||phase!=='ACTIVE';
 $('oneLoss').disabled=waiting||phase!=='ACTIVE';
 $('oneExport').disabled=waiting||!['RESTORED','CANCELLED'].includes(phase);
 const current=!!recoveryCurrent(recovery);
 $('oneRecover').hidden=!current;
 $('oneRecover').disabled=!current||waiting||!!recovery?.busy;
}
function append(el,tag,val){
 const x=document.createElement(tag); if(val!==undefined)x.textContent=String(val); el.append(x);return x;
}
function table(d){
 const g=$('oneGrid');g.replaceChildren();cellButton=null;
 const thead=append(g,'thead'), top=append(thead,'tr');
 append(top,'th','CD \u2216 CB');for(const v of d.axis_CB)append(top,'th',v);
 const body=append(g,'tbody');
 d.axis_CD.forEach((cd,i)=>{
   const row=append(body,'tr');append(row,'th',cd);
   d.axis_CB.forEach((cb,j)=>{
     const td=append(row,'td'),v=d.values[i*7+j];
     if(i===2&&j===3){
       const b=append(td,'button',v);b.type='button';b.id='oneCellF22C';
       b.onclick=()=>perform('read',cell);cellButton=b;
     }else{
       td.textContent=String(v);
       td.title='Только чтение';
     }
   });
 });
 g.hidden=false;
}
/* M405_UI_EVIDENCE_GATE_R1: display only; no new request or independent hardware read. */
function admitView(next,op,args){
 const fail=(why)=>{throw Error('Свидетельство правки не принято: '+why);};
 const n=(x)=>Number.isSafeInteger(x)&&x>=0;
 const hash=(x)=>typeof x==='string'&&/^[0-9a-f]{64}$/.test(x);
 const cfg=next?.logical_cell;
 if(next?.source!=='NATIVE_B25_VM_FIXED_OVERLAY'||next.rom_sha256!==M405.ROM||
    next.mask_sha256!==M405.MASK||typeof next.run_id!=='string'||!/^[0-9a-f]{32}$/.test(next.run_id)||
    !cfg||Object.entries(cell).some(([k,v])=>cfg[k]!==v)||
    !hash(next.worker_sha256)||!hash(next.tape_sha256)||
    next.device_write!==false||next.image_modified!==false||!Array.isArray(next.events))
    fail('чужой выпуск, карта или сеанс');
 if(args?.run_id&&next.run_id!==args.run_id)fail('чужой запуск');
 if(run?.run_id===next.run_id&&
   (run.worker_sha256!==next.worker_sha256||run.tape_sha256!==next.tape_sha256))
    fail('источник сеанса сменился');
 const phase=next.phase,e=next.events;
 if(phase==='UNKNOWN')return [];
 if(op==='read'&&phase!=='READY'||op==='stage'&&phase!=='STAGED'||
    op==='apply'&&!['ACTIVE','RESTORED'].includes(phase)||
    op==='restore'&&phase!=='RESTORED'||
    op==='receipt'&&!['CANCELLED','RESTORED'].includes(phase))
    fail('этап не совпал с запросом');
 const pre=['BASE_NATIVE','READY'], effect=['APPLIED_VIEW_READBACK','APPLIED_NATIVE'];
 const signatures={
   READY:pre,STAGED:pre,ACTIVE:[...pre,...effect],
   RESTORED:[...pre,...effect,'RESTORE_VIEW_READBACK','RESTORED_NATIVE','COMPLETE'],
   CANCELLED:[...pre,'NOT_APPLIED','RESTORED_NATIVE','COMPLETE']
 };
 const match=signatures[phase];
 if(!match||e.length!==match.length||!e.every((x,i)=>x?.event===match[i]))fail('неполный журнал');
 const value=(w,call,raw,q,calc,after,used)=>{
    const rr=w.native_reads;
    return w.call===call&&w.cd===45&&w.cb===35&&w.q8===q&&w.raw4663===calc&&w.raw44cc===after&&
      Array.isArray(rr)&&rr.length===2&&rr.every((x,i)=>x?.pc===[0x3703,0x3722][i]&&x.raw===raw&&n(x.tick))&&
      n(w.q_tick)&&n(w.form_tick)&&rr[0].tick>0&&rr[0].tick<rr[1].tick&&rr[1].tick<w.q_tick&&w.q_tick<w.form_tick&&
      (used?w.rawR8C===after&&n(w.r8c_tick)&&w.r8c_tick>w.form_tick:w.rawR8C===null&&w.r8c_tick===0);
 };
 const [base,ready]=e;
 if(!value(base,31,85,22456,87,515,true)||!n(ready.tick)||ready.tick<=base.r8c_tick||
    ready.profile_cell_raw!==85||ready.native_paused!==true)fail('нет исходного чтения ячейки');
 if(phase==='ACTIVE'||phase==='RESTORED'){
    const [, ,rb,apply]=e;
    if(!n(rb.tick)||rb.tick<ready.tick||rb.effective_raw!==86||rb.underlying_rom_raw!==85||
       !value(apply,33,86,22688,88,519,true)||rb.tick>=apply.native_reads[0].tick)
       fail('нет отдельного readback 86 и двух чтений расчётом');
 }
 if(phase==='RESTORED'||phase==='CANCELLED'){
    const end=e.at(-1),r=e.at(-2),rb=e.at(-3),active=phase==='RESTORED';
    if(!value(r,35,85,22456,87,516,false)||!n(rb.tick)||rb.tick>=r.native_reads[0].tick||
       (active?(rb.tick<e[3].r8c_tick||rb.effective_raw!==85||rb.underlying_rom_raw!==85):rb.tick<ready.tick)||
       next.native_rc!==0||end.success!==true||end.applied!==active||
       end.native_rom_check!==true||end.underlying_rom_immutable!==true||
       end.model_resets!==0||end.watchdog!==0||end.input_count!==3542||
       !n(end.tick)||end.tick<=r.form_tick||rb.why!==end.rollback_reason||
       !['EXPLICIT_RESTORE','CONTROL_LOST','LEASE_TIMEOUT'].includes(end.rollback_reason)||
       !hash(next.native_journal_sha256)||!hash(next.native_summary_sha256))
       fail('возврат ячейки и штатный конец не подтверждены');
 }
 return e.filter(x=>Object.hasOwn(labels,x.event));
}
function noEvidence(reason){
 run=run?{...run,phase:'UNKNOWN'}:{phase:'UNKNOWN'};
 $('oneEvidence').hidden=true;$('oneRows').replaceChildren();stamps=[];
 set('oneNote','Нет подтверждённого текущего чтения. Старые данные сняты.');
 setState('UNKNOWN',states.UNKNOWN+' '+(reason||''));
}
// Opening a new map retires any previous editor receipt before the HTTP request.
function startMapOpen(){
 context++;run=null;profile=null;cellButton=null;stamps=[];recovery=null;
 $('oneGrid').hidden=true;$('oneGrid').replaceChildren();
 $('oneEvidence').hidden=true;$('oneRows').replaceChildren();$('oneActions').hidden=true;
 set('oneIdentity','');set('oneChoice','Откройте карту и выберите выделенную ячейку F22C.');
 set('oneNote','');
 setState('LOADING','Открываю таблицу F20A…');
}
function show(newState,op,args){
 const samples=admitView(newState,op,args);
 if(run&&isActive()&&newState.run_id!==run.run_id)throw Error('Ответ другого запуска.');
 run=newState;
 if(run.phase==='UNKNOWN'){noEvidence('');return;}
 setState(run.phase);
 set('oneChoice','F22C · CD 45 / CB 32 · сеанс '+run.run_id.slice(0,8));
 $('oneActions').hidden=false;
 const out=$('oneRows');out.replaceChildren();
 stamps=samples;
 for(const x of stamps){
    const r=append(out,'tr');
    const t=x.native_reads.map(z=>z.tick+' (PC '+z.pc.toString(16).toUpperCase()+')').join(' / ');
    for(const v of [labels[x.event],x.native_reads[0].raw,x.q8,x.raw4663,x.raw44cc,x.rawR8C??'не наблюдалось',t])append(r,'td',v);
    r.dataset.event=x.event;
 }
 $('oneEvidence').hidden=stamps.length===0;
 const end=run.events.find(x=>x.event==='COMPLETE');
 if(run.phase==='RESTORED'&&end){
   const msg=end.rollback_reason==='EXPLICIT_RESTORE'?
     'Восстановление подтверждено двумя чтениями гостя.':
     'После потери управления VM автоматически вернула 85; подтверждение получено из нативного журнала.';
   set('oneNote',msg+' 44CC после возврата сравнивается отдельно: это не откат всей памяти.');
 }else if(run.phase==='ACTIVE'){
   set('oneNote','Квитанция этого VM-сеанса: активное представление 86 и два чтения расчётом. Периодический статус не перечитывает память.');
 }else set('oneNote','Исходный BIN остаётся 85. Все указанные такты принадлежат текущему виртуальному сеансу.');
}
// Only an explicit read-only status query, never the lost operation, resumes display.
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
    {epoch:c,run_id:run.run_id,evidence:run.events.map(row=>JSON.stringify(row)),busy:false}:null;
 try{
   const r=await ask(op,args);
   if(c!==context){
     if(r?.run_id)ask('loss',{run_id:r.run_id},{keepalive:true}).catch(()=>{});
     return;
   }
   if(op==='info'){
     if(!r.logical_cell||r.logical_cell.cell!=='F22C'||r.values.length!==42)throw Error('Профиль F20A не подтверждён.');
     profile=r;table(r);if(!run)setState('MAP','Таблица подтверждена. Выберите ячейку F22C для нового чтения в VM.');
     set('oneIdentity','B25 7951 · 6×7 RAW · точный ROM проверен.');
   }else show(r,op,args);
 }catch(e){
   if(c!==context)return;
   if(op!=='info'){
      noEvidence(e.message);
      if(lost&&e instanceof MissingHttpReply){
         recovery=lost;
         set('oneNote','Неясно, завершилось ли действие. Можно проверить только итог прежнего сеанса, без повтора.');
      }
   }else {
      set('oneNote','Новая таблица не открылась. Данные прежнего сеанса сняты.');
      setState('UNKNOWN',states.UNKNOWN+' '+e.message);
   }
 }finally{waiting=false;update();}
}
function releaseContext(){
 const oldRecovery=!!recovery;
 context++;recovery=null;
 if(isActive()){
    const run_id=run.run_id;
    ask('loss',{run_id},{keepalive:true}).catch(()=>{});
    run=null;$('oneEvidence').hidden=true;$('oneRows').replaceChildren();
    $('oneActions').hidden=true;stamps=[];
    set('oneChoice','F22C · CD 45 / CB 32 · контекст сменился');
    set('oneNote','Нет подтверждённого текущего чтения.');
    setState('UNKNOWN','Контекст сменился. Текущее значение или возврат не подтверждены.');
 }else if(oldRecovery){
    run=null;$('oneActions').hidden=true;
    set('oneChoice','F22C · контекст сменился');
    noEvidence('Квитанция прежнего сеанса больше не отображается.');
 }else if($('oneState').dataset.phase==='LOADING'){
    setState('UNKNOWN','Контекст сменился. Новая карта не открыта.');
 }
 update();
}
$('oneOpen').onclick=()=>perform('info',{});
$('oneStage').onclick=()=>run&&perform('stage',{run_id:run.run_id,...cell,original_raw:85,candidate_raw:Number($('oneDraft').value)});
$('oneApply').onclick=()=>run&&perform('apply',{run_id:run.run_id});
$('oneRestore').onclick=()=>run&&perform('restore',{run_id:run.run_id});
$('oneLoss').onclick=()=>run&&perform('loss',{run_id:run.run_id});
$('oneRecover').onclick=checkLostReply;

/* Bind export to the terminal already accepted by this UI, not just its run ID. */
function sameReceiptTree(a,b){
 if(Object.is(a,b))return true;
 if(!a||!b||typeof a!=='object'||typeof b!=='object'||Array.isArray(a)!==Array.isArray(b))return false;
 const keys=Object.keys(a);
 return keys.length===Object.keys(b).length&&keys.every(k=>Object.hasOwn(b,k)&&sameReceiptTree(a[k],b[k]));
}
function sameExportTerminal(accepted,next){
 return ['phase','native_journal_sha256','native_summary_sha256','qa_only','qa_origin']
   .every(k=>Object.is(accepted[k],next[k]))&&sameReceiptTree(accepted.events,next.events);
}
$('oneExport').onclick=async()=>{
 if(waiting||!run||!['RESTORED','CANCELLED'].includes(run.phase))return;
 const accepted=run, id=accepted.run_id, own=context;
 try{
   const x=await ask('receipt',{run_id:id});
   if(own!==context||run!==accepted)return;
   admitView(x,'receipt',{run_id:id});
   if(!sameExportTerminal(accepted,x))throw Error('Итог квитанции отличается от уже подтверждённого.');
   const u=URL.createObjectURL(new Blob([JSON.stringify(x,null,2)+'\n'],{type:'application/json'}));
   const a=document.createElement('a');a.href=u;a.download='motronic-f20a-'+(x.run_id)+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);
 }catch(e){if(own===context&&run?.run_id===id)set('oneNote','Квитанция не сохранена: '+e.message);}
};
if(!/^[A-Za-z0-9_-]{43}$/.test(token||'')||!/^http:\/\/127\.0\.0\.1:\d+$/.test(location.origin)){
 $('oneOpen').disabled=true;setState('UNKNOWN','Для нового опыта откройте страницу через локальный запуск Studio.');return;
}
for(const e of ['m405-archive-selected','m405-stock-starting','m405-lesson-starting','pagehide'])window.addEventListener(e,releaseContext);
setInterval(()=>{if(isActive()&&!waiting)perform('status',{run_id:run.run_id});},1700);
update();
})();
