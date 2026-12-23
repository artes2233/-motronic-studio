import React,{useMemo,useRef,useState} from 'react'
import {validateReport} from './fuelStudy'
import type {Study} from './fuelStudy'
import {download,hex,stock} from './project'
import {defaults,evidenceExport,findings,inputLabels,inspectPhases,MAP,MAX_ARCHIVE,parsePhase,phases,reference,referenceExport,validLimits} from './mapImpactModel'
import type {Analysis,Archive,Input,Limits,Phase,ResultStatus} from './mapImpactModel'

const names:Record<Phase,string>={A1:'Сток / A1',B:'Изменённое состояние / B',A2:'Возврат / A2'}
const verdicts:Record<ResultStatus,string>={
 NEED_PHASES:'Нужны три завершённых записи A1, B и A2',
 SOURCE_MISMATCH:'Фазы относятся к разным исследованиям',
 NO_READ:'Нет сохранённого чтения карты',
 READ_UNRESOLVED:'Прочитано, но эффект не разрешён данными и порогами',
 RETURN_NOT_PROVEN:'Измеримое изменение есть, точный возврат не подтверждён',
 EFFECT_AND_RESTORED:'Измеримое изменение и точный возврат согласованы',
}
const clampLabel:Record<keyof Limits,string>={...inputLabels,windows:'Устойчивость, смежных окон',word:'Минимальная Δ слова, RAW',delayMs:'От чтения до фиксации, не более, мс'}
const numeric=(v:number)=>v.toLocaleString('ru',{maximumFractionDigits:3})
type ImportState=Partial<Record<Phase,{record?:Archive;status:string;error?:boolean}>>

function PublicReference(){
 return <>
  <div className="milVerdict"><b>Проверенный архив · {reference.title}</b><span>Эффект и возврат в виртуальном опыте</span></div>
  <p>Фазы сравнивались с синхронным немодифицированным контролем в каждом окне. Отображается опубликованная сводка, а не полный журнал.</p>
  <div className="milCompare">{reference.comparisons.map(s=><section className="milCard" key={s.stage} aria-label={'Фаза '+s.stage}>
   <h3>{names[s.stage]}</h3><small>Окна {s.window} · сопоставимо {s.matched}</small>
   <p data-ref-stage={s.stage}>Чтение изменилось: {s.changedRead}/{s.matched}<br/>Логическое слово 6040 изменилось: {s.changedWord}/{s.matched} {s.stage==='A2'?'· точный возврат':''}</p>
  </section>)}</div>
  <div className="milColumns">
   <section className="milCard"><h3>Входной режим</h3>
    <ul><li>3000 об/мин заданы входной лентой; это не выбор цели ЭБУ.</li><li>В пригодных сравнениях сохранена одна тестовая лента. Нормализованные нагрузка, педаль, IAT и температура ОЖ не опубликованы.</li></ul>
    <h3>Границы измерения</h3><p>Максимум от чтения до логической фиксации: {numeric(reference.certifiedMaxReadToLatchMs)} мс. Это задержка обработки, не время открытия форсунки.</p>
   </section>
   <section className="milCard"><h3>Примеры из открытой сводки</h3>
    <table><thead><tr><th>Фаза / окно</th><th>CPU</th><th>Байт, RAW</th><th>Слово, RAW16</th></tr></thead>
    <tbody>{reference.samples.map(r=><tr key={r.stage}><td>{r.stage} / {r.windowSlot}</td><td><code>{r.cpu}</code></td><td>{r.bytes.join(' → ')}</td><td>{r.words.join(' → ')}</td></tr>)}</tbody></table>
    <small>Столбцы показывают контроль → опыт в том же окне фазы.</small>
   </section>
  </div>
  <div className="milSources"><a target="_blank" rel="noreferrer" href={reference.sources.summary}>Опубликованная сводка ↗</a>
   <a target="_blank" rel="noreferrer" href={reference.sources.notes}>Методика и ограничения ↗</a>
   <a target="_blank" rel="noreferrer" href={reference.sources.inputTape}>Входная лента ↗</a>
   <button onClick={()=>download('F0FC_3000_reference.json',referenceExport())}>↓ Отчёт F0FC-3000</button></div>
 </>
}

