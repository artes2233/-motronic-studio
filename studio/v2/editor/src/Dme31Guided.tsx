import React,{useEffect,useState} from 'react'
import {namedJob} from './dme31Data'
import type {FaultResult} from './dme31Fault'

const rpm='STATUS_MOTORDREHZAHL',power='STATUS_UBATT',ect='STATUS_MOTORTEMPERATUR',iat='STATUS_AN_LUFTTEMPERATUR'
const tps='STATUS_DKP_VOLT',maf='STATUS_LMM_VOLT',lambda='STATUS_L_SONDE'
const procedures={
 [rpm]:{title:'Подтвердить режим двигателя',hint:'Сверьте ответ об оборотах с наблюдаемым режимом: покой, прокрутка или холостой ход. Не подставляйте целевые обороты модели вместо ответа блока.'},
 [power]:{title:'Уточнить питание',hint:'Запишите напряжение в покое и при прокрутке, если она уже наблюдается. Сравнивайте только точки известного режима; одна цифра не локализует неисправность.'},
 [ect]:{title:'Проверить показание ОЖ',hint:'Сравните холодное показание с температурой впуска после полного остывания, затем наблюдайте изменение при прогреве. Не назначайте норму, не зная начальных условий.'},
 [iat]:{title:'Отделить температуру впуска от ОЖ',hint:'Регистрируйте впуск отдельно. Сравнение уместно после одинакового температурного отстоя, а не на прогретом двигателе.'},
 [tps]:{title:'Проверить непрерывность сигнала ДПДЗ',hint:'Сравните закрытый дроссель и несколько последовательных положений в уже наблюдаемом сценарии. Ищите повторяемые разрывы или плато на графике. Вольты не равны процентам открытия.'},
 [maf]:{title:'Проверить отклик ДМРВ',hint:'Сравните напряжение при двух воспроизводимых режимах с известными оборотами и положением дросселя. Из одного значения в вольтах нельзя вывести расход в кг/ч или отказ датчика.'},
 [lambda]:{title:'Наблюдать сигнал лямбда-зонда после прогрева',hint:'Сначала подтвердите показание ОЖ и прогрев. Затем наблюдайте серию ответов на устойчивом режиме; одно напряжение не доказывает ни состав смеси, ни подогрев, ни замкнутый контур.'}
} as const
type Channel=keyof typeof procedures
export const symptoms={
 no_start:{title:'Стартер крутит, двигатель не запускается',channels:[rpm,power,ect,tps,maf]},
 idle:{title:'Неустойчивый холостой ход',channels:[rpm,tps,maf,ect,lambda]},
 response:{title:'Провал при нажатии педали',channels:[tps,rpm,maf,ect,lambda]},
 warm:{title:'Неправдоподобная температура',channels:[ect,iat,power]},
 mixture:{title:'Нестабильная смесь после прогрева',channels:[ect,lambda,tps,maf,rpm]}
} as const satisfies Record<string,{title:string,channels:readonly Channel[]}>
type Symptom=keyof typeof symptoms
type Sample={job:string,display:string,unit:string,responseTick:number,raw:number,receivedAt?:number}
type AcceptedPlan={run:string,epoch:number,samples:readonly Sample[]}
type CheckStatus='FRESH'|'STALE'|'MISSING'|'WAITING'
const freshMs=850
export function planSampleStatus(sample:Sample|undefined,now:number):CheckStatus{
 if(!sample)return 'MISSING'
 // Receipt time is qualified in the controller; an absent timestamp cannot be made fresh.
 if(sample.receivedAt===undefined||!Number.isFinite(sample.receivedAt)||!Number.isFinite(now)||now<sample.receivedAt||now-sample.receivedAt>=freshMs)return 'STALE'
 return 'FRESH'
}
export function FaultMemory({fault,canRead}:{fault:FaultResult,canRead:boolean}){
 return <section aria-label="Память ошибок"><h3>Память ошибок</h3>
 {!canRead&&<button type="button" disabled>Прочитать память ошибок</button>}
 {fault.status==='PENDING'?<p>Выполняется чтение памяти ошибок.</p>:fault.status==='UNAVAILABLE'?<><p>Не прочитано. {fault.reason}</p><small>Это не означает отсутствие ошибок.</small></>:
 fault.status==='VERIFIED_EMPTY'?<p>Память ошибок пуста по полному ответу этого виртуального сеанса.</p>:
 <table aria-label="Прочитанные ошибки"><thead><tr><th>Код</th><th>RAW</th><th>Такт</th></tr></thead><tbody>{fault.records.map((r,i)=><tr key={i}><td>{r.code}</td><td><code>{r.raw.join(' ')}</code></td><td>{r.modelTick}</td></tr>)}</tbody></table>}
 </section>
}

