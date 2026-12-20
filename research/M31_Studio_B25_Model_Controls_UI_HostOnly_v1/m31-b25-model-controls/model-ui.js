(function(root,make){const a=make();if(typeof module==='object'&&module.exports)module.exports=a;else root.M31B25Controls=a;})(globalThis,function(){
'use strict';
const SCOPE='STOCK_B25_R3_HOST_PLANT_ONLY', B25='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822';
const HZ=8000000, FIRST=19680000, STEP=2000000, LEAD=320000, COUNT=120;
const CONTROL=['pedal_permille','brake_permille','ambient_deci_c','starter'];
const SENSOR=['ADC0','ADC2','ADC3','ADC6','MUX0','MUX1'];
const int=(n,a=0,b=Number.MAX_SAFE_INTEGER)=>Number.isSafeInteger(n)&&n>=a&&n<=b;
const run=v=>typeof v==='string'&&/^[0-9a-f]{32}$/.test(v);
const obj=v=>v&&typeof v==='object'&&!Array.isArray(v);
const keyed=(v,keys)=>obj(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const controlSet=c=>keyed(c,CONTROL)&&int(c.pedal_permille,0,1000)&&int(c.brake_permille,0,1000)&&int(c.ambient_deci_c,-300,500)&&typeof c.starter==='boolean';
const sameControls=(a,b)=>controlSet(a)&&controlSet(b)&&CONTROL.every(k=>a[k]===b[k]);
const boundary=t=>int(t,FIRST,FIRST+STEP*(COUNT-1))&&(t-FIRST)%STEP===0;
const hashes=v=>typeof v==='string'&&/^[0-9a-f]{64}$/.test(v);
const bytes=v=>typeof v==='string'&&/^(?:[0-9a-f]{2}){1,32}$/.test(v);
const values=v=>keyed(v,SENSOR)&&SENSOR.every(k=>int(v[k],0,1023));
const SAME_NATIVE='STOCK_B25_R3_VERIFIED_NATIVE';
const JOBS=Object.freeze({
 STATUS_MOTORDREHZAHL:['RAW8',0xfe],STATUS_ZUENDWINKEL:['RAW8',0xfe],
 STATUS_MOTORTEMPERATUR:['RAW10',0xfb,'MUX1'],STATUS_AN_LUFTTEMPERATUR:['RAW10',0xfb,'MUX0'],
 STATUS_LMM_VOLT:['RAW10',0xfb,'ADC0'],STATUS_DKP_VOLT:['RAW10',0xfb,'ADC2'],
 STATUS_UBATT:['RAW10',0xfb,'ADC3'],STATUS_L_SONDE:['RAW10',0xfb,'ADC6']
});
function frameMatches(event,plant){
 const meta=Object.hasOwn(JOBS,event.channel)?JOBS[event.channel]:null;
 if(!meta||event.encoding!==meta[0]||!bytes(event.frame_hex)||event.frame_hex.length!==12)return false;
 const b=event.frame_hex.match(/../g).map(x=>parseInt(x,16));
 const raw=meta[0]==='RAW8'?b[3]:b[3]*256+b[4];
 return b[0]===5&&b[1]===(plant.slot*2+3)&&b[2]===meta[1]&&b[5]===3&&
  raw===event.raw&&(!meta[2]||raw===plant.values[meta[2]]);
}
const stageStates=['STAGED','HOST_STEP_ALREADY_RECORDED'];
const columns=['slot','scheduled_model_input_tick','rpm_milli','crank_model_halfslot_ticks','phase_input_enabled','reference_phase_clock_fixture','values'];
function hostTuple(h){
 const r=h?.sample;
 if(!r||r.slot!==h.slot||r.scheduled_model_input_tick!==h.target_tick||!int(r.slot,0,COUNT-1)||!boundary(h.target_tick)||
    FIRST+r.slot*STEP!==h.target_tick||!int(r.model_rpm_milli_to_crank,0,100000000)||
    typeof r.phase_input_enabled!=='boolean'||typeof r.reference_phase_clock_fixture!=='boolean'||!values(r.raw_virtual_analog_inputs))return null;
 const rpm=r.model_rpm_milli_to_crank;
 const crank=r.reference_phase_clock_fixture?1500:rpm<40000?0:Math.floor((4000000000+Math.floor(rpm/2))/rpm);
 return {slot:r.slot,scheduled_model_input_tick:h.target_tick,rpm_milli:rpm,crank_model_halfslot_ticks:crank,
    phase_input_enabled:r.phase_input_enabled,reference_phase_clock_fixture:r.reference_phase_clock_fixture,values:{...r.raw_virtual_analog_inputs}};
}
const samePlant=(a,b)=>keyed(a,columns)&&keyed(b,columns)&&columns.filter(k=>k!=='values').every(k=>a[k]===b[k])&&
 values(a.values)&&values(b.values)&&SENSOR.every(k=>a.values[k]===b.values[k]);
function panelView(s){
 const view={...s};
 for(const k of ['binding','staged','applied','frame'])view[k]=s[k]?{...s[k]}:null;
 view.host=s.host?{...s.host,values:{...s.host.values}}:null;
 view.requested=s.requested?{...s.requested,controls:{...s.requested.controls}}:null;
 return Object.freeze(view);
}
function create({send,render=()=>{}}={}){
 let epoch=0,windowState=null,nativeAuthority=null,ctl=null, sentBoundary=null;
 let s={binding:null,canSend:false,phase:'DISCONNECTED',requested:null,staged:null,host:null,applied:null,frame:null,notice:''};
 const emit=p=>{s={...s,...p};render(panelView(s));};
 const flags=()=>{const w=windowState,b=s.binding;return !!(b&&w&&!w.closed&& !w.pending && controlSet(ctl)&& typeof send==='function'&&
    boundary(w.next_target_tick)&&int(w.next_seq,1,COUNT)&&sentBoundary!==w.next_target_tick&&
    !['SENDING','WAIT_APPLIED','WAIT_FRAME'].includes(s.phase));};
 function reset(note='',phase='DISCONNECTED'){
  epoch++;windowState=null;nativeAuthority=null;ctl=null;sentBoundary=null;
  emit({binding:null,canSend:false,phase,requested:null,staged:null,host:null,applied:null,frame:null,notice:note});
 }
 function bind({run_id,rom_sha256,ui_epoch,controls,native_adapter=null}={}){
  reset();
  if(!run(run_id)||rom_sha256!==B25||!int(ui_epoch,1)||!controlSet(controls)||controls.starter!==false){
   emit({notice:'Не принята привязка точной штатной B25 и её модельного управления.'});return false;
  }
  ctl={...controls};nativeAuthority=typeof native_adapter==='object'&&native_adapter!==null?native_adapter:null;
  emit({binding:{run_id,ui_epoch},phase:'AWAIT_CURSOR',notice:''});return true;
 }
 const inScope=(event,cap)=>!!(s.binding&&nativeAuthority&&cap===nativeAuthority&&event?.scope===SAME_NATIVE&&
   event.run_id===s.binding.run_id&&event.ui_epoch===s.binding.ui_epoch);
 function poll(status,ui_epoch){
  if(!s.binding||ui_epoch!==s.binding.ui_epoch||status?.scope!==SCOPE||status.run_id!==s.binding.run_id||typeof status.closed!=='boolean')return false;
  if(status.closed){reset('Модельный источник закрыт; свежих данных нет.','CLOSED');return true;}
  // Reject a delayed status whose gateway cursor points behind the latest accepted one.
  if(boundary(windowState?.next_target_tick)&&boundary(status.next_target_tick)&&status.next_target_tick<windowState.next_target_tick)return false;
  windowState={closed:false,pending:status.pending??null,next_target_tick:status.next_target_tick,next_seq:status.next_seq};
  if(controlSet(status.controls)&&status.controls.starter===false&&(!status.host||status.host.state==='HOST_PLANT_STEP')){
   // Host effective baseline is needed to preserve hidden intake inputs; never write hidden controls from sliders.
   if(!s.requested||['HOST_ONLY','OBSERVED','READY','AWAIT_CURSOR','ERROR'].includes(s.phase))ctl={...status.controls};
  }
  const h=status.host, request=s.requested;
  if(request&&h?.run_id===request.run_id&&h.scope===SCOPE&&h.state==='HOST_PLANT_STEP'&&h.seq===request.seq&&
      h.target_tick===request.target_tick&&h.host_plant_tick===request.target_tick&&h.native_applied===false&&h.actual_native_tick===null&&
      sameControls(h.requested,request.controls)&&h.requested.starter===false){
   const tuple=hostTuple(h);
   if(tuple&&!s.host&&['SENDING','WAIT_APPLIED','HOST_ONLY'].includes(s.phase)){
    ctl={...h.requested};
    emit({host:tuple,phase:nativeAuthority?'WAIT_APPLIED':'HOST_ONLY',
      notice:nativeAuthority?'Хост подготовил входы. Ждём нативное APPLIED.':'Хост выполнил шаг. Нативное APPLIED и свежий кадр не подтверждены.'});
   }
  }else if(!s.requested&&s.phase==='AWAIT_CURSOR')emit({phase:'READY',notice:''});
  emit({canSend:flags()});return true;
 }
 async function request(channel,value){
  if(!flags()||!['pedal_permille','brake_permille'].includes(channel)||!int(value,0,1000))return false;
  const captured=epoch,{run_id}=s.binding,w=windowState;
  const req={run_id,seq:w.next_seq,target_tick:w.next_target_tick,controls:{...ctl,[channel]:value}};
  sentBoundary=req.target_tick;
  emit({phase:'SENDING',requested:req,staged:null,host:null,applied:null,frame:null,canSend:false,notice:'Запрос отправляется для следующего такта модели.'});
  try{
   const ack=await send({...req,controls:{...req.controls}});
   if(captured!==epoch||s.requested!==req)return false;
   if(!stageStates.includes(ack?.state)||ack.scope!==SCOPE||ack.run_id!==req.run_id||ack.seq!==req.seq||ack.target_tick!==req.target_tick||
       ack.native_applied!==false)throw Error('Квитанция хоста не совпала.');
   // Host poll can arrive before stage acknowledgement; never move a completed evidence stage backwards.
   emit({staged:{state:ack.state,seq:req.seq,target_tick:req.target_tick},phase:s.phase==='SENDING'?'WAIT_APPLIED':s.phase,
    notice:s.phase==='SENDING'?'Принято хостом. Подтверждения APPLIED пока нет.':s.notice});
   emit({canSend:flags()});return true;
  }catch(_){
   if(captured===epoch&&s.requested===req){
    emit({phase:'ERROR',requested:null,staged:null,host:null,applied:null,frame:null,canSend:false,
      notice:'Не подтверждено хостом. Тот же модельный такт повторно не отправляется; дождитесь другой границы.'});
    emit({canSend:flags()});
   }
   return false;
  }
 }
 function applied(event,cap){
  const req=s.requested,h=s.host;
  if(!inScope(event,cap)||!req||!s.staged||!h||s.phase!=='WAIT_APPLIED'||event.kind!=='PLANT_APPLIED'||
     event.seq!==req.seq||!int(event.wire_epoch,1)||!hashes(event.evidence_sha256)||!int(event.source_line,1)||
     !samePlant(event.plant,h)||!int(event.applied_tick,h.scheduled_model_input_tick,h.scheduled_model_input_tick+255))return false;
  emit({applied:{tick:event.applied_tick,slot:h.slot,wire_epoch:event.wire_epoch,source_line:event.source_line,evidence_sha256:event.evidence_sha256},
   phase:'WAIT_FRAME',canSend:false,notice:'Нативное APPLIED подтверждено. Ждём более поздний кадр этого же сеанса.'});return true;
 }
 function frame(event,cap){
  const a=s.applied, req=s.requested;
  if(!inScope(event,cap)||!a||!req||s.phase!=='WAIT_FRAME'||event.kind!=='NATIVE_SAMPLE'||event.quality!=='FRESH'||
     event.seq!==req.seq||event.wire_epoch!==a.wire_epoch||event.slot!==a.slot||!int(event.request_tick,a.tick+1,a.tick+STEP-1)||
     !int(event.response_tick,event.request_tick+1,s.host.scheduled_model_input_tick+STEP-1)||
     !hashes(event.evidence_sha256)||!int(event.source_line,1)||!bytes(event.frame_hex)||!int(event.raw,0,65535)||
     typeof event.channel!=='string'||!/^STATUS_[A-Z0-9_]{1,36}$/.test(event.channel)||
     !['RAW8','RAW10'].includes(event.encoding)||event.raw>=2**Number(event.encoding.slice(3))||!frameMatches(event,s.host))return false;
  emit({frame:{tick:event.response_tick,request_tick:event.request_tick,channel:event.channel,raw:event.raw,encoding:event.encoding,
    frame_hex:event.frame_hex,evidence_sha256:event.evidence_sha256,source_line:event.source_line},
    phase:'OBSERVED',notice:'Получен более поздний нативный кадр этого же run. RAW не является физическим измерением.'});
  emit({canSend:flags()});return true;
 }
 return Object.freeze({bind,poll,request,applied,frame,disconnect:reset,get state(){return panelView(s);}});
}
return Object.freeze({SCOPE,SAME_NATIVE,B25,HZ,create,hostTuple});
});
