(() => {
'use strict';
const M='M31_EXACT_ZERO14400_LONG_ONLY', S='NEW_GUARDED_VIRTUAL_ZERO_CAL_14400_LONG',
 P='ZERO_CAL_14400_VIRTUAL_DME31_60S', PTH='/api/m31-virtual-zero14400-long/start',
 ROM='f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb',
 MASK='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
 WORK='cba35d9cbe7ae87d686397815f78d33aae613e3d14ff29add741e5bde39989c7',
 FIX='b13c9b2c2797ff25563c7861138b24a92aeb7ea0533d040117d2e7e15fccb3b2',
 T0='564eefbeb1d649ac9f04f94155db983c', P0='752cd5a2e4314f11b39ada37ba592a3c';
const $=k=>document.getElementById('m31Z'+k);
const token=document.querySelector('meta[name="m405-local-token"]')?.content;
const mode=document.querySelector('meta[name="m31-long-zero-diagnostic-mode"]')?.content;
const rx32=x=>typeof x==='string'&&/^[a-f0-9]{32}$/.test(x);
const rx64=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const tick=x=>Number.isSafeInteger(x)&&x>=0&&x<=640000000;
function need(x){if(!x)throw Error('Поток не принадлежит этому точному сеансу.');}
const channels=['Rpm','Ect'], tags=['STATUS_MOTORDREHZAHL','STATUS_MOTORTEMPERATUR'];
let started=false, finished=false, abort=null, timers=[null,null];
const say=(state,msg)=>{$('State').dataset.state=state;$('State').textContent=msg;};
function clear(q) {
 if(timers[q]!==null){clearTimeout(timers[q]);timers[q]=null;}
 const id=channels[q];$(id+'Val').textContent='UNKNOWN';$(id+'Raw').textContent='—';$(id+'Tick').textContent='—';
}
function clearAll(){for(let q=0;q<2;q++)clear(q);}
function show(q,x){
 clear(q);
 const id=channels[q];
 $(id+'Val').textContent=x.value+(q===0?' об/мин':' °C');
 $(id+'Raw').textContent=String(x.raw);$(id+'Tick').textContent=String(x.tick_model);
 timers[q]=setTimeout(()=>{clear(q);
  if(!finished&&$('State').dataset.state==='OBSERVING'&&channels.every(v=>$(v+'Val').textContent==='UNKNOWN'))
   say('WAITING','Нет нового кадра; предыдущие значения не показаны.');
 },3000);
}
function stop(){finished=true;clearAll();abort?.abort();}
window.addEventListener('pagehide',stop);
function incr(rows){
 let inv=null,run=null,ident=null,nativeStop=null,lastIndex=-1,lastTick=-1;
 return d=>{
  need(!finished&&d&&d.origin===S&&d.profile===P&&d.rom_sha256===ROM&&d.mask_sha256===MASK&&
       d.model_hz===8000000&&rx32(d.invocation_id));
  if(d.state==='STARTING'){
   need(inv===null&&d.fresh_data===false);inv=d.invocation_id;
   say('RUNNING','Запускается отдельный ZERO CAL 14400 в изолированной VM; ждём ID.');
   return;
  }
  need(inv===d.invocation_id);
  if(d.state==='UNKNOWN'){
   need(d.fresh_data===false);clearAll();finished=true;$('Source').textContent='Сессия не подтверждена.';
   say('UNKNOWN','Нет подтверждённых свежих данных. Запуск не повторяется.');return;
  }
  need(rx32(d.run_id)&&d.run_id!==T0&&d.run_id!==P0&&d.worker_sha256===WORK&&d.fixture_sha256===FIX);
  if(d.state==='BOUND'){
   need(run===null&&d.fresh_data===false);run=d.run_id;
   $('Source').textContent='Новый виртуальный run '+run+' · ZERO CAL 14400 · ожидается штатный ID.';
   return;
  }
  need(run===d.run_id);
  if(d.state==='IDENTIFIED'){
   need(ident===null&&nativeStop===null&&d.id_ascii==='5040021620'&&tick(d.tick_model)&&d.fresh_data===false);
   ident=d.tick_model;$('Source').textContent='Новый виртуальный run '+run+' · ID '+d.id_ascii+' @ '+ident;
   say('WAITING','ID получен в этом сеансе; ждём первый свежий кадр.');return;
  }
  if(d.state==='OBSERVED'){
   need(ident!==null&&nativeStop===null&&d.fresh_data===true&&Number.isSafeInteger(d.index)&&d.index===lastIndex+1&&
    d.index<96&&tick(d.tick_model)&&d.tick_model>Math.max(ident,lastTick)&&
    d.job===tags[d.index%2]&&Number.isSafeInteger(d.raw)&&d.raw>=0&&d.raw<=(d.index%2?65535:255)&&
    typeof d.value==='string'&&/^-?\d{1,6}(\.\d{1,3})?$/.test(d.value)&&
    d.unit===(d.index%2?'Grad C':'1/min')&&tick(d.primary_source_line_1)&&d.primary_source_line_1>0);
   lastIndex=d.index;lastTick=d.tick_model;
   rows.push({index:d.index,tick:d.tick_model,raw:d.raw,job:d.job,source_line:d.primary_source_line_1});
   show(d.index%2,d);say('OBSERVING','Поступают свежие кадры текущей виртуальной сессии.');return;
  }
  if(d.state==='NATIVE_STOP'){
   need(ident!==null&&nativeStop===null&&d.fresh_data===false&&tick(d.tick_model)&&d.tick_model>lastTick);
   nativeStop=d.tick_model;clearAll();
   say('NO_FRESH','Свежих данных нет; нативный сеанс закончился, проверяется квитанция.');
   return;
  }
  need(d.state==='COMPLETE'&&nativeStop!==null&&d.fresh_data===false&&d.terminal==='NATIVE_CLOSED'&&
   d.id_ascii==='5040021620'&&d.id_tick===ident&&d.close_tick===nativeStop&&d.duration_ticks===nativeStop-ident&&
   d.duration_ticks>=480000000&&d.rpm_count===48&&d.ect_count===48&&d.reset_count===0&&d.watchdog===0&&
   rx64(d.native_primary_sha256)&&rx64(d.native_stdout_sha256)&&rx64(d.attestation_sha256)&&rx64(d.receipt_sha256));
  clearAll();finished=true;
  $('Final').textContent='Штатный CLOSE. Run '+run+'; ID '+ident+' → CLOSE '+nativeStop+
   '; '+(d.duration_ticks/8000000).toFixed(6).replace('.',',')+
   ' с модели; 48 RPM и 48 ОЖ, без reset/watchdog. Это итог закрытой сессии, не текущее значение.';
  $('Final').hidden=false;say('NO_FRESH','Свежих данных нет. Квитанция этого виртуального сеанса подтверждена.');
 };
}
if(mode!==M||!/^[A-Za-z0-9_-]{43}$/.test(token||'')||!/^http:\/\/127\.0\.0\.1:\d+$/.test(location.origin)){
 say('IDLE','Для диагностики откройте точный локальный запуск длительного ZERO CAL 14400.');return;
}
clearAll();say('IDLE','Свежих данных нет.');
$('Start').disabled=false;
$('Start').onclick=async()=>{
 if(started||finished)return;started=true;$('Start').disabled=true;$('Final').hidden=true;
 clearAll();say('RUNNING','Открывается новый сеанс; подписи показываются только после чтения.');
 abort=new AbortController();
 const timer=setTimeout(()=>abort.abort(),96000);
 try{
  const rp=await fetch(PTH,{method:'POST',body:JSON.stringify({profile:P}),credentials:'omit',
   headers:{'Content-Type':'application/json','X-Bench-Token':token},cache:'no-store',redirect:'error',signal:abort.signal});
  need(rp.ok&&rp.headers.get('x-m31-diagnostic-source')===S&&
       rp.headers.get('content-type')?.startsWith('application/x-ndjson')&&rp.body);
  const rd=rp.body.getReader(), code=new TextDecoder('utf-8',{fatal:true}), observe=incr([]);
  let buf='',bytes=0;
  while(true){
   const r=await rd.read();if(r.done)break;
   bytes+=r.value.byteLength;need(bytes<=262144);buf+=code.decode(r.value,{stream:true});
   let n;while((n=buf.indexOf('\n'))!==-1){
    const line=buf.slice(0,n);buf=buf.slice(n+1);
    need(line.length>0&&line.length<=8192);observe(JSON.parse(line));
   }
   need(buf.length<=8192);
  }
  buf+=code.decode();need(buf===''&&finished);
 }catch{
  clearAll();finished=true;$('Final').hidden=true;$('Source').textContent='Сессия не подтверждена.';
  say('UNKNOWN','Нет подтверждённых свежих данных. Запуск не повторяется.');
 }finally{clearTimeout(timer);}
};
})();
