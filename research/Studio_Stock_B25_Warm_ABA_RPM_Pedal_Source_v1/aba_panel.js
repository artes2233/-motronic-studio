(() => {
 "use strict";
 const profile="B25_R3_WARM_FIXED_LOAD_TRANSIENT_ABA_15", base="/m31-engine-aba/";
 const el=n=>document.getElementById("aba-"+n), start=el("start"), gas=el("gas"), release=el("release");
 const key=document.querySelector('meta[name="m31-aba-key"]').content;
 let run=null,began=false,busy=false,ended=false,offer=null;const used=new Set();
 function reset(){gas.disabled=release.disabled=true;offer=null;el("rpm").textContent=el("tps").textContent="UNKNOWN";}
 const same=o=>o&&o.run_id===run&&o.epoch===1;
 function display(o,job){
  return same(o)&&o.job===job&&Number.isSafeInteger(o.raw)&&Number.isSafeInteger(o.response_tick)
   ? (job==="STATUS_MOTORDREHZAHL"?String(o.raw*40)+" об/мин по DME31 · ":"")+"RAW "+o.raw+" · такт "+o.response_tick : "UNKNOWN";
 }
 async function req(path,method,payload) {
  if(!["start","model-input","status"].includes(path))throw Error("Outside exact ABA");
  const r={method,headers:{"X-ABA-Key":key},cache:"no-store",credentials:"same-origin"};
  if(method==="POST"){r.headers["Content-Type"]="application/json";r.body=JSON.stringify(payload);}
  const a=await fetch(base+path,r);if(!a.ok)throw Error("Не принято");return a.json();
 }
 function paint(d) {
  reset();const s=d?.state;
  if(!same(s)||s.profile!==profile){el("phase").textContent="Не текущий сеанс · UNKNOWN";return;}
  el("run").textContent=run;
  if(s.phase==="CLOSED"||s.phase==="HOLD"){
   ended=true;el("phase").textContent=s.phase==="CLOSED"?"Штатно закрыто · NO_FRESH":"Проверка остановлена · UNKNOWN";
   const q=d.terminal?.qualification;
   if(q?.outcome==="QUALIFIED_VIRTUAL_RPM_ABA_TRANSIENT")el("final").textContent="Подъём и возврат оборотов подтверждены в одном виртуальном сеансе";
   else if(q)el("final").textContent="Штатно закрыто, эффект или возврат не подтверждён";
   return;
  }
  el("rpm").textContent=display(s.current_rpm,"STATUS_MOTORDREHZAHL");
  el("tps").textContent=display(s.current_tps,"STATUS_DKP_VOLT");
  el("phase").textContent=({"A1":"Базовые обороты A","B":"Ограниченный подъём B","A2":"Возврат A","ACTION_STAGED":"Вход передан, применение не подтверждено","CLOSE_PENDING":"Штатное закрытие"})[s.phase]||"Ожидание нативных данных";
  const p=d.offer;
  if(!busy&&!ended&&same(p)&&p.profile===profile&&!used.has(p.seq)&& Number.isSafeInteger(p.target_tick)&&
    ((p.seq===1&&p.slot===36&&p.pedal_permille===150&&s.phase==="A1")||(p.seq===2&&p.slot===60&&p.pedal_permille===0&&s.phase==="B"))){
    offer=p;gas.disabled=p.seq!==1;release.disabled=p.seq!==2;
  }
 }
 start.addEventListener("click",async()=>{
  if(began||busy)return;
  began=busy=true;start.disabled=true;
  try{
   const v=await req("start","POST",{profile});if(v.profile!==profile||v.epoch!==1||!/^([a-f0-9]{32})$/.test(v.run_id))throw Error("Неверный сеанс");
   run=v.run_id;el("run").textContent=run;el("phase").textContent="Открытие штатного виртуального сеанса";
  }catch{ended=true;reset();el("phase").textContent="Запуск не подтверждён · UNKNOWN";}
  finally{busy=false;}
 });
 async function act(seq){
  if(!offer||busy||ended||offer.seq!==seq||used.has(seq))return;
  const x=offer;used.add(seq);busy=true;reset();
  try{
   const v=await req("model-input","POST",x);
   if(v.run_id!==run||v.seq!==seq||v.native_applied!==false||v.status!=="STAGED_NOT_APPLIED")throw Error("Нет подтверждения приёма");
   el("phase").textContent="Вход передан, применение не подтверждено";
  }catch{el("phase").textContent="Действие не подтверждено · UNKNOWN";}
  finally{busy=false;}
 }
 gas.addEventListener("click",()=>act(1));release.addEventListener("click",()=>act(2));
 const forever=async()=>{
  if(run&&!busy&&!ended)try{paint(await req("status","GET"));}catch{reset();}
  if(!ended)setTimeout(forever,125);
 };
 reset();setTimeout(forever,125);
})();