function ReasonList({title,counts}:{title:string;counts:Analysis['reasons']}){
 const rows=Object.entries(counts) as [keyof typeof findings,number][]
 return <section className="milCard"><h3>{title}</h3>
  {!rows.length?<p>Нет зафиксированных исключений.</p>:<ul>{rows.map(([k,v])=><li key={k} data-impact-reason={k}>{findings[k]} <b>{v}</b></li>)}</ul>}
 </section>
}
function AnalysisView({result,limits}:{result:Analysis;limits:Limits}){
 const bad=result.status==='NEED_PHASES'||result.status==='SOURCE_MISMATCH'
 return <section className="milAnalysis" aria-label="Результат сопоставления">
  <div className="milVerdict" data-impact-verdict={result.status}><b>{verdicts[result.status]}</b><small>По предоставленным данным. Подлинность файла и отсутствие иных изменений независимо не проверялись.</small></div>
  <table aria-label="Нормализованные входы и чтения">
   <thead><tr><th>Фаза</th>{Object.values(inputLabels).map(n=><th key={n}>{n}</th>)}<th>Чтений / окон</th><th>Записан выход</th></tr></thead>
   <tbody>{phases.map(p=>{
    const a=result.observed[p]
    return <tr key={p}><th>{names[p]}</th>{(Object.keys(inputLabels) as Input[]).map(k=>{
     const g=a?.inputs[k]
     return <td key={k}>{!g?'—':g.min===g.max?numeric(g.min):numeric(g.min)+'–'+numeric(g.max)}{g&&a&&g.available<a.slots?<small> ({g.available}/{a.slots})</small>:null}</td>
    })}<td>{a?a.reads+' / '+a.slots:'—'}</td><td>{a?.outputs??'—'}</td></tr>
   })}</tbody>
  </table>
  {!bad&&<>
   <p>Сопоставлено A1 ↔ B: <b>{result.compared}</b>. Устойчивых изменившихся окон: <b>{result.stable}</b>. Точный возврат в них: <b>{result.restored}/{result.stable}</b>.
    {result.delta?' Δ слова: '+result.delta.min+'…'+result.delta.max+' RAW.':''}
    {result.maxDelayMs!==null?' Максимальная задержка: '+numeric(result.maxDelayMs)+' мс.':''}</p>
   <div className="milColumns"><ReasonList counts={result.reasons} title="Почему чтение не стало доказательством"/><ReasonList counts={result.returnReasons} title="Проверка возврата A2"/></div>
   {result.witnesses.length>0&&<details><summary>Первые {result.witnesses.length} сопоставленных подтверждений</summary>
    <table><thead><tr><th>Ключ окна</th><th>CPU</th><th>Δ слова, RAW</th><th>Задержка, мс</th><th>A2</th></tr></thead>
    <tbody>{result.witnesses.map(w=><tr key={w.key}><td>{w.key}</td><td><code>{hex(w.cpu)}</code></td><td>{w.delta}</td><td>{numeric(w.delayMs)}</td><td>{w.restored?'Точно':'Не подтверждён'}</td></tr>)}</tbody></table>
   </details>}
   <button onClick={()=>download('F0FC_ABA_evidence.json',evidenceExport(result,limits))}>↓ Отчёт сопоставления</button>
  </>}
 </section>
}
function CompareWorkbench(){
 const [records,update]=useState<ImportState>({}),[limits,edit]=useState<Limits>(defaults)
 const token=useRef<Record<Phase,number>>({A1:0,B:0,A2:0})
 const valid=validLimits(limits)
 const result=useMemo(()=>valid?inspectPhases({A1:records.A1?.record,B:records.B?.record,A2:records.A2?.record},limits):null,[records,limits,valid])
 async function read(p:Phase,f?:File){
  const generation=++token.current[p]
  update(x=>({...x,[p]:{status:f?'Проверяю архив…':'Не загружено'}}))
  if(!f)return
  let next:NonNullable<ImportState[Phase]>
  try{
   if(f.size>MAX_ARCHIVE)throw Error('Архив больше 4 МиБ')
   const record=parsePhase(await f.text(),p)
   next={record,status:record.rows.length+' окон · F0FC · виртуальный B25'}
  }catch(e){next={status:e instanceof Error?e.message:String(e),error:true}}
  if(generation===token.current[p])update(x=>({...x,[p]:next}))
 }
 return <>
  <p>Выберите три нормализованных файла одного исследования. Сопоставляются одинаковые ключи окон, одна ячейка и PC. Входы сравниваются после перевода в об/мин, проценты и °C. Неполное чтение не заменяется расчётом по карте.</p>
  <div className="milCompare">{phases.map(p=><section className="milCard" key={p}>
   <h3>{names[p]}</h3><label>Архив JSON <input type="file" accept=".json,application/json" aria-label={'Файл фазы '+p} onChange={e=>{
    const f=e.currentTarget.files?.[0];e.currentTarget.value='';void read(p,f)
   }}/></label><p role="status" data-impact-file={p} className={records[p]?.error?'milError':''}>{records[p]?.status??'Не загружено'}</p>
   <button type="button" disabled={!records[p]||records[p]?.status==='Не загружено'} onClick={()=>void read(p)}>Очистить {p}</button>
  </section>)}</div>
  <fieldset className="milLimits"><legend>Пороги сопоставления и устойчивости</legend>
   {(Object.keys(clampLabel) as (keyof Limits)[]).map(k=><label key={k}>{clampLabel[k]}<input type="number" step={k==='windows'||k==='word'?1:.1} min="0" aria-label={clampLabel[k]}
    value={Number.isFinite(limits[k])?limits[k]:''} onChange={e=>{const v=e.currentTarget.valueAsNumber;edit(l=>({...l,[k]:v}))}}/></label>)}
   <button onClick={()=>edit(defaults)}>Сбросить пороги</button>
  </fieldset>
  {result?<AnalysisView result={result} limits={limits}/>:<p role="alert" className="milError">Пороги вне допустимого диапазона. Для устойчивости нужны 2–100 смежных окон; задержка 0,01–40 мс; минимальная Δ слова 1–65535 RAW.</p>}
 </>
}

