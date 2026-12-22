import React,{useEffect,useState} from 'react'
import type {Frame} from './runtime'
import type {TelemetryMap} from './liveTelemetry'
import type {WidebandSnapshot} from './autotuneStore'
import {alarmState,gaugeKeys,readAlarms,readPages,defaultPages,type Alarm,type DashPage,type GaugeKey} from './editGuards'

export type GaugeValue={key:GaugeKey;label:string;value:number|null;unit:string;source:string;min:number;max:number;decimals:number;note?:string}
const fin=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v)
/** Every value carries its source; the virtual bench is always labelled «Модель». */
export function gaugeValues(f:Frame|null,io:{angleDegrees:number;fuelRaw:number}|null,t:TelemetryMap,wb:WidebandSnapshot|null):Record<GaugeKey,GaugeValue>{
 const pick=(k:string,model:number|null|undefined,label:string,unit:string,min:number,max:number,decimals=0,note?:string):GaugeValue=>{
  const ecu=t[k]
  if(ecu)return {key:k as GaugeKey,label,value:ecu.value,unit:ecu.unit||unit,source:ecu.source,min,max,decimals}
  if(fin(model))return {key:k as GaugeKey,label,value:model,unit,source:'Модель',min,max,decimals}
  return {key:k as GaugeKey,label,value:null,unit,source:'нет данных',min,max,decimals,note}
 }
 const m=f?.model
 const wbFresh=wb&&performance.now()-wb.at<1500&&wb.quality==='VALID'&&fin(wb.lambda)
 return {
  rpm:pick('rpm',f?.rpm,'Обороты','об/мин',0,7000),
  load:pick('load',f?.load,'Нагрузка',t.load?'мс':'%',0,t.load?10:100,1),
  lambda:wbFresh?{key:'lambda',label:'Лямбда',value:wb!.lambda,unit:'λ',source:wb!.source==='SYNTHETIC_WIDEBAND'?'Модель ШДК':'ШДК AEM',min:.6,max:1.4,decimals:2}
   :pick('lambda',m&&fin(m.afr)?m.afr/14.7:null,'Лямбда','λ',.6,1.4,2,'нет ШДК'),
  ignition:t.ignition?pick('ignition',null,'Опережение','°',-10,50,1):io?{key:'ignition',label:'Опережение',value:io.angleDegrees,unit:'°',source:'ОЗУ стенда',min:-10,max:50,decimals:1}:pick('ignition',m?.spark,'Опережение','°',-10,50,1),
  injection:pick('injection',m?.injector,'Впрыск','мс',0,20,2,'шкала ЭБУ не доказана'),
  coolant:pick('coolant',f?.ect,'Охлаждающая','°C',-30,130),
  intake:pick('intake',f?.air,'Воздух на впуске','°C',-30,90),
  battery:pick('battery',m?.battery,'Бортсеть','В',8,16,1),
  iac:pick('iac',m?.idle,'Клапан ХХ','%',0,100),
  knock:{key:'knock',label:'Детонация',value:null,unit:'',source:'н/д',min:0,max:1,decimals:0,note:'нет датчиков в M3.1'},
  throttle:pick('throttle',m?.tpsV,'Дроссель','В',0,5,2),
  maf:pick('maf',m?.mafV,'ДМРВ','В',0,5,2),
  o2:pick('o2',m?.o2,'Узкополосный зонд','В',0,1,3),
  vmTime:{key:'vmTime',label:'Время стенда',value:f?f.tick/8e6:null,unit:'с',source:f?'Модель':'нет данных',min:0,max:600,decimals:1}
 }
}

function usePersisted<T>(key:string,read:(s:string|null)=>T):[T,(v:T)=>void]{
 const [v,set]=useState<T>(()=>{try{return read(localStorage.getItem(key))}catch{return read(null)}})
 return [v,(n:T)=>{set(n);try{localStorage.setItem(key,JSON.stringify(n))}catch{}}]
}
export function useDashboardConfig(){
 const [pages,setPages]=usePersisted<DashPage[]>('mo5.dashPages',readPages)
 const [alarms,setAlarms]=usePersisted<Partial<Record<GaugeKey,Alarm>>>('mo5.alarms',readAlarms)
 return {pages,setPages,alarms,setAlarms}
}

export function Gauge({g,alarm,big=false}:{g:GaugeValue;alarm?:Alarm;big?:boolean}){
 const state=alarmState(g.value,alarm)
 const pct=g.value==null?0:Math.max(0,Math.min(100,(g.value-g.min)/(g.max-g.min)*100))
 return <div className={'rdGauge'+(big?' rdGaugeBig':'')+(g.value==null?' na':'')} data-gauge={g.key} data-alarm={state==='high'||state==='low'?state:undefined} role="group" aria-label={g.label}>
  <div className="l"><span>{g.label}</span><small>{g.source}</small></div>
  <div className="v num">{g.value==null?'н/д':g.value.toLocaleString('ru-RU',{minimumFractionDigits:g.decimals,maximumFractionDigits:g.decimals})}{g.value!=null&&<small>{g.unit}</small>}</div>
  {g.value==null?<div className="note">{g.note??'—'}</div>:<div className="bar"><i style={{width:pct+'%'}}/>
   {alarm?.hi!=null&&<em title={'Порог '+alarm.hi} style={{left:Math.max(0,Math.min(100,(alarm.hi-g.min)/(g.max-g.min)*100))+'%'}}/>}</div>}
 </div>
}