export function checkChannels(selected:readonly Symptom[],samples:readonly Sample[]):{job:Channel,observation:Sample|undefined}[]{
 const paths=new Set<Channel>()
 for(const k of selected)for(const j of symptoms[k].channels)paths.add(j)
 return Array.from(paths,job=>({job,observation:samples.find(s=>s.job===job)}))
}
const empty:readonly Sample[]=[]
type GuidedPlanProps={evidence:AcceptedPlan|null,fault:FaultResult,show:(s:string,job?:Channel)=>void,onMeasure?:(job:Channel)=>void,canMeasure?:(job:Channel)=>boolean,pending?:string|null,result?:{jobId:string,kind:string,status:string,message:string}|null,embedded?:boolean}
export function GuidedPlan({evidence,fault,show,onMeasure,canMeasure,pending,result,embedded=false}:GuidedPlanProps){
 const [draft,setDraft]=useState<Symptom[]>([]),[accepted,setAccepted]=useState<Symptom[]>([]),[rev,reclock]=useState(0)
 const now=performance.now(),checks=checkChannels(accepted,evidence?.samples??empty)
 const statuses=checks.map(({job,observation})=>pending===job?'WAITING':planSampleStatus(observation,now))
 const waiting=statuses.filter(s=>s==='WAITING').length,seen=statuses.filter(s=>s==='FRESH').length
 const next=checks.find((_,i)=>statuses[i]!=='FRESH'&&statuses[i]!=='WAITING')
 useEffect(()=>{
  const soon=(evidence?.samples??empty).map(s=>(s.receivedAt??-Infinity)+freshMs-performance.now()).filter(ms=>ms>0)
  if(!soon.length)return
  const timer=setTimeout(()=>reclock(x=>x+1),Math.ceil(Math.min(...soon))+1)
  return ()=>clearTimeout(timer)
 },[evidence,rev])
 return <section aria-label={embedded?'Рабочий план DIS':'План по симптомам'} className="disChecks">
  <h4>Симптомы и проверки</h4>
  <fieldset><legend>Какие симптомы вы наблюдаете?</legend><div className="disCheckChoices">{Object.entries(symptoms).map(([k,s])=><label key={k}>
   <input type="checkbox" checked={draft.includes(k as Symptom)} onChange={e=>setDraft(old=>e.target.checked?[...old,k as Symptom]:old.filter(x=>x!==k))}/> {s.title}</label>)}</div>
  </fieldset>
  <button type="button" className="disRun" disabled={!draft.length&&!accepted.length} onClick={()=>setAccepted((Object.keys(symptoms) as Symptom[]).filter(k=>draft.includes(k)))}>Сформировать план проверок</button>
  {accepted.length>0&&<p className="disCheckSummary">Ответы VM доступны для {seen} из {checks.length} каналов. {waiting?'Ожидается подтверждение выбранного измерения.':next?'Следующий шаг: '+procedures[next.job].title+'.':'Показания получены. Сопоставьте их с условиями каждого шага до вывода.'}</p>}
  <p className="disCheckSource">{evidence?<>Штатные данные виртуального блока, сеанс <code>{evidence.run}</code>, эпоха {evidence.epoch}. Каналы читаются не одновременно.</>:'Нет подтверждённых данных текущего виртуального сеанса. Модель и архив не подставляются.'}</p>
  <div className="disCheckFault">Память ошибок: {fault.status==='READ'?fault.records.length+' записей':fault.status==='VERIFIED_EMPTY'?'подтверждённый пустой ответ':fault.status==='PENDING'?'читается':'не прочитана'}. <button type="button" onClick={()=>show('Ошибки')}>К ошибкам</button>
   {fault.status==='READ'&&<ul>{fault.records.map((r,i)=><li key={i}>Код {r.code} из ответа блока · такт {r.modelTick}. Причина не установлена.</li>)}</ul>}
  </div>
  <ol className="disCheckSteps">
   {checks.map(({job,observation},i)=>{
    const status=statuses[i],label=namedJob(job)?.title||job,isNext=next?.job===job
    const unavailable=result?.jobId===job&&result.kind==='NATIVE_VM'&&result.status==='UNAVAILABLE'
    return <li key={job} data-plan-job={job} data-plan-status={status} data-next={isNext||undefined}>
     <div className="disCheckStepHead"><strong>{procedures[job].title}</strong>{isNext&&<span>Следующий шаг</span>}</div>
     <p>{procedures[job].hint}</p>
     <div className="disCheckValue">{label}: {status==='WAITING'?'ожидание штатного ответа':status==='FRESH'&&observation?<><strong>{observation.display} {namedJob(job)?.displayUnit}</strong> · такт {observation.responseTick} · ответ получен, норма не установлена</>:status==='STALE'?'показание устарело; нужно повторное чтение':'нет свежего ответа'}</div>
     {unavailable&&status!=='FRESH'&&status!=='WAITING'&&<p>Не удалось подтвердить ответ. Повторите чтение после восстановления связи.</p>}
     <div className="disCheckActions">
      {onMeasure&&<button type="button" disabled={!canMeasure?.(job)||!!pending} onClick={()=>onMeasure(job)}>Запросить показание</button>}
      <button type="button" disabled={status!=='FRESH'} onClick={()=>show('Текущие значения',job)}>К графику канала</button>
     </div>
    </li>
   })}
  </ol>
  {!checks.length&&<p>Отметьте наблюдаемые симптомы. План предложит последовательность измерений, но не поставит диагноз.</p>}
 </section>
}