function StudioArchive(){
 const [doc,setDoc]=useState<Study|null>(null),[message,set]=useState('Нужен полный JSON F0FC из Studio.'),[error,flag]=useState(false)
 const token=useRef(0)
 const rows=useMemo(()=>doc?phases.map((phase,i)=>{
  const group=doc.rows.slice(i===0?0:i===1?150:250,i===0?150:i===1?250:350)
  let matched=0,changed=0
  for(const r of group){
   const a=r.control!,b=r.trial!
   if(a.address>=0&&a.address===b.address&&a.pc===b.pc&&a.word!==null&&b.word!==null&&a.latch>a.last&&b.latch>b.last){
    matched++;if(a.word!==b.word)changed++
   }
  }
  const rpm=group.map(x=>x.rpm),pedal=group.map(x=>x.pedal)
  return {phase,matched,changed,windows:group.length,rpm:[Math.min(...rpm),Math.max(...rpm)],pedal:[Math.min(...pedal),Math.max(...pedal)]}
 }):[],[doc])
 async function load(file?:File){
  const generation=++token.current
  setDoc(null);flag(false);set(file?'Проверяю архив…':'Нужен полный JSON F0FC из Studio.')
  if(!file)return
  try{
   if(file.size>MAX_ARCHIVE)throw Error('Архив больше 4 МиБ')
   const json=JSON.parse((await file.text()).replace(/^\uFEFF/,''))
   if(json?.fixture===true)throw Error('Изолированный синтетический набор не принимается как архив')
   const valid=validateReport(json,json?.run,stock)
   if(generation!==token.current)return
   setDoc(valid);set('VM_PAIR · F0FC · 350 окон')
  }catch(e){if(generation===token.current){flag(true);set(e instanceof Error?e.message:String(e))}}
 }
 return <section className="milCard" aria-label="Готовый экспорт Studio">
  <h3>Импорт готового экспорта «Карта → мотор»</h3><p>JSON VM_PAIR показывает сохранённые сравнения контроля и опыта в окнах A1/B/A2. Формат не содержит отдельных квитанций нормализованных входов по каждой стороне и не используется как независимое доказательство A/B/A.</p>
  <input aria-label="Готовый экспорт F0FC" type="file" accept=".json,application/json" onChange={e=>{const f=e.currentTarget.files?.[0];e.currentTarget.value='';void load(f)}}/>
  <p role="status" data-impact-native className={error?'milError':''}>{message}</p>
  {doc&&<><p data-impact-verdict="ARCHIVE_LIMITED"><b>Чтения можно сравнить; самостоятельный вывод об эффекте не допускается.</b></p>
   <table><thead><tr><th>Фаза</th><th>Пары чтений и слов</th><th>Разные слова</th><th>RPM модели</th><th>Педаль модели, %</th></tr></thead>
    <tbody>{rows.map(r=><tr key={r.phase}><th>{names[r.phase]}</th><td>{r.matched} / {r.windows}</td><td>{r.changed}</td><td>{r.rpm.map(numeric).join('–')}</td><td>{r.pedal.map(numeric).join('–')}</td></tr>)}</tbody></table>
   <button onClick={()=>download('F0FC_Studio_read_summary.json',JSON.stringify({schema:'studio-map-impact-limited/v1',source:'EXISTING_STUDIO_ARCHIVE',map:MAP,verdict:'ARCHIVE_LIMITED',reason:'MISSING_PER_SIDE_NORMALIZED_APPLIED_INPUTS',rows},null,2))}>↓ Отчёт о чтениях</button></>}
 </section>
}

const views={reference:'Проверенный архив',compare:'Сравнить 3 фазы',studio:'Готовый экспорт Studio'} as const
export default function MapImpactLab(){
 const [mode,choose]=useState<keyof typeof views>('reference')
 return <section className="mapImpactLab" aria-label="Лаборатория карты">
  <header><span className="milTag">АРХИВ · ТОЛЬКО ЧТЕНИЕ</span><h2>Лаборатория карты · F0FC</h2><small>Логическое слово 6040, не длительность впрыска</small></header>
  <div className="milToggles">{(Object.keys(views) as (keyof typeof views)[]).map(k=><button key={k} aria-pressed={mode===k} onClick={()=>choose(k)}>{views[k]}</button>)}</div>
  {mode==='reference'?<PublicReference/>:mode==='compare'?<CompareWorkbench/>:<StudioArchive/>}
 </section>
}
