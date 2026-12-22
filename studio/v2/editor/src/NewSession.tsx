import React,{useEffect,useRef,useState} from 'react'
import {klineCommand,type LinkView} from './KlineConnect'
import {hex,maps} from './project'
import {summarize,type ChangedCell} from './editGuards'

type Source='ecu'|'kw71'|'bench'
type Mode='ro'|'online'|'send'
const steps=[['Источник','Откуда данные'],['Порт и скорость','Адаптер K-line'],['Проверка прошивки','Прошивка и патч'],['Режим работы','Чтение или онлайн-правка']] as const

export default function NewSession({open,close,linked,link,changed,bytes,startBench,benchRunning}:{open:boolean;close:()=>void;linked:boolean;link:LinkView|null;changed:ChangedCell[];bytes:Uint8Array;startBench:()=>void;benchRunning:boolean}){
 const dialog=useRef<HTMLDialogElement>(null)
 const [source,setSource]=useState<Source>('ecu'),[mode,setMode]=useState<Mode>('ro')
 const [ports,setPorts]=useState<{name:string;hint:string}[]>([]),[port,setPort]=useState(''),[baud,setBaud]=useState('14400'),[echo,setEcho]=useState(true)
 const [idle,setIdle]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[done,setDone]=useState('')
 const [confirmSend,setConfirmSend]=useState(false)
 useEffect(()=>{const d=dialog.current;if(!d)return;if(open&&!d.open){d.showModal();setError('');setDone('')}if(!open&&d.open)d.close()},[open])
 useEffect(()=>{if(open&&linked&&source!=='bench')void refreshPorts()},[open,source])
 async function refreshPorts(){
  try{const r=await fetch('/api/kline/ports',{method:'POST',headers:{'X-Studio':window.STUDIO_KEY}});const d=await r.json();if(Array.isArray(d))setPorts(d)}catch{}
 }
 const active=link?.state==='ONLINE'||link?.state==='READ_ONLY'
 const step=!active?(source==='bench'?0:port?2:1):3
 const summary=summarize(changed)
 async function connect(){
  setError('');setDone('')
  if(source==='bench'){startBench();setDone(benchRunning?'Виртуальный стенд уже работает.':'Виртуальный стенд запускается.');return}
  if(!linked){setError('Подключение к ЭБУ доступно только в приложении MotronicStudio2.exe.');return}
  if(!/^COM[1-9][0-9]{0,3}$/.test(port)){setError('Выберите COM-порт адаптера.');return}
  if(source==='kw71'){
   if(!idle){setError('Подтвердите: мотор на холостом ходу или остановлен.');return}
   window.dispatchEvent(new CustomEvent('studio:kw71-connect',{detail:{port,baud:'0',echo,idle:true}}))
   setDone('Стоковый KW71: подключение только для чтения запущено. Состояние — в окне «Стоковая прошивка · KW71» (ECU Explorer).');return
  }
  if(!confirm('Открыть '+port+' по вашему запросу? Будут отправлены команды чтения ПЗУ/ОЗУ. Подключение к физическому ЭБУ в Studio ещё не испытывалось.'))return
  setBusy(true)
  const r=await klineCommand(`connect/ecu/${port.toLowerCase()}/${baud}/${mode==='ro'?'ro':'online'}/${echo?'echo':'noecho'}/user`)
  setBusy(false)
  if(!r.ok){setError(r.error||'Не удалось подключиться');return}
  setDone(mode==='send'?'Подключено онлайн. Проверьте список карт и подтвердите отправку проекта.':'Подключено.')
  if(mode==='send')setConfirmSend(true)
 }
 async function sendProject(){
  setBusy(true);setError('')
  for(const s of summary){
   const m=maps[s.map-1]
   const body=Array.from(bytes.slice(m.dataAddr,m.dataAddr+m.rows*m.cols),b=>hex(b,2).toLowerCase()).join('')
   const r=await klineCommand(`write/${s.map}/${body}`)
   if(!r.ok){setBusy(false);setError('Остановлено на карте '+m.tag+': '+(r.error||'ошибка'));return}
  }
  setBusy(false);setConfirmSend(false);setDone('Проект отправлен в ОЗУ: '+summary.length+' карт, каждая проверена чтением.')
 }
 const rows:[string,string,string,'ok'|'wn'|'na'][]=[
  ['Прошивка',link?.profile_sha?'7951 · M50B25 · Zero Cal':'ещё не прочитана',link?.profile_sha?'совпадает с проектом':'—',link?.profile_sha?'ok':'na'],
  ['Патч карт в ОЗУ',link?.patch_read_verified?'найден · 99 карт доступны онлайн':link?.model_profile?'модель протокола':'не проверен',link?.patch_read_verified?'онлайн-правка возможна':link?.model_profile?'не физическое чтение':'—',link?.patch_read_verified?'ok':link?.model_profile?'wn':'na'],
  ['ОЗУ и проект',active?(link?.differs?link.differs+' байт ОЗУ ≠ ПЗУ':'ОЗУ = ПЗУ')+' · в проекте '+changed.length+' ячеек':'ещё не прочитано',active&&changed.length?'выберите режим ниже':'—',active?(changed.length?'wn':'ok'):'na'],
  ['Двигатель',link?.telemetry?'есть кадры телеметрии (сырые значения)':'нет кадров телеметрии','чтение',link?.telemetry?'ok':'na']
 ]
 return <dialog ref={dialog} className="rdWizard" aria-label="Новый сеанс" onCancel={e=>{e.preventDefault();close()}}>
  <div className="steps"><h2>Новый сеанс</h2>
   {steps.map(([t,s],i)=><div key={t} className={'step'+(i<step?' done':i===step?' cur':'')}><span className="n">{i<step?'✓':i+1}</span><div>{t}<small>{i===0?(source==='ecu'?'ЭБУ по K-line':source==='kw71'?'Стоковая прошивка':'Виртуальный стенд'):i===1?(port?port+' · '+baud+' бод':s):i===2?(link?.patch_read_verified?'Zero Cal найден':s):s}</small></div></div>)}
  </div>
  <div className="wbody">
   <section className="wsec"><h3>Источник данных</h3><div className="cards cards3" role="radiogroup" aria-label="Источник данных">
    {([['ecu','ЭБУ автомобиля · K-line','Реальный DME 3.1 с прошивкой Zero Cal: карты в ОЗУ, правка на работающем двигателе.'],
       ['kw71','Стоковая прошивка · только чтение','Штатный протокол KW71: приборы и журнал. Карты не меняются.'],
       ['bench','Виртуальный стенд','Виртуальный ЭБУ и модель M50B25. Безопасная проверка правок без автомобиля.']] as const).map(([id,t,p])=>
     <button type="button" role="radio" aria-checked={source===id} key={id} className={'card'+(source===id?' on':'')} disabled={busy||active} onClick={()=>setSource(id)}>
      <b>{t}</b><p>{p}</p>{source===id&&<span className="tag">выбрано</span>}</button>)}
   </div></section>
   {source!=='bench'&&<section className="wsec"><h3>Подключение</h3><div className="row3">
    <label><span className="lab">Адаптер</span><select aria-label="COM-порт" value={port} disabled={busy||active} onChange={e=>setPort(e.target.value)}>
     <option value="">Выберите COM</option>{ports.map(p=><option key={p.name} value={p.name}>{p.name} · {p.hint}</option>)}{port&&!ports.some(p=>p.name===port)&&<option value={port}>{port}</option>}</select></label>
    <label><span className="lab">Скорость</span><select aria-label="Скорость, бод" value={baud} disabled={busy||active||source==='kw71'} onChange={e=>setBaud(e.target.value)}>{source==='kw71'?<option value="14400">автопоиск</option>:<><option value="14400">14 400 бод</option><option value="2400">2 400 бод</option></>}</select></label>
    <label><span className="lab">Эхо адаптера</span><span className="field"><input type="checkbox" aria-label="Адаптер возвращает эхо" checked={echo} disabled={busy||active} onChange={e=>setEcho(e.target.checked)}/> {echo?'есть':'нет'} <button type="button" className="rdLink" disabled={!linked||busy} onClick={()=>void refreshPorts()}>обновить порты</button></span></label>
   </div>
   {!linked&&<p className="rdWarn" role="note">Открыт файл без приложения: COM-порты недоступны. Запустите MotronicStudio2.exe.</p>}
   {source==='kw71'&&<label className="rdCheck"><input type="checkbox" checked={idle} onChange={e=>setIdle(e.target.checked)}/> Подтверждаю: мотор на холостом ходу или остановлен (не выше 2000 об/мин)</label>}
   </section>}
   {source==='ecu'&&<section className="wsec"><h3>Что в ЭБУ</h3><div className="checks" role="table" aria-label="Проверка ЭБУ">
    {rows.map(([n,r,s,tone])=><div className="ck" role="row" key={n}><span className={tone==='ok'?'ok':tone==='wn'?'wn':'muted'} aria-hidden="true">{tone==='ok'?'✓':tone==='wn'?'!':'·'}</span><span role="cell">{n}</span><span role="cell" className="r">{r}</span><span role="cell" className={'s '+(tone==='ok'?'ok':tone==='wn'?'wn':'muted')}>{s}</span></div>)}
   </div></section>}
   {source==='ecu'&&<section className="wsec"><h3>Режим работы</h3><div className="cards cards3" role="radiogroup" aria-label="Режим работы">
    {([['ro','Только чтение','Приборы и журнал. Карты в ЭБУ не меняются.'],['online','Онлайн-правка','Взять карты из ЭБУ в проект, правки сразу в ОЗУ.'],['send','Отправить проект','Загрузить карты проекта в ОЗУ ЭБУ, затем онлайн.']] as const).map(([id,t,p])=>
     <button type="button" role="radio" aria-checked={mode===id} key={id} className={'card'+(mode===id?' on':'')} disabled={busy||active} onClick={()=>setMode(id)}><b>{t}</b><p>{p}</p>{mode===id&&<span className="tag">выбрано</span>}</button>)}
   </div></section>}
   {confirmSend&&<section className="wsec rdConfirm" aria-label="Подтверждение отправки"><h3>Отправить в ОЗУ: {summary.length} карт · {changed.length} ячеек</h3>
    <ul>{summary.map(s=><li key={s.map}>{maps[s.map-1].tag} · {s.count} ячеек · наибольший шаг {s.maxStep}</li>)}</ul>
    <button className="rdBtn pri" disabled={busy||!summary.length||link?.state!=='ONLINE'} onClick={()=>void sendProject()}>Отправить {summary.length} карт</button> <button className="rdBtn" onClick={()=>setConfirmSend(false)}>Отмена</button></section>}
   {error&&<p className="rdErr" role="alert">{error}</p>}
   {done&&<p className="rdOk" role="status">{done}</p>}
  </div>
  <div className="wfoot"><span className="hint">ПЗУ не меняется, пока вы не нажмёте «Записать в ПЗУ».</span>
   <button type="button" className="rdBtn ghost" onClick={close}>{active||done?'Закрыть':'Назад'}</button>
   <button type="button" className="rdBtn pri" disabled={busy||active&&source==='ecu'} onClick={()=>void connect()}>{busy?'Подключение…':source==='bench'?'Запустить стенд':'Подключить'}</button></div>
 </dialog>
}
