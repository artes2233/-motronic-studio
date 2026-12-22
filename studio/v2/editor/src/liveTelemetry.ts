// Latest ECU-side readings from the shared studio:telemetry contract (K-line AA55,
// stock KW71) plus the virtual bench frame. Values expire; nothing is held or guessed.
import {useEffect,useRef,useState} from 'react'
export type Reading={value:number;unit:string;source:string;at:number}
export type TelemetryMap=Partial<Record<string,Reading>>
const KW71_UNITS:Record<string,[string,string]>={rpm:['rpm','об/мин'],loadMs:['load','мс'],ignition:['ignition','°'],mafVolts:['maf','В'],tpsVolts:['throttle','В'],
 batteryVolts:['battery','В'],narrowbandVolts:['o2','В'],intake:['intake','°C'],coolant:['coolant','°C']}
export const STALE_MS=1500
export function useEcuTelemetry(){
 const [map,setMap]=useState<TelemetryMap>({})
 const latest=useRef<TelemetryMap>({})
 useEffect(()=>{
  const on=(e:Event)=>{
   const d=(e as CustomEvent).detail||{},now=performance.now(),next={...latest.current}
   if(d.source==='STOCK_KW71'&&typeof d.key==='string'&&KW71_UNITS[d.key]&&Number.isFinite(d.value)){const [k,u]=KW71_UNITS[d.key];next[k]={value:d.value,unit:u,source:'ЭБУ · KW71',at:now}}
   if(d.source==='ZEROCAL_AA55'||d.source==='VIRTUAL_MODEL'){
    const src=d.source==='VIRTUAL_MODEL'?'Модель K-line':'ЭБУ · K-line'
    if(Number.isInteger(d.o2Integrator))next.o2raw={value:d.o2Integrator,unit:'RAW',source:src,at:now}
    next.kline={value:1,unit:'',source:src,at:now}
    for(const k of ['rpm','load','throttle','coolant'])if(Number.isFinite(d[k]))next[k]={value:d[k],unit:k==='rpm'?'об/мин':k==='coolant'?'°C':'%',source:src,at:now}
   }
   latest.current=next
  }
  window.addEventListener('studio:telemetry',on)
  const t=setInterval(()=>{const now=performance.now(),fresh:TelemetryMap={};for(const [k,v] of Object.entries(latest.current))if(v&&now-v.at<=STALE_MS)fresh[k]=v;setMap(fresh)},250)
  return()=>{window.removeEventListener('studio:telemetry',on);clearInterval(t)}
 },[])
 return map
}
