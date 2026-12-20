'use strict';
(()=>{
 const h=document.getElementById('m31-model-controls'), k=document.querySelector('meta[name="m31-local-key"]').content;
 const button=document.getElementById('m31-start'), notice=document.getElementById('m31-run-state');
 const token=Object.freeze(Object.create(null));let run=null, observed=false, busy=false;
 async function ask(url,body){
   const headers={'X-Model-Key':k};
   if(body!==undefined)headers['Content-Type']='application/json';
   const r=await fetch(url,{method:body===undefined?'GET':'POST',headers,mode:'same-origin',credentials:'omit',cache:'no-store',
     redirect:'error',body:body===undefined?undefined:JSON.stringify(body),signal:AbortSignal.timeout(2200)});
   if(!r.ok)throw Error('not admitted');return r.json();
 }
 const m=M31B25ControlsPanel.mount(h,M31B25Controls,c=>ask('/control',c));
 button.addEventListener('click',async()=>{
    button.disabled=true;try{await ask('/start',{});}catch{notice.textContent='Пуск не принят.';}
 });
 async function tick(){
   if(busy)return;busy=true;
   try{
    const state=await ask('/status');
    if(state.phase==='RUNNING'&&run===null){
      run=state.run_id;m.bind({run_id:run,rom_sha256:state.rom_sha256,ui_epoch:state.ui_epoch,
         controls:state.status.controls,native_adapter:token});
      notice.textContent='Двигатель ответил штатной диагностикой. Окно одной команды педали или нагрузки.';
    }
    if(run&&state.run_id===run&&['RUNNING','ACTING'].includes(state.phase)){
      if(state.phase==='ACTING')notice.textContent='Окно команд закрыто. Проверяется фактический ответ.';
      if(state.status)m.poll(state.phase==='ACTING'?{...state.status,next_seq:null}:state.status,1);
      if(state.applied&&state.frame&&!observed){
        // Delay to the next single poll if the host ACK promise has not landed yet.
        if(m.applied(state.applied,token)){
          const f={...state.frame,request_tick:state.frame.request_tick};
          observed=m.frame(f,token);
          if(observed)notice.textContent='RX: точный такт UNKNOWN, подтверждён предел '+f.native_rx_interval.join('…')+' модельных тактов.';
        }
      }
    }else if(['CLOSED','UNKNOWN'].includes(state.phase)){
      m.disconnect('Сеанс закрыт; текущих значений нет.',state.phase);notice.textContent='Сеанс завершён; свежих данных нет.';
    }
   }catch{m.disconnect('Нет актуального ответа локального источника.','UNKNOWN');notice.textContent='Источник недоступен; данные сняты.';}
   finally{busy=false;}
 }
 setInterval(tick,150);tick();
})();
