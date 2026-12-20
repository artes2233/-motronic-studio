// Optional manual ADC B25 VM inside the existing Full Online page. No live RPM or device IO.
(()=>{
'use strict';
const $=id=>document.getElementById(id);
const token=document.querySelector('meta[name="m405-local-token"]')?.content;
const local=/^[A-Za-z0-9_-]{43}$/.test(token||'')&&/^http:\/\/127\.0\.0\.1:\d+$/.test(location.origin);
if(!local)return;
$('pausedPanel').hidden=false;
const enabled=$('pausedModeMarker').value==='M405_PAUSED_UI_ENABLED';
const txt=(id,s)=>{$(id).textContent=s;};
if(!enabled){
 txt('pausedStatus','Ручной режим выключен. Включите его при запуске локального serve.py флагом --paused-lab.');
 return;
}
const PROFILE='B25_7951_MANUAL_ADC0_ADC2_FIXED_TIMING_VM_ONLY', START='motronic405-live-adc-start.v1',
 SESS='motronic405-live-adc-session.v1', RECEIPT='motronic405-live-adc-receipt.v1',
 MANIFEST='motronic405-live-adc-manifest.v1', ROOT='/api/mvp03/live-adc/',
 TAPE='eb0aaef85198e4921c34fd968437f1a7d06859d53ca20b5dfaa1fb42735e7e00',
 WORKER='db7896492b7f4e5bfc1406010757b331cf8a4181e8b28330407b36f51babed29',
 SOURCE='d6413869b223cd6c1aaba902dce1e024567167603755270294f1ab37ef5bbbf5', H=4321019;
const IDS=['job_id','run_id','launcher_nonce'], RUN=['profile','request_nonce',...IDS],
 PROC=['pid','parent_pid','kernel_start_ticks','exe_sha256'],
 STATE=['status','revision','pid','horizon','cycle','steps','pc_hex','native_seq','pending','applied_pairs','raw0','raw2','sample_seen','fingerprint'],
 HEAD=['schema','mode','profile','request_nonce',...IDS,'pause_nonce','initial_tape_sha256','process','state'],
 RECEIPT_FIELDS=['schema',...RUN,'process','manifest_sha256','export_sha256'];
const SHA=/^[a-f0-9]{64}$/, NONCE=/^[a-f0-9]{32}$/, PC=/^(0|[1-9a-f][0-9a-f]{0,3})$/;
const LIFE='observed/adc_lifecycle.csv', READ='observed/adc_result_reads.csv';
const need=(x,s)=>{if(!x)throw Error(s);};
const int=(x,a,b)=>Number.isSafeInteger(x)&&x>=a&&x<=b;
const plain=o=>o&&typeof o==='object'&&!Array.isArray(o);
const keys=(o,k)=>plain(o)&&Object.keys(o).length===k.length&&k.every(n=>Object.hasOwn(o,n));
const pick=(o,ks)=>Object.fromEntries(ks.map(k=>[k,o[k]]));
const eq=(a,b,k)=>k.every(n=>a[n]===b[n]);
const stable=x=>Array.isArray(x)?'['+x.map(stable).join(',')+']':plain(x)?
 '{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+stable(x[k])).join(',')+'}':JSON.stringify(x);
const same=(a,b)=>stable(a)===stable(b);
const nonce=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),x=>x.toString(16).padStart(2,'0')).join('');
const idShape=o=>/^liveadcjob-[a-f0-9]{32}$/.test(o.job_id)&&/^liveadcrun-[a-f0-9]{32}$/.test(o.run_id)&&
 /^[a-f0-9]{48}$/.test(o.launcher_nonce);
const procShape=o=>keys(o,PROC)&&PROC.slice(0,3).every(k=>int(o[k],1,Number.MAX_SAFE_INTEGER))&&o.exe_sha256===WORKER;
const auth=a=>({...pick(a.data,IDS),revision:a.data.state.revision,pause_nonce:a.data.pause_nonce});
const pausedState=(a,b)=>eq(a,b,STATE.filter(k=>!['pending','revision','status'].includes(k)));
const viewKeys={start:'Начинается локальный сеанс…',status:'Проверяю паузу…',advance:'VM идёт до следующей границы…',
 stage:'Проверяю и ставлю пару входов…',seal:'Проверяю нативный журнал…',export:'Проверяю SHA ZIP…',release:'Освобождаю сеанс…'};
