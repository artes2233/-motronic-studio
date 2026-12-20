/* M31_VIRTUAL_FACTORY_LIVE_1: only application HTTP, no diagnostic client stream. */
'use strict';
(()=>{
 const $=id=>document.getElementById('m31VD'+id);
 const mode=document.querySelector('meta[name="m31-diag-mode"]')?.content;
 const token=document.querySelector('meta[name="m405-local-token"]')?.content;
 const trust=mode==='M31_EXACT_VIRTUAL_FACTORY_ONLY'&&/^[A-Za-z0-9_-]{43}$/.test(token||'')&&
             /^http:\/\/127\.0\.0\.1:\d+$/.test(location.origin);
 const mask='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8';
 const worker='11d6164d0d1b0674a4ec7131b81ea9c1da6a63ab21048fc10cb1b5a7f751deb4';
 const fixture='8e6e373ad501cf9d3489d56da611cdde9ecd6b4b83f82f6171d079f1ca653cf8';
 const profiles={
  B25:['Сток B25','57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'],
  ZERO_CAL_14400:['ZERO CAL 14400','f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb'],
  ZERO_CAL_2400:['ZERO CAL 2400','e62e9639cb24aa6c75d82a887851bebdf4169a388ce93aae2631c212c6382184']
 };
 const order=['ID','RPM','ECT'];
 const titles={ID:'ID',RPM:'Обороты',ECT:'Температура ОЖ'};
 const id=v=>typeof v==='string'&&/^[0-9a-f]{32}$/.test(v);
 const sha=v=>typeof v==='string'&&/^[0-9a-f]{64}$/.test(v);
 const n=v=>Number.isSafeInteger(v)&&v>=0;
 const tick=v=>String(v).replace(/\B(?=(\d{3})+(?!\d))/g,'\u00a0');
 let inFlight=false, b25Gate=null;
 function want(x){if(!x)throw Error('Не подтверждено происхождение нового сеанса.');}
 function mark(phase,notice){
  $('State').dataset.state=phase;$('State').textContent=notice;
  $('Current').textContent='Текущие значения: неизвестно. '+(phase==='RUNNING'?'Подтверждённых полноценных ответов ещё нет.':'Свежих данных нет.');
 }
 function buttons(){ $('StartB25').disabled=!trust||inFlight; $('StartZero').disabled=!trust||inFlight||!b25Gate; }
 function clear(){ $('Rows').replaceChildren();$('Results').hidden=true;$('Source').textContent=''; }
 function verify(event, phase){
  const runs=event.runs, q=phase==='B25'?['B25']:['ZERO_CAL_14400','ZERO_CAL_2400'];
  want(event.state==='COMPLETE'&&event.origin==='FRESH_ISOLATED_VIRTUAL_FACTORY'&&event.fresh_data===false&&
       Array.isArray(runs)&&runs.length===q.length&&id(event.control_b25_run_id));
  want(phase==='B25'?event.control_b25_run_id===runs[0]?.run_id:event.control_b25_run_id===b25Gate);
  const distinct=new Set();
  runs.forEach((r,i)=>{
    want(r.profile===q[i]&&r.rom_sha256===profiles[q[i]][1]&&r.mask_sha256===mask&&r.worker_sha256===worker&&
      r.fixture_sha256===fixture&&id(r.run_id)&&!distinct.has(r.run_id)&&sha(r.receipt_sha256)&&
      sha(r.native_stdout_sha256)&&sha(r.virtual_wire_sha256)&&sha(r.isolation_sha256)&&
      r.terminal==='NATIVE_CLOSED'&&r.native_exit===0&&r.native_rx_count===42&&r.client_delivery_and_stop_count===40&&
      r.reset_count===0&&r.watchdog===0&&n(r.first_key_tick)&&n(r.close_tick)&&(phase==='B25'||r.run_id!==b25Gate));
    distinct.add(r.run_id);
    let last=r.first_key_tick;
    for(const c of order){
      const x=r.reads?.[c];
      want(x&&n(x.response_complete_model_tick)&&x.response_complete_model_tick>last&&
           x.response_complete_model_tick<r.close_tick&&typeof x.native_frame_hex==='string'&&
           /^(?:[0-9a-f]{2})+$/.test(x.native_frame_hex));
      if(c==='ID')want(x.ASCII==='5040021620');
      if(c==='RPM')want(x.raw===20&&x.display===800&&x.display_unit==='1/min');
      if(c==='ECT')want(x.raw===240&&x.display===82&&x.display_unit==='Grad C');
      last=x.response_complete_model_tick;
    }
  });
  return runs;
 }
 function td(row,text,code=false){
   const el=document.createElement('td');
   if(code){const b=document.createElement('code');b.textContent=text;el.append(b);}
   else el.textContent=text;
   row.append(el);
 }
 function show(runs){
   for(const r of runs)for(const k of order){
     const x=r.reads[k],tr=document.createElement('tr');tr.dataset.profile=r.profile;tr.dataset.channel=k;
     td(tr,profiles[r.profile][0]+' · '+r.run_id,true);
     td(tr,titles[k]);td(tr,k==='ID'?x.ASCII:String(x.display)+(k==='RPM'?' об/мин':' °C'));
     td(tr,k==='ID'?'ASCII':String(x.raw));td(tr,tick(x.response_complete_model_tick),true);
     td(tr,x.native_frame_hex.match(/../g).join(' ').toUpperCase(),true);
     $('Rows').append(tr);
   }
   $('Source').textContent=runs.map(r=>profiles[r.profile][0]+': CLOSED '+tick(r.close_tick)+
     ', ROM SHA-256 '+r.rom_sha256+', маска SHA-256 '+r.mask_sha256+
     ', первичный RX SHA-256 '+r.virtual_wire_sha256).join(' | ');
   $('Results').hidden=false;
 }
 async function start(phase){
   if(!trust||inFlight||phase==='ZERO'&&!b25Gate)return;
   inFlight=true;
   if(phase==='B25')b25Gate=null;
   clear();buttons();mark('RUNNING','Открывается новый виртуальный диагностический сеанс…');
   let job=null,final=null,error=null;
   function onLine(line){
    want(line.length>0&&line.length<24*1024);
    const e=JSON.parse(line);
    want(id(e.invocation_id)&&e.phase===phase&&final===null&&error===null);
    if(job===null){want(e.state==='STARTING'&&e.origin==='FRESH_ISOLATED_VIRTUAL_FACTORY');job=e.invocation_id;
      mark('RUNNING','Выполняется штатное чтение. Запуск Studio: '+job);return;}
    want(e.invocation_id===job);
    if(e.state==='BLOCKED'){error=e.notice||'Закрытый профиль запуска отклонил запрос.';return;}
    final=verify(e,phase);
   }
   try{
     const r=await fetch('/api/m31-virtual-factory/start',{method:'POST',mode:'same-origin',cache:'no-store',
       credentials:'omit',redirect:'error',headers:{'Content-Type':'application/json','X-Bench-Token':token},
       body:JSON.stringify({phase})});
     want(r.ok&&r.headers.get('x-m31-diagnostic-source')==='FRESH_ISOLATED_VIRTUAL_FACTORY'&&r.body);
     const reader=r.body.getReader(), decoder=new TextDecoder('utf-8',{fatal:true});
     let buf='',total=0;
     for(;;){
       const x=await reader.read();
       if(x.done){buf+=decoder.decode();break;}
       total+=x.value.byteLength;want(total<48*1024);
       buf+=decoder.decode(x.value,{stream:true});
       let i;
       while((i=buf.indexOf('\n'))>=0){const line=buf.slice(0,i);buf=buf.slice(i+1);onLine(line);}
     }
     if(error!==null)throw Error(error);
     want(buf===''&&job&&final);
     show(final);
     b25Gate=phase==='B25'?final[0].run_id:null;
     mark('NO_FRESH','Новый виртуальный сеанс завершён штатно. Свежий поток закрыт; квитанция запуска ниже.');
   }catch(err){
     clear();mark('UNKNOWN',err.message+' Состояние неизвестно.');b25Gate=null;
   }finally{
     inFlight=false;buttons();
   }
 }
 $('StartB25').onclick=()=>start('B25');
 $('StartZero').onclick=()=>start('ZERO');
 buttons();
})();
