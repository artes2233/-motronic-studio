import React,{useEffect,useRef,useState} from 'react'
import {linked} from './runtime'
import {maps,download,restore,corrected,hex} from './project'

export type LinkView={
 frames:{observed_ms:number;sequence:number;raw:number[];quality:string}[];state:string;error:string;source:string;run:string|null;clockMs:number;profile_sha:string|null;
 patch_read_verified:boolean;model_profile:boolean;uncertain:boolean;rollback:boolean;differs:number|null;
 telemetry:{observed_ms:number;raw:number[];quality:string}|null
}
const off:LinkView={frames:[],state:'DISCONNECTED',error:'',source:'',run:null,clockMs:0,profile_sha:null,patch_read_verified:false,model_profile:false,uncertain:false,rollback:false,differs:null,telemetry:null}
export type KlineCommand={op:string;done?:(r:{ok:boolean;data?:any;error?:string})=>void}
/** Other screens (New session wizard, write/compare dialogs) send commands through this event;
 * this component stays the single owner of the K-line session, polling and telemetry. */
export function klineCommand(op:string){
 return new Promise<{ok:boolean;data?:any;error?:string}>(resolve=>window.dispatchEvent(new CustomEvent<KlineCommand>('studio:kline-command',{detail:{op,done:resolve}})))
}
export default function KlineConnect({id,bytes,apply,onStatus,onView}:{id:number;bytes:Uint8Array;apply:(id:number,data:number[])=>void;onStatus:(text:string)=>void;onView?:(v:LinkView)=>void}){
 const [open,show]=useState(false),[view,setView]=useState(off),[ports,setPorts]=useState<{name:string;hint:string}[]>([])
 const [source,setSource]=useState('ecu'),[port,setPort]=useState(''),[baud,setBaud]=useState('14400'),[mode,setMode]=useState('ro'),[echo,setEcho]=useState(true)
 const [busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('')
 const commandPending=useRef(false),pending=useRef(false),lastSample=useRef(''),dialog=useRef<HTMLDialogElement>(null),trigger=useRef<HTMLButtonElement>(null)
 const active=view.state==='ONLINE'||view.state==='READ_ONLY'
 const selected=maps[id-1]
 async function call(op:string){
  const response=await fetch('/api/kline/'+op,{method:'POST',headers:{'X-Studio':window.STUDIO_KEY},signal:AbortSignal.timeout(op.startsWith('connect/')?360000:30000)})
  const data=await response.json()
  if(!response.ok)throw Error(data.error||'Ошибка K-line')
  return data
 }
 function accept(v:LinkView){
  setView(v);onView?.(v)
  const tag=v.source==='VIRTUAL_MODEL'?'МОДЕЛЬ K-line':'K-line'
  onStatus(`${tag} · ${v.state} · RAM ≠ ROM: ${v.differs??'—'}${v.uncertain?' · ЗАПИСЬ НЕОПРЕДЕЛЕНА':''}`)
  for(const t of v.frames||[]) {
   const key=v.run+':'+t.sequence
   if(!v.run||key===lastSample.current)continue
   lastSample.current=key
   // AA55 checksum and RAW layout are known, physical scales/flags are not yet qualified.
   // Never pass raw integers as physical readings to AutoTune.
   window.dispatchEvent(new CustomEvent('studio:telemetry',{detail:{runId:v.run,timeMs:t.observed_ms,clockMs:v.clockMs,source:v.source==='VIRTUAL_MODEL'?'VIRTUAL_MODEL':'ZEROCAL_AA55',
    rpm:null,load:null,throttle:null,coolant:null,running:null,fuelCut:null,misfire:null,closedLoop:null,narrowbandVolts:null,
    o2Integrator:t.raw[16]+256*t.raw[17],raw:t.raw,quality:t.quality}}))
  }
 }
 async function act(op:string,action?:(data:any)=>void){
  if(commandPending.current)return
  commandPending.current=true;setBusy(true);setError('');setNotice('')
  // User commands wait for an in-flight state poll; never silently drop a click.
  while(pending.current)await new Promise(resolve=>setTimeout(resolve,10))
  pending.current=true
  try{const data=await call(op);if(action)action(data);else accept(data)}
  catch(e){setError(String(e).replace('Error: ',''));try{accept(await call('state'))}catch{accept({...off,state:'NO_RESPONSE'})}}
  finally{pending.current=false;commandPending.current=false;setBusy(false)}
 }
 useEffect(()=>{
  const on=(e:Event)=>{
   const {op,done}=(e as CustomEvent<KlineCommand>).detail||{op:''}
   void (async()=>{
    if(!linked){done?.({ok:false,error:'K-line доступна только в приложении MotronicStudio2.exe'});return}
    if(commandPending.current){done?.({ok:false,error:'K-line занята предыдущей операцией'});return}
    commandPending.current=true;setBusy(true);setError('')
    while(pending.current)await new Promise(resolve=>setTimeout(resolve,10))
    pending.current=true
    try{const data=await call(op);if(data&&typeof data==='object'&&'state' in data&&'frames' in data)accept(data);done?.({ok:true,data})}
    catch(err){const msg=String(err).replace('Error: ','');setError(msg);try{accept(await call('state'))}catch{accept({...off,state:'NO_RESPONSE'})};done?.({ok:false,error:msg})}
    finally{pending.current=false;commandPending.current=false;setBusy(false)}
   })()
  }
  window.addEventListener('studio:kline-command',on)
  return()=>window.removeEventListener('studio:kline-command',on)
 },[])
 useEffect(()=>{
  // Poll only while a session is active or the dialog is open: an idle Studio
  // must not generate K-line traffic (other screens assert /api/state-only polling).
  if(!linked||!(active||open))return
  const tick=async()=>{
   if(pending.current||commandPending.current)return
   pending.current=true
   try{accept(await call('state'))}catch{accept({...off,state:'NO_RESPONSE'})}
   finally{pending.current=false}
  }
  tick();const timer=setInterval(tick,250)
  return()=>clearInterval(timer)
 },[active,open])
 useEffect(()=>{
  const node=dialog.current;if(!node)return
  if(open&&!node.open){node.showModal();if(linked)act('ports',setPorts)}
  if(!open&&node.open){node.close();trigger.current?.focus()}
 },[open])
 const raw=view.telemetry?.raw
 const metrics=raw?[['RPM · RAW',raw[0]+256*raw[1],65535],['MAF · RAW',raw[2]+256*raw[3],65535],['Впрыск · RAW',raw[6]+256*raw[7],65535],['Нагрузка D2 · RAW',raw[9],255],['ОЖ D4 · RAW',raw[11],255]] as const:[]
 async function connect(){
  if(source==='ecu'&&!confirm('Открыть выбранный COM по вашему запросу? Будут отправлены A5 и команды чтения ROM/RAM. Подключение к физическому ЭБУ здесь не испытывалось. Выберите момент boot-window вручную.'))return
  await act(`connect/${source}/${source==='bench'?'none':port.toLowerCase()}/${baud}/${mode}/${echo?'echo':'noecho'}/user`)
 }
 return <><button ref={trigger} type="button" className="tool" onClick={()=>show(true)}>Подключение · {active?'●':'○'}</button>
 <dialog ref={dialog} className="dialog klineDialog" aria-labelledby="klineTitle" onCancel={()=>show(false)} onClose={()=>show(false)}>
  {/* Content only while open: closed dialog must not add duplicate texts (BLOCKED_NATIVE_PROFILE etc.) to the page. */}
  {open&&<>
  <div className="bar"><strong id="klineTitle">Подключение · Bosch 405 / Zero Cal</strong><span className="space"/><button type="button" onClick={()=>show(false)}>Свернуть</button></div>
  <div className="inside klineInside">
   <p>Только явное подключение. 8N1, без DTR/RTS и flow control. Автоподключения нет. Запись RAM разрешена в режиме онлайн после полного совпадения ROM с профилем. На физическом ЭБУ не испытано.</p>
   {!linked&&<p role="alert">Экран доступен в StudioHost на 127.0.0.1. Статический HTML не открывает COM.</p>}
   <div className="klineFields">
    <label>Источник<select aria-label="Источник" value={source} disabled={active||busy} onChange={e=>setSource(e.target.value)}><option value="ecu">ЭБУ по K-line</option><option value="bench">Виртуальный протокольный стенд</option></select></label>
    <label>Порт<select aria-label="COM порт" value={port} disabled={active||busy||source==='bench'} onChange={e=>setPort(e.target.value)}><option value="">Выберите COM</option>{ports.map(p=><option key={p.name} value={p.name}>{p.name} · {p.hint}</option>)}</select></label>
    <label>Скорость<select aria-label="Скорость" value={baud} disabled={active||busy} onChange={e=>setBaud(e.target.value)}><option>14400</option><option>2400</option></select></label>
    <label>Режим<select aria-label="Режим" value={mode} disabled={active||busy} onChange={e=>setMode(e.target.value)}><option value="ro">Только чтение</option><option value="online">Онлайн · whitelist 99 карт</option></select></label>
   </div>
   <label className="klineEcho"><input type="checkbox" checked={echo} disabled={active||busy} onChange={e=>setEcho(e.target.checked)}/> Адаптер возвращает K-line echo (точное удаление эха)</label>
   <div className="klineActions">
    <button type="button" disabled={!linked||busy||active||source==='ecu'&&!port} onClick={connect}>Подключиться</button>
    <button type="button" disabled={!linked||busy||!active} onClick={()=>act('disconnect')}>Отключиться</button>
    <button type="button" disabled={!linked||busy||active} onClick={()=>act('ports',setPorts)}>Обновить порты</button>
    <button type="button" disabled={!active||busy} onClick={()=>act('refresh')}>Перечитать RAM</button>
   </div>
   {busy&&<p role="status">Операция K-line: чтение полного ROM для SHA может занять время. Не отключайте адаптер.</p>}
   <div className="klineChecks" role="status">
    <strong>{view.source==='VIRTUAL_MODEL'?'МОДЕЛЬ · ':''}{view.state}</strong>
    <span>SHA профиля: {view.profile_sha||'не проверен'}</span>
    <span>Patch через чтение: {view.patch_read_verified?'полный ROM совпал с pinned Zero Cal':view.model_profile?'модель, не физическое чтение':'не подтверждён'}</span>
    <span>RAM ≠ ROM-image: {view.differs??'—'} байт · {view.telemetry?'AA55 свежий':'AA55 нет свежего кадра'}</span>
   </div>
   {view.uncertain&&<p role="alert">Возможна частичная запись. Соединение закрыто. Автоповтора и автоматического rollback нет. Повторное подключение — вручную, затем перечитать RAM.</p>}
   {(error||view.error)&&<p role="alert">{error||view.error}</p>}
   {notice&&<p role="status">{notice}</p>}
   <h3>Тело выбранной карты · {selected.tag} · {selected.rows*selected.cols} байт</h3>
   <p>Измените ячейки в существующем редакторе, затем запишите только выбранное тело. Оси и 51 поле недоступны для записи. Блоки до 16 байт; вся карта не атомарна.</p>
   <div className="klineActions">
    <button type="button" disabled={!active||busy} onClick={()=>act('map/'+id,data=>{apply(id,data.data);setNotice('Тело карты считано в редактор')} )}>Читать карту в редактор</button>
    <button type="button" disabled={view.state!=='ONLINE'||busy} onClick={()=>{if(confirm(`Записать тело ${selected.tag} (${selected.rows*selected.cols} байт) из редактора? После каждого блока — read-back и сравнение.`))act(`write/${id}/`+Array.from(bytes.slice(selected.dataAddr,selected.dataAddr+selected.rows*selected.cols),b=>hex(b,2).toLowerCase()).join(''))}}>Записать → прочитать → сравнить</button>
    <button type="button" disabled={!active||!view.rollback||busy} onClick={()=>{if(confirm('Вернуть предыдущее тело последней записанной карты и проверить чтением?'))act('rollback')}}>Rollback последней карты</button>
   </div>
   <h3>Проект · diff RAM относительно stock 7951</h3>
   <p>Перед экспортом RAM перечитывается. JSON совместим с существующим импортом проекта; BIN — stock 7951 + whitelist diff + CAL checksum, не образ для прошивки и не Zero Cal patch.</p>
   <div className="klineActions">
    <button type="button" disabled={!active||busy} onClick={()=>act('project',data=>download('7951_RAM.studio.json',JSON.stringify(data,null,1)))}>Сохранить RAM diff</button>
    <button type="button" disabled={!active||busy} onClick={()=>act('project',data=>download('7951_RAM_offline.bin',corrected(restore(JSON.stringify(data)))))}>Экспорт BIN</button>
    <button type="button" disabled={!active||busy} onClick={()=>act('log',data=>download('AA55_raw.json',JSON.stringify({source:view.source,run:view.run,clock:'host monotonic ms',units:'RAW',frames:data},null,1)))}>Журнал AA55 · RAW</button>
   </div>
   <h3>AA55 · сырые каналы, не физические шкалы</h3>
   <p>Контроль SUM8. Неизвестные единицы и флаги не подставляются в VM и AutoTune. Данные скрываются после 850 мс без нового кадра.</p>
   <div className="klineMeters">{metrics.length?metrics.map(([name,value,max])=><div className="pair" key={name}><span>{name}</span><b>{value}</b><meter min={0} max={max} value={value}/></div>):<p>Нет свежих AA55 данных</p>}</div>
  </div>
 </>}
 </dialog></>
}