export function GaugeStrip({values,alarms,keys}:{values:Record<GaugeKey,GaugeValue>;alarms:Partial<Record<GaugeKey,Alarm>>;keys:GaugeKey[]}){
 return <section className="rdGauges" aria-label="Приборы" data-studio-chrome="gauges">{keys.slice(0,10).map(k=><Gauge key={k} g={values[k]} alarm={alarms[k]}/>)}</section>
}

export function activeAlarms(values:Record<GaugeKey,GaugeValue>,alarms:Partial<Record<GaugeKey,Alarm>>){
 return gaugeKeys.map(k=>({k,s:alarmState(values[k].value,alarms[k])})).filter(x=>x.s==='high'||x.s==='low').map(x=>values[x.k].label+(x.s==='high'?' выше порога':' ниже порога'))
}

export function Dashboard({values,config}:{values:Record<GaugeKey,GaugeValue>;config:ReturnType<typeof useDashboardConfig>}){
 const {pages,setPages,alarms,setAlarms}=config
 const [page,setPage]=useState(0),[editing,setEditing]=useState(false)
 useEffect(()=>{if(page>=pages.length)setPage(0)},[pages.length,page])
 const p=pages[Math.min(page,pages.length-1)]??defaultPages[0]
 const setP=(next:DashPage)=>setPages(pages.map((x,i)=>i===page?next:x))
 const list=activeAlarms(values,alarms)
 return <section className="rdDash" aria-label="Панель приборов">
  <div className="rdDashBar">
   <div className="rdSeg" role="tablist" aria-label="Страницы панели">{pages.map((x,i)=><button key={i} role="tab" aria-selected={i===page} className={i===page?'on':''} onClick={()=>setPage(i)}>{x.name}</button>)}</div>
   <button className="rdBtn" onClick={()=>{if(pages.length<8){setPages([...pages,{name:'Страница '+(pages.length+1),gauges:['rpm','coolant']}]);setPage(pages.length);setEditing(true)}}} disabled={pages.length>=8}>+ Страница</button>
   <button className="rdBtn" aria-pressed={editing} onClick={()=>setEditing(!editing)}>{editing?'Готово':'Настроить'}</button>
   <span className="space"/>
   <span className={'rdAlarmSummary'+(list.length?' on':'')} role="status">{list.length?'Тревога: '+list.join(' · '):'Тревог нет'}</span>
  </div>
  {editing&&<div className="rdDashEdit" aria-label="Настройка страницы">
   <label>Название <input aria-label="Название страницы" value={p.name} maxLength={24} onChange={e=>setP({...p,name:e.target.value||'Страница'})}/></label>
   <fieldset><legend>Приборы на странице</legend>{gaugeKeys.map(k=><label key={k} className="rdCheck"><input type="checkbox" checked={p.gauges.includes(k)} onChange={e=>setP({...p,gauges:e.target.checked?[...p.gauges,k].slice(0,12):p.gauges.filter(x=>x!==k)})}/>{values[k].label}</label>)}</fieldset>
   <fieldset><legend>Пороги тревоги</legend><table className="rdAlarmTable"><thead><tr><th>Прибор</th><th>Мин.</th><th>Макс.</th></tr></thead><tbody>
    {p.gauges.filter(k=>k!=='knock').map(k=>{const a=alarms[k]??{lo:null,hi:null},num=(s:string)=>s.trim()===''?null:Number(s.replace(',','.'))
     return <tr key={k}><th>{values[k].label} <small>{values[k].unit}</small></th>
      <td><input aria-label={'Минимум: '+values[k].label} inputMode="decimal" value={a.lo??''} onChange={e=>{const v=num(e.target.value);if(v===null||Number.isFinite(v))setAlarms({...alarms,[k]:{...a,lo:v}})}}/></td>
      <td><input aria-label={'Максимум: '+values[k].label} inputMode="decimal" value={a.hi??''} onChange={e=>{const v=num(e.target.value);if(v===null||Number.isFinite(v))setAlarms({...alarms,[k]:{...a,hi:v}})}}/></td></tr>})}
   </tbody></table></fieldset>
   <button className="rdBtn ghost" disabled={pages.length<=1} onClick={()=>{setPages(pages.filter((_,i)=>i!==page));setPage(0)}}>Удалить страницу</button>
  </div>}
  <div className="rdDashGrid">{p.gauges.map(k=><Gauge key={k} g={values[k]} alarm={alarms[k]} big/>)}</div>
  <p className="rdNote">Значения «Модель» — виртуальный стенд, не измерение. Показания ЭБУ появляются после подключения; устаревшие скрываются через 1,5 с.</p>
 </section>
}
