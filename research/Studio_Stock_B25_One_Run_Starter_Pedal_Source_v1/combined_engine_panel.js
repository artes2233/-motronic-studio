"use strict";
/* Transport-independent presentation: host entry must register the exact live profile separately. */
(function(root){
 const PROFILE="STOCK_B25_R3_ZERO_START_THEN_PEDAL";
 const ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822";
 const MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8";
 const goodKey=r=>typeof r==="string"&&/^[0-9a-f]{32}$/.test(r);
 function mount(doc){
  const el=id=>doc.getElementById("m31-engine-"+id);
  const state=el("mode"), rlabel=el("run"), rpm=el("rpm"), tps=el("tps"), ign=el("ignition"), on=el("starter-on"), off=el("starter-off"), pedal=el("pedal");
  let bound=null, source=null, pending=new Set(), dispatch=null, next=null;
  function clear(){
   rpm.textContent="UNKNOWN";tps.textContent="UNKNOWN";next=null;
   for(const q of [ign,on,off,pedal])q.disabled=true;
  }
  function wait(text){clear();state.textContent=text;}
  function attach(approved){
   wait("Нет подтверждения нового сеанса");
   if(!approved||approved.runtime!== "SEPARATELY_REGISTERED_FRESH_NATIVE"||approved.profile!==PROFILE||
      approved.rom_sha256!==ROM||approved.mask_sha256!==MASK||typeof approved.send!=="function")return false;
   source=approved;dispatch=approved.send;ign.disabled=false;
   state.textContent="Можно включить зажигание отдельной виртуальной модели";
   return true;
  }
  const b=(x)=>x&&bound!==null&&x.run_id===bound&&x.epoch===1;
  const frame=(x,job,max)=>b(x)&&x.job===job&&Number.isSafeInteger(x.raw)&&x.raw>=0&&x.raw<=max&&
     Number.isSafeInteger(x.response_tick)&&/^[a-f0-9]{64}$/.test(x.primary_source_sha256);
  function view(o,a){
   clear();
   if(!o||o.profile!==PROFILE||!b(o)){
    state.textContent="Сведения не относятся к текущему запуску";return false;
   }
   if(o.state==="CLOSED"||o.state==="HOLD"){
    state.textContent=o.state==="CLOSED"?"Сеанс закрыт. NO_FRESH":"Проверка остановлена. UNKNOWN";
    bound=null;return true;
   }
   rlabel.textContent=bound;
   const cr=o.current_rpm, ct=o.current_tps;
   const r=frame(cr,"STATUS_MOTORDREHZAHL",255), t=frame(ct,"STATUS_DKP_VOLT",1023);
   if(r)rpm.textContent="RAW "+cr.raw+" / такт "+cr.response_tick;
   if(t&&["PEDAL_PROVEN_AWAIT_CLOSE"].includes(o.state))tps.textContent="RAW "+ct.raw+" / такт "+ct.response_tick;
   const aOK=b(a)&&a.profile===PROFILE&&Number.isSafeInteger(a.seq)&&
     Number.isSafeInteger(a.target_tick)&&!pending.has(a.seq);
   if(aOK&&o.state==="PEDAL_OPERATOR_WINDOW"&&a.kind==="MODEL_PEDAL_ONLY"&&a.seq===3&&a.pedal_permille===210&&
      (a.slot===36||a.slot===44)&&r&&cr.raw>0&&o.starter_state==="SUSTAINED_AWAIT_CLOSE"){
      next=a;pedal.disabled=false;state.textContent="После старта подтверждены устойчивые RPM. Доступна одна проверка педали.";return true;
   }
   if(aOK&&o.state==="STARTER_SEQUENCE"&&a.kind==="MODEL_STARTER_ONLY"&&r){
    if(o.starter_state==="READY_STOPPED"&&a.seq===1&&a.starter===true&&cr.raw===0){next=a;on.disabled=false;}
    if(o.starter_state==="READY_RELEASE"&&a.seq===2&&a.starter===false&&cr.raw>0){next=a;off.disabled=false;}
   }
   state.textContent="Активный виртуальный B25 · "+o.state;
   return true;
  }
  ign.addEventListener("click",async()=>{
   if(!source||ign.disabled)return;
   wait("Запрос новой виртуальной сессии");
   try {
    const r=await dispatch("start",{profile:PROFILE});
    if(!r||r.profile!==PROFILE||!goodKey(r.run_id)||r.epoch!==1)throw new Error("WRONG_RUN");
    bound=r.run_id;rlabel.textContent=bound;
   }catch{wait("Запуск не подтверждён. UNKNOWN");}
  });
  const submit=async seq=>{
   const a=next;
   if(!a||a.seq!==seq||!b(a)||pending.has(seq)||!source)return;
   pending.add(seq);wait("Вход передан модели, применение пока не доказано");
   try{
    const r=await dispatch("model-input",a);
    if(!r||r.run_id!==bound||r.seq!==seq||r.state!=="STAGED_NOT_APPLIED")throw new Error("UNKNOWN");
   }catch{wait("Подтверждения входа нет. UNKNOWN");}
  };
  on.addEventListener("click",()=>submit(1));off.addEventListener("click",()=>submit(2));pedal.addEventListener("click",()=>submit(3));
  wait("Предварительная проверка. Виртуальный запуск не зарегистрирован.");
  return {attach,view};
 }
 if(typeof module!=="undefined")module.exports={mount,PROFILE};
 if(root.document)root.M31CombinedEnginePreflight={mount:()=>mount(root.document)};
})(globalThis);
