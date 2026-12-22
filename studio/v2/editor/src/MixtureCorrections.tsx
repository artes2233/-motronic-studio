import LiveWideband from './LiveWideband'
import MslMixtureReview from './MslMixtureReview'
import React,{useRef,useState} from 'react'
import {scenario} from '../../offline/autotune/demo-input.mjs'
import type {MixtureCell} from '../../offline/autotune/offline-autotune.mjs'
import {MAX_MIXTURE_FILE_BYTES,reviewArchive,reviewCsv,reviewExport} from './mixtureReview'
import type {Review} from './mixtureReview'

const reasons:Record<string,string>={
 START_OR_STOP:'Пуск или остановка',WARMUP:'Прогрев',TRANSIENT:'Переходный режим',FUEL_CUT:'Отсечка топлива',MISFIRE:'Пропуск воспламенения',
 ACTIVE_FUEL_FEEDBACK:'Активная коррекция по λ',UNKNOWN_STATE:'Режим не подтверждён',UNSUPPORTED_SENSOR:'Нет широкополосных данных',
 MEASUREMENT_INVALID:'Некорректный замер',UNKNOWN_UNIT:'Нет единицы λ/AFR',OUT_OF_RANGE:'Замер за пределами диапазона',
 NO_SINGLE_ALIGNED_WINDOW:'Нет целого окна с учётом задержки',SETTLING:'Ещё не установился режим',NO_TARGET_CELL:'Нет ячейки в контрольной карте',
 CORRELATED_SAMPLE:'Замеры слишком близко по времени',NO_QUALIFIED_DATA:'Нет подходящих замеров',MIN_SAMPLES:'Мало независимых замеров',
 MIN_COVERAGE:'Мало времени наблюдения',MIXED_SOURCES:'Смешаны данные модели и архива',EXCESS_SPREAD:'Слишком большой разброс',
 DIRECTION_DISAGREEMENT:'Нет согласия по знаку поправки',
}
const confidence={NONE:'Без предложения',PRELIMINARY:'Предварительно',HIGH_REPEATABILITY:'Повторяемые данные'}
const sources={SYNTHETIC_WIDEBAND:'Модель',WIDEBAND_ARCHIVE:'Архив ШДК'}
const nf=(value:number,max=3)=>value.toLocaleString('ru-RU',{maximumFractionDigits:max})
const describe=(code:string)=>reasons[code]??code
const div=(row:MixtureCell,review:Review)=>row.reason==='MIN_SAMPLES'
 ? describe(row.reason)+' ('+row.samples+'/'+review.limits.samples+')'
 : row.reason==='MIN_COVERAGE'
  ? describe(row.reason)+' ('+nf(row.coverageMs,0)+'/'+nf(review.limits.coverageMs,0)+' мс)'
  : row.reason?describe(row.reason):row.limited?'Достигнут лимит ±'+nf(review.limits.maxCorrectionPct,2)+'%':'—'

function download(name:string,text:string,mime:string){
 const link=document.createElement('a')
 const url=URL.createObjectURL(new Blob([text],{type:mime+';charset=utf-8'}))
 link.href=url;link.download=name;link.click()
 // Download begins asynchronously on some builds of Chromium.
 setTimeout(()=>URL.revokeObjectURL(url),5000)
}

