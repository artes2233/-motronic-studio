import React,{useEffect,useRef,useState} from 'react'
import {dynoExample} from './dynoPlant'
import type {DynoSetup,DynoControls} from './dynoPlant'
import {newDynoRun,dynoCsv} from './dynoRun'
import type {DynoSample} from './dynoRun'
import {download} from './project'

const settings=[
 ['gearRatio','Передаточное число',.4,7,.01],['finalRatio','Главная пара',1,6,.01],
 ['wheelRadiusM','Радиус качения, м',.2,.5,.00001],['rollerRadiusM','Радиус ролика, м',.12,.9,.01],
 ['rollerInertia','Суммарная инерция роликов, кг·м²',1,180,.1],['wheelInertia','Суммарная инерция колёс, кг·м²',.1,12,.1],
 ['gearLossNm','Потери трансмиссии на входе, Н·м',0,40,.1],['rollerLossNm','Трение роликов, Н·м',0,80,.1],
 ['rollingN','Постоянное сопротивление дороги, Н',0,800,1],['airDragNPerMps2','Воздух, Н/(м/с)²',0,4,.01]
] as const
function Lines({rows,a,b,title}:{rows:DynoSample[];a:'rpm'|'engineShaftNm'|'engineKw';b:'rollerRpm'|'rollerNm'|'rollerKw';title:string}){
 const max=Math.max(1,...rows.map(x=>Math.max(x[a],x[b]))),min=Math.min(0,...rows.map(x=>Math.min(x[a],x[b])))
 const points=(k:typeof a|typeof b)=>rows.map((x,i)=>(i?'L':'M')+(i*580/Math.max(1,rows.length-1)).toFixed(1)+' '+(52-48*(x[k]-min)/(max-min)).toFixed(1)).join(' ')
 return <figure><figcaption>{title} · {min.toFixed(0)}…{max.toFixed(0)} · {rows.at(-1)?.seconds.toFixed(1)??'0'} с</figcaption>
 <svg viewBox="0 0 580 54" preserveAspectRatio="none" role="img" aria-label={title}><path d={points(a)} stroke="#57c8e8" fill="none"/><path d={points(b)} stroke="#e9aa5b" strokeDasharray="5 3" fill="none"/></svg></figure>
}
export default function DynoPanel({close}:{close:()=>void}){
 const [p,setProfile]=useState<DynoSetup>({...dynoExample}),[running,run]=useState(false),[pedal,setPedal]=useState(0)
 const [c,setControls]=useState<DynoControls>({rollerBrakeNm:0,alternatorW:0,acW:0})
 const [last,sample]=useState<DynoSample|null>(null),[error,alert]=useState('')
 const engine=useRef<ReturnType<typeof newDynoRun>|null>(null),log=useRef<DynoSample[]>([]),live=useRef({pedal,c})
 live.current={pedal,c}
 useEffect(()=>{
  if(!running)return
  const id=window.setInterval(()=>{
   try{
    const frame=engine.current!(live.current.pedal,live.current.c)
    log.current.push(frame);sample(frame)
    if(log.current.length>=3000)run(false)
   }catch(e){alert(e instanceof Error?e.message:'Ошибка расчёта');run(false)}
  },40)
  return ()=>window.clearInterval(id)
 },[running])
 function start(){
  try{engine.current=newDynoRun(p);log.current=[];sample(null);alert('');run(true)}
  catch(e){alert(e instanceof Error?e.message:'Проверьте настройки')}
 }
 function metric(label:string,id:string,a:number|undefined,units:string){return <div><small>{label}</small><strong data-id={id}>{a===undefined?'—':a.toFixed(1)} <small>{units}</small></strong></div>}
 function slider(label:string,v:number,max:number,set:(v:number)=>void,disabled=false,step=1){
  return <label className="dynoRange"><span>{label} <b>{v}</b></span><input aria-label={label} type="range" min={0} max={max} step={step} value={v} onChange={e=>set(+e.target.value)} disabled={disabled}/></label>
 }
 const rows=log.current.filter((_,i)=>i%4===0||i===log.current.length-1)
 return <section className="dynoPanel" aria-label="Виртуальный динамометр"><header><button onClick={close}>← Двигатель</button><div><h2>Виртуальный динамометр</h2><small>Автономная модель · без удержания оборотов и без подключения к ЭБУ</small></div></header>
 <div className="dynoLayout"><div className="dynoSetup">
 <label>Связь с роликами <select value={p.connection} disabled={running} onChange={e=>setProfile({...p,connection:e.target.value as DynoSetup['connection']})}><option value="neutral">Нейтраль</option><option value="gear">На передаче</option></select></label>
 <label>Тип прохода <select value={p.mode} disabled={running} onChange={e=>setProfile({...p,mode:e.target.value as DynoSetup['mode']})}><option value="inertia">Инерционный</option><option value="loaded">Нагрузочный</option></select></label>
 <details><summary>Параметры и потери стенда</summary><small>Все числа настраиваемые, не паспорт ZF. 0,30325 м — геометрический радиус 205/55 R15, не измеренный радиус качения.</small>
 {settings.map(([k,label,min,max,step])=><label key={k}>{label}<input aria-label={label} type="number" min={min} max={max} step={step} value={Number.isFinite(p[k])?p[k]:''} disabled={running} onChange={e=>setProfile({...p,[k]:e.target.valueAsNumber})}/></label>)}</details>
 {slider('Педаль, %',pedal,100,setPedal)}
 {slider('Тормоз роликов, Н·м',c.rollerBrakeNm,700,v=>setControls({...c,rollerBrakeNm:v}),p.connection==='neutral'||p.mode==='inertia')}
 {slider('Генератор, Вт на валу',c.alternatorW,3000,v=>setControls({...c,alternatorW:v}),false,25)}
 {slider('Кондиционер, Вт на валу',c.acW,6000,v=>setControls({...c,acW:v}),false,25)}
 <div className="dynoActions">{running?<button onClick={()=>run(false)}>Остановить проход</button>:<button onClick={start}>Начать проход</button>}
 <button disabled={!last} onClick={()=>download('M50_virtual_dyno.csv',dynoCsv(log.current))}>Скачать лог CSV</button></div>
 {error&&<div role="alert">{error}</div>}
 </div><div className="dynoRead">
 <div className="dynoMetrics">
 {metric('Вал двигателя','dyno-engine-rpm',last?.rpm,'об/мин')}{metric('Ролики','dyno-roller-rpm',last?.rollerRpm,'об/мин')}
 {metric('Скорость по роликам','dyno-speed',last?.speedKmh,'км/ч')}{metric('Прошло','dyno-time',last?.seconds,'с')}
 {metric('Момент двигателя','dyno-engine-nm',last?.engineShaftNm,'Н·м')}{metric('Момент на роликах','dyno-roller-nm',last?.rollerNm,'Н·м')}
 {metric('Мощность двигателя','dyno-engine-kw',last?.engineKw,'кВт')}{metric('Мощность на роликах','dyno-roller-kw',last?.rollerKw,'кВт')}
 </div>
 <div className="dynoLegend"><span>Двигатель</span><span>Ролики</span></div>
 <Lines rows={rows} a="rpm" b="rollerRpm" title="Обороты, об/мин"/>
 <Lines rows={rows} a="engineShaftNm" b="rollerNm" title="Момент, Н·м"/>
 <Lines rows={rows} a="engineKw" b="rollerKw" title="Мощность, кВт"/>
 <small>Мощность = момент × угловая скорость. При замедлении момент и мощность могут быть отрицательны. Передача и радиусы фиксированы в проходе, без сцепления и пробуксовки.</small>
 </div></div></section>
}
