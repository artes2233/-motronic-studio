import React,{useEffect,useRef,useState} from 'react'
import {LiveAutoTune,defaultTarget} from '../../offline/autotune/live-autotune.mjs'
import type {Sample,Telemetry} from '../../offline/autotune/live-autotune.mjs'
import {warmPlant} from './plant'
import {publishReport,publishWideband} from './autotuneStore'

type Sensor={status:string;clockMs:number;session:string;port:string;error:string;reading:(Omit<Sample,'session'>&{mode:string;ageMs:number|null})|null}
const linked=location.hostname==='127.0.0.1'&&/^[0-9a-f]{32}$/.test(window.STUDIO_KEY)
const nf=(n:number|null|undefined,d=3)=>n==null?'—':n.toLocaleString('ru-RU',{maximumFractionDigits:d})
function save(name:string,value:unknown){
 const url=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:'application/json'}))
 const link=document.createElement('a');link.href=url;link.download=name;link.click();setTimeout(()=>URL.revokeObjectURL(url),5000)
}
export default function LiveWideband(){
 const session=useRef<LiveAutoTune|null>(null),bench=useRef<ReturnType<typeof setInterval>|null>(null),sensor=useRef<Sensor|null>(null)
 const rawReadings=useRef<(Sample&{observedMs:number})[]>([])
 const responseAt=useRef(0)
 const stopped=useRef(false),inflight=useRef(false),latestTelemetry=useRef<Telemetry|null>(null),generation=useRef(0)
 const [port,setPort]=useState(''),[ports,setPorts]=useState<string[]>([]),[stoich,setStoich]=useState(14.7),[stale,setStale]=useState(1000)
 const [delay,setDelay]=useState(200),[settle,setSettle]=useState(200),[minimum,setMinimum]=useState(3),[coolant,setCoolant]=useState(75),[tpsDelta,setTpsDelta]=useState(2),[loadDelta,setLoadDelta]=useState(3)
 const [target,setTarget]=useState(JSON.stringify(defaultTarget(),null,2)),[error,setError]=useState(''),[busy,setBusy]=useState(false),[kind,setKind]=useState<'native'|'bench'>('native')
 const [view,setView]=useState<Sensor|null>(null),[report,setReport]=useState<ReturnType<LiveAutoTune['report']>|null>(null)
 const [preview,setPreview]=useState<{cell:string;before:number;after:number;predictedLambda:number;targetLambda:number}|null>(null)
 const settings=useRef({stoich,target,delay,settle,minimum,coolant,tpsDelta,loadDelta,stale})
 // Share the latest proposals with the Datalogger side panel (read-only, never applied).
 useEffect(()=>{const s=session.current;publishReport(report&&s?{runId:s.runId,source:s.source,accepted:report.accepted,excluded:report.excluded,cells:report.cells as never,rpm:(s as unknown as {target:{rpm:number[]}}).target.rpm,load:(s as unknown as {target:{load:number[]}}).target.load,at:Date.now()}:null)},[report])
 useEffect(()=>{const r=view?.reading;publishWideband(r?{lambda:r.quality==='VALID'?r.lambda:null,quality:r.quality,source:r.source,at:performance.now()}:null)},[view])
 const configured=()=>{const s=settings.current;return {stoichAfr:s.stoich,target:JSON.parse(s.target),options:{delayMs:s.delay,settleMs:s.settle,minSamples:s.minimum,minCoverageMs:s.minimum,minCoolant:s.coolant,maxThrottleDelta:s.tpsDelta,maxLoadDelta:s.loadDelta,staleMs:s.stale}}}
 function reset(){session.current=null;latestTelemetry.current=null;setReport(null);setPreview(null)}
 function stopBench(){if(bench.current!==null)clearInterval(bench.current);bench.current=null}
 async function request(path:string){
  if(!linked)throw Error('COM доступен только в StudioHost. В браузере используйте виртуальный стенд.')
  const started=performance.now()
  const response=await fetch('/api/wideband/'+path,{method:'POST',headers:{'X-Studio':window.STUDIO_KEY},signal:AbortSignal.timeout(4000),cache:'no-store'})
  const data=await response.json();if(!response.ok)throw Error(data.error||'Ошибка ШДК')
  if(data.reading&&data.reading.ageMs!==null){
   data.reading.ageMs+=Math.ceil(performance.now()-started)
   if(data.reading.quality==='VALID'&&data.reading.ageMs>settings.current.stale){data.reading.quality='STALE';data.reading.lambda=null}
  }
  return data
 }
 function update(){if(session.current)setReport(session.current.report())}
 function acceptTelemetry(f:Telemetry){
  if(f.source!=='ZEROCAL_AA55')return
  if(!session.current||session.current.runId!==f.runId||session.current.source!==f.source){reset();session.current=new LiveAutoTune({runId:f.runId,source:f.source,...configured()})}
  session.current.frame(f);latestTelemetry.current=f;update()
 }
 useEffect(()=>{
  stopped.current=false
  const telemetry=(event:Event)=>{if(bench.current!==null)return;try{acceptTelemetry((event as CustomEvent<Telemetry>).detail)}catch(e){setError(String(e));reset()}}
  window.addEventListener('studio:telemetry',telemetry)
  const timer=setInterval(async()=>{
   if(!linked||bench.current!==null)return
   const current=sensor.current,elapsed=performance.now()-responseAt.current
   if(current&&(elapsed>850||current.reading&&elapsed+(current.reading.ageMs??0)>settings.current.stale)){
    const expired=!!current.reading&&elapsed+(current.reading.ageMs??0)>settings.current.stale
    setView({...current,reading:expired&&current.reading?{...current.reading,quality:'STALE',lambda:null}:current.reading})
   }
   if(inflight.current)return
   const id=generation.current;inflight.current=true
   try{
    const data:Sensor=await request('state');if(stopped.current||id!==generation.current)return
    responseAt.current=performance.now();sensor.current=data;setView(data)
    if(data.reading){const r={...data.reading,session:data.session,observedMs:data.clockMs};if(!rawReadings.current.length||r.observedMs>rawReadings.current.at(-1)!.observedMs)rawReadings.current.push(r);if(rawReadings.current.length>4000)rawReadings.current.shift()}
    if(session.current?.source==='ZEROCAL_AA55'&&data.reading){session.current.measurement({...data.reading,session:data.session},data.clockMs);update()}
   }catch(e){if(!stopped.current&&id===generation.current){sensor.current=null;setView(null);setError(String(e))}}
   finally{inflight.current=false}
  },200)
  return ()=>{stopped.current=true;++generation.current;clearInterval(timer);stopBench();window.removeEventListener('studio:telemetry',telemetry);if(linked)void request('disconnect').catch(()=>{})}
 },[])
 async function action(path:string){setError('');setBusy(true);++generation.current
  try{stopBench();setKind('native');reset();rawReadings.current=[];const data=await request(path);responseAt.current=performance.now();sensor.current=data;setView(data)}catch(e){setError(String(e));setView(null)}finally{setBusy(false)}
 }
 function apply(){
  try{
   const next={stoich:Math.round(stoich*100)/100,target,delay,settle,minimum,coolant,tpsDelta,loadDelta,stale},old=settings.current;settings.current=next
   try{new LiveAutoTune({runId:'validate',source:'VIRTUAL_BENCH',...configured()})}catch(e){settings.current=old;throw e}
   stopBench();reset();setKind('native');setError('');setView(null);++generation.current
   if(linked)void request('disconnect').catch(e=>setError(String(e)))
  }catch(e){setError('Настройки не приняты: '+String(e))}
 }
 async function demo(){
  setError('');setBusy(true);++generation.current;stopBench();reset()
  try{
   rawReadings.current=[]
   if(linked)await request('disconnect')
   const runId='bench_'+Date.now().toString(16),s=new LiveAutoTune({runId,source:'VIRTUAL_BENCH',...configured()})
   session.current=s;setKind('bench');const engine=warmPlant();let tick=0,sequence=0
   bench.current=setInterval(()=>{
    try{
     const f=engine(25,20,20,tick===0,{noLambda:true,fuelScale:.94},2500)
     const timeMs=tick++*100
     s.frame({runId,source:'VIRTUAL_BENCH',timeMs,rpm:f.rpm,load:20,throttle:25,coolant:f.ect,running:f.model.running,fuelCut:f.model.fuelCut,misfire:false,closedLoop:false,narrowbandVolts:f.model.o2})
     // Explicit synthetic sensor with a 200ms transport lag, not a measured AEM value.
     const sample={source:'SYNTHETIC_WIDEBAND',quality:'VALID',lambda:f.model.afr/14.7,receivedMs:timeMs+settings.current.delay,sequence:++sequence,session:runId}
     s.measurement(sample,sample.receivedMs)
     const data={status:'VIRTUAL_BENCH',clockMs:sample.receivedMs,session:runId,port:'',error:'',reading:{...sample,mode:'lambda',ageMs:0}}
     responseAt.current=performance.now();sensor.current=data;setView(data);setReport(s.report())
    }catch(e){stopBench();setError(String(e))}
   },100)
  }catch(e){setError(String(e))}finally{setBusy(false)}
 }
 function previewCell(cell:string){
  try{
   const p=session.current!.preview(cell),control=warmPlant(),experiment=warmPlant();let before=0,after=0
   for(let i=0;i<600;i++){
    before=control(25,20,20,i===0,{noLambda:true,fuelScale:.94},2500).model.afr/14.7
    after=experiment(25,20,20,i===0,{noLambda:true,fuelScale:.94*p.fuelScale},2500).model.afr/14.7
   }
   setPreview({cell,before,after,predictedLambda:p.predictedLambda,targetLambda:p.targetLambda})
  }catch(e){setError(String(e))}
 }
 const latest=session.current?.frames.at(-1),reading=view?.reading
 const freshTelemetry=latest&&view&&performance.now()-responseAt.current<=850&&view.clockMs>=latest.timeMs&&view.clockMs-latest.timeMs<=850?latest:null
 function exportLog(){
  const doc=session.current?.exportLog()??{schema:'motronic.wideband.log.v1',runId:rawReadings.current.find(r=>r.session)?.session??view?.session,telemetrySource:'UNAVAILABLE',timeUnit:'ms',clock:'HOST_MONOTONIC_MS',frames:[],measurements:[]}
  save('wideband-live.json',{...(doc as object),...(kind==='native'?{rawReadings:rawReadings.current}:{}),applied:false})
 }
 return <section className="mixReview" aria-label="AEM live AutoTune">
  <div className="mixHero"><div className="mixBadge">ШДК · ТОЛЬКО ПРЕДЛОЖЕНИЯ</div><h2>AEM X-Series 30-0300</h2>
   <p>Второй COM: синий провод, RS-232 → USB (не TTL), 9600 8N1. Режим дисплея λ или AFR; O₂ % не поддерживается. Подключение только кнопкой.</p>
   <p>Запись — только вашим нажатием в проверенном сеансе K-line. ШДК сама не пишет. AA55 пока без подтверждённых физических шкал: автоматический перевод λ в байты карты недоступен.</p></div>
  <div className="mixToolbar">
   <label>COM ШДК <input aria-label="COM ШДК" value={port} placeholder="COM5" onChange={e=>setPort(e.target.value)} disabled={busy}/></label>
   <button disabled={!linked||busy} onClick={()=>{void request('ports').then(d=>setPorts(d.ports)).catch(e=>setError(String(e)))}}>Список портов</button>
   <span>{ports.join(', ')}</span>
   <button disabled={!linked||busy||!/^COM[1-9][0-9]{0,3}$/i.test(port)} onClick={()=>void action('connect/'+port.toLowerCase()+'/'+Math.round(settings.current.stoich*100)+'/'+settings.current.stale)}>Подключить ШДК</button>
   <button disabled={!linked||busy} onClick={()=>void action('disconnect')}>Отключить</button>
   <button disabled={busy} onClick={()=>void demo()}>Виртуальный стенд</button>
   <button disabled={kind!=='bench'} onClick={()=>{stopBench();reset();setView(null);setKind('native')}}>Остановить стенд</button>
  </div>
  <div className="mixSummary" role="status">
   <div><span>Источник</span><strong>{kind==='bench'?'МОДЕЛЬ · не измерение':view?.status??'Нет соединения'}</strong><small>{view?.port} {reading?.mode}</small></div>
   <div><span>AEM · λ</span><strong>{nf(reading?.quality==='VALID'?reading.lambda:null)}</strong><small>{reading?.quality??'NO_DATA'} · возраст {nf(reading?.ageMs,0)} мс</small></div>
   <div><span>Штатный узкополосный · В</span><strong>{nf(freshTelemetry?.narrowbandVolts)}</strong><small>{freshTelemetry?.source??'Нет свежей телеметрии ЭБУ'} · не measured λ · O₂ integrator RAW16: {nf(freshTelemetry?.o2Integrator,0)}</small></div>
  </div>
  {error&&<p role="alert" className="mixError">{error}</p>}
  <details className="mixFilters"><summary>Целевая карта и фильтры (изменение сбрасывает накопление)</summary>
   <p>Оси — центры ячеек; выбирается ближайшая внутри диапазона. Цели только для анализа, не карта RAM. Для AFR обязательно задайте стехиометрию топлива; числовой serial не сообщает тип топлива.</p>
   <label>Карта JSON <textarea aria-label="Целевая карта JSON" rows={12} style={{width:'100%'}} value={target} onChange={e=>setTarget(e.target.value)}/></label>
   <div className="mixToolbar">{[
    ['Стехиометрия AFR',stoich,setStoich,.01],['Таймаут ШДК мс',stale,setStale,100],['Задержка датчика мс',delay,setDelay,10],['Установление мс',settle,setSettle,10],
    ['Минимум замеров',minimum,setMinimum,1],['Минимум ОЖ °C',coolant,setCoolant,1],['Макс. Δдросселя %/кадр',tpsDelta,setTpsDelta,1],['Макс. Δнагрузки %/кадр',loadDelta,setLoadDelta,1]
   ].map(([label,value,setter,step])=><label key={String(label)}>{String(label)} <input aria-label={String(label)} type="number" step={Number(step)} value={value as number} onChange={e=>(setter as (v:number)=>void)(Number(e.target.value))}/></label>)}</div>
   <button onClick={apply}>Применить настройки / сбросить</button>
   <p>Независимые замеры ≥100 мс, разрыв кадров &gt;500 мс исключается. Прогрев, переходные режимы, отсечка, пропуски и активная обратная связь блокируют расчёт. Неизвестные флаги — предупреждение, не запрет; обороты ниже 600 и бедный выбег (≥1500 об/мин, нагрузка ≤5%, λ≥1.2) исключаются. Аналоговый вход пока только формулы: λ=0.1621×V+0.4990, AFR=2.3750×V+7.3125; &lt;0.5 V не готов, &gt;4.5 V ошибка.</p>
  </details>
  <div className="mixToolbar"><span>Принято {report?.accepted??0} · исключено {report?.excluded??0} · run {session.current?.runId??'—'}</span>
   <button disabled={!session.current&&!rawReadings.current.length} onClick={exportLog}>Скачать лог + предложения JSON</button></div>
  <p className="mixNote">{latest?'Накопление по текущему сеансу.':'Нужен поток телеметрии Zero Cal с подтверждёнными состояниями или виртуальный стенд. Без него ШДК показывает λ, но AutoTune не строит предложения.'} При потере данных не подставляется последняя λ.</p>
  {report&&<div className="mixTableScroll"><table><thead><tr><th>Ячейка нагрузка:об/мин</th><th>Цель λ</th><th>Факт λ</th><th>Замеры</th><th>Поправка</th><th>Статус / фильтр</th><th>Модель</th></tr></thead>
   <tbody>{report.cells.map(c=><tr key={c.cell}><th>{c.cell}</th><td>{nf(c.targetLambda)}</td><td>{nf(c.observedLambda)}</td><td>{c.samples}</td><td>{c.correctionPct===null?'—':nf(c.correctionPct,2)+'%'}</td><td>{c.reason??c.status}</td><td><button disabled={c.status!=='PROPOSAL_ONLY'} onClick={()=>previewCell(c.cell)}>Предпросмотр</button></td></tr>)}</tbody></table></div>}
  {!!report?.warnings.length&&<p role="alert" className="mixNote">Неизвестные признаки: {report.warnings.join(", ")}. Риск неверной поправки; применение только после ручной проверки.</p>}
  {report&&report.excluded>0&&<p className="mixNote">Фильтры: {Object.entries(report.exclusionCounts).map(([k,v])=>k+': '+v).join(' · ')}</p>}
  {preview&&<p role="status" className="mixNote">Виртуальный двигатель · ячейка {preview.cell}: λ {nf(preview.before)} → {nf(preview.after)}. Отдельный модельный режим 2500 об/мин, 25% дросселя; это не прогноз физического двигателя. Пропорциональный расчёт по данным ячейки: {nf(preview.predictedLambda)} (цель {nf(preview.targetLambda)}). Ничего не применено.</p>}
 </section>
}