export default function MixtureCorrections(){
 const [mode,select]=useState<'virtual'|'msl'|'live'>('virtual')
 return <><div className="mixToolbar mixModes" aria-label="Источник данных смеси">
  <button type="button" aria-pressed={mode==='virtual'} onClick={()=>select('virtual')}>Архив виртуального прогона</button>
  <button type="button" aria-pressed={mode==='msl'} onClick={()=>select('msl')}>Внешний MSL · ШДК</button>
  <button type="button" aria-pressed={mode==='live'} onClick={()=>select('live')}>AEM · live AutoTune</button>
 </div>{mode==='live'?<LiveWideband/>:mode==='virtual'?<VirtualMixtureReview/>:<MslMixtureReview/>}</>
}
function VirtualMixtureReview(){
 const [review,setReview]=useState<Review|null>(null)
 const [fileName,setFileName]=useState('')
 const [selected,setSelected]=useState<Set<string>>(new Set())
 const [busy,setBusy]=useState(false)
 const [error,setError]=useState('')
 const [display,setDisplay]=useState<'lambda'|'AFR'>('lambda')
 const file=useRef<HTMLInputElement>(null),sequence=useRef(0)
 function clear(){
  ++sequence.current
  setReview(null);setFileName('');setError('');setBusy(false);setSelected(new Set());setDisplay('lambda')
  if(file.current)file.current.value=''
 }
 function show(data:unknown,source:string){
  setReview(reviewArchive(data));setFileName(source)
 }
 async function load(item:File){
  clear()
  const id=sequence.current
  setBusy(true)
  try{
   if(item.size>MAX_MIXTURE_FILE_BYTES)throw new Error('Файл больше 4 МиБ.')
   const text=await item.text()
   if(id!==sequence.current)return
   let data:unknown
   try{data=JSON.parse(text.replace(/^\uFEFF/,''))}catch{throw new Error('Не удалось прочитать JSON. Проверьте формат архива.')}
   show(data,item.name)
  }catch(problem){if(id===sequence.current)setError(problem instanceof Error?problem.message:'Не удалось открыть архив.')}
  finally{if(id===sequence.current)setBusy(false)}
 }
 function demo(){
  clear()
  try{show(scenario(),'Демонстрация · синтетический прогон')}catch{setError('Встроенная демонстрация недоступна.')}
 }
 function check(cell:string){setSelected(before=>{const next=new Set(before);if(next.has(cell))next.delete(cell);else next.add(cell);return next})}
 function exportRows(format:'json'|'csv'){
  if(!review||!selected.size)return
  const exported=reviewExport(review,selected)
  if(format==='json')download('mixture-review.json',JSON.stringify(exported,null,2)+'\n','application/json')
  else download('mixture-review.csv','\uFEFF'+reviewCsv(exported),'text/csv')
 }
 const renderRatio=(value:number|null)=>value===null?'—':nf(display==='AFR'&&review?.stoichAfr?value*review.stoichAfr:value)
 const report=review?.report
 const proposals=report?.cells.filter(row=>row.status==='PROPOSAL_ONLY')??[]
 const excluded=Object.entries(report?.exclusionCounts??{}).sort((a,b)=>b[1]-a[1])
 return <div className="mixReview">
  <div className="mixHero">
   <div className="mixBadge">ОФЛАЙН · ТОЛЬКО ПРОСМОТР</div>
   <h2>Смесь по ячейкам</h2>
   <p>Сравните широкополосную λ или AFR с контрольной картой. Поправки предлагаются в процентах подачи топлива, но не применяются.</p>
  </div>
  <div className="mixToolbar">
   <input type="file" ref={file} accept=".json,application/json" hidden aria-label="Архив смеси JSON"
    onChange={e=>{const item=e.currentTarget.files?.[0];if(item)void load(item)}}/>
   <button type="button" className="mixPrimary" onClick={()=>file.current?.click()}>Открыть архив JSON</button>
   <button type="button" onClick={demo}>Демонстрация</button>
   <button type="button" onClick={()=>download('mixture-example-virtual.json',JSON.stringify(scenario(),null,2)+'\n','application/json')}>Скачать пример JSON</button>
   <button type="button" onClick={clear} disabled={!review&&!busy&&!error}>Очистить</button>
   <span className="mixFile" title={fileName} role="status">{busy?'Читаю архив…':fileName||'Архив не открыт'}</span>
  </div>
  {error&&<p className="mixError" role="alert">Архив не принят. {error}</p>}
  {(!review||!report)?<div className="mixEmpty" aria-live="polite">
   <strong>Нет данных</strong><p>Откройте JSON одного виртуального прогона с контрольной картой и широкополосными замерами.</p>
   <p>Демонстрация использует данные модели, не замеры реального двигателя.</p>
  </div>:<>
   <div className="mixSummary">
    <div><span>Контрольная карта</span><strong title={review.map.id}>{review.map.label}</strong><small>{review.map.id}</small></div>
    <div><span>Виртуальный прогон</span><strong title={report.runId}>{report.runId}</strong><small>Задержка λ: {nf(review.limits.delayMs,1)} мс</small></div>
    <div><span>Замеры</span><strong>{report.accepted} принято · {report.excluded} отброшено</strong><small>Ячеек с предложением: {proposals.length}/{report.cells.length}</small></div>
   </div>
   {!report.accepted&&<p className="mixNote" role="status">Нет подходящих данных. Цели видны, но поправки не рассчитаны.</p>}
   <div className="mixToolbar mixSelection">
    <label>Единица <select aria-label="Единица смеси" value={display} onChange={e=>setDisplay(e.currentTarget.value==='AFR'?'AFR':'lambda')}>
     <option value="lambda">λ</option><option value="AFR" disabled={review.stoichAfr===null}>AFR</option>
    </select></label>
    <span className="mixSelected" aria-live="polite">Выбрано: {selected.size}</span>
    <button type="button" disabled={!proposals.length} onClick={()=>setSelected(new Set(proposals.map(row=>row.cell)))}>Выбрать с поправками</button>
    <button type="button" disabled={!selected.size} onClick={()=>setSelected(new Set())}>Снять выбор</button>
    <span className="mixPush"/>
    <button type="button" disabled={!selected.size} onClick={()=>exportRows('json')}>Экспорт JSON</button>
    <button type="button" disabled={!selected.size} onClick={()=>exportRows('csv')}>Экспорт CSV</button>
   </div>
   <div className="mixTableScroll" tabIndex={0} aria-label="Таблица поправок">
    <table>
     <thead><tr><th scope="col" aria-label="Выбор"/><th scope="col">Ячейка</th><th scope="col">Источник</th>
      <th scope="col">Факт · {display==='AFR'?'AFR':'λ'}</th><th scope="col">Цель · {display==='AFR'?'AFR':'λ'}</th>
      <th scope="col">Поправка</th><th scope="col">Качество · замеры</th><th scope="col">Причина отказа / лимит</th></tr></thead>
     <tbody>{report.cells.map(row=><tr key={row.cell} data-selected={selected.has(row.cell)} data-status={row.status}>
      <td><input type="checkbox" checked={selected.has(row.cell)} aria-label={'Выбрать '+row.cell} onChange={()=>check(row.cell)}/></td>
      <th scope="row">{row.cell}</th>
      <td>{row.sources.length?row.sources.map(key=>sources[key]).join(' / '):'—'}</td>
      <td className="mixNumber">{renderRatio(row.observedLambda)}</td>
      <td className="mixNumber">{renderRatio(row.targetLambda)}</td>
      <td className={'mixNumber '+(row.correctionPct===null?'':row.correctionPct<0?'mixMinus':'mixPlus')}>
       {row.correctionPct===null?'—':(row.correctionPct>0?'+':'')+nf(row.correctionPct,2)+'%'}
      </td>
      <td><strong>{confidence[row.confidence]}</strong><small>{row.samples} зам. · {nf(row.coverageMs,0)} мс</small></td>
      <td>{div(row,review)}{Object.keys(row.cellExclusions).length>0&&<small>{Object.entries(row.cellExclusions).map(([key,count])=>describe(key)+': '+count).join(' · ')}</small>}</td>
     </tr>)}</tbody>
    </table>
   </div>
   {excluded.length>0&&<details className="mixFilters"><summary>Почему отброшено: {report.excluded} зам.</summary>
    <ul>{excluded.map(([key,count])=><li key={key}>{describe(key)} <strong>{count}</strong></li>)}</ul>
   </details>}
   <p className="mixNote">Модель ≠ измерение: «Архив ШДК» означает заявленный в файле источник; Studio не подтверждает калибровку прибора. Экспорт включает только выбранные строки для просмотра, без адресов и данных для записи.</p>
  </>}
 </div>
}
