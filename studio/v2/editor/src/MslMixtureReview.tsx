import React,{useRef,useState} from 'react'
import {analyzeMsl,contractTemplate,inspectMsl,MAX_MSL_BYTES,MAX_REPORT_BYTES,reopenMslReport} from '../../offline/autotune/msl-evidence.mjs'
import type {MslReport,MslSummary} from '../../offline/autotune/msl-evidence.mjs'
import {mslDemo,mslDemoContract,mslMapDemo,mslMapDemoContract} from '../../offline/autotune/msl-demo.mjs'
import {makeRecommendationReview,recommendationCsv,reviewContractTemplate} from '../../offline/autotune/recommendation-review.mjs'

type Input='log'|'contract'|'project'
type Log={source:string;name:string;digest:string;summary:MslSummary}
type Contract={value:unknown;name:string;digest:string;source:string}
const encode=new TextEncoder()
const emptyBusy={log:false,contract:false,project:false}
const decode=(v:ArrayBuffer)=>new TextDecoder('utf-8',{fatal:true}).decode(v)
const hash=async (v:ArrayBuffer|Uint8Array<ArrayBuffer>)=>{
 if(!globalThis.crypto?.subtle)throw Error('SHA-256 недоступен в этом browser-контексте. Откройте автономный HTML в современном Chromium.')
 return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',v)),b=>b.toString(16).padStart(2,'0')).join('')
}
const nf=(v:number|null,max=3)=>v===null?'—':v.toLocaleString('ru-RU',{maximumFractionDigits:max})
const rawPct=(v:number|null)=>v===null?'—':(v>0?'+':'')+nf(v,2)+'%'
const labels:Record<string,string>={
 TIME_GAP_OR_LAST:'Пропуск или последняя точка без интервала',WIDEBAND_NOT_VALID:'ШДК невалиден',SIGNAL_OUT_OF_RANGE:'Нет допустимого λ/AFR',
 DELAY_WINDOW_UNRESOLVED:'Задержка пересекает границу или пропуск',STATE_UNKNOWN:'Флаг режима неизвестен',START_OR_STOP:'Пуск / остановка',
 WARMUP:'Прогрев',TRANSIENT:'Переходный режим',FUEL_CUT:'Отсечка',MISFIRE:'Пропуск воспламенения',ACTIVE_FEEDBACK:'Активная топливная обратная связь',
 OUTSIDE_GRID:'Вне сетки',NO_TARGET:'Нет цели',BOUNDARY_TRANSITION:'Смена ячейки / состояния',SETTLING:'Не выдержан устойчивый интервал',
 CORRELATED:'Слишком близко к учтённому отсчёту',MIN_SAMPLES:'Недостаточно независимых отсчётов',MIN_COVERAGE:'Недостаточно времени наблюдения',
 DISAGREEMENT:'Не согласуются знак или разброс',NOT_AT_MAP_KNOT:'Не на точном узле F0FC',
}
const descr=(code:string)=>labels[code]??code
function saveText(name:string,body:string,type='text/plain;charset=utf-8'){
 const link=document.createElement('a'),url=URL.createObjectURL(new Blob([body],{type}))
 link.href=url;link.download=name;link.click()
 setTimeout(()=>URL.revokeObjectURL(url),5000)
}
function download(name:string,payload:unknown){saveText(name,JSON.stringify(payload,null,2)+'\n','application/json;charset=utf-8')}
export default function MslMixtureReview(){
 const [log,setLog]=useState<Log|null>(null),[meta,setMeta]=useState<Contract|null>(null)
 const [report,setReport]=useState<MslReport|null>(null),[reopened,setReopened]=useState(false)
 const [issue,setIssue]=useState(''),[busy,setBusy]=useState(emptyBusy),[demoBusy,setDemoBusy]=useState(false)
 const [chosen,setChosen]=useState(0)
 const controls={log:useRef<HTMLInputElement>(null),contract:useRef<HTMLInputElement>(null),project:useRef<HTMLInputElement>(null)}
 const entries=useRef({log:0,contract:0,project:0,demo:0})
 function reset(){
  for(const key of ['log','contract','project','demo'] as const)entries.current[key]++
  for(const key of ['log','contract','project'] as const)if(controls[key].current)controls[key].current!.value=''
  setLog(null);setMeta(null);setReport(null);setReopened(false);setIssue('');setBusy(emptyBusy);setDemoBusy(false);setChosen(0)
 }
 async function load(kind:Input,item:File){
  const serial=++entries.current[kind]
  ++entries.current.demo
  if(kind==='project'){++entries.current.log;++entries.current.contract;setLog(null);setMeta(null);setBusy(emptyBusy)}
  else {++entries.current.project;setBusy(prev=>({...prev,project:false}))}
  if(controls[kind].current)controls[kind].current!.value=''
  setIssue('');setReport(null);setReopened(false);setChosen(0);setDemoBusy(false);setBusy(prev=>({...prev,[kind]:true}))
  if(kind==='log')setLog(null)
  if(kind==='contract')setMeta(null)
  try{
   if(!item.size||item.size>(kind==='log'?MAX_MSL_BYTES:MAX_REPORT_BYTES))throw Error('Файл пуст или превышает допустимый размер.')
   const bytes=await item.arrayBuffer()
   if(serial!==entries.current[kind])return
   const source=decode(bytes)
   if(kind==='project'){setReport(reopenMslReport(source));setReopened(true);return}
   const digest=await hash(bytes)
   if(serial!==entries.current[kind])return
   if(kind==='log')setLog({source,digest,name:item.name,summary:inspectMsl(source)})
   else {
    let value:unknown
    try{value=JSON.parse(source.replace(/^\uFEFF/,''))}catch{throw Error('Не удалось прочитать JSON-контракт.')}
    setMeta({value,digest,name:item.name,source})
   }
  }catch(error){if(serial===entries.current[kind])setIssue(error instanceof Error?error.message:'Не удалось открыть файл.')}
  finally{if(serial===entries.current[kind])setBusy(prev=>({...prev,[kind]:false}))}
 }
 async function demo(map=false){
  reset()
  const serial=entries.current.demo
  setDemoBusy(true)
  try{
   const source=map?mslMapDemo():mslDemo(),digest=await hash(encode.encode(source)),
    value=map?mslMapDemoContract(digest):mslDemoContract(digest),metadata=JSON.stringify(value,null,2)+'\n',md=await hash(encode.encode(metadata))
   if(serial!==entries.current.demo)return
   const logInfo={source,digest,name:map?'Синтетический MSL F0FC':'Встроенный пример MSL',summary:inspectMsl(source)}
   const output=analyzeMsl(source,value,{logSha256:digest,contractSha256:md})
   setLog(logInfo);setMeta({value,digest:md,name:'Контракт синтетического примера',source:metadata});setReport(output)
  }catch(error){if(serial===entries.current.demo)setIssue(error instanceof Error?error.message:'Не удалось открыть пример.')}
  finally{if(serial===entries.current.demo)setDemoBusy(false)}
 }
 function calculate(){
  if(!log||!meta)return
  setIssue('');setReport(null);setReopened(false);setChosen(0)
  try{setReport(analyzeMsl(log.source,meta.value,{logSha256:log.digest,contractSha256:meta.digest}))}
  catch(error){setIssue(error instanceof Error?error.message:'Отчёт не построен.')}
 }
 const c=report?.cells[chosen],grid=report?.grid,evidence=report?.evidence
 const pendingInput=Object.values(busy).some(Boolean)||demoBusy
 const exportable=!!(report?.mapMatch&&log&&meta&&!reopened&&!pendingInput&&report.cells.some(c=>c.correctionPct!==null))
 const downloadableFixture=exportable&&evidence?.origin==='SYNTHETIC_FIXTURE'&&log?.name==='Синтетический MSL F0FC'
 function exportMap(format:'JSON'|'CSV'){
  if(!report||!exportable)return
  const bundle=makeRecommendationReview(report)
  if(format==='CSV')saveText('f0fc-recommendations.csv',recommendationCsv(bundle),'text/csv;charset=utf-8')
  else download('f0fc-recommendations.json',bundle)
 }
 const displayName=(k:Input)=>k==='log'?'Открыть MSL':k==='contract'?'Открыть контракт JSON':'Открыть проектный отчёт'
 return <div className="mixReview mslReview">
  <div className="mixHero"><div className="mixBadge">MSL · ОФЛАЙН · ТОЛЬКО ПРЕДЛОЖЕНИЕ</div>
   <h2>Карта предложений по внешнему ШДК</h2>
   <p>Откройте текстовый MSL TunerStudio или RealDash и его JSON-контракт. AFR-колонка не подтверждает датчик, состояние или происхождение.</p>
  </div>
  <div className="mixToolbar">
   {(['log','contract','project'] as const).map(k=><React.Fragment key={k}>
    <input type="file" ref={controls[k]} accept={k==='log'?'.msl,text/plain':'.json,application/json'} hidden
      onChange={event=>{const item=event.currentTarget.files?.[0];if(item)void load(k,item)}}/>
    <button type="button" onClick={()=>controls[k].current?.click()}>{displayName(k)}</button>
   </React.Fragment>)}
   <button type="button" onClick={()=>void demo()}>Пример MSL</button>
   <button type="button" onClick={()=>void demo(true)}>Связанный пример F0FC</button>
   <button type="button" onClick={reset} disabled={!log&&!meta&&!report&&!issue&&!pendingInput}>Очистить MSL</button>
  </div>
  {log&&<div className="mslSource">
   <strong title={log.name}>{log.name} · {log.summary.rows} записей · Time {log.summary.timeUnit}</strong>
   <p>λ/AFR: {log.summary.ratioChannels.map(x=>x.name+' ('+x.unit+')').join(' · ')||'нет подтверждённой единицы'}.</p>
   <p>На этом этапе проверен формат, не качество измерения.</p>
  </div>}
  {meta&&<p className="mixNote">Контракт: {meta.name}</p>}
  <div className="mixToolbar">
   <button type="button" disabled={!log} onClick={()=>log&&download('wideband-msl-contract-template.json',contractTemplate(log.digest))}>Шаблон контракта</button>
   <button type="button" className="mixPrimary" disabled={!log||!meta||pendingInput} onClick={calculate}>Рассчитать предложения</button>
   <button type="button" disabled={!report||pendingInput} onClick={()=>report&&download('wideband-msl-project.json',report)}>Сохранить проектный отчёт</button>
   {pendingInput&&<span role="status">Читаю локальные данные…</span>}
  </div>
  <details className="mixFilters" open={report?.mapMatch?true:undefined}>
   <summary>Перенос в просмотр F0FC без записи</summary>
   <p>Нужен синхронный канал D2_RAW того же прогона B25 7951. MAP (кПа) и нагрузка (%) не заменяют D2. Засчитываются только точные узлы карты, без интерполяции.</p>
   <div className="mixToolbar">
    <button type="button" disabled={!log||pendingInput} onClick={()=>log&&download('wideband-f0fc-contract-template.json',reviewContractTemplate(log.digest))}>Шаблон контракта F0FC</button>
    <button type="button" disabled={!exportable} onClick={()=>exportMap('JSON')}>Экспорт предложений F0FC JSON</button>
    <button type="button" disabled={!exportable} onClick={()=>exportMap('CSV')}>Экспорт предложений F0FC CSV</button>
    {downloadableFixture&&<>
     <button type="button" onClick={()=>log&&saveText('f0fc-example.msl',log.source)}>Скачать MSL примера</button>
     <button type="button" onClick={()=>meta&&saveText('f0fc-example-contract.json',meta.source,'application/json;charset=utf-8')}>Скачать контракт примера</button>
    </>}
   </div>
   <p className="mixNote">Откройте один экспорт вместе с исходными MSL и контрактом в «Калибровки A/B → Предпросмотр предложений ШДК». Старый проект без повторного чтения источника не экспортируется для редактора.</p>
  </details>
  {issue&&<p className="mixError" role="alert">Предложения не допущены. {issue}</p>}
  {!report&&<div className="mixEmpty"><strong>Карты предложений пока нет</strong>
   <p>Нужны график цели RPM × нагрузка, λ или AFR с опорой λ=1, валидность ШДК, флаги режимов и обоснованная задержка.</p></div>}
  {report&&evidence&&grid&&<>
   <div className="mslSource">
    <strong>{evidence.origin==='SYNTHETIC_FIXTURE'?'Синтетика · не замер':'Заявленный измеренный ШДК · физически не подтверждён'}</strong>
    <p>{reopened?'Загруженный проектный отчёт · не пересчитан':'Рассчитано локально'} · {report.totals.accepted} принято · {report.totals.excluded} отброшено · ничего не применено.</p>
    <p>Канал: {evidence.observedUnit}{evidence.observedAfrBasis!==null?' (λ=1 при AFR '+nf(evidence.observedAfrBasis)+')':''}
     {' · цель: '}{evidence.targetUnit}{evidence.targetAfrBasis!==null?' (λ=1 при AFR '+nf(evidence.targetAfrBasis)+')':''}
     {' · расчёт в λ · задержка '}{nf(report.timing.delayMs,1)} ± {nf(report.timing.uncertaintyMs,1)} мс.</p>
   </div>
   <div className="mixTableScroll" aria-label="Карта предложений MSL" tabIndex={0}>
    <table>
     <thead><tr><th scope="col">об/мин \ {grid.loadUnit}</th>{grid.loadEdges.slice(0,-1).map((v,i)=><th key={v}>{report.mapMatch?report.mapMatch.d2Knots[i]:v+'…'+grid.loadEdges[i+1]}</th>)}</tr></thead>
     <tbody>{grid.rpmEdges.slice(0,-1).map((v,r)=><tr key={v}><th scope="row">{report.mapMatch?report.mapMatch.rpmKnots[r]:v+'…'+grid.rpmEdges[r+1]}</th>
      {grid.loadEdges.slice(0,-1).map((value,k)=>{
       const index=r*(grid.loadEdges.length-1)+k,item=report.cells[index]
       return <td key={value}><button type="button" aria-pressed={chosen===index}
        aria-label={'Ячейка '+(r+1)+':'+(k+1)+' · '+rawPct(item.correctionPct)}
        className={item.correctionPct===null?'':item.correctionPct<0?'mixMinus':'mixPlus'} onClick={()=>setChosen(index)}>{rawPct(item.correctionPct)}</button>
        <small>{item.metrics.samples} зам.</small></td>
      })}</tr>)}</tbody>
    </table>
   </div>
   {c&&<div className="mslSource" aria-label="Метрики ячейки MSL">
    <strong>Ячейка {c.r+1}:{c.c+1} · {c.reason?descr(c.reason):'Предложение '+rawPct(c.correctionPct)}</strong>
    <p>Факт λ {nf(c.observedLambda)} · цель λ {nf(c.targetLambda)} · {c.metrics.samples} зам. / {nf(c.metrics.coverageMs,1)} мс · посещений {c.metrics.visits}.</p>
    <p>Медиана до лимита {rawPct(c.metrics.rawPct)} · MAD {nf(c.metrics.madPct,2)} п.п. · согласие знака {c.metrics.agreement===null?'—':nf(c.metrics.agreement*100,1)+'%'}. {c.metrics.limited?'Ограничено ±'+nf(report.qualification.maxCorrectionPct,2)+'%.':''}</p>
   </div>}
   <details className="mixFilters"><summary>Причины исключений и след источника</summary>
    <ul>{Object.entries(report.totals.reasons).map(([key,n])=><li key={key}>{descr(key)}: {n}</li>)}</ul>
    <p>ШДК: {evidence.instrument} · калибровка: {evidence.calibrationRef} · канал: {evidence.channelRef} · режимы: {evidence.stateRef} · задержка: {evidence.delayRef}.</p>
    <p className="mslHash">MSL SHA-256: {evidence.logSha256}<br/>Контракт SHA-256: {evidence.contractSha256}</p>
   </details>
   <p className="mixNote">{report.mapMatch?'Засчитываются только точные узлы F0FC.':'Диапазоны с исключённой верхней границей.'} «—» означает отказ или нет цели, не нулевую поправку. Проект не содержит исходных строк, координат, адресов карт или команд записи.</p>
  </>}
 </div>
}
