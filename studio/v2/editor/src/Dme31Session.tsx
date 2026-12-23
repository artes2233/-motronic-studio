import React,{useEffect,useRef,useState} from 'react'
import {diagnosticLoadJob,namedJob} from './dme31Data'
import {canReadDtc,checkedFaults,currentDiagnosticReply,shortTestReport} from './dme31Fault'
import {appendFaultHistory,closeFaultHistory,emptyFaultHistory,openFaultHistory} from './dme31FaultHistory'
import type {FaultHistory,FaultRun} from './dme31FaultHistory'
import {download} from './project'
import {FaultMemory,GuidedPlan} from './Dme31Guided'
import type {FaultResult} from './dme31Fault'
import {discoverDisJobs,disCurrentReport,disIdentity as identity,disInfo,disLifecycle,disNativeRead,disResult,disWatermark,newDisTraining,pinnedReply as pins,runPattern,simulateDisJob,supportsDiagnosticLoad,validDisSample as valid} from './dme31Jobs'
import type {DisJobResult,DisJobsViewProps,DisTraining,DisWatermark,Reply,Sample} from './dme31Jobs'
import {disArchiveSpeed,disEngineModelRead} from './disLocalDiagnostics'
import type {DisEngineModel} from './disLocalDiagnostics'

const phases=['OPENING','IDENTIFIED','LIVE','CLOSING','CLOSED','FAILED','UNAVAILABLE']
const term=(v:Reply|null)=>!v||['CLOSED','FAILED','UNAVAILABLE'].includes(v.status)
type DisPending={id:string,kind:'LIFECYCLE'|'NATIVE_VM',run:string|null,after:DisWatermark,timer:ReturnType<typeof setTimeout>|null}
let savedFaultHistory=emptyFaultHistory()
const teachingStorage=()=>{try{return window.localStorage}catch{return null}}
export default function Dme31Session({linked,renderJobs,engineModel,startBlocked=false,onWorkspaceActivity}:{linked:boolean,renderJobs?:(props:DisJobsViewProps)=>React.ReactNode,engineModel?:DisEngineModel|null,startBlocked?:boolean,onWorkspaceActivity?:(activity:'OFF'|'WAIT'|'OPEN')=>void}){
 const [selected,select]=useState(false),[busy,setBusy]=useState(false),[tab,show]=useState('Связь')
 const [data,setData]=useState<Reply|null>(null),[failure,fail]=useState(''),[history,save]=useState<Record<string,Sample[]>>({}),[channel,setChannel]=useState('')
 const [result,setResult]=useState<DisJobResult|null>(null),[busyJobId,setBusyJobId]=useState<string|null>(null)
 const [trainer,setTrainer]=useState<DisTraining|null>(null)
 const [coInput,setCoInput]=useState('0')
 const coDraft=useRef('0')
 const route=useRef<DisPending|null>(null),training=useRef<DisTraining|null>(null)
 const expiry=useRef<ReturnType<typeof setTimeout>|null>(null)
 const epochFloor=useRef(0)
 const watermark=useRef(new Map<string,DisWatermark>())
 const planStamp=useRef(new Map<string,{epoch:number,tick:number,at:number}>())
 const [log,setLog]=useState(savedFaultHistory)
 function faultHistory(next:FaultHistory){if(next!==savedFaultHistory){savedFaultHistory=next;setLog(next)}}
 const shortRequested=useRef(false)
 const acceptedReport=useRef<{run:string|null;tick:number;at:number}>({run:null,tick:-1,at:-Infinity})
 const [exportMessage,setExportMessage]=useState('')
 const generation=useRef(0),session=useRef<string|null>(null),pending=useRef(false),command=useRef(false)
 const catalog=window.MO.dme31Catalog
 const workspaceActivity=busy?'WAIT':session.current?'OPEN':'OFF'
 useEffect(()=>{onWorkspaceActivity?.(workspaceActivity)},[workspaceActivity,onWorkspaceActivity])
 function finish(job:DisPending,r:DisJobResult){
   if(route.current!==job)return
   if(job.timer!==null)clearTimeout(job.timer)
   route.current=null;setBusyJobId(null);setResult(r)
   if(expiry.current!==null)clearTimeout(expiry.current)
   if(r.kind==='NATIVE_VM'&&r.status==='READ'&&r.jobId===diagnosticLoadJob){
    expiry.current=setTimeout(()=>setResult(last=>last===r?
     disResult(r.jobId,'NATIVE_VM','UNAVAILABLE','Образец уже не свежий. Дождитесь нового полного ответа.'):last),850)
   }else if(r.kind==='NATIVE_VM'&&r.status==='READ'&&!!namedJob(r.jobId))
    expiry.current=setTimeout(()=>setResult(last=>last===r?{
     ...last,status:'OK',message:'Снимок подтверждённого ответа: образец уже не свежий. Можно получить следующий.'
    }:last),850)
 }
 function rejectRoute(message:string){
   const job=route.current
   if(job)finish(job,disResult(job.id,job.kind,'UNAVAILABLE',message))
 }
 function observeJob(v:Reply){
   const job=route.current,run=session.current
   if(!job)return
   const expected=job.run??run
   if(job.kind==='NATIVE_VM'&&(!run||expected!==run||v.run!==run)){
    rejectRoute('Ответ не относится к активному сеансу.');return
   }
   if(job.id===diagnosticLoadJob){
    if(!supportsDiagnosticLoad(v,run)){rejectRoute('Штатный канал нагрузки больше не подтверждён.');return}
    const frame=disCurrentReport(v,expected!,epochFloor.current)
    if(frame&&job.after&&frame.epoch!==job.after.epoch){rejectRoute('Диагностическая эпоха сменилась. Повторите чтение.');return}
    // The first qualified poll after the click is only a barrier. A load
    // sample already in flight at click time can never become the receipt.
    if(!job.after){
     if(frame)job.after=disWatermark(v,job.id,run)
     return
    }
   }
   const got=job.kind==='LIFECYCLE'?disLifecycle(job.id,v,expected):disNativeRead(job.id,v,expected!,job.after,epochFloor.current)
   if(got)finish(job,got)
   else if(term(v))rejectRoute(v.reason||'Сеанс закончился без подтверждения операции.')
 }
 async function call(path:string){
   const res=await fetch('/api/diag/'+path,{method:'POST',headers:{'X-Studio':window.STUDIO_KEY},cache:'no-store',signal:AbortSignal.timeout(2200)})
   if(!res.ok)throw new Error('HTTP '+res.status)
   const v=await res.json() as Reply
   if(!v||!phases.includes(v.status)||v.run!==null&&!runPattern.test(v.run))throw new Error('Некорректный ответ профиля')
   if(v.status==='CLOSED'&&(!Number.isSafeInteger(v.nativeCloseTick)||Number(v.nativeCloseTick)<=0||!pins(v)))throw new Error('Закрытие без подтверждения виртуального ЭБУ')
   return v
 }
 function accept(v:Reply){
   observeJob(v)
   const observed=v.run===session.current&&v.run?disCurrentReport(v,v.run,epochFloor.current):null
   if(observed){
    epochFloor.current=observed.epoch
    for(const s of observed.samples){
     const stamp=planStamp.current.get(s.job)
     if(!stamp||stamp.epoch<observed.epoch||stamp.epoch===observed.epoch&&stamp.tick<s.responseTick)
      planStamp.current.set(s.job,{epoch:observed.epoch,tick:s.responseTick,at:performance.now()})
     const before=watermark.current.get(s.job)
     if(!before||s.responseTick>before.tick)watermark.current.set(s.job,{epoch:observed.epoch,tick:s.responseTick,line:s.wireLine})
    }
   }
   setData(v)
   if(v.run===session.current&&pins(v)&&v.run){
    if(term(v))faultHistory(closeFaultHistory(savedFaultHistory,v.run,v.status==='CLOSED'))
    else if(v.status!=='CLOSING')faultHistory(openFaultHistory(savedFaultHistory,v.run))
   }
   if(!term(v))fail('')
   if(v.status!=='LIVE'||!pins(v)||!identity(v))return
   const rows=(Array.isArray(v.samples)?v.samples:[]).filter(s=>s?.job!==diagnosticLoadJob&&valid(s,v))
   if(observed&&v.samples){
    const sample=v.samples.find(s=>s.job===diagnosticLoadJob)
    if(sample&&loadStillFresh(sample,observed.epoch))rows.push(sample)
   }
   const scoped=[...new Map(rows.map(s=>[s.job,s])).values()]
   const qualified=shortTestReport(v,session.current,true,false,scoped,'')
   if(qualified){
    faultHistory(appendFaultHistory(savedFaultHistory,qualified,v.dtc))
    const tick=Math.max(...qualified.samples.map(s=>s.responseTick))
    if(acceptedReport.current.run!==qualified.run||tick>acceptedReport.current.tick)
     acceptedReport.current={run:qualified.run,tick,at:performance.now()}
   }
   save(old=>{
    const next={...old}
    for(const s of rows){const points=next[s.job]||[]; const p=points.at(-1)
     if(!p||s.epoch===p.epoch&&s.responseTick>p.responseTick) next[s.job]=[...points.slice(-79),s]
     else if(p&&s.epoch>p.epoch)next[s.job]=[s]
    }
    return next
   })
 }
 async function start(){
   if(!linked||!selected||startBlocked||command.current||session.current||training.current)return
   if(route.current?.id!=='INITIALISIERUNG')setResult(null)
   watermark.current.clear();planStamp.current.clear();epochFloor.current=0
   setExportMessage('');shortRequested.current=true;command.current=true;setBusy(true);setData(null);fail('');save({});setChannel('');show('Связь')
   const g=++generation.current
   try{const v=await call('start');if(g!==generation.current){if(v.run&&!term(v))void call('end/'+v.run).catch(()=>{});return}session.current=term(v)?null:v.run;accept(v)}
   catch(e){if(g===generation.current){const msg='Не удалось открыть сеанс: '+String(e);fail(msg);rejectRoute(msg)}}
   finally{command.current=false;if(g===generation.current)setBusy(false)}
 }
 async function end(){
   const run=session.current;if(!run||command.current)return
   if(route.current?.id!=='DIAGNOSE_ENDE'){rejectRoute('Сеанс закрывается.');setResult(null)}
   setExportMessage('');command.current=true;setBusy(true);setData(null);save({});fail('')
   const g=++generation.current
   try{const v=await call('end/'+run);if(g===generation.current){if(v.run!==run)throw new Error('Чужой сеанс');accept(v);if(term(v))session.current=null}}
   catch(e){if(g===generation.current){const msg='Отключение не подтверждено: '+String(e);fail(msg);rejectRoute(msg)}}
   finally{command.current=false;if(g===generation.current)setBusy(false)}
 }
 useEffect(()=>{
   const timer=setInterval(async()=>{
    const run=session.current;if(!run||pending.current||command.current)return
    pending.current=true;const g=generation.current
    try{const v=await call('state/'+run);if(g===generation.current){if(v.run!==run)throw new Error('Чужой сеанс');accept(v);if(term(v)){session.current=null;save({})}}}
    catch(e){if(g===generation.current){setData(null);save({});fail('Связь не подтверждена: '+String(e));rejectRoute('Связь не подтверждена: '+String(e))}}
    finally{pending.current=false}
   },320)
   return()=>{
    clearInterval(timer);if(expiry.current!==null)clearTimeout(expiry.current)
    if(route.current?.timer!=null)clearTimeout(route.current.timer)
    route.current=null;generation.current++;const run=session.current;session.current=null
    if(run)savedFaultHistory=closeFaultHistory(savedFaultHistory,run,false);if(run)void call('end/'+run).catch(()=>{})
   }
 },[])
 function loadStillFresh(sample:Sample,epoch:number){
  const stamp=planStamp.current.get(diagnosticLoadJob)
  return !!stamp&&stamp.epoch===epoch&&sample.epoch===epoch&&stamp.tick===sample.responseTick&&performance.now()-stamp.at<850
 }
 const observed=currentDiagnosticReply(data,session.current,linked,busy)
 const id=identity(observed)
 const qualifiedLoad=observed?.run?disCurrentReport(observed,observed.run,epochFloor.current):null
 const current=observed&&id&&observed.status==='LIVE'&&Array.isArray(observed.samples)?
  [...new Map(observed.samples.filter(s=>valid(s,observed)&&(s.job!==diagnosticLoadJob||!!qualifiedLoad&&loadStillFresh(s,qualifiedLoad.epoch))).map(s=>[s.job,s])).values()]:[]
 const sensor=current.some(s=>s.job===channel)?channel:current[0]?.job
 const points=sensor&&current.some(s=>s.job===sensor)?history[sensor]||[]:[]
 const now=data?.status||'ОТКЛЮЧЕНО'
 const reason=data?.reason||''
 const readAllowed=!!id&&canReadDtc(observed,session.current)
 const epochs=[...new Set(current.map(s=>s.epoch))]
 const fault=checkedFaults(observed,session.current,epochs.length===1?epochs[0]:undefined)
 const shortState=!shortRequested.current?'Не запускался':now==='CLOSED'?'Сеанс завершён':busy||now==='OPENING'?'Выполняется':!id?'Блок не ответил или связь потеряна':!current.length?'Идентификация получена; ожидаются параметры':fault.status==='PENDING'?'Читается память ошибок':fault.status==='UNAVAILABLE'?'Частичный: связь и параметры есть, память ошибок не прочитана':'Связь, параметры и память ошибок получены'
 const report=shortTestReport(observed,session.current,linked,busy,current,'')
 function canExport(){
  return !!report&&!command.current&&report.run===session.current&&report.run===acceptedReport.current.run&&
   Math.max(...report.samples.map(s=>s.responseTick))===acceptedReport.current.tick&&performance.now()-acceptedReport.current.at<850
 }
 function exportReport(){
  if(!report||!canExport()){setExportMessage('Нет свежего снимка. Дождитесь нового ответа блока.');return}
  download('DME31-short-test-'+report.run+'.json',JSON.stringify({...report,capturedAt:new Date().toISOString()},null,2)+'\n')
  setExportMessage('Снимок виртуального сеанса сохранён.')
 }
 function updateTrainer(next:DisTraining|null){training.current=next;setTrainer(next)}
 function changeCo(value:string){coDraft.current=value;setCoInput(value)}
 function beginTraining(){
  if(session.current||command.current||route.current||training.current)return
  const exercise=newDisTraining(teachingStorage())
  setResult(null);updateTrainer(exercise);changeCo(String(exercise.local.saved))
 }
 function resetTraining(){
  if(session.current||command.current||route.current)return
  setResult(null);updateTrainer(null)
 }
 function execJob(id:string){
  // Guard re-entry synchronously: a button from an old render cannot dispatch on stale discovery.
  if(route.current||command.current||id==='INITIALISIERUNG'&&startBlocked)return
  const run=session.current
  const j=discoverDisJobs(catalog,{linked,selected,run,busy:false,training:!!training.current,local:training.current?.local,
   coInput:coDraft.current,engineModel,reply:observed}).find(j=>j.id===id)
  if(!j||!j.available){setResult(disResult(id,j?.kind??'BLOCKED','BLOCKED',j?.reason??'Функция не входит в каталог.'));return}
  if(j.kind==='METADATA'){setResult(disInfo(catalog));return}
  if(j.kind==='ARCHIVE'){setResult(disArchiveSpeed(catalog));return}
  if(j.kind==='MODEL'){setResult(disEngineModelRead(id,engineModel));return}
  if(j.kind==='SIMULATED'){
   const simulated=simulateDisJob(id,training.current,coDraft.current,teachingStorage());updateTrainer(simulated.state);setResult(simulated.result);return
  }
  if(j.kind!=='LIFECYCLE'&&j.kind!=='NATIVE_VM')return
  const w=id===diagnosticLoadJob?null:watermark.current.get(id)??null
  const next:DisPending={id,kind:j.kind,run,after:w,timer:null}
  route.current=next;setBusyJobId(id);setResult(null)
  next.timer=setTimeout(()=>finish(next,disResult(id,next.kind,'UNAVAILABLE','Не получено подтверждение в текущем сеансе. Архив и модель не подставлены.')),id==='FS_LESEN'||id==='INITIALISIERUNG'?10000:3500)
  if(id==='INITIALISIERUNG')void start()
  if(id==='DIAGNOSE_ENDE')void end()
 }
 const staleNative=result?.kind==='NATIVE_VM'&&result.status!=='OK'&&result.run&&
  (!observed||result.run!==observed.run||result.epoch&&!epochs.some(e=>String(e)===result.epoch))
 const foreignModel=result?.kind==='MODEL'&&result.run&&result.run!==engineModel?.run
 const currentResult=staleNative||foreignModel?null:result
 const discovery=discoverDisJobs(catalog,{linked,selected,run:session.current,busy:busy||!!busyJobId,training:!!trainer,local:trainer?.local,coInput,engineModel,reply:observed})
  .map(j=>startBlocked&&j.id==='INITIALISIERUNG'?{...j,available:false,reason:'Сначала завершите сеанс карт.'}:j)
 const planReport=trainer?null:qualifiedLoad
 const evidence=planReport?{run:planReport.run,epoch:planReport.epoch,samples:planReport.samples.flatMap(s=>{
  const stamp=planStamp.current.get(s.job)
  return stamp&&stamp.epoch===planReport.epoch&&stamp.tick===s.responseTick?[{...s,receivedAt:stamp.at}]:[]
 })}:null
 const planFault:FaultResult=planReport&&planReport.fault.readId===planReport.run+':'+planReport.epoch&&
  (planReport.fault.status==='READ'||planReport.fault.status==='VERIFIED_EMPTY')
  ?{status:planReport.fault.status,records:planReport.fault.records??[],reason:''}
  :{status:planReport?.fault.status==='PENDING'?'PENDING':'UNAVAILABLE',records:[],reason:planReport?.fault.reason||'Текущее чтение не подтверждено.'}
 function openPlanData(tab:string,job?:string){
  if(job)setChannel(job)
  show(tab)
  document.activeElement?.closest('section[aria-label="Сеанс диагностики"]')?.querySelector('.disWork')?.scrollIntoView({block:'nearest'})
 }
 const planProps={evidence,fault:planFault,show:openPlanData,pending:busyJobId,result:currentResult,
  canMeasure:(job:string)=>discovery.some(j=>j.id===job&&j.available&&j.kind==='NATIVE_VM'),
  onMeasure:(job:string)=>{if(discovery.some(j=>j.id===job&&j.available&&j.kind==='NATIVE_VM'))execJob(job)}}
 const jobsProps:DisJobsViewProps={
  jobs:discovery,
  result:currentResult,busyJobId,onExecute:execJob,
  tools:{onShortTest:linked&&selected&&!startBlocked&&!busy&&!session.current&&!trainer?()=>execJob('INITIALISIERUNG'):undefined,
   onFaults:()=>show('Ошибки'),onValues:()=>show('Текущие значения'),onPlan:()=>show('Тест-план'),plan:<GuidedPlan {...planProps} embedded/>,
   onExport:canExport()?exportReport:undefined,onEnd:linked&&!!session.current&&!busy?()=>execJob('DIAGNOSE_ENDE'):undefined,
   connected:!!id,modelLoad:engineModel&&!trainer?disEngineModelRead(diagnosticLoadJob,engineModel):undefined,training:{active:!!trainer,canStart:!trainer&&!session.current&&!busy&&!busyJobId,onStart:beginTraining,onReset:resetTraining,
    coInput:{value:coInput,onChange:changeCo}}}
 }
 const currentText=current.length?'Свежие ответы получены':'Свежих ответов нет'
 return <section aria-label="Сеанс диагностики">
  <div className="dme31SessionHead"><div><h2>Сеанс диагностики</h2><p>Виртуальный блок · штатный DME31 · только чтение</p></div>
    <label>Выберите блок <select aria-label="Блок диагностики" value={selected?'405':''} disabled={busy||!!session.current} onChange={e=>select(e.target.value==='405')}><option value="">Не выбран</option><option value="405">Bosch 405 / DME31 · M50B25</option></select></label>
    <button type="button" onClick={start} disabled={!linked||!selected||startBlocked||busy||!!session.current||!!trainer} title={startBlocked?'Сначала завершите сеанс карт':undefined}>Короткий тест DME 405</button>
    <button type="button" onClick={end} disabled={!linked||!session.current||busy}>Отключиться</button>
    <button type="button" onClick={exportReport} disabled={!canExport()}>Сохранить короткий тест (JSON)</button>
  </div>
  {exportMessage&&report&&<p>{exportMessage}</p>}
  <p className="dme31Status" role="status" data-source={id&&!term(data)?'DME31_VM':'NONE'}>{!linked?'Офлайн: подключение доступно только из локального приложения.':busy?'Выполняется запрос…':failure||statusNames[now]||now}{reason&&<> · <code>{reason}</code></>}</p>
  {renderJobs?renderJobs(jobsProps):<DisJobsList {...jobsProps}/>}
  <div className="disWork"><div className="labrow dme31Nav" role="group" aria-label="Шаги диагностики">
   {['Связь','Текущие значения','Ошибки','Тест-план'].map(t=><button key={t} type="button" aria-pressed={tab===t} className={tab===t?'on':''} onClick={()=>show(t)}>{t}</button>)}
  </div>
  <div className="disBody">
  {tab==='Связь'&&<><h3>Короткий тест: DME 405</h3><p aria-label="Результат короткого теста">{shortState}</p><p>Проверяется один виртуальный блок, не весь автомобиль.</p><h3>Идентификация блока</h3>{id&&!term(data)&&data?.status!=='CLOSING'?<p><strong>{id.value}</strong> · такт {id.modelTick} · строка {id.wireLine} · сеанс <code>{data?.run}</code></p>:<p>Идентификация не прочитана.</p>}{id&&<><button type="button" onClick={()=>show('Ошибки')}>К памяти ошибок</button> <button type="button" onClick={()=>show('Текущие значения')}>К параметрам</button> <button type="button" onClick={()=>show('Тест-план')}>Выбрать симптомы</button></>}</>}
  {tab==='Текущие значения'&&<><h3>Текущие значения</h3>{current.length?<><label>Канал <select value={sensor} onChange={e=>setChannel(e.target.value)}>{current.map(s=><option key={s.job} value={s.job}>{namedJob(s.job)?.title}</option>)}</select></label>
   <div className="disValues">{current.map(s=><button key={s.job} type="button" aria-pressed={s.job===sensor} onClick={()=>setChannel(s.job)}>
     <small>{namedJob(s.job)?.title}</small><b>{s.display} <em>{namedJob(s.job)?.displayUnit}</em></b><small>RAW {s.raw} · слот {s.slot}</small>
   </button>)}</div>
   <Graph points={points}/>
   <table aria-label="Свежие ответы DME31"><thead><tr><th>Параметр</th><th>Значение</th><th>RAW</th><th>Такт ответа / слот</th></tr></thead><tbody>{current.map(s=><tr key={s.job}><td>{namedJob(s.job)?.title}</td><td>{s.display} {namedJob(s.job)?.displayUnit}</td><td>{s.raw}</td><td>{s.responseTick} / {s.slot}</td></tr>)}</tbody></table></>:<p>{currentText}. Архив и модель сюда не подставляются.</p>}</>}
  {tab==='Ошибки'&&<><FaultMemory fault={fault} canRead={readAllowed}/><FaultHistoryPanel history={log}/></>}
  {tab==='Тест-план'&&<GuidedPlan {...planProps}/>}

  </div></div>
 </section>
}
function DisJobsList({jobs,result,busyJobId,onExecute,tools}:DisJobsViewProps){
 const t=tools?.training
 return <details aria-label="Операции DME31">
  <summary>Операции DME31 · {jobs.length}</summary>
  <p>Штатные чтения и учебные проверки разделены. Упоминание функции в каталоге не подтверждает её выполнение блоком.</p>
  {t&&(t.active?<button type="button" onClick={t.onReset}>Выйти из учебного стенда</button>:
   <button type="button" onClick={t.onStart} disabled={!t.canStart}>Учебный стенд</button>)}
  {t?.active&&<p>Учебный стенд: SIMULATED · без соединения с ЭБУ. Модель остановлена.</p>}
  {t?.active&&t.coInput&&<label>Условное CO (учебное) <input value={t.coInput.value} onChange={e=>t.coInput!.onChange(e.target.value)}/></label>}
  {busyJobId&&<p role="status">Ожидается подтверждение {busyJobId}…</p>}
  {result&&<section aria-label="Результат операции DME31" data-job-result={result.jobId} data-dis-kind={result.kind} data-dis-status={result.status}>
   <h3>{result.jobId} · {result.kind} · {result.status}</h3><p>{result.message}</p>
   {result.run&&<p>Сеанс {result.run}{result.epoch&&' · эпоха '+result.epoch}</p>}
   <dl>{result.rows.map((r,i)=><React.Fragment key={i}><dt>{r.label}</dt><dd>{r.value}</dd></React.Fragment>)}</dl>
  </section>}
  <table aria-label="Доступность операций DME31"><thead><tr><th>Позиция</th><th>Источник</th><th>Условия</th></tr></thead>
   <tbody>{jobs.map(j=><tr key={j.id} data-dis-job={j.id} data-dis-kind={j.kind}>
    <th><button type="button" disabled={!j.available} onClick={()=>onExecute(j.id)} aria-label={j.id}>{j.label}</button></th>
    <td>{j.kind} · {j.source}</td><td>{j.reason}</td>
   </tr>)}</tbody>
  </table>
 </details>
}
const statusNames:Record<string,string>={OPENING:'Устанавливается связь',IDENTIFIED:'Блок идентифицирован',LIVE:'Диагностический сеанс активен',CLOSING:'Ожидается закрытие',CLOSED:'Сеанс закрыт',FAILED:'Ошибка сеанса',UNAVAILABLE:'Диагностика недоступна',ОТКЛЮЧЕНО:'Не подключено'}
function Graph({points}:{points:Sample[]}){
 if(points.length<2)return <p>Для графика нужны два свежих ответа одного сеанса.</p>
 const xs=points.map(s=>s.responseTick),ys=points.map(s=>Number(s.display))
 const x=xs[0],dx=xs.at(-1)!-x||1,min=Math.min(...ys),max=Math.max(...ys)
 const px=(i:number)=>64+638*(xs[i]-x)/dx,py=(i:number)=>max===min?67:110-86*(ys[i]-min)/(max-min)
 return <svg className="dme31Graph" role="img" aria-label="График свежих ответов одного сеанса по тактам" viewBox="0 0 720 148">
  {[24,45.5,67,88.5,110].map(y=><path key={y} d={'M64 '+y+'H702'} stroke="#2b5264" />)}
  {Array.from({length:11},(_,i)=><path key={i} d={'M'+(64+63.8*i)+' 16V118'} stroke="#244350"/>)}
  <g fill="#bfe5ed" fontSize="12" fontFamily="Consolas,monospace">
   <text x="55" y={max===min?71:28} textAnchor="end">{max}</text>
   {max!==min&&<text x="55" y="114" textAnchor="end">{min}</text>}
   <text x="64" y="136">{x}</text><text x="382" y="136" textAnchor="middle">Такт ответа</text>
   <text x="702" y="136" textAnchor="end">{xs.at(-1)}</text>
  </g>
  {points.map((p,i)=><g key={p.responseTick}>
    {i>0&&p.slot===points[i-1].slot+1&&p.epoch===points[i-1].epoch&&p.run===points[i-1].run&&<line x1={px(i-1)} y1={py(i-1)} x2={px(i)} y2={py(i)} stroke="#64efdc" strokeWidth="2"/>}
    <circle cx={px(i)} cy={py(i)} r={i===points.length-1?5:2.6} fill={i===points.length-1?'#e3ff52':'#84fce4'}><title>{p.display} · {p.responseTick}</title></circle>
  </g>)}
 </svg>
}

