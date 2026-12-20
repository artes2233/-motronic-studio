'use strict';
(()=>{
const $=id=>document.getElementById(id);
const token=document.querySelector('meta[name="m405-local-token"]')?.content;
if(!/^[A-Za-z0-9_-]{43}$/.test(token||'')||!/^http:\/\/127\.0\.0\.1:\d+$/.test(location.origin))return;
const ids=['job_id','run_id','launcher_nonce'], recKeys=['schema',...ids,'manifest_sha256','export_sha256'];
const SHA=/^[0-9a-f]{64}$/;
let gen=0,winGen=0,active=null,selected=[],busy=false;
const txt=(id,s)=>{$(id).textContent=s;};
const need=(v,s)=>{if(!v)throw Error(s);};
const eq=(p,q,keys)=>keys.every(k=>p[k]===q[k]);
const stable=v=>Array.isArray(v)?'['+v.map(stable).join(',')+']':v&&typeof v==='object'?
  '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+stable(v[k])).join(',')+'}':JSON.stringify(v);
const take=(o,keys)=>Object.fromEntries(keys.map(k=>[k,o[k]]));
const exactId=o=>/^job-[a-f0-9]{32}$/.test(o.job_id)&&/^run-[a-f0-9]{32}$/.test(o.run_id)
                 &&/^[a-f0-9]{48}$/.test(o.launcher_nonce);
const request=(endpoint,data)=>fetch('/api/mvp03/'+endpoint,{method:'POST',mode:'same-origin',
 credentials:'omit',redirect:'error',cache:'no-store',
 headers:{'Content-Type':'application/json','X-Bench-Token':token},body:JSON.stringify(data)});
async function json(endpoint,data){
 const r=await request(endpoint,data);
 const x=await r.json();
 need(r.ok,x.error||'Запрос не выполнен');
 return x;
}
function save(name,data,mime){
 const a=document.createElement('a'),url=URL.createObjectURL(new Blob([data],{type:mime}));
 a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function clearPlot(){
 winGen++;selected=[];
 const cv=$('freshGraph');cv.getContext('2d').clearRect(0,0,cv.width,cv.height);
 txt('freshPoints','');
}
function invalidate(clearDetails=true){
 gen++;active=null;clearPlot();txt('freshInfo','');txt('freshCounters','');
 for(const k of ['freshZip','freshReceipt','freshPlot'])$(k).disabled=true;
 if(clearDetails)globalThis.MotronicNativeFresh.clear();
}
function number(id){
 const s=$(id).value;need(/^\d+$/.test(s),'Введите целый модельный такт');
 const v=Number(s);need(Number.isSafeInteger(v),'Такт вне диапазона');return v;
}
function draw(res,key){
 const a=res.series[key],cv=$('freshGraph'),ctx=cv.getContext('2d'),
   {start_model_cycle:from,end_model_cycle:to}=res.window;
 need(a&&a.returned_count===a.points.length,'Неверная выборка');
 ctx.clearRect(0,0,cv.width,cv.height);selected=[];
 const ps=a.points.filter(p=>Number.isSafeInteger(p.plot_raw));
 if(ps.length){
  const lo=Math.min(...ps.map(p=>p.plot_raw)),hi=Math.max(...ps.map(p=>p.plot_raw));
  ctx.fillStyle='#145d8c';
  for(const p of ps){
   const x=12+(p.cycles-from)*(cv.width-24)/Math.max(1,to-from);
   const y=cv.height-12-(p.plot_raw-lo)*(cv.height-24)/Math.max(1,hi-lo);
   ctx.fillRect(x-2,y-2,4,4);selected.push({x,seq:p.seq});
  }
 }
 const msg=a.raw_matching_count?(ps.length?'Показано '+ps.length+' из '+a.raw_matching_count+' зарегистрированных точек.':'Есть байты; числовое значение слова неизвестно.'):'Нет наблюдений в окне.';
 txt('freshInfo',msg+' Без интерполяции. MODEL_CYCLES / RAW.');
 const pre=$('freshPoints');pre.replaceChildren();
 for(const p of a.points.slice(0,24)){
  const btn=document.createElement('button');btn.type='button';btn.textContent='seq '+p.seq+' · '+p.cycles+' / '+(p.plot_raw??'UNKNOWN');
  btn.onclick=()=>globalThis.MotronicNativeFresh.at(p.seq);pre.append(btn);
 }
}
async function plot(){
 const a=active;
 clearPlot(); const requestId=winGen;
 if(!a)return;
 try{
  const from=number('freshFrom'),to=number('freshTo'),series=$('freshField').value;
  const obj=await json('window',{...a.ids,start:from,end:to,series,limit:400});
  if(active!==a||requestId!==winGen)return;
  need(eq(obj,a.receipt,recKeys)&&eq(obj.result.source,a.receipt,ids)
     &&obj.result.source.source_mode==='FRESH_STOCK_B25_VM'&&obj.result.validated_events===a.term.observer_events,
     'Окно другого прогона');
  draw(obj.result,series);
 }catch(e){if(a===active&&requestId===winGen)txt('freshInfo','Отклонено: '+e.message);}
}
async function run(){
 if(busy)return;
 invalidate();
 const turn=gen;
 try{
  const cfg=globalThis.MotronicFreshConfig();
  need(cfg.duration_model_cycles<=12000000,'Для нового прогона выберите 2–12 млн модельных тактов');
  busy=true;$('freshRun').disabled=true;
  txt('freshRunStatus','Выполняется оригинальная B25 в локальной VM…');
  const obj=await json('run',cfg);
  if(turn!==gen)return;
  need(obj.schema==='motronic405-fresh-receipt.v1'&&obj.mode==='FRESH_STOCK_B25_VM'
     &&exactId(obj)&&SHA.test(obj.manifest_sha256)&&SHA.test(obj.export_sha256)
     &&await M405.sha(obj.manifest_canonical)===obj.manifest_sha256,'Квитанция нового запуска не подтверждена');
  if(turn!==gen)return;
  const m=M405.parse(obj.manifest_canonical);
  const [cfgHash,tapeHash]=await Promise.all([M405.sha(stable(cfg)+'\n'),M405.sha(M405.tape(cfg))]);
  if(turn!==gen)return;
  need(eq(m,obj,ids)&&m.source_mode===obj.mode&&m.rom_sha256===M405.ROM&&m.mask_sha256===M405.MASK&&
       m.worker_sha256==='ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416'&&
       m.physical_measurement===false&&m.scenario_sha256===cfgHash&&m.input_tape_sha256===tapeHash,
       'Сценарий, профиль или принадлежность не совпадает');
  const a={receipt:take(obj,recKeys),ids:take(obj,ids),term:m.terminal,mode:obj.mode};
  active=a;$('freshControls').hidden=false;
  const step=m.native_observations.adc0_step_receipts.find(s=>s.target_tick>0);
  const anchor=step?.apply_tick??0;
  $('freshFrom').value=String(Math.max(0,anchor-50_000));
  $('freshTo').value=String(Math.min(a.term.terminal_tick,anchor+200_000));
  txt('freshCounters',a.ids.run_id+' · NEW_STOCK_VM\n'+
   'Входные события: '+a.term.input_events_consumed+'/'+a.term.input_tape_rows+'\n'+
   'События наблюдателя: '+a.term.observer_events+'\n'+
   'Пассивные снимки: '+a.term.trace_rows+'\n'+
   'Запрос / фактический конец: '+a.term.requested_horizon+' / '+a.term.terminal_tick+' (+'+a.term.overshoot_ticks+')');
  const provider={mode:a.mode,events:a.term.observer_events,async at(seq,cancel){
   const x=await json('event',{...a.ids,seq});
   need(a===active&&!cancel()&&eq(x,a.receipt,recKeys)&&eq(x.event,a.receipt,ids)&&x.event.seq===seq&&x.event.source_mode===a.mode,
      'Событие относится к другому запросу');
   return x;
  }};
  globalThis.MotronicNativeFresh.use(provider);
  for(const id of ['freshZip','freshReceipt','freshPlot'])$(id).disabled=false;
  txt('freshRunStatus','Новый прогон завершён. Журнал, окно и экспорт доступны в разделе 3.');
  await plot();
 }catch(e){if(turn===gen){invalidate();txt('freshRunStatus','Прогон не подтверждён: '+e.message);}}
 finally {busy=false;$('freshRun').disabled=false;}
}
$('freshRun').hidden=false;$('freshExample').hidden=false;
$('freshExample').onclick=()=>{
 invalidate();
 globalThis.MotronicFreshConfig({
  schema:'motronic405-bench-v1',rpm_nominal:2000,adc_raw10:[400,222,333,444,555,666,777,888],
  phase_enabled:true,duration_model_cycles:10123459,
  steps:[{cycle:2711359,adc_channel:0,raw10:681},{cycle:6381125,adc_channel:0,raw10:400}]});
 txt('freshRunStatus','Пример заполнен. Можно изменить параметры перед запуском.');
};
$('freshRun').onclick=run;$('freshPlot').onclick=plot;$('freshField').onchange=plot;
$('freshGraph').onclick=e=>{
 const cv=$('freshGraph'),rect=cv.getBoundingClientRect();if(!selected.length||rect.width<=0)return;
 const x=(e.clientX-rect.left)*cv.width/rect.width;
 let best=selected[0];for(const a of selected)if(Math.abs(a.x-x)<Math.abs(best.x-x))best=a;
 return globalThis.MotronicNativeFresh.at(best.seq);
};
$('freshZip').onclick=async()=>{
 const a=active;if(!a)return;
 try{
  const r=await request('export',a.ids);need(r.ok,'Сеанс экспорта истёк');
  const b=new Uint8Array(await r.arrayBuffer());need(b.byteLength<=16*1024*1024&&await M405.sha(b)===a.receipt.export_sha256,'SHA экспорта не совпадает');
  if(a===active)save('motronic-'+a.ids.run_id+'.zip',b,'application/zip');
 }catch(e){if(a===active)txt('freshInfo','Экспорт отклонён: '+e.message);}
};
$('freshReceipt').onclick=()=>{const a=active;if(a)save('launcher-receipt-'+a.ids.run_id+'.json',JSON.stringify(a.receipt,null,2)+'\n','application/json');};
document.addEventListener('input',e=>{
 if(/^(rpm|duration|phase|steps|adc[0-7])$/.test(e.target?.id||'')&&(busy||active)){
   invalidate();txt('freshRunStatus','Сценарий изменён. Нужен новый запуск.');
 }
});
document.addEventListener('m405-scenario-configured',()=>{
 if(busy||active){invalidate();txt('freshRunStatus','Сценарий изменён. Нужен новый запуск.');}
});
window.addEventListener('m405-archive-selected',()=>{if(busy||active){invalidate(false);$('freshControls').hidden=true;}});
})();

