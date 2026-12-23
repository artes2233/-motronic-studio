import React,{useEffect,useRef,useState} from 'react'
import {linked} from './runtime'
import {download} from './project'
type Sample={source:'STOCK_KW71';provenance:'DME31.prg';quality:string;key:string;unit:string;sequence:number;raw:number;payloadHex:string;timeMs:number;value:number}
type View={state:string;error:string;runId:string;clockMs:number;identity:string|null;baud:number;hardware:string;samples:Sample[];faults:string[];faultsComplete:boolean|null;requests:number}
const names:Record<string,string>={rpm:'Обороты',loadMs:'Сигнал нагрузки (не впрыск)',ignition:'Зажигание',mafVolts:'ДМРВ',tpsVolts:'ДПДЗ',batteryVolts:'Питание',narrowbandVolts:'Узкополосная лямбда',intake:'Воздух',coolant:'ОЖ'}
export default function Kw71Connect(){
 const [open,setOpen]=useState(false),[view,setView]=useState<View|null>(null),[port,setPort]=useState('COM3'),[baud,setBaud]=useState('0'),[profile,setProfile]=useState('kkl'),[echo,setEcho]=useState(true),[idle,setIdle]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('')
 const dialog=useRef<HTMLDialogElement>(null),trigger=useRef<HTMLButtonElement>(null),pending=useRef(false),seen=useRef(new Set<string>())
 const active=view?.state==='READ_ONLY'
 async function call(op:string){
  const r=await fetch('/api/kw71/'+op,{method:'POST',headers:{'X-Studio':window.STUDIO_KEY},signal:AbortSignal.timeout(30000)})
  const v=await r.json();if(!r.ok)throw Error(v.error||'Ошибка KW71');return v
 }
 function accept(v:View){
  setView(v)
  for(const s of v.samples){
   const tag=v.runId+':'+s.sequence;if(seen.current.has(tag))continue;seen.current.add(tag)
   if(v.state!=='READ_ONLY'||v.clockMs-s.timeMs>1000)continue
   // Sparse observations: never carry fields from earlier blocks or convert ms load
   // to a percentage / TPS volts to throttle %. DME31 display provenance is explicit.
   window.dispatchEvent(new CustomEvent('studio:telemetry',{detail:{runId:v.runId,timeMs:s.timeMs,clockMs:v.clockMs,source:'STOCK_KW71',
    rpm:s.key==='rpm'?s.value:null,load:null,throttle:null,coolant:s.key==='coolant'?s.value:null,
    running:null,fuelCut:null,misfire:null,closedLoop:null,narrowbandVolts:s.key==='narrowbandVolts'?s.value:null,o2Integrator:null,
    raw:Array.from(s.payloadHex.match(/../g)??[],v=>parseInt(v,16)),quality:s.quality,provenance:s.provenance,key:s.key,value:s.value,unit:s.unit,hardware:v.hardware}}))
  }
 }
 async function act(op:string){if(pending.current)return;pending.current=true;setBusy(true);setError('');try{accept(await call(op))}catch(e){setError(String(e));setView(v=>v?{...v,state:'DISCONNECTED'}:v)}finally{pending.current=false;setBusy(false)}}
 useEffect(()=>{if(!active||!view)return;const id=setInterval(()=>void act('state/'+view.runId),300);return()=>clearInterval(id)},[active,view?.runId])
 useEffect(()=>{
  // New session wizard: explicit user connect with the same idle consent; this component owns the session.
  const on=(e:Event)=>{const d=(e as CustomEvent).detail||{};if(d.idle!==true||!/^COM[1-9][0-9]{0,3}$/.test(d.port||''))return;setPort(d.port);setIdle(true);seen.current.clear();void act(`connect/${d.port.toLowerCase()}/${d.baud||'0'}/${d.echo===false?'noecho':'echo'}/idle`)}
  window.addEventListener('studio:kw71-connect',on);return()=>window.removeEventListener('studio:kw71-connect',on)
 },[])
 useEffect(()=>{if(open){dialog.current?.showModal();return()=>{dialog.current?.close();trigger.current?.focus()}}},[open])
 const latest=view?Object.fromEntries(view.samples.map(s=>[s.key,s])):{}
 return <><button type="button" ref={trigger} onClick={()=>setOpen(true)}>Стоковая прошивка · KW71</button>
 <dialog className="kw71Dialog" ref={dialog} aria-label="Подключение STOCK KW71" onCancel={e=>{e.preventDefault();setOpen(false)}}>
  <h2>Подключение</h2><button type="button" onClick={()=>setOpen(false)}>Закрыть</button>
  <label>Источник <select aria-label="Источник KW71" value="stock" onChange={()=>{}}><option value="stock">Стоковая прошивка (KW71, только чтение)</option></select></label>
  <p><strong>UNVERIFIED_ON_HARDWARE</strong> · Bosch 405 / M3.1 / 7951. Ручной тест на машине — только с владельцем. Запись, очистка ошибок и исполнительные тесты отсутствуют.</p>
  <label>Адаптер <select value={profile} disabled={active||busy} onChange={e=>setProfile(e.target.value)}><option value="kkl">K-only KKL · FT232 / CH340</option><option value="ads">L-line ADS · отдельный wake</option></select></label>
  {profile==='ads'&&<p role="status">Нужен подтверждённый адаптер с отдельной L-линией и захватом 0x55. Распиновка RTS/DTR не предполагается; этот физический профиль пока недоступен.</p>}
  <label>COM <input aria-label="Порт KW71" value={port} disabled={active||busy} onChange={e=>setPort(e.target.value.toUpperCase())} pattern="COM[1-9][0-9]{0,3}"/></label>
  <label>Скорость <select value={baud} disabled={active||busy} onChange={e=>setBaud(e.target.value)}><option value="0">Поиск: 10000 → 9600 → 4800 → 1200</option>{[10000,9600,4800,1200].map(n=><option key={n} value={n}>{n}</option>)}</select></label>
  <p>Каждая попытка: новый 5-baud wake 0x10 по K, проверка 55 00 81 и F6. USB-таймстампы байтов не считаются замером битовой скорости. 10000 — архивный профиль; остальные — кандидаты, не доказанные скорости 7951.</p>
  <label><input type="checkbox" checked={echo} disabled={active||busy} onChange={e=>setEcho(e.target.checked)}/> Адаптер возвращает эхо TX</label>
  <label><input type="checkbox" checked={idle} disabled={active||busy} onChange={e=>setIdle(e.target.checked)}/> Подтверждаю сейчас: мотор на холостом ходу или остановлен (не выше 2000 об/мин); разрешаю этот init</label>
  <p><button type="button" disabled={!linked||busy||active||!idle||profile!=='kkl'||!/^COM[1-9][0-9]{0,3}$/.test(port)} onClick={()=>{seen.current.clear();void act(`connect/${port.toLowerCase()}/${baud}/${echo?'echo':'noecho'}/idle`)}}>Подключить KW71 · только чтение</button>{' '}
  <button type="button" disabled={!active||busy} onClick={()=>void act('end/'+view?.runId)}>Отключить KW71</button>{' '}
  <button type="button" disabled={!active||busy} onClick={()=>void act('faults/'+view?.runId)}>Прочитать память ошибок · RAW</button>{' '}
  <button type="button" disabled={!view?.samples.length||busy} onClick={()=>void call('log/'+view?.runId).then(v=>download('STOCK_KW71.json',JSON.stringify(v,null,1))).catch(e=>setError(String(e)))}>Сохранить журнал KW71</button></p>
  <p role="status">{busy?'Обмен KW71…':view?.state??'DISCONNECTED'} · {view?.identity??'ID неизвестен'} · {view?.baud??'—'} бод · {view?.requests??0}/127 запросов</p>
  <p>Опрос сохраняет сеанс; после 127 запросов требуется ручное переподключение. Нет опроса интерфейса 5 с — порт закрывается. Для анализа откройте сохранённый STOCK_KW71.json в «Логи». Это не Zero Cal AA55.</p>
  {(error||view?.error)&&<p role="alert">{error||view?.error}</p>}
  <h3>DME31.prg · отображаемые величины (не калиброванный замер)</h3>
  <dl>{Object.entries(names).map(([key,name])=>{const s=latest[key],fresh=active&&s&&view.clockMs-s.timeMs<=1000;return <React.Fragment key={key}><dt>{name}</dt><dd>{fresh?`${s.value.toLocaleString('ru',{maximumFractionDigits:4})} ${s.unit} · RAW ${s.raw}`:'—'}</dd></React.Fragment>})}</dl>
  <p>Неизвестные flags, процент нагрузки/дросселя и состояние двигателя — null. TPS показан в вольтах; нагрузка D2 — мс, не время впрыска. Напряжение УДК — не AFR и не широкополосная lambda. ADC rails 0/1023 не доказывают физическую исправность.</p>
  {!!view?.faults.length&&<p>Пять сырых байтов на запись, не декодированные DTC: {view.faults.join(' · ')}{view.faultsComplete?'':' · список неполный'}</p>}
 </dialog></>
}
