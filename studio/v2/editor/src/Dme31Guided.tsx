import React,{useState} from 'react'
import {namedJob} from './dme31Data'

import type {FaultResult} from './dme31Fault'
export const symptoms={
 no_start:{title:'Стартер крутит, двигатель не запускается',channels:['STATUS_MOTORDREHZAHL','STATUS_UBATT','STATUS_MOTORTEMPERATUR']},
 idle:{title:'Неустойчивый холостой ход',channels:['STATUS_MOTORDREHZAHL','STATUS_DKP_VOLT','STATUS_LMM_VOLT','STATUS_MOTORTEMPERATUR']},
 response:{title:'Провал при нажатии педали',channels:['STATUS_DKP_VOLT','STATUS_LMM_VOLT','STATUS_MOTORDREHZAHL','STATUS_L_SONDE']},
 warm:{title:'Неправдоподобная температура',channels:['STATUS_MOTORTEMPERATUR','STATUS_AN_LUFTTEMPERATUR','STATUS_UBATT']}
} as const
type Symptom=keyof typeof symptoms
type Sample={job:string,display:string,unit:string,responseTick:number,raw:number}
export function FaultMemory({fault,canRead}:{fault:FaultResult,canRead:boolean}){
 return <section aria-label="Память ошибок"><h3>Память ошибок</h3>
 {!canRead&&<button type="button" disabled>Прочитать память ошибок</button>}
 {fault.status==='PENDING'?<p>Выполняется чтение памяти ошибок.</p>:fault.status==='UNAVAILABLE'?<><p>Не прочитано. {fault.reason}</p><small>Это не означает отсутствие ошибок.</small></>:
 fault.status==='VERIFIED_EMPTY'?<p>Память ошибок пуста по полному ответу этого виртуального сеанса.</p>:
 <table aria-label="Прочитанные ошибки"><thead><tr><th>Код</th><th>RAW</th><th>Такт</th></tr></thead><tbody>{fault.records.map((r,i)=><tr key={i}><td>{r.code}</td><td><code>{r.raw.join(' ')}</code></td><td>{r.modelTick}</td></tr>)}</tbody></table>}
 </section>
}
export function checkChannels(selected:Symptom[],samples:Sample[]){
 const paths=[...new Set(selected.flatMap(k=>symptoms[k].channels))]
 return paths.map(job=>({job,observation:samples.find(s=>s.job===job)}))
}
export function GuidedPlan({samples,fault,show}:{samples:Sample[],fault:FaultResult,show:(s:string)=>void}){
 const [draft,setDraft]=useState<Symptom[]>([]),[accepted,setAccepted]=useState<Symptom[]>([])
 const checks=checkChannels(accepted,samples)
 return <section aria-label="План по симптомам">
 <h3>Симптомы и проверки</h3>
 <fieldset><legend>Какие симптомы вы наблюдаете?</legend>{Object.entries(symptoms).map(([k,s])=><label key={k} style={{display:'block'}}>
 <input type="checkbox" checked={draft.includes(k as Symptom)} onChange={e=>setDraft(old=>e.target.checked?[...old,k as Symptom]:old.filter(x=>x!==k))}/> {s.title}</label>)}</fieldset>
 <button type="button" onClick={()=>setAccepted([...draft])}>Сформировать план проверок</button>
 <p>План не определяет неисправность только по наличию ответа. Он показывает, какие каналы проверить и что из них уже видно в этом сеансе.</p>
 <ol>
 <li>Память ошибок: {fault.status==='READ'?fault.records.length+' записей':fault.status==='VERIFIED_EMPTY'?'подтверждённый пустой ответ':fault.status==='PENDING'?'читается':'не прочитана'}. <button type="button" onClick={()=>show('Ошибки')}>К ошибкам</button></li>
 {fault.status==='READ'&&fault.records.map((r,i)=><li key={'fault-'+i}>Код {r.code}: сверить значение по документации именно этого блока. RAW {r.raw.join(' ')} · такт {r.modelTick}. Без справки причина не назначается.</li>)}
 {checks.map(({job,observation})=><li key={job}>{namedJob(job)?.title||job}: {observation?<><strong>{observation.display} {namedJob(job)?.displayUnit}</strong> · RAW {observation.raw} · такт {observation.responseTick} · ответ наблюдался, норма не определялась</>:'нет свежего ответа'}</li>)}
 </ol>
 {!checks.length&&<p>Для выбора каналов отметьте наблюдаемые симптомы.</p>}
 {!!checks.length&&<button type="button" onClick={()=>show('Текущие значения')}>К текущим значениям</button>}
 </section>
}
