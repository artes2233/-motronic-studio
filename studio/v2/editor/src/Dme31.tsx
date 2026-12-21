import React,{useMemo,useState} from 'react'
import type {Frame,View} from './runtime'
import {archive,download} from './project'
import Dme31Session from './Dme31Session'
import {stockCatalogStatuses} from './dme31CatalogStatus'
import {archiveSamples,namedJob} from './dme31Data'
import type {Dme31Catalog,Dme31Job,Dme31Sample} from './dme31Data'

type Tab='session'|'functions'|'model'|'archive'
type Bucket='checked'|'unknown'|'unavailable'
function bucket(label:string|undefined):Bucket{if(label?.startsWith('Проверено в общей виртуальной сессии')||label?.startsWith('Проверено отдельно в VM'))return 'checked';if(label?.startsWith('Отключено: меняет состояние')||label?.startsWith('Недоступно для этой прошивки'))return 'unavailable';return 'unknown'}
const bucketLabels:Record<Bucket,string>={checked:'Проверено в VM',unknown:'Не подтверждено',unavailable:'Недоступно / отключено'}
const tabs:[Tab,string][]=[['session','Диагностический сеанс'],['functions','Функции'],['model','Модель (справка)'],['archive','Архив DME31']]
const normalName=(j:Dme31Job)=>namedJob(j.name)?.title||j.label
const sourceOf=(j:Dme31Job)=>j.scope==='READ_ONLY'?'PRG · без свежего ответа по умолчанию':'PRG · только каталог'
function JobRows({samples}:{samples:Dme31Sample[]}){
 return <table aria-label="Диагностические значения"><thead><tr><th>Параметр / ID</th><th>Значение</th><th>RAW</th><th>Сеанс / эпоха / слот</th><th>Запрос → ответ</th></tr></thead>
  <tbody>{samples.map(s=><tr key={s.run+'/'+s.epoch+'/'+s.slot+'/'+s.job}>
   <td>{namedJob(s.job)?.title}<br/><code>{s.job}</code></td><td><strong>{s.display} {namedJob(s.job)?.displayUnit}</strong></td><td><code>{s.raw}</code></td>
   <td><code>{s.run}</code><br/>Эпоха {s.epoch} · слот {s.slot}</td><td><code>{s.requestTick} → {s.responseTick}</code><br/>Строка {s.wireLine}</td></tr>)}</tbody>
 </table>
}
function Model({frame,run}:{frame:Frame|null,run:string|null}){
 if(!frame||!run)return <p>Нет текущего кадра модели, связанного с активным сеансом VM. В автономном режиме модель видна в окне двигателя.</p>
 const a=[['Обороты',frame.rpm.toFixed(0),'об/мин'],['ОЖ',frame.ect.toFixed(1),'°C'],['Впуск',frame.air.toFixed(1),'°C'],['ДМРВ',frame.model.mafV.toFixed(3),'В']]
 return <><p className="dme31Status" data-source="MODEL">Модель · расчёт, не диагностика ЭБУ</p>
 <p><code>{run}</code> · слот {frame.slot} · такт {frame.tick}</p>
 <table aria-label="Показания модели"><tbody>{a.map(([label,v,u])=><tr key={label}><th>{label}</th><td>{v} {u}</td></tr>)}</tbody></table></>
}
export default function Dme31({view,linked,catalog}:{view:View,linked:boolean,catalog:Dme31Catalog}){
 const saved=useMemo(()=>archiveSamples(archive),[])
 const epochs=useMemo(()=>[...new Set(saved.map(s=>s.epoch))], [saved])
 const [tab,setTab]=useState<Tab>('session'),[group,setGroup]=useState(''),[query,search]=useState('')
 const [epoch,setEpoch]=useState(()=>epochs.at(-1)??0),[selected,select]=useState('')
 const [channel,setChannel]=useState('')
 const [proof,setProof]=useState<Bucket|''>('')
 const jobs=catalog.jobs
 const statuses=useMemo(()=>stockCatalogStatuses(jobs),[jobs])
 const tallies=jobs.reduce((a,j)=>{a[bucket(statuses.get(j.id))]++;return a},{checked:0,unknown:0,unavailable:0})
 const groups=[...new Set(jobs.map(j=>j.category))]
 const q=query.trim().toLowerCase()
 const functions=jobs.filter(j=>(!proof||bucket(statuses.get(j.id))===proof)&&(!group||j.category===group)&&(!q||(j.id+' '+j.name+' '+j.category+' '+normalName(j)).toLowerCase().includes(q)))
 const samples=saved.filter(s=>s.epoch===epoch)
 const chosen=jobs.find(j=>j.name===selected)
 const archiveRow=chosen?samples.filter(s=>s.job===chosen.name).at(-1):undefined
 function availability(j:Dme31Job){
  return (statuses.get(j.id)||'Статус не подтверждён для этого каталога')+' · не текущий ответ.'
 }
 return <article className="dme31" aria-label="Диагностика DME31">
  <div className="disBanner"><strong>BMW · E34</strong><span>525i　/　M50B25　/　DME 3.1</span><b>405　·　SW 7951</b></div>
  <div className="labrow dme31Nav" role="group" aria-label="Разделы диагностики">
   {tabs.map(([id,label])=><button key={id} type="button" aria-pressed={tab===id} className={tab===id?'on':''} onClick={()=>setTab(id)}>{label}</button>)}
   <span className="space"/><small>Только чтение · виртуальный Bosch 405</small>
  </div>
  <div hidden={tab!=='session'}><Dme31Session linked={linked}/></div>
  {tab==='functions'&&<>
   <p>Каталог DME31.prg: {jobs.length} функций. {catalog.origin}. Статусы показывают результаты проверок штатной виртуальной B25 7951, а не доступность функций в текущем сеансе. Наличие описания не доказывает исполнение.</p>
   <div className="diagInventory" role="group" aria-label="Группы по подтверждённости"><button type="button" aria-pressed={!proof} onClick={()=>setProof('')}>Все · {jobs.length}</button>{(Object.keys(bucketLabels) as Bucket[]).map(k=><button key={k} type="button" aria-pressed={proof===k} onClick={()=>setProof(k)}>{bucketLabels[k]} · {tallies[k]}</button>)}</div>
   <div className="labrow"><input className="space" type="search" aria-label="Найти функцию DME31" placeholder="Идентификатор, название или категория" value={query} onChange={e=>search(e.target.value)}/>
    <label>Категория <select value={group} onChange={e=>setGroup(e.target.value)}><option value="">Все</option>{groups.map(g=><option key={g}>{g}</option>)}</select></label><span>{functions.length} / {jobs.length}</span>
   </div>
   <div className="dme31Functions"><table aria-label="Функции DME31">
    <thead><tr><th>Функция / ID</th><th>Категория</th><th>Источник · статус</th></tr></thead>
    <tbody>{functions.map(j=><tr key={j.id} data-dme31-job={j.name}>
     <td><button type="button" aria-pressed={selected===j.name} onClick={()=>select(j.name)}>{j.id} · {normalName(j)}</button><br/><code>{j.name}</code></td>
     <td>{j.category}</td><td title={availability(j)}><span className="diagPill">{bucketLabels[bucket(statuses.get(j.id))]}</span><br/>{sourceOf(j)}<br/><small>{availability(j)}</small></td>
    </tr>)}</tbody>
   </table></div>
   {chosen&&<div className="dme31Detail" aria-label="Карточка функции">
    <h3>{normalName(chosen)} · <code>{chosen.name}</code></h3>
    <dl><dt>Категория</dt><dd>{chosen.category}</dd><dt>Условия</dt><dd>{chosen.conditions}</dd>
     <dt>Источник</dt><dd>{sourceOf(chosen)} · {chosen.sourceRefs.join(', ')} · SHA-256 <code>{catalog.sha256}</code></dd>
     <dt>Доказанность</dt><dd><code>{chosen.proof}</code> · {chosen.evidence}</dd><dt>Статус</dt><dd>{availability(chosen)}</dd></dl>
    {!!chosen.archiveEvidence.length&&<div aria-label="Архивные доказательства функции"><strong>Архивное подтверждение · не текущий ответ</strong>
     {chosen.archiveEvidence.map((e,i)=><p key={i}>{e.capture&&<code>{e.capture}</code>}{e.reply_tick!==undefined&&<> · такт {e.reply_tick}</>}
      {e.raw!==undefined&&<> · RAW {e.raw}</>}{e.control_raw!==undefined&&<> · контроль RAW {e.control_raw}</>}
      {chosen.archiveUnit==='RAW8'&&<> · не км/ч</>}</p>)}
    </div>}

    {archiveRow&&<button type="button" onClick={()=>{setChannel(chosen.name);setTab('archive')}}>К архивному ответу</button>}
   </div>}
  </>}
  {tab==='model'&&<Model frame={view.done?null:view.frame} run={view.run}/>}
  {tab==='archive'&&<>
   <p className="dme31Status" data-source="ARCHIVE">Архив DME31 · не текущий ответ.</p>
   {epochs.length?<><div className="labrow">
    <label>Эпоха архива <select value={epoch} onChange={e=>setEpoch(+e.target.value)}>{epochs.map(e=><option key={e}>{e}</option>)}</select></label>
    <label>Канал архива <select value={channel} onChange={e=>setChannel(e.target.value)}><option value="">Все</option>
     {[...new Set(saved.map(s=>s.job))].map(j=><option key={j} value={j}>{namedJob(j)?.title}</option>)}</select></label>
    <button type="button" onClick={()=>download('DME31_archive.csv',archive)}>↓ Архив CSV</button>
   </div><ArchiveGrid rows={samples} channel={channel} choose={setChannel}/><JobRows samples={channel?samples.filter(s=>s.job===channel):samples}/></>:<p>Архив не прошёл проверку или не содержит подтверждённых именованных записей.</p>}
  </>}
 </article>
}

function ArchiveGrid({rows,channel,choose}:{rows:Dme31Sample[],channel:string,choose:(id:string)=>void}){
 const jobs=[...new Set(rows.map(s=>s.job))]
 return <div className="disValues">{jobs.map(job=>{
  const p=rows.filter(r=>r.job===job).at(-1)!
  return <button key={job} type="button" aria-pressed={channel===job} onClick={()=>choose(channel===job?'':job)}>
    <small>{namedJob(job)?.title}</small><b>{p.display} <em>{namedJob(job)?.displayUnit}</em></b><small>Архив · слот {p.slot}</small>
   </button>
 })}</div>
}
