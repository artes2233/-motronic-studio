import {v3Window} from './stockVmObservations'
import {qualifiedPrestart,PreparedView,isFrostPrestart} from './b25Prestart'
import {useEffect,useRef,useState} from 'react'
import {validReading,keys,flags,Reading} from './plant'
import {maps,check,stock,download,hex} from './project'
export const linked=location.hostname==='127.0.0.1'&&/^[0-9a-f]{32}$/.test(window.STUDIO_KEY)
export type Frame=Reading & {ram:number[];nativeTick?:number;rpmEvidence?:unknown;ioEvidence?:unknown;v3Verified?:NonNullable<ReturnType<typeof v3Window>>}
export type View={prestart?:PreparedView|null,pair?:{run:string;slots:number;complete:boolean}|null,diagnostics?:unknown,mapEvidence?:unknown,iacEvidence?:unknown,logicalIoEvidence?:unknown,source:string,run:string|null;state:string;done:boolean;frame:Frame|null;hits:number[][];history:number[][];totals:number[]}
export const ram=['CD','D2','D4','AE','44D8','44D9','44E2','44E3']
const empty:View={source:'',run:null,state:linked?'Готов к пуску':'Редактор без VM',done:true,frame:null,hits:[],history:[],totals:[]}
function validate(v:View){
 if(!v.run)return {...empty,diagnostics:v.diagnostics}
 check(v.source==='B25_VM'&&/^[0-9a-f]{32}$/.test(v.run),'Профиль VM')
 if(v.done||!v.frame)return {...v,prestart:qualifiedPrestart(v.prestart,v.run,null,v.done),frame:null,hits:[]}
 const f=v.frame
 check(validReading(f,isFrostPrestart(v.prestart,v.run)&&v.prestart.phase!=='CLOSED'?v.prestart.requestedIntakeC:undefined)&&Number.isSafeInteger(f.tick)&&f.tick>=(f.slot+1)*320000&&f.tick<(f.slot+1)*320000+200&&f.ram.length===8&&f.ram.every(x=>Number.isInteger(x)&&x>=0&&x<=255),'Неполный кадр VM')
 for(const [id,t,,addr,raw,,,rate] of v.hits){
  const m=maps[id-1],i=addr-32768
  check(m&&i>=m.dataAddr&&i<m.dataAddr+m.rows*m.cols&&stock[i]===raw&&rate>0&&t<f.tick&&t>=(f.slot-24)*320000,'Неверное событие чтения')
 }
 return {...v,prestart:qualifiedPrestart(v.prestart,v.run,f,v.done)}
}
export function useMonitor(){
 const [view,set]=useState(empty),[busy,lock]=useState(false)
 const last=useRef(empty),samples=useRef<Frame[]>([]),seq=useRef(0),at=useRef(0)
 const pending=useRef(false)
 function emit(v:View){last.current=v;set(v)}
 async function call(op='state'){
  if(!linked||op==='state'&&pending.current)return
  const cmd=op!=='state',id=++seq.current
  pending.current=true
  if(cmd){lock(true);if(op.startsWith('stop/'))emit({...last.current,hits:[],frame:null,state:'Остановка'})}
  try{
   const res=await fetch('/api/'+op,{method:'POST',headers:{'X-Studio':window.STUDIO_KEY},signal:AbortSignal.timeout(cmd?9000:1500)})
   const json=await res.json()
   if(id!==seq.current)return
   if(!res.ok)throw Error(json.error||'Ошибка сеанса')
   const v=validate(json),prev=last.current
   if(v.run!==prev.run)samples.current=[]
   const log=samples.current,f=v.frame,tail=log.at(-1)
   if(f){
    check(!tail||f.slot>=tail.slot,'Нарушен порядок кадров')
    if(!tail||tail.slot<f.slot){const modelV3=v3Window(v);log.push(modelV3?{...f,v3Verified:modelV3}:f);if(log.length>12000)log.shift();at.current=performance.now()}
    else if(performance.now()-at.current>850){v.frame=null;v.hits=[];v.prestart=qualifiedPrestart(v.prestart,v.run,null,v.done)}
   }
   emit(v)
  }catch(e){if(id===seq.current)emit({...last.current,prestart:qualifiedPrestart(last.current.prestart,last.current.run,null,last.current.done),frame:null,hits:[],state:String(e).replace('Error: ','')})}
  finally{if(id===seq.current){pending.current=false;lock(false)}}
 }
 useEffect(()=>{
  if(!linked)return
  call()
  const t=setInterval(()=>{
   const v=last.current
   if(v.frame&&performance.now()-at.current>850)emit({...v,prestart:qualifiedPrestart(v.prestart,v.run,null,v.done),frame:null,hits:[],state:'Нет свежих данных'})
   call()
  },70)
  return ()=>clearInterval(t)
 },[])
 function save(){
  const fields=['pressureKPa','throttleGs','iacGs','airInGs','mafFilteredGs','cylinderGs','filmStoredG','cylinderFuelGs','modelDeliveredFuelGs'] as const
  const withV3=samples.current.some(f=>!!f.v3Verified)
  const suffix=withV3?[',v3_model_source',...fields.map(k=>',v3_model_'+k)].join(''):''
  const rows=samples.current.map(f=>[view.run,f.slot,f.tick,f.rpm,f.pedal,f.load,f.air,f.ect,...f.ram,...keys.map(k=>f.model[k]),...flags.map(k=>Number(f.model[k])),...(withV3?[f.v3Verified?.source??'',...fields.map(k=>f.v3Verified?.[k]??'')]:[])].join(','))
  download('VM_'+view.run+'.csv',['run_id,slot,tick,model_rpm,pedal_pct,manual_load_pct,air_C,model_ect_C,'+[...ram.map(z=>'RAM_'+z+'_decimal'),...[...keys,...flags].map(k=>'model_'+k)].join(',')+suffix,...rows].join('\r\n'))
 }
 return {view,busy,call,save,samples:samples.current,running:!!view.run&&!view.done}
}
