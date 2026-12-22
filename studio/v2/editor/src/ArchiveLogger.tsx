import React,{memo,useEffect,useMemo,useRef,useState} from 'react'
import {archiveRead,archiveReport,at,F0FC,MAX_SIZE,parse,segments} from '../../tools/datalogger/logger'
import type {Archive,ArchiveRead,Channel,Side} from '../../tools/datalogger/logger'
import {zeroCalArchive} from './zeroCalArchive'

type Id='A'|'B'
export type ArchiveMapSelection=ArchiveRead & {capture:Id}
const captures=['A','B'] as const,sides=['control','trial'] as const
const sideName:Record<Side,string>={control:'Контроль',trial:'Опыт'}
const time=(v:number)=>v.toFixed(3)+' с'
const addr=(v:number)=>v.toString(16).toUpperCase()
const series=(c:Channel)=>[c.layer,c.key,c.unit].join('|')
const x=(t:number,d:number)=>50+716*t/(d||1)
const colors={A:'#45d7c0',B:'#f2a659'}
const format=(v:number)=>v.toLocaleString('ru',{maximumFractionDigits:3})
const kindLabel={GAP:'Разрыв',RPM_MISMATCH:'Несогласованные RPM',TELEMETRY_UNAVAILABLE:'Нет телеметрии'}
type Imports=Record<Id,{run:Archive|null;status:string;error?:boolean}>

const Curves=memo(function Curves({logs,channel,duration}:{logs:Imports;channel:string;duration:number}){
 const lines=captures.flatMap(id=>{
  const run=logs[id].run,key=run?.channels.find(c=>series(c)===channel)?.key
  return run&&key?segments(run,key).map(points=>({id,points})):[]
 })
 let min=Infinity,max=-Infinity
 for(const {points} of lines)for(const [,v] of points){min=Math.min(min,v);max=Math.max(max,v)}
 if(!Number.isFinite(min)){min=0;max=1}
 if(min===max){min-=1;max+=1}
 const y=(v:number)=>145-126*(v-min)/(max-min)
 return <>
  <path d="M50 17V145H766" className="archiveAxes"/>
  <text x="7" y="21">{format(max)}</text><text x="7" y="145">{format(min)}</text>
  <text x="50" y="167">0</text><text x="766" y="167" textAnchor="end">{time(duration)}</text>
  {lines.map(({id,points},i)=>points.length===1?
   <circle key={i} cx={x(points[0][0],duration)} cy={y(points[0][1])} r="3" fill={colors[id]} data-capture={id}/>:
   <polyline key={i} points={points.map(([t,v])=>x(t,duration)+','+y(v)).join(' ')} fill="none" stroke={colors[id]} strokeWidth="2" vectorEffect="non-scaling-stroke" data-capture={id}/>)}
 </>
})

const Heat=memo(function Heat({counts,side}:{counts:number[];side:Side}){
 const max=Math.max(1,...counts)
 return <div><div className="archSub">{sideName[side]} · {counts.reduce((sum,c)=>sum+c,0)} окон с чтением</div>
  <div className="archiveHeat" aria-label={'Посещения: '+sideName[side]}>{counts.map((c,i)=>
   <span key={i} title={'CPU '+addr(F0FC.base+i)+' · '+c+' окон'} style={{background:c?'rgba(86,183,174,'+(.2+.67*c/max)+')':undefined}}>{c||'·'}</span>)}</div>
 </div>
})

const Findings=memo(function Findings({id,run}:{id:Id;run:Archive}){
 const report=useMemo(()=>archiveReport(run),[run])
 const [page,changePage]=useState(0),limit=8, pages=Math.ceil(report.issues.length/limit)
 return <section className="archiveCard" aria-label={'Отчёт '+id}>
  <h3>Заезд {id} · наблюдения ({report.issues.length})</h3>
  <div className="archSub">{report.signals.rpm}. {report.signals.telemetry}. {report.signals.dtc}.</div>
  {!report.issues.length?<p>На доступных сигналах по правилам отчёта отклонений не найдено.</p>:
   <ol>{report.issues.slice(page*limit,(page+1)*limit).map((f,i)=><li key={page*limit+i} data-finding={f.kind}>
    <b>{kindLabel[f.kind]}{f.side?' · '+sideName[f.side]:''}</b> <code>{time(f.from)}{f.to!==f.from?' – '+time(f.to):''}</code>
    <div>{f.detail}{f.missingSlots!==undefined?' Пропущено окон: '+f.missingSlots+'.':''}
     {f.maxRpmDelta!==undefined?' Макс. Δ '+format(f.maxRpmDelta)+' об/мин (модель '+format(f.modelRpm!)+', RAM '+format(f.ramRpm!)+').':''}</div>
   </li>)}</ol>}
  {pages>1&&<div className="archivePager"><button disabled={!page} onClick={()=>changePage(page-1)}>Назад</button> {page+1} / {pages} <button disabled={page+1>=pages} onClick={()=>changePage(page+1)}>Далее</button></div>}
 </section>
})

