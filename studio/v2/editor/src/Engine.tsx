import EngineFaultCard from './EngineFaultCard'
import {engineFaultWindow} from './engineFaultWindow'
import {beginRamp,position,releaseRamp,type PedalRamp} from './deskPedal'
import {defaultPrestart,readyTemperatures,StartProfile,DraftTemps,preparing,isFrostPrestart,FrostIntake} from './b25Prestart'
import StartLifecyclePanel from './StartLifecyclePanel'
import DynoPanel from './DynoPanel'
import VmTorqueView from './VmTorqueView'
import {advanceTorque} from './torqueBalance'
import {couplingWindow,v3Window,stockVmIac,stockVmLogicalIo} from './stockVmObservations'
import React,{useState,useEffect,useRef} from 'react'
import {createPortal} from 'react-dom'
import {maps,hex,download} from './project'
import {stockVmRpm} from './mapUnits'
import {useMonitor,linked,type Frame} from './runtime'
import {Reading,Conditions,warmPlant,keys,flags} from './plant'
import {EngineSound} from './engineSound'

const clamp=(v:number)=>Math.round(Math.max(0,Math.min(100,v)))
const arc=(v:number,r=70)=>[104-r*Math.cos(v*Math.PI/200),95-r*Math.sin(v*Math.PI/200)]
const num=(x:number|undefined,d=1)=>x===undefined?'—':x.toFixed(d)
function Pedal({value,change,disabled,snap,blip,f,session}:{session:string|null,value:number,change:(v:number)=>void,disabled:boolean,snap:boolean,blip:()=>void,f:Reading|null}){
 const drag=useRef<{y:number,value:number,arc:boolean,pointer:number,session:string,last:number}|null>(null)
 // Space operates only on the focused pedal. Reuse the map desk's ramp, not a new input model.
 const latest=useRef({value,change,session,disabled});latest.current={value,change,session,disabled}
 const svg=useRef<SVGSVGElement>(null)
 const press=useRef<{r:PedalRamp,last:number,session:string|null,clock:Window,id:number}|null>(null)
 function endPress(restore:boolean){
  const p=press.current;if(!p)return
  p.clock.clearInterval(p.id);press.current=null
  const l=latest.current
  if(restore&&p.session===l.session&&!l.disabled&&p.last!==p.r.origin)l.change(p.r.origin)
 }
 function endDrag(restore:boolean){
  const d=drag.current;drag.current=null
  if(!d)return
  const el=svg.current,l=latest.current
  if(el?.hasPointerCapture(d.pointer))el.releasePointerCapture(d.pointer)
  if(restore&&l.session===d.session&&!l.disabled&&d.last!==d.value)l.change(d.value)
 }
 function spaceDown(e:React.KeyboardEvent<SVGSVGElement>){
  if(e.code!=='Space'||e.altKey||e.ctrlKey||e.metaKey||disabled||!session||drag.current)return
  e.preventDefault();e.stopPropagation()
  if(e.repeat||press.current&&!press.current.r.down)return
  const w=e.currentTarget.ownerDocument.defaultView;if(!w)return
  const origin=press.current?.r.origin??value;endPress(false)
  const p={r:{...beginRamp(value,w.performance.now()),origin},last:value,session,clock:w,id:0}
  press.current=p;p.id=w.setInterval(()=>{
   const l=latest.current;if(l.session!==p.session||l.disabled){endPress(false);return}
   const v=position(p.r,w.performance.now())
   if(v!==p.last){p.last=v;l.change(v)}
   if(p.r.down&&v===p.r.origin)endPress(false)
  },60)
 }
 useEffect(()=>{
  const d=svg.current?.ownerDocument,w=d?.defaultView;if(!d||!w)return
  const blur=()=>{endDrag(true);endPress(true)},hide=()=>{if(d.hidden)blur()}
  w.addEventListener('blur',blur);d.addEventListener('visibilitychange',hide)
  return ()=>{w.removeEventListener('blur',blur);d.removeEventListener('visibilitychange',hide);blur()}
 },[session])
 function point(e:React.PointerEvent<SVGSVGElement>,start=false){
  if(disabled||!session)return
  const el=e.currentTarget,r=el.getBoundingClientRect()
  if(!r.width||!r.height)return
  const x=(e.clientX-r.left)*170/r.width,y=(e.clientY-r.top)*120/r.height
  if(start){
   if(drag.current)return
   const origin=press.current?.r.origin??value;endPress(false)
   el.focus();el.setPointerCapture(e.pointerId)
   drag.current={y,value:origin,arc:x<99&&y<101,pointer:e.pointerId,session,last:value}
  }
  const d=drag.current
  if(!d||d.pointer!==e.pointerId||d.session!==session)return
  const next=d.arc?clamp(Math.atan2(Math.max(0,95-y),Math.max(0,104-x))*200/Math.PI):start?d.last:clamp(d.value+(d.y-y)*1.25)
  if(d.last!==next){d.last=next;change(next)}
 }
 const [nx,ny]=arc(value,66)
 return <div className="gasZone">
 <div className="engineLabel">Педаль газа <span>TPS</span></div>
 <div className="gasFace">
 <svg ref={svg} className="gas" viewBox="0 0 170 120" preserveAspectRatio="none" role="slider" aria-label="Педаль газа" aria-describedby="stand-pedal-help" aria-disabled={disabled} aria-valuenow={value} aria-valuemin={0} aria-valuemax={100} tabIndex={disabled?-1:0}
 onBlur={()=>{endDrag(true);endPress(true)}} onKeyUp={e=>{const p=press.current;if(e.code==='Space'&&p){e.preventDefault();p.r=releaseRamp(p.r,p.clock.performance.now(),p.last)}}}
 onKeyDown={e=>{spaceDown(e);const delta=e.shiftKey?10:1,move:Record<string,number>={ArrowUp:value+delta,ArrowRight:value+delta,ArrowDown:value-delta,ArrowLeft:value-delta,Home:0,End:100,PageUp:value+10,PageDown:value-10}
 if(!disabled&&Object.hasOwn(move,e.key)){e.preventDefault();e.stopPropagation();endDrag(false);endPress(false);change(clamp(move[e.key]))}}}
 onPointerDown={e=>{if(e.button===0)point(e,true)}} onPointerMove={e=>{if(e.currentTarget.hasPointerCapture(e.pointerId))point(e)}} onPointerUp={e=>{if(drag.current?.pointer===e.pointerId)endDrag(true)}}
 onPointerCancel={e=>{if(drag.current?.pointer===e.pointerId)endDrag(true)}} onLostPointerCapture={e=>{if(drag.current?.pointer===e.pointerId)endDrag(true)}}>
 <title>Нажмите на шкалу или тяните педаль вверх и вниз. Стрелки меняют газ на 1 %, с Shift на 10 %.</title>
 <defs><linearGradient id="metal"><stop stopColor="#647689"/><stop offset=".43" stopColor="#cad6e0"/><stop offset="1" stopColor="#7a8b9d"/></linearGradient>
 <linearGradient id="sweep" x2="1" y2="1"><stop stopColor="#27c9d8" stopOpacity=".52"/><stop offset="1" stopColor="#25afca" stopOpacity=".03"/></linearGradient></defs>
 <path d="M34 95 A70 70 0 0 1 104 25 V95Z" fill="#132a37" stroke="#405563"/>
 <path d={'M104 95 H34 A70 70 0 0 1 '+arc(value).join(' ')+'Z'} fill="url(#sweep)"/>
 <path d="M34 95 A70 70 0 0 1 104 25" pathLength="100" stroke="#4cdedb" strokeWidth="3" strokeDasharray={value+' 101'} fill="none"/>
 {Array.from({length:21},(_,i)=>{const [x,y]=arc(i*5),[a,b]=arc(i*5,i%5?66:62),[u,v]=arc(i*5,83);return <g key={i}><line x1={x} y1={y} x2={a} y2={b} stroke={i%5?'#64818f':'#d0e7f5'}/>{i%5===0&&<text x={u} y={v+3} textAnchor="middle" fontSize="10" fill="#b4cfde">{i*5}%</text>}</g>})}
 <line x1="104" y1="95" x2={nx} y2={ny} stroke="#74ebff" strokeWidth="2.6"/><circle cx="104" cy="95" r="5" fill="#4ed6dd"/>
 <path d="M98 108l27-14 34 4-27 16z" fill="#40515e" stroke="#96aab9"/>
 <g transform={'rotate('+(10+.38*value)+' 117 103)'}><path d="M106 104V35l22-3 5 4v67l-19 5Z" fill="#475865" stroke="#9eb2c4"/><path d="M106 104V35l22-3v68Z" fill="url(#metal)"/>
 {[110,114,118,122].map(i=><path key={i} d={'M'+i+' 40v22m0 6v28'} stroke="#364955" strokeWidth="2.4"/>)}</g>
 </svg>
 <div className="gasRead"><b>{value}<small> %</small></b><span>{num(f?.model.tpsV,2)} В</span><small>Применено</small><strong data-id="gasActual">{f?f.pedal+' %':'—'}</strong></div></div>
 <small className="standPedalHint" id="stand-pedal-help">Удерживайте педаль или нажмите <kbd>Пробел</kbd> в фокусе. Отпускание возвращает газ.</small>
 <div className="presets">{[0,25,50,100].map(v=><button key={v} disabled={disabled} className={v===value?'picked':''} title={v===0?'Сбросить газ до 0 %':undefined} onClick={()=>{endDrag(false);endPress(false);change(v)}}>{v}%</button>)}<button disabled={disabled} className={snap?'picked':''} onClick={blip} title="Газ до 75 % на 0,6 с с возвратом">Перегазовка</button></div>
 </div>
}
type TrendFrame=Reading&Partial<Pick<Frame,'ram'|'rpmEvidence'|'nativeTick'>>
type ChartRow={t:number;rpm:number;cd:number|null;tCoolant:number;tAir:number;gas:number;load:number;hold:number|null}
const setup={
 rpm:{name:'Обороты',unit:'об/мин',min:0,max:7000,series:[['rpm','Модель','#7cddc1'],['cd','ЭБУ · CD','#93c5fc'],['hold','Цель стенда','#f4bd65']]},
 temperature:{name:'Температуры',unit:'°C',min:-40,max:125,series:[['tCoolant','ОЖ · модель','#f4bd65'],['tAir','Впуск · модель','#93c5fc']]},
 input:{name:'Управление',unit:'%',min:0,max:100,series:[['gas','Педаль · применено','#7cddc1'],['load','Ручная нагрузка · применена','#f4bd65']]},
} as const
function Trend({samples,frame,run,source,online}:{samples:readonly TrendFrame[];frame:Reading|null;run:string|null;source:string;online:boolean}){
 const [chart,choose]=useState<keyof typeof setup>('rpm'),[span,zoom]=useState(10)
 const [fixed,freeze]=useState<ChartRow[]|null>(null),[cursor,inspect]=useState<number|null>(null)
 const fresh=online&&!!frame
 useEffect(()=>{if(!fresh){freeze(null);inspect(null)}},[fresh])
 const latest=frame?.tick??0
 const rows=fresh?fixed??samples.slice(-420).filter(s=>s.tick<=latest&&s.tick>=latest-15*8e6-1000).map(s=>({
  t:s.tick/8e6,rpm:s.rpm,cd:s.ram?stockVmRpm({source,run,done:false,frame:{...s,ram:s.ram}})?.rpm??null:null,
  tCoolant:s.ect,tAir:s.air,gas:s.pedal,load:s.load,hold:s.model.holdRpm||null
 })):[] as ChartRow[]
 const end=rows.at(-1)?.t??0,start=end-span,visible=rows.filter(s=>s.t>=start)
 const cfg=setup[chart],x=(t:number)=>(t-start)*800/span
 const max=chart==='rpm'?Math.max(cfg.max,Math.ceil(Math.max(0,...visible.map(s=>s.cd??0))/1000)*1000):cfg.max
 const y=(n:number)=>109-(n-cfg.min)*98/(max-cfg.min)
 const idx=cursor===null?visible.length-1:visible.findIndex(s=>s.t===cursor)
 const picked=visible[idx]
 function nearest(e:React.PointerEvent<SVGSVGElement>){
  const box=e.currentTarget.getBoundingClientRect()
  if(!visible.length||!box.width)return
  const t=start+Math.max(0,Math.min(1,(e.clientX-box.left)/box.width))*span
  if(t<visible[0].t-.05){inspect(null);return}
  const hit=visible.reduce((a,s)=>Math.abs(s.t-t)<Math.abs(a.t-t)?s:a)
  inspect(Math.abs(hit.t-t)<=.05?hit.t:null)
 }
 return <section className="standTrend" aria-label="История стенда">
  <div className="standTrendTools">
   <div role="group" aria-label="Величины графика">{(Object.keys(setup) as Array<keyof typeof setup>).map(k=><button key={k} aria-pressed={chart===k} onClick={()=>choose(k)}>{setup[k].name}</button>)}</div>
   <div role="group" aria-label="Окно графика">{[5,10,15].map(n=><button key={n} aria-pressed={span===n} onClick={()=>{zoom(n);inspect(null)}}>{n} с</button>)}
   <button disabled={!visible.length} aria-pressed={!!fixed&&fresh} onClick={()=>{freeze(fixed?null:rows);inspect(null)}} title="Останавливает только обновление графика">{fixed&&fresh?'Продолжить график':'Пауза графика'}</button></div>
  </div>
  <div className="standTrendSource"><span data-id="stand-series-state">{!online?'Стенд выключен':!fresh?'Нет свежего кадра':fixed?'История · пауза графика':'История текущего сеанса'}</span><small>{cfg.min}…{max} {cfg.unit}</small></div>
  <div className="standTrendPanel">
   <svg viewBox="0 0 800 120" preserveAspectRatio="none" tabIndex={visible.length?0:-1} role="img" aria-label="График. Стрелки переключают точку просмотра" onPointerMove={nearest} onPointerDown={nearest}
    onKeyDown={e=>{if(!visible.length||!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return;e.preventDefault()
     const next=e.key==='Home'?0:e.key==='End'?visible.length-1:Math.max(0,Math.min(visible.length-1,(idx<0?visible.length-1:idx)+(e.key==='ArrowLeft'?-1:1)))
     inspect(visible[next].t)
    }}>
    {cfg.series.map(([key,label,color])=>{
     const coords=visible.map((s,i)=>s[key]===null?null:{x:x(s.t),y:y(s[key]!),split:i===0||visible[i-1][key]===null||s.t-visible[i-1].t>.081})
     const d=coords.map(p=>p?(p.split?'M':'L')+p.x.toFixed(2)+' '+p.y.toFixed(2):'').join(' ')
     const last=coords.at(-1),mark=picked?.[key]
     return <g key={key}><title>{label}</title><path data-series={key} d={d} stroke={color} fill="none" strokeWidth="1.8" strokeDasharray={key==='hold'?'5 4':undefined} vectorEffect="non-scaling-stroke"/>
      {last&&last.split&&<path d={`M${last.x} ${last.y} h-.5`} stroke={color} strokeWidth="3" vectorEffect="non-scaling-stroke"/>}
      {picked&&mark!=null&&cursor!==null&&<path d={`M${x(picked.t)} ${y(mark)-3} v6`} stroke={color} strokeWidth="3" vectorEffect="non-scaling-stroke"/>}</g>
    })}
    {picked&&cursor!==null&&<path d={`M${x(picked.t)} 0V120`} stroke="#e3eef6" strokeOpacity=".6" vectorEffect="non-scaling-stroke"/>}
   </svg>
   {!visible.length&&<span>Нет точек для графика</span>}
  </div>
  <div className="standTrendAxis"><span>−{span} с</span><span>−{span/2} с</span><span>0 с</span></div>
  <div className="standTrendLegend">{cfg.series.map(([key,label,color])=><span key={key}><i style={{background:color}}/>{label} <b data-value={key}>{picked?.[key]==null?'—':num(picked[key],chart==='temperature'?1:0)}</b></span>)}
   {picked&&<small data-id="stand-chart-tick">{picked.t.toFixed(2)} с сеанса{cursor!==null?' · курсор':''}</small>}</div>
 </section>
}
type Props={workspaceLayout?:{view:'balanced'|'focus';density:'compact'|'comfortable';blockVmStart?:boolean},workspaceNavigation?:(leave:()=>void)=>React.ReactNode,workspaceStatus?:(modelOnly:boolean,modelOn:boolean,state:string)=>React.ReactNode,light?:boolean,themeSwitch?:React.ReactNode,visible:boolean,vm:ReturnType<typeof useMonitor>,staged:number[],send:(v:number[])=>void,power:(profile?:StartProfile,temperatures?:DraftTemps,frostIntake?:FrostIntake)=>void,pick:(i:number)=>void,close:()=>void,popup:Window|null,dock:(w:Window|null)=>void}
export default function Engine({visible,light,themeSwitch,workspaceNavigation,workspaceStatus,workspaceLayout,vm,staged,send,power,pick,close,popup,dock}:Props){
 const [labStart,setLabStart]=useState(false)
 const {view,running,busy,call}=vm
 const [prepareTemps,selectPrestart]=useState(false),[preDraft,editPreDraft]=useState<DraftTemps>({...defaultPrestart})
 const [prepFrost,selectFrost]=useState(false),[frostIntake,setFrostIntake]=useState<FrostIntake>(-20)
 const frostActive=running&&isFrostPrestart(view.prestart,view.run)
 const pausedForPrestart=running&&preparing(view.prestart)
 const [dynoOpen,showDyno]=useState(false)
 const [iacProfile,pickIacProfile]=useState<StartProfile>('start')
 const mayPrepare=linked&&!running&&iacProfile==='start'&&prepareTemps
 const mayFrost=linked&&!running&&iacProfile==='start'&&prepFrost
 const [solo,local]=useState(!linked),[on,start]=useState(!linked),[paused,freeze]=useState(false),[rate,speed]=useState(1)
 const [input,change]=useState([0,11,20,3000]),[sim,adjust]=useState<Conditions>({}),[last,update]=useState<Reading|null>(null)
 const [hint,hintText]=useState(''),[snap,flash]=useState(false)
 const plant=useRef(warmPlant()),log=useRef<Reading[]>([]),crank=useRef(false)
 const timer=useRef(0),prior=useRef(0)
 const only=solo&&!running,live=only?on:running,f=only?last:view.frame,m=f?.model
 const fault=engineFaultWindow(view,!only&&linked,busy)
 const ecuRpm=only?null:stockVmRpm(view)
 const couple=only?null:couplingWindow(view)
 // Remember only the confirmed run's profile, never the latest actuation values.
 const [confirmedCoupling,setConfirmedCoupling]=useState<{run:string; calibration:string|undefined}|null>(null)
 const confirmedNow=!!couple,calibrationNow=couple?.calibration
 useEffect(()=>{
  const activeRun=running&&!only?view.run:null
  setConfirmedCoupling(prior=>{
   if(!activeRun)return null
   if(!confirmedNow)return prior?.run===activeRun?prior:null
   return prior?.run===activeRun&&prior.calibration===calibrationNow?prior:{run:activeRun,calibration:calibrationNow}
  })
 },[running,only,view.run,confirmedNow,calibrationNow])
 const coupledDisplay=!only&&running&&view.run!==null&&(confirmedNow||confirmedCoupling?.run===view.run)
 const activeCalibration=coupledDisplay?(confirmedNow?calibrationNow:confirmedCoupling?.run===view.run?confirmedCoupling.calibration:undefined):undefined
 const geoCatch=activeCalibration==='LAB_GEOMETRIC_START_LG1'
 const v3Catch=activeCalibration==='MODEL_ONLY_V3_AIR_FILM'||activeCalibration==='MODEL_ONLY_V3_WITH_LG1_ACTUATION'
 const v3=only||!running?null:v3Window(view)
 const iac=only?null:stockVmIac(view),logical=only?null:stockVmLogicalIo(view)
 const [sound,setSound]=useState(false),[volume,setVolume]=useState(45),[loadingSound,setLoadingSound]=useState(false)
 const audio=useRef<EngineSound|null>(null),audioRequest=useRef(0),audioPending=useRef(false)
 const recording=useRef<AudioBuffer|null>(null)
 function pending(value:boolean){audioPending.current=value;setLoadingSound(value)}
 const [soundOrigin,origin]=useState(''),[recordDuration,recordLength]=useState(0)
 const [trimStart,setTrimStart]=useState('0'),[trimLength,setTrimLength]=useState('0.8'),[sampleRpm,setSampleRpm]=useState('850')
 function audioEngine(){if(!audio.current)audio.current=new EngineSound(new AudioContext());return audio.current}
 async function loadRecording(file:File){
  const request=++audioRequest.current
  pending(true)
  try{
   if(file.size>20*1024*1024)throw Error('Нужен WAV или MP3 до 20 МБ')
   const e=audioEngine()
   // User gesture permits the audio graph to resume; decode async after that.
   await e.resume()
   const raw=await file.arrayBuffer()
   const decoded=await e.decode(raw)
   if(request!==audioRequest.current)return
   const length=Math.min(1,Math.floor(decoded.duration*100)/100)
   e.useRecording(decoded,0,length,850)
   recording.current=decoded;recordLength(decoded.duration)
   setTrimStart('0');setTrimLength(String(length));setSampleRpm('850')
   origin(file.name);setSound(true);hintText('')
  }catch(err){if(request===audioRequest.current)hintText(err instanceof Error?err.message:'Не удалось открыть аудио')}
  finally{if(request===audioRequest.current)pending(false)}
 }
 function applyRecording(){
  try{
   if(!recording.current||!audio.current)return
   audio.current.useRecording(recording.current,+trimStart,+trimLength,+sampleRpm)
   audio.current.update(f,sound&&live&&!(only&&paused),volume);hintText('')
  }catch(err){hintText(err instanceof Error?err.message:'Не удалось выбрать фрагмент')}
 }
 function useSynth(){
  ++audioRequest.current;pending(false);audio.current?.resetRecording();recording.current=null;origin('Рядная шестёрка');recordLength(0)
  audio.current?.update(f,sound&&live&&!(only&&paused),volume);hintText('')
 }
 async function toggleSound(){
  if(sound||audioPending.current){
   ++audioRequest.current;pending(false);setSound(false);audio.current?.update(null,false,0);return
  }
  const request=++audioRequest.current
  pending(true)
  try{
   await audioEngine().resume()
   if(request===audioRequest.current){setSound(true);hintText('')}
  }catch{
   if(request===audioRequest.current){setSound(false);hintText('Браузер не разрешил запустить звук')}
  }finally{if(request===audioRequest.current)pending(false)}
 }
 useEffect(()=>{audio.current?.update(f,sound&&live&&!dynoOpen&&!(only&&paused),volume)},[f,sound,live,paused,only,volume,dynoOpen])
 useEffect(()=>()=>{++audioRequest.current;audio.current?.close();audio.current=null},[])
 const cfg=only?input:staged,buf=only?log.current:vm.samples
 const hold=cfg[3]||0
 const [target,setTarget]=useState(hold||3000)
 const [draft,write]=useState(String(hold||3000))
 function goal(v:number){
  const a=Math.min(6400,Math.max(800,Math.round(v)))
  setTarget(a);write(String(a))
  if(hold)set(3,a)
 }
 function applyGoal(){
  if(!draft.trim()||!Number.isFinite(+draft)){write(String(target));return}
  goal(+draft)
 }
 useEffect(()=>{if(hold){setTarget(hold);write(String(hold))}},[hold])
 const settings=useRef({cfg,sim});settings.current={cfg,sim}
 const activeRun=useRef(view.run);activeRun.current=view.run
 function advance(){
  const {cfg:[gas,load,air,hold],sim}=settings.current
  const x=plant.current(gas,load,air,crank.current,sim,hold)
  crank.current=false;log.current.push(x);if(log.current.length>12000)log.current.shift();update(x)
 }
 useEffect(()=>{
  if(!only||!on||paused||labStart||dynoOpen)return
  const id=window.setInterval(()=>{advance();if(rate===2)advance()},40)
  return ()=>window.clearInterval(id)
 },[only,on,paused,rate,labStart,dynoOpen])
 function cancel(){window.clearTimeout(timer.current);timer.current=0;flash(false)}
 function setGas(v:number){cancel();set(0,v)}
 function set(i:number,v:number){
  const a=settings.current.cfg.slice();a[i]=v;settings.current.cfg=a
  if(only)change(a);else if(running)send(a)
 }
 function blip(){
  if(!timer.current)prior.current=cfg[0]
  cancel();flash(true);set(0,Math.max(75,prior.current))
  const id=view.run
  timer.current=window.setTimeout(()=>{if(only||id===activeRun.current)setGas(prior.current);else cancel()},600)
 }
 function leave(){
  if(timer.current)setGas(prior.current)
  close()
 }
 useEffect(()=>()=>window.clearTimeout(timer.current),[])
 useEffect(()=>{if(!only&&!running)cancel()},[only,running,view.run])
 function switchPower(){
  cancel()
  if(!only){power(iacProfile,mayPrepare?preDraft:undefined,mayFrost?frostIntake:undefined);return}
  if(!on){plant.current=warmPlant();log.current=[];crank.current=false}
  change([0,input[1],input[2],input[3]]);update(null);freeze(false);start(!on)
 }
 useEffect(()=>{
  if(!popup||!visible)return
  const finished=()=>dock(null),exit=()=>popup.close()
  popup.addEventListener('pagehide',finished);window.addEventListener('pagehide',exit)
  return ()=>{popup.removeEventListener('pagehide',finished);window.removeEventListener('pagehide',exit);if(!popup.closed)popup.close()}
 },[popup,visible])
 function separate(){
  if(popup){dock(null);return}
  const win=window.open('','_blank','popup,width=1344,height=790,resizable=yes,scrollbars=yes')
  if(!win){hintText('Всплывающее окно заблокировано браузером');return}
  win.document.title='Motronic Studio · Виртуальный двигатель'
  document.querySelectorAll('style').forEach(s=>win.document.head.appendChild(s.cloneNode(true)))
  win.document.documentElement.lang='ru';hintText('');dock(win)
 }
 function save(){
  if(!only){vm.save();return}
  const rows=log.current.map(x=>['M50_MODEL',x.tick/8e6,x.rpm,x.pedal,x.load,x.air,x.ect,...keys.map(k=>x.model[k]),...flags.map(k=>+x.model[k])].join(','))
  download('M50_model.csv',['source,time_s,model_rpm,pedal_pct,manual_load_pct,air_C,model_ect_C,'+[...keys,...flags].join(','),...rows].join('\r\n'))
 }
 const disabled=!only&&(!running||pausedForPrestart||frostActive)
 const vmStartBlocked=!only&&!running&&!!workspaceLayout?.blockVmStart
 function slider(name:string,v:number,unit:string,min:number,max:number,fn?:(n:number)=>void,reset?:()=>void,step=1){
  return <div className="engSlider"><div><span>{name}</span>{reset&&<button onClick={reset}>Авто</button>}<b>{num(v,step===1?0:1)} {unit}</b></div>
   <input aria-label={name} type="range" step={step} min={min} max={max} value={v} disabled={disabled||!fn} onChange={e=>fn?.(+e.target.value)}/></div>
 }
 const state=pausedForPrestart?'Подготовка B25':paused&&only?'Пауза':!live?'Выключен':!f?'Нет свежего кадра':m?.starter?'Пуск':m?.running?'Работает':'Заглох'
 const hits=view.hits.slice().sort((a,b)=>b[1]-a[1])
 const kw=f?f.model.torque*f.rpm*Math.PI/30000:undefined
 const appliedHold=m?.holdRpm??0,holdPending=f!==null&&hold!==appliedHold
 const saturated=!!(live&&f&&hold&&appliedHold&&f.rpm>appliedHold+2&&f.model.brakeNm>=320)
 const holdState=!f?'—':holdPending&&!hold?'Выход в ручной режим':saturated?'Тормоз на максимуме':
  !appliedHold?(hold?'Ожидание цели':'Нагрузка '+f.load+' %'):f.rpm>appliedHold+2?'Торможение':
  Math.abs(f.rpm-appliedHold)<=2&&f.model.brakeNm>0?'Удержание':f.model.brakeNm>0?'Подвод':'Ниже цели'
 const setpoint=holdPending?'Запрос '+(hold||'ручной')+' · факт '+(appliedHold||'ручной'):
  appliedHold?'Цель '+appliedHold:hold?'Запрос '+hold:'Ручной режим'
 if(dynoOpen&&only&&visible){const panel=<DynoPanel close={()=>showDyno(false)}/>;return popup?createPortal(panel,popup.document.body):panel}
 const profileProof=activeCalibration==='MODEL_ONLY_V3_WITH_LG1_ACTUATION'?'V3 × LG1 · эксперимент':activeCalibration==='MODEL_ONLY_V3_AIR_FILM'?'V3 strict · без горения':geoCatch?'LG1 · геометрическая модель':coupledDisplay?'Контур 7951 · гипотезы':only?'Без прошивки':null
 const ui=<div className={'engineShell standA6'+(light?' classicEngine':'')} data-workspace-view={workspaceLayout?.view} data-workspace-density={workspaceLayout?.density}><div className="enginePanel">
 <div className="engTop">{workspaceNavigation?workspaceNavigation(leave):<><div className="brand"><i/><i/><i/><strong>MOTRONIC</strong><span>STUDIO</span></div>
 <button onClick={leave}>← Карты</button><strong>Виртуальный двигатель</strong></>}<div className="space"/>
 <button disabled={running||busy} onClick={()=>{setSound(false);audio.current?.update(null,false,0);setLabStart(true)}}>Пуск и прогрев</button>{themeSwitch}{only&&<button onClick={()=>{setSound(false);audio.current?.update(null,false,0);showDyno(true)}}>Динамометр</button>}<button onClick={save} disabled={!buf.length}>↓ CSV</button><button onClick={separate}>{popup?'Вернуть в Studio':'Отдельное окно ↗'}</button></div>
 <div className="engBar">
 {workspaceStatus?workspaceStatus(only,on,state):<span className={'engStatus '+(f?'litState':'')}>● {state}</span>}
 {linked&&<select aria-label="Источник стенда" value={only?'local':'vm'} disabled={live||busy} onChange={e=>{cancel();local(e.target.value==='local')}}><option value="vm">Виртуальный 405</option><option value="local">Только модель</option></select>}
 {linked&&!only&&<select aria-label="Профиль виртуального двигателя" value={iacProfile} disabled={live||busy} onChange={e=>pickIacProfile(e.target.value as StartProfile)}>
  <option value="start">РХХ: модель</option><option value="startiacplus">Опыт РХХ: HSO3−HSO2</option><option value="startiacminus">Опыт РХХ: HSO2−HSO3</option><option value="startcoupled">Контур 7951 · гипотезы топлива и искры</option><option value="startcoupledgeo">Контур 7951 · геометрический подхват LG1 (модель)</option><option value="startcoupledv3">V3 · воздух и плёнка, без калибровки горения</option><option value="startcoupledv3experiment">V3 × LG1 · экспериментальная модель двигателя</option></select>}
 <button className={'ignition '+(live?'fired':'')} disabled={!only&&(busy||vmStartBlocked||mayPrepare&&!readyTemperatures(preDraft))} title={vmStartBlocked?'Сначала отключите диагностику':undefined} onClick={switchPower}><i/>{live?'Зажигание':only?'Пуск модели':mayFrost?'Подготовить мороз':mayPrepare?'Подготовить стенд':'Пуск стенда'}</button>
 <button className="starter" aria-pressed={!!m?.starter} title="Прокрутка при оборотах ниже 500" disabled={!live||(!only&&busy)||!!f&&f.rpm>=500||pausedForPrestart&&(!f||view.prestart?.phase!=='APPLIED_AT_REST')} onClick={()=>{if(only)crank.current=true;else call('crank/'+view.run)}}>{m?.starter?'↻ Стартер активен':'↻ Стартер'}</button>
 <button className="engStop" aria-label="Стоп" disabled={!live||(!only&&busy)} onClick={switchPower}>■ Стоп</button>
 {only?<><button disabled={!on} onClick={()=>freeze(!paused)}>{paused?'Продолжить':'Пауза'}</button><button disabled={!on||!paused} onClick={advance}>Шаг 40 мс</button>
 {[1,2].map(r=><button key={r} className={r===rate?'picked':''} onClick={()=>speed(r)}>{r}×</button>)}</>:<span className="dataState">{view.state}</span>}
 <div className="space"/><button type="button" aria-pressed={sound} onClick={toggleSound} title="Запись или синтез по оборотам и нагрузке">{loadingSound?'Загрузка звука…':sound?'Звук: вкл.':'Звук: выкл.'}</button>
 {sound&&<input className="soundVolume" type="range" min={0} max={100} value={volume} aria-label="Громкость двигателя" onChange={e=>setVolume(+e.target.value)}/>}
 <small>{only?'Модель без ЭБУ':'Bosch M3.1 · 405 · 7951.bin'}</small><code>{f?(f.tick/8e6).toFixed(2):'—'} с</code>
 </div>
 <section className="standOverview" aria-label="Основные показатели стенда">
 <div className="standIdentity"><small>МОТОРНЫЙ СТЕНД</small><h1>BMW M50B25</h1><span>{only?'Автономная модель':'Модель + виртуальный 405'}</span>{profileProof&&<strong data-id="stand-profile">{profileProof}</strong>}</div>
 <div className="engineRPM standMetric standModel"><div className="rpmTitle">Обороты модели <span data-id="setpoint">{setpoint}</span></div><b data-id="rpm">{num(f?.rpm,0)} <small>об/мин</small></b><div className="revbar"><i style={{width:(f?f.rpm/68:0)+'%'}}/>{!!hold&&<b className="revMarker" style={{left:hold/68+'%'}}/>}</div></div>
 {!only&&<div data-id="ecu-rpm" className="standMetric standEcu" title="Снимок CD × 40. Не штатный ответ диагностики.">Обороты ЭБУ (VM RAM)<b>{ecuRpm?ecuRpm.rpm+' об/мин':'—'}</b><small>{ecuRpm?'CD '+hex(ecuRpm.raw,2):'Нет свежего кадра'}</small></div>}
 {only&&<div className="standMetric standEcu"><span>Обороты ЭБУ</span><b>—</b><small>ЭБУ не подключён</small></div>}
 <div className="standMetric standTemp"><span>ОЖ двигателя</span><b>{num(f?.ect)} <small>°C</small></b><small>Модель · ОЖ</small></div>
 <div className="standMetric standTemp"><span>Воздух на впуске</span><b>{num(f?.air,0)} <small>°C</small></b><small>Модель · IAT</small></div>
 </section>
 <div className="engineBody">
 <div className="engLeft">
 <div className="engBox env"><div className="engHead">Условия и нагрузка</div>
 {linked&&!only&&(iacProfile==='start'||view.prestart)&&<div className="engineRecording">
  <fieldset disabled={running||busy}>
   <legend>Подготовка виртуального B25</legend>
   <label><input type="checkbox" checked={prepareTemps} onChange={e=>{selectPrestart(e.target.checked);if(e.target.checked)selectFrost(false)}}/> Задать температуры до стартера</label>
   <label><input type="checkbox" checked={prepFrost} onChange={e=>{selectFrost(e.target.checked);if(e.target.checked)selectPrestart(false)}}/> Мороз (лаборатория)</label>
   {prepFrost&&<label>Впуск лаборатории <select aria-label="Впуск в лаборатории" value={frostIntake} onChange={e=>setFrostIntake(e.target.value==='20'?20:-20)}>
    <option value={-20}>−20 °C</option><option value={20}>+20 °C · контроль</option>
   </select></label>}
   {prepareTemps&&<div><label>ОЖ <input aria-label="Начальная ОЖ B25" type="number" min={0} max={100} step={1} value={preDraft.coolant} onChange={e=>editPreDraft({...preDraft,coolant:e.target.value})}/> °C</label>
   {' '}<label>Впуск <input aria-label="Начальный впуск B25" type="number" min={0} max={50} step={1} value={preDraft.intake} onChange={e=>editPreDraft({...preDraft,intake:e.target.value})}/> °C</label></div>}
  </fieldset>
  <small>{view.prestart?.phase==='APPLIED_AT_REST'?'Принято окно при 0 об/мин. Теперь можно включить стартер.':
   view.prestart?.phase==='WAITING_FRAME'?'Ожидание свежего окна без прокрутки.':
   view.prestart?.phase==='STARTER_SELECTED'?'Начальные условия были внесены до прокрутки.':'По умолчанию +82 °C / +20 °C. Подготовка не запускает стартер.'}</small>
  {prepFrost&&<small>ОЖ −20 °C; впуск {frostIntake} °C. Только виртуально: новый сеанс, отдельный стартер и OFF.</small>}
  {running&&view.prestart&&<small data-id="b25-prestart">Начальные условия модели: ОЖ {view.prestart.requestedCoolantC} °C, впуск {view.prestart.requestedIntakeC} °C. Не ответ ЭБУ.</small>}
 </div>}
 <Pedal session={live&&!pausedForPrestart?(only?'local':view.run):null} value={cfg[0]} disabled={disabled} f={f} snap={snap} change={setGas} blip={blip}/>
 {m?.airGs!==undefined&&<div className="brakeRead"><span>Воздух модели: дроссель + РХХ</span><b>{num(m.throttleAirGs,2)} + {num(m.iacAirGs,2)} = {num(m.airGs,2)} г/с</b></div>}
 {m?.idleControl==='VM_LOGIC_EXPERIMENT'&&<small>Две логические линии VM · полярность и расход не откалиброваны</small>}
 {m?.idleControl==='MODEL_FALLBACK'&&!only&&<small>Опыт РХХ не активен: нужны тёплый ХХ и свежее окно VM</small>}
 <div className="dynoHold">
 <div><button className={hold?'picked':''} aria-pressed={!!hold} disabled={disabled||!!(only&&sim.balanceStep)||(!only&&m?.idleControl!==undefined&&m.idleControl!=='MODEL_LEGACY')} onClick={()=>set(3,hold?0:target)}>{hold?'✓ ':''}Удержание</button>
 <input aria-label="Цель удержания" disabled={frostActive} type="number" min={800} max={6400} step={1} value={draft} onChange={e=>write(e.target.value)} onBlur={applyGoal} onKeyDown={e=>{if(e.key==='Enter')e.currentTarget.blur()}}/><span>об/мин</span></div>
 <input aria-label="Целевые обороты" disabled={frostActive} type="range" min={800} max={6400} step={50} value={target} onChange={e=>goal(+e.target.value)}/>
 </div>
 <div className="engineSliders">
 {hold?<div className="brakeRead"><span>Тормоз стенда</span><b data-id="brake">{num(m?.brakeNm)} Н·м</b></div>:slider('Нагрузка стенда',cfg[1],'%',0,60,v=>set(1,v))}
 <small className="standAppliedLoad" data-id="stand-load-applied">{appliedHold?'Тормоз применён: '+num(m?.brakeNm)+' Н·м':f?'Нагрузка применена: '+f.load+' %':'Нагрузка применена: —'}</small>
 {only||f?slider('Температура ОЖ',only?sim.coolant??f?.ect??82:f!.ect,'°C',frostActive?-20:0,122,only?v=>adjust({...sim,coolant:v}):undefined,only&&sim.coolant!==undefined?()=>adjust({...sim,coolant:undefined}):undefined):<div>ОЖ модели　—</div>}
 {slider('Воздух на впуске',cfg[2],'°C',frostActive?-20:0,50,v=>set(2,v))}
 {only||f?slider('Напряжение',only?sim.volts??m?.battery??12.6:m!.battery,'В',9,16,only?v=>adjust({...sim,volts:v}):undefined,only&&sim.volts!==undefined?()=>adjust({...sim,volts:undefined}):undefined,.1):<div>Напряжение　—</div>}
 </div> <details className="engineRecording"><summary>Источник звука: {soundOrigin||'Рядная шестёрка'}</summary>

 <label>Свой WAV / MP3 <input type="file" accept="audio/wav,audio/mpeg,audio/ogg,audio/mp4,.wav,.mp3,.m4a,.ogg" onChange={e=>{const file=e.currentTarget.files?.[0];e.currentTarget.value='';if(file)void loadRecording(file)}}/></label>
 {recordDuration>0&&<><div>Фрагмент записи · {num(recordDuration,2)} с</div><div className="recordEditor">
 <label>Сек. начала <input type="number" min={0} step={.05} value={trimStart} onChange={e=>setTrimStart(e.target.value)}/></label>
 <label>Длина, с <input type="number" min={.2} max={4} step={.05} value={trimLength} onChange={e=>setTrimLength(e.target.value)}/></label>
 <label>Об/мин записи <input type="number" min={400} max={7000} step={10} value={sampleRpm} onChange={e=>setSampleRpm(e.target.value)}/></label>
 </div><button type="button" onClick={applyRecording}>Применить фрагмент</button></>}
 <button type="button" onClick={useSynth}>Выбрать синтез</button>
 <small>Синтез · 1–5–3–6–2–4 · выпуск, впуск и механика. Нагрузка и отсечка меняют звук.</small>
 </details>
</div>
 {only?<div className="engBox engFaults"><div className="engHead">Опыты с моделью <button onClick={()=>adjust({})}>Сброс</button></div>
 <button role="switch" aria-checked={!!sim.balanceStep} onClick={()=>{if(!sim.balanceStep)set(3,0);adjust({...sim,balanceStep:sim.balanceStep?undefined:advanceTorque,cutFuel:false,cutSpark:false})}}><i/>Баланс момента · без удержания оборотов</button>
 {sim.balanceStep&&<>{(['cutFuel','cutSpark'] as const).map((k,i)=><button key={k} role="switch" aria-checked={!!sim[k]} onClick={()=>adjust({...sim,[k]:!sim[k]})}><i/>{['Отключить топливо','Отключить искру'][i]}</button>)}</>}
 {(['leak','noLambda','retard','fan'] as const).map((k,i)=><button key={k} role="switch" aria-checked={!!sim[k]} onClick={()=>adjust({...sim,[k]:!sim[k]})}><i/>{['Дополнительный воздух','Отключить λ-коррекцию','Сдвиг зажигания −6°','Включить вентилятор'][i]}</button>)}</div>:
 <div className="engBox mapReads"><div className="engHead">Чтения VM · {hits.length} карт</div>
 <div>{hits.length?hits.map(([id,t,pc,addr,raw,,,rate])=><button key={id} title={maps[id-1].title+' · PC '+hex(pc)+' · '+t} onClick={()=>{pick(addr-32768);if(!popup)leave();else window.focus()}}><b>{maps[id-1].tag}</b><code>{hex(addr)}</code><span>{raw} RAW</span><small>{rate} Б/с</small></button>):<p>Здесь появятся чтения карт виртуального 405 за последнюю секунду.</p>}</div></div>}
 </div>
 <div className="engBox engCenter"><div className="engHead">Двигатель в разрезе <span>R6 / 24V · датчики модели</span></div>
 <div className="engCut">
 <img src={'data:image/webp;base64,'+window.MO.engine} draggable={false} alt="Иллюстрация рядного шестицилиндрового двигателя в разрезе"/>
 <svg className="wires" viewBox="0 0 800 500" preserveAspectRatio="none">
 {[[120,106,189,264,150],[120,225,166,236,191],[120,353,161,260,303],[679,56,635,578,100]].map(([x,y,a,b,c],i)=><g key={i} color={['#62d5f4','#f2b64f','#61debc','#62d5f4'][i]}><path d={'M'+x+' '+y+' H'+a+' L'+b+' '+c} stroke="currentColor" strokeWidth="1.2" fill="none"/><circle cx={b} cy={c} r="3" fill="currentColor"/></g>)}
 </svg>
 <div className="badge inj">Впрыск<b>{coupledDisplay?'мс не измерены':num(m?.injector,2)+' мс'}</b></div>
 <div className="badge spark">Зажигание<b>{v3Catch?'модель / не измерено':coupledDisplay?'гипотеза по AE':num(m?.spark)+'° · '+num(m?.dwell,2)+' мс'}</b></div>
 <div className="badge lambda">Лямбда-зонд<b>{num(m?.o2,3)} В</b></div>
 <div className="badge maf">ДМРВ<b>{num(m?.mafV,3)} В</b></div>
 </div>
 <Trend key={only?'local':view.run??'idle'} samples={buf} frame={f} run={only?null:view.run} source={only?'M50_MODEL':view.source} online={live}/>
 </div>
 <div className="engBox engRight"><div className="engHead">Данные и источники</div>
 <div className="metrics">
 {only&&m?.balance&&<div className="srcNote">Расчёт модели, не показания ЭБУ. На валу после потерь и нагрузки: {num(m.balance.netNm)} Н·м. Работа сгорания: {num(m.balance.combustionJ,2)} Дж за последний шаг 10 мс.</div>}
 <div className="split"><div>{v3Catch||only&&m?.balance?'Момент сгорания':'Момент'}<b>{num(m?.torque)} <small>Н·м</small></b></div><div>Мощность<b>{num(kw===undefined?undefined:kw/.73549875)} <small>л.с.</small></b></div></div>
 <div className="engineAfr" title="Расчёт модели. Показаний широкополосного датчика здесь нет.">{geoCatch||v3Catch?<>Состав смеси<b>Не откалиброван</b><span>AFR и λ не измерены</span></>:<>Состав смеси · расчёт модели<b>{m?.fuelCut?'—':num(m?.afr,2)} <small>AFR</small></b><span>λ　{m&&!m.fuelCut?num(m.afr/14.7,3):'—'}　·　{!m?'—':m.fuelCut?'Подача отключена':'Подача топлива'}</span></>}</div>
 <div>Впрыск и РХХ (модель)<div className="engPair"><strong>{coupledDisplay?'мс не измерены':num(m?.injector,2)+' мс'}</strong><strong data-id="iac-model-opening" title="Управляющая величина модели РХХ, не ШИМ обмоток">{m?num(m.idle)+' %':'—'}</strong></div>
 {!only&&<div data-id="iac-vm-windings" data-status={iac?'OBSERVED':'UNOBSERVED'} title="Логические уровни IOS0. Не ток обмоток и не положение клапана.">
 {iac?<><small>РХХ · логические выходы VM · окно {num(iac.windowMs)} мс</small>
 <div className="engPair"><strong>HSO2: {num(iac.hso2.highPct)} % HIGH · {iac.hso2.edges} фронтов</strong></div>
 <div className="engPair"><strong>HSO3: {num(iac.hso3.highPct)} % HIGH · {iac.hso3.edges} фронтов</strong></div></>:
 <small>Обмотки РХХ: нет данных</small>}</div>}</div>
 {!only&&<EngineFaultCard fault={fault}/>}
 {!only&&!coupledDisplay&&<VmTorqueView view={view}/>}
 {v3Catch&&<div data-id="v3-air-film" data-source={v3?.source??'UNAVAILABLE'}>
 <small>V3 MODEL · {activeCalibration==='MODEL_ONLY_V3_AIR_FILM'?'горение запрещено без калибровки · 0 Н·м от сгорания':'подача и фаза — гипотезы LG1, не измерения'}</small>
 {v3?<div>Ресивер {num(v3.pressureKPa)} кПа · дроссель {num(v3.throttleGs,2)} + РХХ {num(v3.iacGs,2)} г/с
 <br/>ДМРВ (фильтр) {num(v3.mafFilteredGs,2)} · в цилиндры {num(v3.cylinderGs,2)} г/с
 {v3.thermal&&<><br/>Прогрев · модель, не датчик ЭБУ: ОЖ {num(v3.thermal.coolantC,1)} °C · впуск {num(v3.thermal.iatC,1)} °C · внешняя среда {num(v3.thermal.outsideC,1)} °C</>}
 <br/>Плёнка {num(v3.filmStoredG,4)} г · топливо в цилиндры {num(v3.cylinderFuelGs,3)} г/с (модель)</div>:<div>Нет свежего окна V3</div>}</div>}
 {coupledDisplay&&!v3Catch&&<div data-id="m50-engine-coupling" data-status={couple?.state??'UNAVAILABLE'}>
 {geoCatch&&<small>LG1: геометрическая модель впуска. Масса топлива, искра и смесь не откалиброваны.</small>}
 <small>Гипотеза: 6040 → относительный расход; AE + HSO0 → модельная искра; РХХ → модель воздуха.</small>
 {couple?<div>Окно {couple.consumedSlot??'—'} → {couple.slot} · {couple.state==='ACTIVE_HYPOTHESIS'?'модель применена':'сгорание не подтверждено'}
 <br/>{geoCatch?<>Впуск {num(couple.manifoldKPa??undefined)} кПа · в цилиндры {num(couple.cylinderAirGs??undefined,2)} г/с (модель)</>:<>Топливо {num(couple.assumedFuelGs??undefined,3)} г/с (модель)</>} · ДМРВ ADC {couple.modelAdc[0]}</div>:<div>Нет свежего подтверждения окна</div>}</div>}
 {!only&&<div data-id="logical-vm-outputs" data-status={logical?'OBSERVED':'UNOBSERVED'} title="События виртуальной платы; не сигнал форсунки, не искра и не её угол.">
 {logical?<><small>Логические события VM · окно {num(logical.windowMs)} мс</small>
 <div className="engPair"><strong>6040: принято {logical.fuelAccepted} · {logical.fuelRaw===null?'—':logical.fuelRaw+' RAW'}</strong></div>
 <div className="engPair"><strong>HSO0: {logical.hso0Edges} фронтов CAM · 6041: {logical.ignitionWrites} записей</strong></div></>:
 <small>6040, HSO0, 6041: нет данных</small>}</div>}
 <div>УОЗ и накопление<div className="engPair"><strong>{coupledDisplay?(couple?.assumedAngleDeg==null?'—':num(couple.assumedAngleDeg)+'° · гипотеза'):num(m?.spark)+'°'}</strong><strong>{coupledDisplay?'накопление не измерено':num(m?.dwell,2)+' мс'}</strong></div></div>

 <div className="engLow"><span data-id="holdState">{holdState}</span><span>{num(m?.battery)} В</span></div>
 </div></div>
 </div>
 <div className="engFoot"><span>{hint||(only?'Автономная модель · без прошивки':'VM 405 · '+(view.run?.slice(0,8)||'нет сеанса'))}</span>
 <div className="space"/>{only?'Тяните педаль вверх или нажмите на шкалу':'Чтения карт из VM · приборы по модели'}<div className="space"/><span>Расчёт M50B25 · шаг 10 мс</span></div>
 </div></div>
 const screen=labStart&&!running?<StartLifecyclePanel close={()=>setLabStart(false)}/>:ui
 return !visible?null:popup?createPortal(screen,popup.document.body):screen
}