let a=null,busy=false,epoch=0,quarantine=false;
const locked=()=>!!a||busy||quarantine;
globalThis.MotronicPausedUI=Object.freeze({locked});
function paint(){
 const s=a?.data.state, live=s&&s.status!=='SEALED', pending=!!s?.pending;
 const canStage=live&&!pending&&s.cycle>=250000&&s.cycle+1024<=H-200000&&a.stages.length<2&&
    (!a.stages.length||s.sample_seen===3);
 const canSeal=live&&!pending&&s.cycle>=H&&s.applied_pairs>=1&&s.applied_pairs===a.stages.length&&s.sample_seen===3;
 $('pausedStart').disabled=locked();
 $('pausedObserve').disabled=busy||quarantine||!live;
 $('pausedAdvance').disabled=busy||quarantine||!live||s.cycle>=H;
 $('pausedAdvanceTick').disabled=$('pausedAdvance').disabled;
 for(const id of ['pausedStage','pausedStageTick','pausedAdc0','pausedAdc2'])$(id).disabled=busy||quarantine||!canStage;
 $('pausedSeal').disabled=busy||quarantine||!canSeal;
 $('pausedRelease').disabled=busy||!a||quarantine;
 $('pausedRelease').textContent=a?.receipt?'Снять завершённый сеанс':'Прервать сеанс без экспорта';
 $('pausedExport').disabled=busy||quarantine||!a?.receipt;
 $('pausedReceipt').disabled=$('pausedExport').disabled;
 $('pausedEvidence').hidden=!a?.receipt;
 if(!s)txt('pausedState','');
 else txt('pausedState',[
  (s.status==='SEALED'?'Журнал этого сеанса запечатан':'VM на паузе')+' · '+a.data.run_id,
  'Такт '+s.cycle+' / '+H+' · шаг '+s.steps+' · PC '+s.pc_hex.toUpperCase()+' · последний native seq '+s.native_seq,
  'Текущий внешний код: ADC0 '+s.raw0+' · ADC2 '+s.raw2+' RAW10.',
  pending?'В очереди одна пара на такт '+a.pending?.target_model_cycle+'. Входы ещё не изменены.':
   s.applied_pairs?'Применено пар: '+s.applied_pairs+(s.sample_seen===3?'; VM считала оба кода.':' ; ещё нет обеих выборок.'):'Пары ещё не применялись.'
 ].join('\n'));
 window.dispatchEvent(new Event('m405-paused-ownership'));
}
function clearGraph(){
 const cv=$('pausedPlot');cv.getContext('2d')?.clearRect(0,0,cv.width,cv.height);
 $('pausedPoints').replaceChildren();txt('pausedDetail','');
}
function suggest(x){
 const s=x.data.state;
 if(s.status==='SEALED')return;
 if(s.cycle<H)$('pausedAdvanceTick').value=String(Math.min(H,Math.max(s.cycle+525001,(x.pending?.target_model_cycle??0)+198001)));
 if(!x.pending&&s.cycle>=250000&&s.cycle+1024<=H-200000&&x.stages.length<2){
   let t=Math.min(H-200000,s.cycle+193113);
   if(t%2===0)t--;
   $('pausedStageTick').value=String(t);
 }
}
async function http(op,data,asBytes=false){
 const r=await fetch(ROOT+op,{method:'POST',mode:'same-origin',cache:'no-store',credentials:'omit',redirect:'error',
    ...(globalThis.AbortSignal?.timeout?{signal:globalThis.AbortSignal.timeout(18000)}:{}),
    headers:{'Content-Type':'application/json','X-Bench-Token':token},body:JSON.stringify(data)});
 if(r.ok&&asBytes){
  const b=new Uint8Array(await r.arrayBuffer());need(b.byteLength<16777216,'Слишком большой ZIP.');return b;
 }
 const body=await r.text();need(body.length<6291456,'Слишком большой ответ.');
 const x=M405.parse(body);
 if(!r.ok){
  const err=new Error(x?.error||'Запрос отклонён');err.http=r.status;throw err;
 }
 return x;
}
function ack(op,obj,prior,req){
 const s=obj?.state, sealed=op==='seal';
 need(keys(obj,sealed?[...HEAD,'receipt','manifest','manifest_canonical']:HEAD)&&obj.schema===SESS&&obj.mode==='LOCAL_PAUSED_STOCK_B25_VM'&&
   obj.profile===PROFILE&&NONCE.test(obj.request_nonce)&&idShape(obj)&&NONCE.test(obj.pause_nonce)&&
   obj.initial_tape_sha256===TAPE&&procShape(obj.process)&&keys(s,STATE)&&
   s.horizon===H&&s.pid===obj.process.pid&&int(s.revision,0,20)&&int(s.cycle,0,H+128)&&int(s.steps,0,500000)&&
   PC.test(s.pc_hex)&&int(s.native_seq,1,100000)&&int(s.pending,0,1)&&int(s.applied_pairs,0,2)&&
   int(s.raw0,256,767)&&int(s.raw2,256,767)&&int(s.sample_seen,0,3)&&/^[a-f0-9]{16}$/.test(s.fingerprint),
   'Не подтверждены сеанс, процесс или граница VM.');
 if(!prior){
  need(op==='start'&&obj.request_nonce===req.request_nonce&&s.status==='READY'&&s.revision===0&&s.cycle===0&&s.steps===0&&
       s.pc_hex==='2080'&&s.native_seq===9&&s.raw0===433&&s.raw2===349&&s.applied_pairs===0&&s.pending===0&&s.sample_seen===0,
       'Начальный ответ не соответствует этому запросу.');
  return {data:obj,states:[s],stages:[],pending:null};
 }
 const o=prior.data,v=o.state;
 need(eq(obj,o,RUN)&&same(obj.process,o.process)&&s.revision===v.revision+1&&obj.pause_nonce!==o.pause_nonce&&
      !prior.usedNonces?.has(obj.pause_nonce),
      'Устарела ревизия или ответ от другого процесса.');
 need(s.status===(sealed?'SEALED':op==='stage'?'QUEUED':'PAUSED'),'Неожиданное состояние worker.');
 let queued=prior.pending;const stages=[...prior.stages];
 if(op==='advance'){
  const t=req.target_model_cycle,apply=queued&&queued.target_model_cycle<=s.cycle;
  need(t<=s.cycle&&s.cycle<=t+128&&s.steps>v.steps&&s.native_seq>=v.native_seq,'VM не подтвердила продолжение до цели.');
  if(apply){
   need(s.pending===0&&s.applied_pairs===v.applied_pairs+1&&s.raw0===queued.new_adc0&&s.raw2===queued.new_adc2,
        'Применённая пара не совпала с очередью.');
   queued=null;
  }else need(eq(s,v,['pending','applied_pairs','raw0','raw2']),'Обнаружено незаявленное изменение внешнего входа.');
 }else{
  need(pausedState(s,v)&&s.pending===v.pending+(op==='stage'?1:0),'Гостевое состояние изменилось во время паузы.');
  if(op==='stage'){
   queued={stage_revision:s.revision,...pick(req,['target_model_cycle','expected_old_adc0','expected_old_adc2','new_adc0','new_adc2'])};
   stages.push(queued);
  }
 }
 return {data:obj,states:[...prior.states,s],stages,pending:queued,
    usedNonces:new Set([...(prior.usedNonces??[]),o.pause_nonce,obj.pause_nonce])};
}
function sources(epoch,ch,stage,m){
 const t=stage?.target_model_cycle??0, raw=stage?.['new_adc'+ch]??(ch===0?433:349);
 const ap=epoch.apply, f=epoch.first, s=f?.sample, b=f?.busy, c=f?.complete, r=f?.high_read;
 const n=m.terminal.observer_events,end=m.terminal.terminal_tick;
 function source(x,k,sourcePath){
  return x?.native_kind===k&&x.source_member===sourcePath&&SHA.test(x.source_member_sha256)&&
    m.files?.[sourcePath]?.sha256===x.source_member_sha256&&int(x.source_line,2,100002)&&
    int(x.seq,1,n)&&int(x.cycles,0,end)&&PC.test(x.pc_hex);
 }
 need(epoch.requested_tick===t&&epoch.raw10===raw&&int(epoch.input_tape_line,3,m.terminal.input_tape_rows)&&int(epoch.count,1,2500)&&
  source(ap,'A',LIFE)&&ap.address_hex===String(ch)&&ap.value_raw===raw&&ap.aux===t&&
  ap.cycles>=t&&ap.cycles<=t+1024&&source(s,'S',LIFE)&&source(b,'B',LIFE)&&source(c,'C',LIFE)&&source(r,'R',READ)&&
  s.address_hex===(ch===0?'8':'a')&&s.pc_hex===(ch===0?'da4e':'dabe')&&s.value_raw===raw&&
  b.address_hex==='2'&&b.cycles-s.cycles===16&&c.address_hex==='2'&&c.value_raw===((raw<<6)|ch)&&
  [182,316].includes(c.cycles-s.cycles)&&r.address_hex==='3'&&r.pc_hex===(ch===0?'dabb':'dae4')&&r.aux===0&&
  r.value_raw===(raw>>2)&&int(r.cycles-c.cycles,1,64)&&ap.cycles<=s.cycles&&ap.seq<s.seq&&s.seq<b.seq&&b.seq<c.seq&&c.seq<r.seq,
  'ADC'+ch+': не совпадает цепочка нативных строк.');
 if(stage){
  const j=epoch.enqueue_apply_ledger;
  need(j?.stage_revision===stage.stage_revision&&j.actual_model_tick===ap.cycles&&j.raw10===raw&&j.seq===ap.seq&&j.pc_hex===ap.pc_hex&&
     int(j.ledger_line,2,10),'Не подтверждена связь очереди и применения пары.');
 }else need(ap.cycles===0&&!Object.hasOwn(epoch,'enqueue_apply_ledger'),'Неверная исходная эпоха.');
 return {channel:ch,epoch,sample:s};
}
async function acceptSeal(x){
 const obj=x.data,r=obj.receipt,s=obj.state;
 need(keys(r,RECEIPT_FIELDS)&&r.schema===RECEIPT&&eq(r,obj,RUN)&&same(r.process,obj.process)&&
   SHA.test(r.manifest_sha256)&&SHA.test(r.export_sha256)&&typeof obj.manifest_canonical==='string'&&
   await M405.sha(obj.manifest_canonical)===r.manifest_sha256,'Отдельная квитанция или SHA манифеста не совпали.');
 const m=M405.parse(obj.manifest_canonical), t=m.terminal, n=x.stages.length;
 need(same(m,obj.manifest)&&m.schema===MANIFEST&&eq(m,obj,RUN)&&same(m.process,obj.process)&&
   m.rom_sha256===M405.ROM&&m.mask_sha256===M405.MASK&&m.worker_sha256===WORKER&&m.worker_source_sha256===SOURCE&&
   m.initial_tape_sha256===TAPE&&m.files?.['initial_tape.csv']?.sha256===TAPE&&
   SHA.test(m.effective_tape_sha256)&&m.files?.['effective_tape.csv']?.sha256===m.effective_tape_sha256&&
   m.physical_measurement===false&&m.rpm_live_change===false&&m.raw_units_only===true&&m.transport==='NONE'&&
   same(m.pauses,x.states)&&int(n,1,2)&&s.applied_pairs===n&&t?.requested_horizon===H&&t.terminal_tick===s.cycle&&
   t.steps===s.steps&&t.observer_events===s.native_seq&&t.input_tape_rows===2060+2*n&&t.input_events_consumed===t.input_tape_rows,
   'График относится к другому сеансу, процессу, сценарию или последовательности пауз.');
 const points=[0,2].map(ch=>{
  const list=m.adc_epochs?.['adc'+ch];
  need(Array.isArray(list)&&list.length===n+1,'Не хватает подтверждённых эпох ADC'+ch+'.');
  return list.map((p,i)=>sources(p,ch,x.stages[i-1],m));
 });
 for(let i=1;i<=n;i++){
  const p=points[0][i].epoch,q=points[1][i].epoch;
  need(points[0][i-1].sample.cycles<p.apply.cycles&&points[1][i-1].sample.cycles<q.apply.cycles&&
       p.apply.cycles===q.apply.cycles&&q.apply.seq===p.apply.seq+1,'Два ADC не относятся к одной принятой паре.');
 }
 return {...x,receipt:r,points};
}
function detail(p,owner){
 if(a!==owner||!owner.receipt)return;
 const q=p.epoch, f=q.first;
 const row=(k,x)=>k+' seq '+x.seq+' · PC '+x.pc_hex.toUpperCase()+' · такт '+x.cycles+' · RAW '+x.value_raw+
    '\n  '+x.source_member+':'+x.source_line+' · SHA-256 '+x.source_member_sha256;
 txt('pausedDetail',['ADC'+p.channel+' · RAW10 '+q.raw10+' · входная лента, строка '+q.input_tape_line+
    ', запрос t '+q.requested_tick,row('Применение A',q.apply),row('Выборка S',f.sample),
    row('Busy B',f.busy),row('Завершение C',f.complete),row('Чтение R',f.high_read)].join('\n'));
}
function draw(x){
 clearGraph();
 const cv=$('pausedPlot'),ctx=cv.getContext('2d'),w=cv.width,h=cv.height/2,end=x.data.state.cycle;
 x.points.forEach((group,i)=>{
  const n=i*2;
  ctx.fillStyle='#203853';ctx.fillText('ADC'+n+' · RAW10 / модельные такты',12,i*h+14);
  for(const p of group){
   const t=p.sample.cycles,u=12+(w-24)*t/end,v=(i+1)*h-10-(h-29)*p.sample.value_raw/1023;
   ctx.fillStyle=i===0?'#145d8c':'#5b3d92';ctx.fillRect(u-3,v-3,6,6);
   const b=document.createElement('button');b.type='button';
   b.textContent='ADC'+n+' · '+p.sample.value_raw+' · S seq '+p.sample.seq+' · t '+t;
   b.onclick=()=>detail(p,x);$('pausedPoints').append(b);
  }
 });
 txt('pausedGraphInfo','График только этого завершённого сеанса: по одной подтверждённой выборке на эпоху (и связанное чтение). Нет интерполяции.');
}
async function discard(x){
 if(!x)return;
 try{
  const r=await http('release',auth(x));
  need(r.status==='released'&&eq(r,x.data,IDS),'Освобождение другого сеанса.');
 }catch(e){
  if(!e.http||e.message!=='PAUSE_NO_ACTIVE_SESSION')throw e;
 }
}
function invalidated(){
 if(!locked()||quarantine)return;
 const old=a;++epoch;a=null;clearGraph();
 txt('pausedStatus','Выбран архив. Закрываю ручной сеанс; новые точки в архив не попадают.');
 if(busy){paint();return;}
 busy=true;paint();
 discard(old).then(()=>txt('pausedStatus','Ручной сеанс закрыт. Открыт архив.')).catch(e=>{
  quarantine=true;txt('pausedStatus','Состояние неизвестно. Дождитесь завершения или перезапустите локальный сервер.');
 }).finally(()=>{busy=false;paint();});
}
function number(id,min,max){
 const s=$(id).value;need(/^(0|[1-9]\d{0,7})$/.test(s),'Введите целое число: '+id+'.');
 const n=Number(s);need(int(n,min,max),'Допустимо '+min+'–'+max+'.');return n;
}
function build(op,cur){
 if(op==='start')return {schema:START,profile:PROFILE,request_nonce:nonce()};
 const s=cur.data.state,v=auth(cur);
 if(op==='advance')return {...v,target_model_cycle:number('pausedAdvanceTick',s.cycle+1,H)};
 if(op==='stage'){
  const t=number('pausedStageTick',s.cycle+1024,H-200000),
      x=number('pausedAdc0',256,767),y=number('pausedAdc2',256,767);
  need(t%2===1,'Для этой модели укажите нечётный будущий такт.');
  need(x!==s.raw0&&y!==s.raw2,'Оба новых входа должны отличаться от текущих.');
  return {...v,target_model_cycle:t,expected_old_adc0:s.raw0,expected_old_adc2:s.raw2,new_adc0:x,new_adc2:y};
 }
 return v;
}
function save(n,b,mime){
 const click=document.createElement('a'),url=URL.createObjectURL(new Blob([b],{type:mime}));
 click.href=url;click.download=n;click.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
async function operation(op){
 if(busy||quarantine||(op==='start'?!!a:!a))return;
 let req;const prior=a,own=epoch;
 try{req=build(op,prior);}catch(e){txt('pausedStatus',e.message);return;}
 let verified=null;
 busy=true;paint();txt('pausedStatus',viewKeys[op]);
 if(op==='start')window.dispatchEvent(new Event('m405-pause-starting'));
 try{
  if(op==='export'){
   need(prior.receipt,'График и экспорт доступны после проверки журнала.');
   const b=await http(op,req,true);
   need(await M405.sha(b)===prior.receipt.export_sha256,'SHA ZIP не совпал.');
   if(own!==epoch){await discard(prior);return;}
   save('motronic-paused-'+prior.data.run_id+'.zip',b,'application/zip');
   txt('pausedStatus','ZIP сверён с отдельной квитанцией.');
   return;
  }
  const rsp=await http(op,req);
  if(op==='release'){
   need(rsp.status==='released'&&eq(rsp,prior.data,IDS),'Освобождение другого сеанса.');
   a=null;clearGraph();
   txt('pausedStatus',own===epoch?'Ручной сеанс освобождён.':'Архив открыт; ручной сеанс освобождён.');
   return;
  }
  verified=ack(op,rsp,prior,req);
  if(own!==epoch){await discard(verified);txt('pausedStatus','Ручной сеанс закрыт. Открыт архив.');return;}
  if(op==='seal'){
   const checked=await acceptSeal(verified);
   if(own!==epoch){await discard(verified);txt('pausedStatus','Ручной сеанс закрыт. Открыт архив.');return;}
   a=checked;draw(a);txt('pausedStatus','Нативный журнал подтверждён. Доступны график, ZIP и отдельная квитанция.');
  }else{
   a=verified;if(op!=='status')suggest(a);
   if(op==='stage'){$('pausedAdc0').value='';$('pausedAdc2').value='';}
   txt('pausedStatus',op==='stage'?'Пара в очереди. Нажмите «Продолжить до такта», чтобы VM дошла до изменения.':
      'Пауза подтверждена. Виртуальное время не идёт.');
  }
 }catch(e){
  if(verified){
   a=null;clearGraph();
   try{await discard(verified);}catch{quarantine=true;}
  }else if(e.http===409&&['PAUSE_NO_ACTIVE_SESSION','PAUSE_RELEASE_EXISTING_SESSION_FIRST','PAUSE_DUPLICATE_NONCE_OR_SESSION_CAP'].includes(e.message)){
   a=null;clearGraph();
  }else if(op==='export'&&own===epoch){
   // Read-only response cannot advance or rotate a known sealed revision.
  }else{
   a=null;clearGraph();quarantine=true;
  }
  txt('pausedStatus',quarantine?'Состояние сеанса неизвестно. Не повторяйте команду; дождитесь очистки или перезапустите локальный сервер.':
       'Отклонено: '+e.message);
 }finally{busy=false;paint();}
}
for(const [id,op] of Object.entries({pausedStart:'start',pausedObserve:'status',pausedAdvance:'advance',
 pausedStage:'stage',pausedSeal:'seal',pausedExport:'export',pausedRelease:'release'}))$(id).onclick=()=>operation(op);
$('pausedReceipt').onclick=()=>{
 if(a?.receipt&&!busy&&!quarantine)save('launcher-receipt-'+a.data.run_id+'.json',stable(a.receipt)+'\n','application/json');
};
window.addEventListener('m405-archive-selected',invalidated);
paint();
})();