export default function ArchiveLogger({visible,onLocate}:{visible:boolean;onLocate:(p:ArchiveMapSelection)=>void}){
 const [logs,setLogs]=useState<Imports>({A:{run:null,status:'Не выбран'},B:{run:null,status:'Не выбран'}})
 const [cursor,setCursor]=useState(0),[play,setPlay]=useState(false),[selected,select]=useState('')
 const imports=useRef({A:0,B:0}), origin=useRef({now:0,t:0})
 const duration=Math.max(0,...captures.map(id=>logs[id].run?.duration||0))
 const channels=useMemo(()=>Array.from(new Map(captures.flatMap(id=>(logs[id].run?.channels??[]).map(c=>[series(c),c] as const))).values()),[logs])
 const channel=channels.some(c=>series(c)===selected)?selected:channels[0]?series(channels[0]):''
 const effective=Math.min(cursor,duration)
 useEffect(()=>{if(!visible)setPlay(false)},[visible])
 useEffect(()=>{
  if(!visible||!play||duration<=0)return
  let frame=0
  const update=(now:number)=>{
   const elapsed=Math.min(duration,origin.current.t+(now-origin.current.now)/1000)
   setCursor(elapsed)
   if(elapsed>=duration)setPlay(false)
   else frame=requestAnimationFrame(update)
  }
  frame=requestAnimationFrame(update)
  return ()=>cancelAnimationFrame(frame)
 },[play,visible,duration])
 async function open(id:Id,file?:File){
  const token=++imports.current[id]
  setPlay(false);setCursor(0)
  setLogs(prev=>({...prev,[id]:{run:null,status:file?'Читаю '+file.name:'Не выбран'}}))
  if(!file)return
  let next:Imports[Id]
  try{
   if(file.size>MAX_SIZE)throw Error('Файл больше 8 МиБ')
   const run=parse(await file.text())
   next={run,status:run.schema+' · '+run.source+' · run '+run.run+' · '+run.samples.length+' окон'}
  }catch(err){next={run:null,status:err instanceof Error?err.message:String(err),error:true}}
  if(token===imports.current[id])setLogs(prev=>({...prev,[id]:next}))
 }
 function togglePlay(){
  if(play){setPlay(false);return}
  const t=effective>=duration?0:effective
  setCursor(t);origin.current={now:performance.now(),t};setPlay(true)
 }
 const zeroProof=zeroCalArchive(window.MO.zeroCalArchive)
 const same=logs.A.run&&logs.B.run&&logs.A.run.run===logs.B.run.run
 return <section className="archiveLogger" aria-label="Логи · архив" hidden={!visible}>
  <div className="archiveTitle"><span className="archiveBadge">● АРХИВ</span><h2>Сравнение заездов</h2><small>Офлайн · файлы остаются в этой вкладке</small></div>
  <p className="archiveIntro">Откройте два экспорта Studio (VM CSV, F0FC CSV/JSON или STOCK_KW71.json). Один курсор отсчитывает время от первого окна каждого файла; разрывы не заполняются.</p>
  <details className="archiveCard" data-source="ARCHIVE" data-runtime="UNAVAILABLE">
   <summary>Zero Cal · архивное подтверждение</summary>
   <p>Свежий сеанс Zero Cal недоступен в этой версии. Данные ниже не подключают K-Line, не подменяют стоковый B25 и не становятся показаниями LIVE.</p>
   {zeroProof?<><p><span className="archiveBadge">АРХИВ · Linux</span> Два отдельных закрытые опыта виртуального ЭБУ; часы модели 8 МГц, не время реального блока.</p>
    <ul>{zeroProof.runs.map((r,i)=><li key={r.profile}>{i===0?'Короткий опыт':'Длинный опыт'}: {r.namedRpm+r.namedCoolant} полных ответов
     (обороты: {r.namedRpm}; ОЖ: {r.namedCoolant}), {format(r.modelSeconds)} модельных с; закрытие подтверждено в архиве.</li>)}</ul></>:
    <p role="status">Сводка архива не прошла точную проверку. Данные не отображаются.</p>}
  </details>
  <div className="archiveColumns">{captures.map(id=><div key={id} className="archiveCard">
   <label className="archiveChoose">Заезд {id} <input aria-label={'Файл заезда '+id} type="file" accept=".csv,.json,text/csv,application/json" onChange={e=>{
    const f=e.currentTarget.files?.[0];e.currentTarget.value='';void open(id,f)
   }}/></label>
   <button type="button" disabled={!logs[id].run&&logs[id].status==='Не выбран'} onClick={()=>void open(id)}>Очистить {id}</button>
   <p data-log-meta={id} role="status" className={logs[id].error?'archiveError':''}>{logs[id].status}</p>
  </div>)}</div>
  {same&&<p className="archiveBadge">У A и B один run. Это не два независимых заезда.</p>}
  <section className="archiveCard archivePlot" aria-label="Воспроизведение архивов">
   <div className="archiveControls">
    <button type="button" disabled={duration<=0} onClick={togglePlay}>{play?'Пауза':'Пуск повтора'}</button>
    <label>Канал <select aria-label="Канал архива" value={channel} disabled={!channel} onChange={e=>select(e.target.value)}>
     {!channel&&<option value="">—</option>}{channels.map(c=><option key={series(c)} value={series(c)}>{c.layer} · {c.title} [{c.unit}]</option>)}
    </select></label>
    <label className="archiveCursor">Курсор <input aria-label="Курсор двух заездов" type="range" min={0} max={Math.ceil(duration*1000)/1000} step=".001" value={effective} disabled={duration<=0} onChange={e=>{setPlay(false);setCursor(Math.min(duration,+e.target.value))}}/></label>
    <output data-log-time>{time(effective)}</output>
   </div>
   <svg viewBox="0 0 784 174" role="img" aria-label="График выбранного канала A и B">
    <Curves logs={logs} duration={duration} channel={channel}/>
    <line data-log-cursor x1={x(effective,duration)} x2={x(effective,duration)} y1="17" y2="147" className="archiveCursorLine" vectorEffect="non-scaling-stroke"/>
   </svg>
   <div className="archiveColumns">{captures.map(id=>{
    const run=logs[id].run,spec=run?.channels.find(c=>series(c)===channel), sample=at(run,effective)
    const v=spec&&sample?.vals[spec.key]
    return <div key={id} data-log-value={id}><b className={'archiveSeries'+id}>{id}</b> · {!run?'файл не выбран':!spec?'канал недоступен':!sample||typeof v!=='number'?'нет данных у курсора':format(v)+' '+spec.unit+' · окно '+sample.slot}</div>
   })}</div>
  </section>
  <h3>Фактические чтения F0FC</h3>
  <p>Подсчитаны окна с сохранённым последним чтением, не все обращения и не расчётная позиция по осям.</p>
  <div className="archiveColumns">{captures.map(id=>{
   const run=logs[id].run
   return <section key={id} className="archiveCard" aria-label={'Карта заезда '+id}>
    <h3>Заезд {id}</h3>
    {!run?.counts?<p>{run?'В экспорте нет адресов чтений. Нужен полный F0FC JSON пары VM.':'Файл не выбран.'}</p>:
     sides.map(side=>{
      const marker=archiveRead(run,effective,side)
      return <div key={side} className="archiveHeatSection">
       <Heat counts={run.counts![side]} side={side}/>
       <div className="archiveMapActions"><span>{marker?'CPU '+addr(marker.address)+' · '+marker.raw+' RAW · окно '+marker.slot:'Нет архивного чтения в этом окне.'}</span>
        <button type="button" disabled={!marker} onClick={()=>{if(marker){setPlay(false);onLocate({...marker,capture:id})}}}>К ячейке F0FC · {sideName[side]}</button></div>
      </div>
     })}
   </section>
  })}</div>
  <h3>Отчёт по сигналам</h3>
  <p>Наблюдения, а не подтверждённые ошибки. RPM: расхождение больше 80 об/мин и 5% не менее трёх последовательных окон; CD × 40 — оценка, не подтверждённый ответ диагностики.</p>
  <div className="archiveColumns">{captures.map(id=>logs[id].run&&<Findings key={id+':'+logs[id].run!.run} id={id} run={logs[id].run!}/>)}</div>
 </section>
}