function FaultHistoryPanel({history}:{history:FaultHistory}){
 const blocks:[string,FaultRun|null][]=[['Текущий сеанс',history.current],['Предыдущий сеанс',history.previous]]
 if(!history.current&&history.older)blocks.push(['Предшествующий сеанс',history.older])
 return <section aria-label="История чтений памяти ошибок" data-source="SESSION_HISTORY">
  <h3>История чтений памяти ошибок</h3><p>Журнал наблюдений Studio для двух последних сеансов в этой вкладке. Это не текущий ответ ЭБУ и не штатные стоп-кадры.</p>
  {blocks.map(([label,run])=><div key={label} aria-label={label}>
   <h4>{label}</h4>{!run?<p>Нет сеанса.</p>:<><p><code>{run.run}</code> · {run.end==='CLOSED'?'закрыт подтверждённо':run.end==='INTERRUPTED'?'закрытие не подтверждено':'открыт'}</p>
   {!run.entries.length?<p>Нет сохранённых результатов чтения. Это не означает, что ошибок нет.</p>:<ol>{run.entries.map((e,i)=><li key={i} data-fault-history-state={e.status}>
   Эпоха {e.epoch} · {e.status==='READ'?('Прочитано: '+e.codes.map(k=>k.code+' ['+k.raw+']').join('; ')):e.status==='VERIFIED_EMPTY'?'Пусто по полному ответу':'Нет ответа: '+e.reason}
   {e.tick!==null&&<> · такт {e.tick} · <code>{e.readId}</code></>}</li>)}</ol>}</>}
  </div>)}
 </section>
}
