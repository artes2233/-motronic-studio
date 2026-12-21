import React,{useEffect,useRef,useState} from 'react'
import {namedJob} from './dme31Data'
import {canReadDtc,checkedFaults,currentDiagnosticReply,shortTestReport} from './dme31Fault'
import {download} from './project'
import {FaultMemory,GuidedPlan} from './Dme31Guided'

type Sample={job:string,run:string,slot:number,epoch:number,appliedTick:number,requestTick:number,responseTick:number,wireLine:number,raw:number,encoding:string,display:string,unit:string,fresh:boolean}
type Identity={value:string,modelTick:number,wireLine:number}
type Reply={run:string|null,status:string,source:string,kind:string,reason?:string,identity?:Identity|null,samples?:Sample[],dtc?:unknown,capabilities?:{readDtc?:boolean},nativeCloseTick?:number|null}
const runPattern=/^[a-f0-9]{32}$/
const phases=['OPENING','IDENTIFIED','LIVE','CLOSING','CLOSED','FAILED','UNAVAILABLE']
const term=(v:Reply|null)=>!v||['CLOSED','FAILED','UNAVAILABLE'].includes(v.status)
const integer=(v:unknown)=>Number.isSafeInteger(v)&&Number(v)>=0
const pins=(v:Reply)=>v.source==='STOCK_B25_DME31_WINDOWS'&&v.kind==='DME31_VM'
type ReadStamp={epoch:number;tick:number;at:number}
const freshMs=2500
function recordProgress(prev:ReadStamp|undefined,epoch:number,tick:number,at:number){return !prev||epoch>prev.epoch||epoch===prev.epoch&&tick>prev.tick?{epoch,tick,at}:prev}
function liveStamp(p:ReadStamp|undefined,epoch:number,tick:number,at:number){return !!p&&p.epoch===epoch&&p.tick===tick&&at>=p.at&&at-p.at<freshMs}
function identity(v:Reply|null){const i=v?.identity;return v&&pins(v)&&i&&typeof i.value==='string'&&i.value.trim().length&&integer(i.modelTick)&&integer(i.wireLine)&&i.wireLine>0?i:null}
function valid(s:Sample,v:Reply){const j=namedJob(s?.job);return !!j&&s.run===v.run&&s.fresh===true&&[s.slot,s.epoch,s.appliedTick,s.requestTick,s.responseTick,s.wireLine,s.raw].every(integer)&&s.wireLine>0&&s.raw<=j.max&&s.encoding===(j.max===255?'RAW8':'RAW10')&&s.appliedTick<s.requestTick&&s.requestTick<s.responseTick&&s.unit===j.unit&&typeof s.display==='string'&&s.display.trim()!==''&&Number.isFinite(Number(s.display))&&(s.job!=='STATUS_MOTORDREHZAHL'||Number(s.display)===s.raw*40)}
export default function Dme31Session({linked}:{linked:boolean}){
 const [selected,select]=useState(false),[busy,setBusy]=useState(false),[tab,show]=useState('Связь')
 const [data,setData]=useState<Reply|null>(null),[failure,fail]=useState(''),[history,save]=useState<Record<string,Sample[]>>({}),[channel,setChannel]=useState('')
 const progress=useRef<Record<string,ReadStamp>>({}); const [clock,nowClock]=useState(0)
 const shortRequested=useRef(false)
 const acceptedReport=useRef<{run:string|null;tick:number;at:number}>({run:null,tick:-1,at:-Infinity})
 const [exportMessage,setExportMessage]=useState('')
 const generation=useRef(0),session=useRef<string|null>(null),pending=useRef(false),command=useRef(false)
 async function call(path:string){
   const res=await fetch('/api/diag/'+path,{method:'POST',headers:{'X-Studio':window.STUDIO_KEY},cache:'no-store',signal:AbortSignal.timeout(2200)})
   if(!res.ok)throw new Error('HTTP '+res.status)
   const v=await res.json() as Reply
   if(!v||!phases.includes(v.status)||v.run!==null&&!runPattern.test(v.run))throw new Error('Некорректный ответ профиля')
   if(v.status==='CLOSED'&&(!integer(v.nativeCloseTick)||!pins(v)))throw new Error('Закрытие без подтверждения виртуального ЭБУ')
   return v
 }
 function accept(v:Reply){
   setData(v)
   if(!term(v))fail('')
   if(v.status!=='LIVE'||!pins(v)||!identity(v))return
   const rows=(Array.isArray(v.samples)?v.samples:[]).filter(s=>valid(s,v))
   const at=performance.now();for(const s of rows)progress.current[s.job]=recordProgress(progress.current[s.job],s.epoch,s.responseTick,at);nowClock(at)
   const scoped=[...new Map(rows.map(s=>[s.job,s])).values()]
   const qualified=shortTestReport(v,session.current,true,false,scoped,'')
   if(qualified){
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
   if(!linked||!selected||command.current)return
   progress.current={};setExportMessage('');shortRequested.current=true;command.current=true;setBusy(true);setData(null);fail('');save({});setChannel('');show('Связь')
   const g=++generation.current
   try{const v=await call('start');if(g!==generation.current){if(v.run&&!term(v))void call('end/'+v.run).catch(()=>{});return}session.current=term(v)?null:v.run;accept(v)}
   catch(e){if(g===generation.current)fail('Не удалось открыть сеанс: '+String(e))}
   finally{command.current=false;if(g===generation.current)setBusy(false)}
 }
 async function end(){
   const run=session.current;if(!run||command.current)return
   progress.current={};setExportMessage('');command.current=true;setBusy(true);setData(null);save({});fail('')
   const g=++generation.current
   try{const v=await call('end/'+run);if(g===generation.current){if(v.run!==run)throw new Error('Чужой сеанс');accept(v);if(term(v))session.current=null}}
   catch(e){if(g===generation.current)fail('Отключение не подтверждено: '+String(e))}
   finally{command.current=false;if(g===generation.current)setBusy(false)}
 }
 useEffect(()=>{
   const timer=setInterval(async()=>{
    const run=session.current;if(!run||pending.current||command.current)return
    pending.current=true;const g=generation.current
    try{const v=await call('state/'+run);if(g===generation.current){if(v.run!==run)throw new Error('Чужой сеанс');accept(v);if(term(v)){session.current=null;save({})}}}
    catch(e){if(g===generation.current){setData(null);save({});fail('Связь не подтверждена: '+String(e))}}
    finally{pending.current=false}
   },320)
   return()=>{clearInterval(timer);generation.current++;const run=session.current;session.current=null;if(run)void call('end/'+run).catch(()=>{})}
 },[])
 useEffect(()=>{if(!linked||term(data)||data?.status!=='LIVE')return;const tick=setInterval(()=>nowClock(performance.now()),250);return()=>clearInterval(tick)},[linked,data?.status])
 const observed=currentDiagnosticReply(data,session.current,linked,busy)
 const id=identity(observed)
 const admitted=observed&&id&&observed.status==='LIVE'&&Array.isArray(observed.samples)?[...new Map(observed.samples.filter(s=>valid(s,observed)).map(s=>[s.job,s])).values()]:[]
 const current=admitted.filter(s=>liveStamp(progress.current[s.job],s.epoch,s.responseTick,clock))
 const stale=admitted.length>0&&current.length===0
 const sensor=current.some(s=>s.job===channel)?channel:current[0]?.job
 const points=sensor&&current.some(s=>s.job===sensor)?history[sensor]||[]:[]
 const now=data?.status||'ОТКЛЮЧЕНО'
 const reason=data?.reason||''
 const readAllowed=!!id&&canReadDtc(observed,session.current)
 const epochs=[...new Set(current.map(s=>s.epoch))]
 const fault=checkedFaults(stale?null:observed,session.current,epochs.length===1?epochs[0]:undefined)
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
 const currentText=current.length?'Свежие ответы получены':stale?'Данные устарели: новых ответов нет':'Свежих ответов нет'
 return <section aria-label="Сеанс диагностики">
  <div className="dme31SessionHead"><div><h2>Сеанс диагностики</h2><p>Виртуальный блок · штатный DME31 · только чтение</p></div>
    <label>Выберите блок <select aria-label="Блок диагностики" value={selected?'405':''} disabled={busy||!!session.current} onChange={e=>select(e.target.value==='405')}><option value="">Не выбран</option><option value="405">Bosch 405 / DME31 · M50B25</option></select></label>
    <button type="button" onClick={start} disabled={!linked||!selected||busy||!!session.current}>Короткий тест DME 405</button>
    <button type="button" onClick={end} disabled={!linked||!session.current||busy}>Отключиться</button>
    <button type="button" onClick={exportReport} disabled={!canExport()}>Сохранить короткий тест (JSON)</button>
  </div>
  {exportMessage&&report&&<p>{exportMessage}</p>}
  <p className="dme31Status" role="status" data-freshness={stale?'STALE':current.length?'FRESH':'NONE'} data-source={id&&!term(data)?'DME31_VM':'NONE'}>{!linked?'Офлайн: подключение доступно только из локального приложения.':busy?'Выполняется запрос…':failure||(stale?currentText:statusNames[now])||now}{reason&&<> · <code>{reason}</code></>}</p>
  <div aria-label="Обзор диагностики" className="diagSummary">
   <button type="button" onClick={()=>show('Связь')}><small>Подключение</small><b>{!linked?'Нет связи с приложением':id?'Виртуальный ЭБУ ответил':busy?'Открываем сеанс':'Нет активного ответа'}</b><small>{id?'DME31 · только чтение':'Запустите короткий тест для проверки'}</small></button>
   <button type="button" onClick={()=>show('Текущие значения')}><small>Параметры ЭБУ</small><b>{stale?'Данные устарели':current.length?'Свежих каналов: '+current.length:'Нет показаний'}</b><small>Не модель и не архив</small></button>
   <button type="button" onClick={()=>show('Ошибки')}><small>Память ошибок</small><b>{fault.status==='VERIFIED_EMPTY'?'Ошибок нет по полному ответу':fault.status==='READ'?fault.records.length+' записей':fault.status==='PENDING'?'Идёт чтение':'Не прочитана'}</b><small>{fault.status==='READ'||fault.status==='VERIFIED_EMPTY'?'Ответ виртуального ЭБУ':'Не означает отсутствие ошибок'}</small></button>
  </div>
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
  {tab==='Ошибки'&&<FaultMemory fault={fault} canRead={readAllowed}/>}
  {tab==='Тест-план'&&<GuidedPlan samples={current} fault={fault} show={show}/>}

  </div></div>
 </section>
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
