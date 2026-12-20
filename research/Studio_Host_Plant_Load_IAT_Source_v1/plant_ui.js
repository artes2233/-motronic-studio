(() => {
  "use strict";
  const SCOPE="HOST_PLANT_MODEL_ONLY", get=id=>document.getElementById(id);
  const key=document.querySelector('meta[name="m31-model-key"]').content;
  const start=get("plant-start"), finish=get("plant-close");
  const switches=["load-value","set-load","air-value","set-air"].map(get);
  const values=["reading-load","reading-rpm","reading-air","reading-coolant","reading-applied","reading-tick"];
  const text=(n,s)=>{get(n).textContent=s;};
  let run=null, latest=null, pending=false, ended=false, lastSlot=-1, closedThrough=null;
  function enable(v){ for(const x of switches)x.disabled=!v; }
  function clear(){ latest=null; enable(false); for(const n of values)text(n,"—"); }
  const correct=o=>o&&o.source===SCOPE&&o.native_ecu===false&&o.run_id===run;
  function paint(o){
    if(!correct(o)){clear();text("plant-state","Не подтверждено · нет свежих показаний");return;}
    if(o.phase==="CLOSED"||o.phase==="CLOSED_LIMIT"||o.phase==="HOLD"){
      ended=true;finish.disabled=true;clear();
      text("plant-state",o.phase==="HOLD"?"Остановлено · нет свежих показаний":"Сеанс завершён · нет свежих показаний");
      return;
    }
    finish.disabled=pending;
    const v=o.sample, r=v?.readings, c=v?.controls;
    if(o.phase!=="ACTIVE"||!o.fresh||!correct(v)||!r||!c||
       !Number.isSafeInteger(v.slot)||v.slot<lastSlot||!Number.isSafeInteger(v.model_sample_tick)||
       v.model_tick_hz!==8000000||v.model_sample_tick-v.model_input_tick!==2000000||
       v.input_rev!==o.present_rev||c.throttle_pct!==0||c.starter_on!==false||
       ![r.engine_rpm_model, r.intake_air_model_c, r.intake_mux0_raw10, r.coolant_model_c,
         r.coolant_mux1_raw10,c.load_pct].every(Number.isFinite)){
      clear();text("plant-state","Модель: нет свежих показаний");return;
    }
    latest=v;lastSlot=v.slot;enable(!pending&&!o.queued);
    text("plant-state",r.running_model?"Модель двигателя работает":"Модель активна · двигатель в модели не вращается");
    text("reading-load",c.load_pct+" %");
    text("reading-rpm",r.engine_rpm_model.toFixed(1)+" об/мин · модель");
    text("reading-air",r.intake_air_model_c+" °C · MUX0 RAW "+r.intake_mux0_raw10);
    text("reading-coolant",r.coolant_model_c.toFixed(2)+" °C · MUX1 RAW "+r.coolant_mux1_raw10);
    const e=v.last_apply;
    text("reading-applied",e?.run_id===run&&e.sequence===v.input_rev&&e.apply_model_tick<=v.model_input_tick?
         String(e.apply_model_tick):"—");
    text("reading-tick",String(v.model_sample_tick));
    if(e?.run_id===run&&e.sequence===v.input_rev&&closedThrough!==e.sequence){
      closedThrough=e.sequence;
      text("plant-action","Вход "+e.sequence+" применён в модели; получено новое показание.");
    }
  }
  async function request(name, data){
    if(!["start","status","model-input","close"].includes(name))throw Error("Лишний путь приложения");
    const h={"X-Plant-Key":key};
    const o={method:data?"POST":"GET",headers:h,credentials:"same-origin",cache:"no-store"};
    if(data){h["Content-Type"]="application/json";o.body=JSON.stringify(data);}
    const a=await fetch("/app/plant/"+name,o);if(!a.ok)throw Error("Запрос не принят");
    return a.json();
  }
  async function poll(){
    if(run&&!pending&&!ended){
      try{ const v=await request("status");if(!ended&&!pending)paint(v); }
      catch{ if(!ended){clear();text("plant-state","Модель: нет свежих показаний");} }
    }
    if(!ended)setTimeout(poll,125);
  }
  start.addEventListener("click",async()=>{
    if(run||pending||ended)return;
    pending=true;start.disabled=true;clear();
    try{
      const v=await request("start",{scope:SCOPE});
      if(v.source!==SCOPE||v.native_ecu!==false||!/^[a-f0-9]{32}$/.test(v.run_id))throw Error("Другой сеанс");
      run=v.run_id;text("plant-run",run);text("plant-state","Ждём первый снимок модели");
    }catch{text("plant-state","Не удалось начать сеанс");start.disabled=false;}
    finally{pending=false;}
  });
  const action=async(field,id,min,max)=>{
    if(!latest||pending||ended)return;
    const s=get(id).value.trim(), v=Number(s);
    if(!/^-?[0-9]{1,3}$/.test(s)||!Number.isSafeInteger(v)||v<min||v>max){
      text("plant-action","Введите целое значение в указанном диапазоне.");return;
    }
    const last=latest;
    pending=true;enable(false);
    try{
      const a=await request("model-input",{run_id:run,field,value:v,seen_rev:last.input_rev});
      if(a.source!==SCOPE||a.run_id!==run||a.sequence!==last.input_rev+1||a.status!=="QUEUED"||
         a.applied!==false||a.field!==field||a.value!==v)throw Error("Вход не подтверждён");
      text("plant-action","Вход "+a.sequence+" принят моделью и ждёт следующего окна.");
    }catch{text("plant-action","Изменение не подтверждено.");}
    finally{pending=false;}
  };
  get("set-load").addEventListener("click",()=>action("load_pct","load-value",0,100));
  get("set-air").addEventListener("click",()=>action("air_c","air-value",-30,50));
  finish.addEventListener("click",async()=>{
    if(!run||pending||ended)return;
    pending=true;finish.disabled=true;clear();
    try{
      const o=await request("close",{run_id:run});
      if(!correct(o)||o.phase!=="CLOSED"||o.sample!==null)throw Error("Нет окончания");
      paint(o);text("plant-action","");
    }catch{text("plant-state","Конец сеанса не подтверждён · нет свежих показаний");}
    finally{pending=false;}
  });
  clear();setTimeout(poll,125);
})();
