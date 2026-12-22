import {mapName,mapCategory,categoryNames,categoryOrder,cellCount} from './mapPresentation'
import React,{useEffect,useMemo,useRef,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {createPortal} from 'react-dom'
import {maps,stock,groups,hex,download,corrected,isProject,bytesOf,check} from './project'
import {TableOps,cellKey,parseCellKey} from './mac'
import {newBook,workspace,unpack,importXdf,linearXdf} from './lab'
import {guardEdit,changedCells,readGuards,toggleLock,gridHotkey,applyPatch} from './editGuards'
import {axisView,cellView,shown,convert,choices,label as scaleLabels,type ViewMode} from './mapUnits'
import {linked,useMonitor,type Frame} from './runtime'
import {warmPlant,type Reading} from './plant'
import {gaugeValues,type GaugeValue} from './Gauges'
import {useEcuTelemetry} from './liveTelemetry'
import {useAutoTuneStore} from './autotuneStore'
import KlineConnect,{klineCommand,type LinkView} from './KlineConnect'
import Kw71Connect from './Kw71Connect'
import {currentMapReads} from './currentMapEvidence'
import {startOperation} from './b25Prestart'
import {Xdf,Versions,Finder,Hex,Dyno,blank} from './Panels'
import EcuExplorer from './EcuExplorer'
import FuelLab from './FuelLab'
import MapImpactLab from './MapImpactLab'
import CalibrationReview from './CalibrationReview'
import MixtureCorrections from './MixtureCorrections'
import Engine from './Engine'
import Dme31 from './Dme31'
import Timeline from './Timeline'
import MafPanel from './MafPanel'

// The new screen deliberately loads none of the former application's styles.
// Old specialist views live in their own document, sharing this project/controller.
function ExpertFrame({children}:{children:React.ReactNode}){
 const [doc,setDoc]=useState<Document|null>(null)
 return <iframe title="Экспертный инструмент" className="v2-expert-frame" onLoad={e=>{
  const d=e.currentTarget.contentDocument!;d.head.innerHTML='<style>'+(window.MO as any).expertCss+'</style>'
  d.body.className='night';setDoc(d)
 }} srcDoc="<!doctype html><html lang='ru'><head><meta charset='utf-8'></head><body><div id='expert-root'></div></body></html>">
  {doc&&createPortal(children,doc.getElementById('expert-root')!)}
 </iframe>
}
function Modal({title,close,children,wide=false}:{title:string;close:()=>void;children:React.ReactNode;wide?:boolean}){
 const ref=useRef<HTMLDialogElement>(null)
 useEffect(()=>{ref.current?.showModal()},[])
 return <dialog ref={ref} className={'v2-modal'+(wide?' wide':'')} aria-label={title} onCancel={e=>{e.preventDefault();close()}}>
  <header><h2>{title}</h2><button onClick={close} aria-label="Закрыть">×</button></header>{children}
 </dialog>
}
const format=(n:number,d=0)=>n.toLocaleString('ru-RU',{maximumFractionDigits:d,minimumFractionDigits:d})
function Surface({grid,selected}:{grid:number[][];selected:number}){
 const [angle,rotate]=useState(-.65),drag=useRef<number|null>(null)
 const flat=grid.flat(),lo=Math.min(...flat),span=Math.max(1,Math.max(...flat)-lo),R=grid.length,C=grid[0].length
 const p=(r:number,c:number)=>{const x=(c/Math.max(1,C-1)-.5)*200,y=(r/Math.max(1,R-1)-.5)*160,z=(grid[r][c]-lo)/span*55;return [180+x*Math.cos(angle)-y*Math.sin(angle),140+(x*Math.sin(angle)+y*Math.cos(angle))*.58-z]}
 const polys=[]
 for(let r=0;r<R-1;r++)for(let c=0;c<C-1;c++){const v=(grid[r][c]-lo)/span;polys.push(<polygon key={r+':'+c} points={[[r,c],[r,c+1],[r+1,c+1],[r+1,c]].map(([r,c])=>p(r,c).join(',')).join(' ')} fill={`hsl(${200-v*180} 48% ${22+v*12}%)`} stroke="var(--v2-bg)" strokeWidth=".6"/>)}
 const [cx,cy]=p(Math.floor(selected/C),selected%C)
 return <svg className="v2-surface" viewBox="0 0 360 225" aria-label="Поверхность текущей карты" onPointerDown={e=>{drag.current=e.clientX;e.currentTarget.setPointerCapture(e.pointerId)}} onPointerMove={e=>{if(drag.current!==null){rotate(a=>a+(e.clientX-drag.current!)/140);drag.current=e.clientX}}} onPointerUp={()=>{drag.current=null}} onPointerCancel={()=>{drag.current=null}}>
  {polys}<circle cx={cx} cy={cy} r="4.5" fill="var(--v2-accent)" stroke="var(--v2-bg)" strokeWidth="2"/>
 </svg>
}
function Slice({values,base,selected,labels}:{values:number[];base:number[];selected:number;labels:number[]}){
 const lo=Math.min(...values,...base)-1,hi=Math.max(...values,...base)+1
 const pt=(v:number,i:number)=>[30+i/Math.max(1,values.length-1)*310,155-(v-lo)/(hi-lo)*135]
 return <svg className="v2-slice" viewBox="0 0 360 185" aria-label="Срез выбранной строки">
  {[0,1,2,3].map(i=><g key={i}><line x1="30" x2="340" y1={20+i*45} y2={20+i*45} stroke="var(--v2-line)"/><text x="22" y={24+i*45} textAnchor="end">{format(hi-(hi-lo)*i/3,1)}</text></g>)}
  <polyline points={base.map((v,i)=>pt(v,i).join(',')).join(' ')} fill="none" stroke="var(--v2-muted)" strokeDasharray="3 4"/>
  <polyline points={values.map((v,i)=>pt(v,i).join(',')).join(' ')} fill="none" stroke="var(--v2-text)" strokeWidth="1.6"/>
  {values.map((v,i)=><circle key={i} cx={pt(v,i)[0]} cy={pt(v,i)[1]} r={i===selected?4:2} fill={i===selected?'var(--v2-accent)':'var(--v2-subtle)'}/>)}
  {labels.map((v,i)=>i%Math.max(1,Math.ceil(labels.length/6))===0&&<text key={i} x={pt(0,i)[0]} y="177" textAnchor="middle">{format(v,1)}</text>)}
 </svg>
}
function StudioV2(){
 const [light,setLight]=useState(()=>localStorage.getItem('mo4.theme')==='classic')
 const [bytes,setBytes]=useState<Uint8Array>(stock),[saved,setSaved]=useState<Uint8Array>(stock),[book,setBook]=useState(newBook)
 const [id,setId]=useState(27),[query,setQuery]=useState(''),[filter,setFilter]=useState('all'),[tab,setTab]=useState('table')
 const [start,setStart]=useState(0),[end,setEnd]=useState(0),[op,setOp]=useState('='),[input,setInput]=useState('128')
 const [back,setBack]=useState<Uint8Array[]>([]),[forward,setForward]=useState<Uint8Array[]>([])
 const [guards,setGuards]=useState(()=>readGuards(localStorage.getItem('mo5.guards')))
 const [viewMode,setViewMode]=useState<ViewMode>('verified'),[cmp,setCmp]=useState<Uint8Array>(stock),[compare,setCompare]=useState('Сток')
 const [notice,setNotice]=useState(''),[tool,setTool]=useState(''),[menu,setMenu]=useState(false),[more,setMore]=useState(false)
 const [sourceMenu,setSourceMenu]=useState(false),[bench,setBench]=useState(false),[drawer,setDrawer]=useState(false),[localRunning,runLocal]=useState(false)
 const [pedal,setPedal]=useState(0),[load,setLoad]=useState(11),[localFrame,setLocalFrame]=useState<Reading|null>(null)
 const [link,setLink]=useState<LinkView|null>(null),[romAck,setRomAck]=useState(false),[dash,setDash]=useState(false)
 const [log,setLog]=useState(blank),[diagPhase,setDiagPhase]=useState<'OFF'|'WAIT'|'OPEN'>('OFF')
 const file=useRef<HTMLInputElement>(null),purpose=useRef('project'),gridRef=useRef<HTMLDivElement>(null),drag=useRef(false),plant=useRef(warmPlant())
 const vm=useMonitor(),telemetry=useEcuTelemetry(),at=useAutoTuneStore(),m=maps[id-1],offset=m.dataAddr,n=m.cols,R=m.rows
 const activeLink=link?.state==='ONLINE'||link?.state==='READ_ONLY',running=linked?vm.running:localRunning
 const frame=bench?(linked?vm.view.frame:localFrame):null
 const gauges=gaugeValues(frame as Frame|null,null,telemetry,at.wideband)
 if(!telemetry.load)gauges.load={...gauges.load,value:null,note:'Физическая нагрузка не получена; тормоз стенда — отдельная величина'}
 const changed=useMemo(()=>changedCells(stock,bytes,maps),[bytes])
 const row=Math.floor(end/n),col=end%n,r0=Math.min(Math.floor(start/n),row),r1=Math.max(Math.floor(start/n),row),c0=Math.min(start%n,col),c1=Math.max(start%n,col)
 const selected=(r:number,c:number)=>r>=r0&&r<=r1&&c>=c0&&c<=c1
 const cells=new Set<string>();for(let r=r0;r<=r1;r++)for(let c=c0;c<=c1;c++)cells.add(cellKey({r,c}))
 const baseScale=cellView(m.tag,viewMode==='verified'&&m.tag==='F0FC'?'xdf-ratio':viewMode,book.defs[id],book.xdf?.[id],Array.from(bytes.slice(offset,offset+R*n)))
 const scale=baseScale&&viewMode==='verified'&&m.tag==='F0FC'?{...baseScale,unit:'%',decimals:1,evaluate:(v:number)=>(baseScale.evaluate(v)-1)*100}:baseScale
 const xa=axisView(m.xAxis.varId,m.xAxis.raw,viewMode),ya=axisView(m.yAxis.varId,m.yAxis.raw,viewMode)
 const grid=Array.from({length:R},(_,r)=>Array.from({length:n},(_,c)=>bytes[offset+r*n+c]))
 const reads=bench&&linked&&bytes.every((v,i)=>v===stock[i])?currentMapReads(vm.view,maps,stock):[]
 const hit=reads.find(x=>x.map===id),live=hit?hit.address-32768-offset:-1
 const title=(i:number)=>mapName(maps[i-1],book.defs[i]?.title)
 const groupsList=categoryOrder
 const list=maps.filter(a=>(title(a.index)+' '+a.tag).toLowerCase().includes(query.toLowerCase())&&(filter!=='changed'||changed.some(c=>c.map===a.index))&&(filter!=='active'||reads.some(r=>r.map===a.index)))
 const show=(v:number)=>shown(v,scale).replace('.',','),unit=scale?.unit||'RAW'
 const axisShort=(a:typeof xa)=>a.label.startsWith('Код ')?'код оси':a.short
 const range=(a:number,b:number)=>a===b?format(a):format(a)+'–'+format(b)
 useEffect(()=>{document.querySelector('[data-map-id="'+id+'"]')?.scrollIntoView({block:'nearest'})},[id])
 useEffect(()=>{const on=(e:BeforeUnloadEvent)=>{if(bytes!==saved){e.preventDefault();e.returnValue=true}};window.addEventListener('beforeunload',on);return()=>window.removeEventListener('beforeunload',on)},[bytes,saved])
 useEffect(()=>{localStorage.setItem('mo4.theme',light?'classic':'dark')},[light])
 useEffect(()=>{localStorage.setItem('mo5.guards',JSON.stringify(guards))},[guards])
 useEffect(()=>{if(!notice)return;const t=setTimeout(()=>setNotice(''),5000);return()=>clearTimeout(t)},[notice])
 useEffect(()=>{if(!localRunning)return;const t=setInterval(()=>setLocalFrame(plant.current(pedal,load,20)),40);return()=>clearInterval(t)},[localRunning,pedal,load])
 useEffect(()=>{if(!localRunning)setLocalFrame(null)},[localRunning])
 useEffect(()=>{if(!bench||!linked||!vm.running||vm.busy||!vm.view.run)return;void vm.call('inputs/'+vm.view.run+'/'+[pedal,load,20,0].join('/'))},[pedal,load])
 const safe=(f:()=>void)=>{try{f()}catch(e){setNotice((e as Error).message)}}
 function pick(i:number){setId(i);setStart(0);setEnd(0);setInput(String(bytes[maps[i-1].dataAddr]));setMore(false)}
 function replace(next:Uint8Array){const reason=guardEdit(bytes,next,maps,guards);if(reason){setNotice(reason);return}if(bytes.every((v,i)=>v===next[i]))return;setBack(b=>[...b.slice(-98),bytes]);setForward([]);setBytes(next)}
 function edit(kind='apply'){
  safe(()=>{const val=({r,c}:{r:number;c:number})=>grid[r][c],xx=({c}:{c:number})=>m.xAxis.raw[c],yy=({r}:{r:number})=>m.yAxis.raw[r]
   let values:Map<string,number>
   if(kind==='smooth')values=TableOps.smooth(cells,val,xx,yy)
   else if(kind==='interp')values=TableOps.interpolate(cells,r0===r1?'horizontal':c0===c1?'vertical':'bilinear',val,xx,yy)
   else{const num=Number(input.replace(',','.'));check(Number.isFinite(num)&&input.trim(),'Введите число');values=new Map([...cells].map(k=>{const {r,c}=parseCellKey(k),v=grid[r][c];return [k,kind==='inc'?Math.min(255,v+1):kind==='dec'?Math.max(0,v-1):kind==='reset'?stock[offset+r*n+c]:op==='+'?v+num:op==='%'?v*(1+num/100):num]}))}
   const next=bytes.slice();for(const [k,v]of values){const {r,c}=parseCellKey(k);check(r<R&&c<n&&Number.isFinite(v)&&v>=0&&v<=255,'Правка выходит за RAW 0…255');next[offset+r*n+c]=Math.round(v)}replace(next)
  })
 }
 function undo(reverse=true){const from=reverse?back:forward;if(!from.length)return;(reverse?setBack:setForward)(from.slice(0,-1));(reverse?setForward:setBack)(s=>[...s,bytes]);setBytes(from.at(-1)!)}
 function choose(kind:string){purpose.current=kind;file.current!.accept=kind==='xdf'?'.xdf,.xml':kind==='compare'?'.bin':'.json,.bin';file.current!.value='';file.current!.click();setMenu(false)}
 async function read(f:File){try{check(f.size<3000000,'Слишком большой файл');if(purpose.current==='xdf'){const x=importXdf(await f.text(),book.defs,f.name);setBook({...book,defs:x.defs,xdf:x.xdf});setNotice('XDF импортирован: '+x.count+' карт');return}
  const info=f.name.endsWith('.json')?unpack(await f.text()):null,b=info?info.bytes:bytesOf(new Uint8Array(await f.arrayBuffer()))
  if(purpose.current==='compare'||!isProject(b)){setCmp(b);setCompare(f.name);setNotice('Образ открыт для сравнения');return}
  if(bytes!==saved&&!confirm('Заменить несохранённый проект?'))return;b[0x799c]=stock[0x799c];b[0x799d]=stock[0x799d];setBytes(b);setSaved(b);setBook(info?.book||newBook());setBack([]);setForward([]);pick(info?.view?.id||27)
 }catch(e){setNotice((e as Error).message)}}
 function power(){if(activeLink){setNotice('Сначала отключите сеанс ЭБУ через меню подключения.');return}setBench(true);if(linked){if(diagPhase!=='OFF'){setNotice('Сначала отключите диагностику.');return}if(vm.running)void vm.call('stop/'+vm.view.run);else{const s=startOperation('start');if(s)void vm.call(s.path)}}else{if(!localRunning)plant.current=warmPlant();runLocal(!localRunning)}}
 function key(e:React.KeyboardEvent){const hot=gridHotkey(e.key,{ctrl:e.ctrlKey,alt:e.altKey,meta:e.metaKey});if(hot){e.preventDefault();if(hot==='increase')edit('inc');if(hot==='decrease')edit('dec');if(hot==='interpolate')edit('interp');if(hot==='smooth')edit('smooth');return}const d:Record<string,number>={ArrowLeft:-1,ArrowRight:1,ArrowUp:-n,ArrowDown:n};if(d[e.key]){e.preventDefault();const i=Math.max(0,Math.min(R*n-1,end+d[e.key]));setEnd(i);if(!e.shiftKey)setStart(i)}}
 useEffect(()=>{const on=(e:KeyboardEvent)=>{if((e.ctrlKey||e.metaKey)&&!tool&&!/INPUT|SELECT|TEXTAREA/.test((e.target as HTMLElement).tagName)){if(e.key==='z'){e.preventDefault();undo(!e.shiftKey)}if(e.key==='y'){e.preventDefault();undo(false)}}};window.addEventListener('keydown',on);return()=>window.removeEventListener('keydown',on)})
 const tools=['Подключение к ЭБУ','ECU Explorer','Поля калибровки','ДМРВ','HEX','Поиск карт','Редактор XDF','Снимки проекта','Карта → мотор','Лаборатория карты','Калибровки A/B','AutoTune','Диагностика · эксперт','Стенд · эксперт','График каналов','Диностенд']
 return <main className={'v2-app'+(light?' light':'')} data-testid="studio-v2">
 <input ref={file} type="file" hidden onChange={e=>{if(e.target.files?.[0])void read(e.target.files[0])}}/>
 <div hidden><KlineConnect id={id} bytes={bytes} onStatus={()=>{}} onView={setLink} apply={(i,data)=>{const m=maps[i-1];check(data.length===m.rows*m.cols,'Неполная карта');setBytes(prev=>{const b=prev.slice();b.set(data,m.dataAddr);return b})}}/><Kw71Connect/></div>
 <header className="v2-top">
  <svg className="v2-mark" viewBox="0 0 24 24" aria-label="Motronic Studio"><path d="M2 17V7l4 7 4-7v10m3-3 2-5 3 6 4-8" fill="none" stroke="currentColor" strokeWidth="1.5"/></svg>
  <nav aria-label="Разделы"><button aria-current="page">Настройка</button></nav>
  <div className="v2-top-space"/>
  <div className="v2-source-wrap"><button className="v2-source" onClick={()=>setSourceMenu(!sourceMenu)}>▣　{bench?'Виртуальный стенд':activeLink?'ЭБУ · K-line':'Источник данных'}　⌄</button>
   {sourceMenu&&<div className="v2-popover v2-source-menu"><button onClick={()=>{setBench(true);setDrawer(true);setSourceMenu(false)}}>Виртуальный стенд</button><button onClick={()=>{setTool('Подключение к ЭБУ');setSourceMenu(false)}}>ЭБУ автомобиля · K-line / KW71</button><button onClick={()=>{if(running){setNotice('Сначала остановите стенд');return}setBench(false);setSourceMenu(false)}}>Офлайн-редактор</button></div>}</div>
  <span className="v2-connection"><i className={running||activeLink?'on':''}/>{activeLink?'На связи':running?'Модель · работает':bench?'Модель · остановлена':'Нет связи с ЭБУ'}</span>
  <span className={'v2-unsaved'+(changed.length?' dirty':'')} data-unsaved={changed.length}>{changed.length?'Не в образе: '+changed.length+' яч.':'Образ без изменений'}</span>
  <button className="v2-button" onClick={()=>{setRomAck(false);setTool('Образ для ПЗУ')}}>Образ для ПЗУ</button>
  <button className="v2-button" aria-expanded={menu} onClick={()=>setMenu(!menu)}>Меню　⌄</button>
 </header>
 {menu&&<div className="v2-popover v2-menu"><h3>Проект</h3><button onClick={()=>choose('project')}>Открыть проект / BIN…</button><button onClick={()=>{download('B25.studio.json',workspace(bytes,book,{id,open:[id],mode:'Вместе',end}));setSaved(bytes);setMenu(false)}}>Сохранить проект</button><button onClick={()=>{setRomAck(false);setTool('Образ для ПЗУ');setMenu(false)}}>Экспорт BIN…</button><button onClick={()=>choose('xdf')}>Импорт XDF…</button><button onClick={()=>download('B25_Studio.xdf',linearXdf(book.defs))}>Экспорт XDF</button><button onClick={()=>choose('compare')}>Сравнить с BIN…</button><hr/><button onClick={()=>setLight(!light)}>{light?'Тёмная':'Светлая'} тема</button><button onClick={()=>{setFilter('all');setQuery('');setTab('table');setMore(false);setMenu(false)}}>Сбросить раскладку</button><details><summary>Экспертные инструменты</summary>{tools.map(t=><button key={t} onClick={()=>{setTool(t);setMenu(false)}}>{t}</button>)}</details><button onClick={()=>{setTool('О программе и границы');setMenu(false)}}>О программе и границы</button></div>}
 <section className="v2-workspace">
  <aside className="v2-catalog"><label className="v2-search">⌕ <input placeholder="Поиск карты" aria-label="Поиск карты" value={query} onChange={e=>setQuery(e.target.value)}/></label>
   <div className="v2-filters">{[['all','Все'],['changed','Изменённые'],['active','Активные']].map(([k,t])=><button key={k} className={filter===k?'on':''} onClick={()=>setFilter(k)}>{t}</button>)}</div>
   <div className="v2-map-list">{groupsList.map(g=>{const a=list.filter(m=>mapCategory(m)===g);return !!a.length&&<section key={g}><h3>{categoryNames[g]||g}<span>{a.length}</span></h3>{a.map(a=><button key={a.index} data-map-id={a.index} className={id===a.index?'on':''} title={title(a.index)+' · '+a.title+' · '+a.tag+' · '+hex(a.dataAddr+32768)} onClick={()=>pick(a.index)}><span>{changed.some(c=>c.map===a.index)&&<i/>}{title(a.index)}</span><small>{a.rows}×{a.cols}</small></button>)}</section>})}</div>
   <footer>{maps.length} карт · 51 параметр</footer>
  </aside>
  <section className="v2-map">
   <div className="v2-map-heading"><div><h1>{title(id)}</h1><p>{categoryNames[mapCategory(m)]||m.category} · {R} × {n}　<span className="v2-scale-note">{scale?.proof==='XDF_HYPOTHESIS'?'● Шкала XDF: гипотеза':scale?'Шкала пользователя':'● RAW · шкала не доказана'}</span> {scale&&<button className="v2-raw-switch" onClick={()=>setViewMode('raw')}>RAW</button>}</p></div><div className="v2-tabs">{[['table','Таблица'],['diff','Разница со стоком'],['visits','Посещённые']].map(([k,t])=><button key={k} className={tab===k?'on':''} onClick={()=>setTab(k)}>{t}</button>)}</div></div>
   <div className="v2-edit-row"><select aria-label="Операция" value={op} onChange={e=>setOp(e.target.value)}><option>=</option><option>+</option><option>%</option></select><input aria-label="Значение RAW" value={input} onChange={e=>setInput(e.target.value)} onKeyDown={e=>{if(e.key==='Enter')edit()}}/><button className="v2-button primary" onClick={()=>edit()}>Применить</button><span className="v2-divider"/><button className="v2-button" disabled={r1-r0<2&&c1-c0<2} onClick={()=>edit('interp')}>Интерполировать</button><button className="v2-button" onClick={()=>edit('smooth')}>Сгладить</button><button aria-label="Отменить" disabled={!back.length} onClick={()=>undo()}>↶</button><button aria-label="Повторить" disabled={!forward.length} onClick={()=>undo(false)}>↷</button><span className="v2-edit-state">{activeLink&&link?.state==='ONLINE'?'Онлайн: правки в проекте':running?'Модель · не измерение':'Офлайн · правки в проекте'}</span><button className="v2-more" aria-label="Параметры карты" aria-expanded={more} onClick={()=>setMore(!more)}>⋯</button></div>
   {more&&<div className="v2-popover v2-map-more" role="group" aria-label="Защита правок и сравнение"><button onClick={()=>setGuards(toggleLock(guards,id))}>{guards.locked.includes(id)?'Карта заблокирована · разблокировать':'Заблокировать карту'}</button><label>Макс. шаг RAW <input aria-label="Максимальный шаг правки, RAW" type="number" min="1" max="255" value={guards.maxStep??''} onChange={e=>setGuards({...guards,maxStep:e.target.value?Number(e.target.value):0})}/></label><label>Отображение <select value={viewMode} onChange={e=>setViewMode(e.target.value as ViewMode)}>{choices(m.tag,book.defs[id],book.xdf?.[id]).map(v=><option value={v} key={v}>{scaleLabels[v]}</option>)}</select></label><button onClick={()=>setViewMode('raw')}>Показать RAW</button><button onClick={()=>{setTool('Оси и детали карты');setMore(false)}}>Оси и детали карты</button><button onClick={()=>{setCmp(stock);setCompare('Сток')}}>Сравнивать со стоком</button><button onClick={()=>{setCmp(saved);setCompare('Сохранённый проект')}}>Сравнивать с сохранённым</button><button onClick={()=>choose('compare')}>Сравнивать с BIN…</button><button onClick={()=>edit('reset')}>Вернуть выделение к стоку</button>{activeLink&&<button onClick={async()=>{const r=await klineCommand('project');if(r.ok){setCmp(applyPatch(stock,r.data.patch));setCompare('ОЗУ ЭБУ')}else setNotice(r.error||'ОЗУ недоступно')}}>Сравнивать с ОЗУ ЭБУ</button>}{link?.state==='ONLINE'&&<button onClick={async()=>{if(!confirm('Отправить текущую карту в ОЗУ ЭБУ с проверкой чтением?'))return;const r=await klineCommand('write/'+id+'/'+grid.flat().map(v=>hex(v,2)).join('').toLowerCase());setNotice(r.ok?'Карта отправлена и проверена':r.error||'Запись отклонена')}}>Отправить карту в ОЗУ…</button>}</div>}
   <div className="v2-grid-wrap">
   <div ref={gridRef} role="grid" aria-label="Карта калибровки" tabIndex={0} className="v2-grid" style={{gridTemplateColumns:`58px repeat(${n},minmax(34px,1fr))`,gridTemplateRows:`28px repeat(${R},minmax(25px,1fr))`}} onKeyDown={key} onPointerUp={()=>{drag.current=false}} onPointerLeave={()=>{drag.current=false}} onCopy={e=>{e.preventDefault();e.clipboardData.setData('text/plain',TableOps.tsv(grid.slice(r0,r1+1).map(r=>r.slice(c0,c1+1).map(String))))}} onPaste={e=>{e.preventDefault();safe(()=>{const g=TableOps.parseGrid(e.clipboardData.getData('text/plain'));check(g.every(r=>r.length===g[0].length),'Нужен прямоугольник');const b=bytes.slice();g.forEach((r,ri)=>r.forEach((v,ci)=>{check(/^\d{1,3}$/.test(v)&&+v<=255&&r0+ri<R&&c0+ci<n,'Неверная область RAW');b[offset+(r0+ri)*n+c0+ci]=+v}));replace(b)})}}>
    <div role="columnheader" className="v2-axis corner">{axisShort(ya)} \ {axisShort(xa)}</div>{xa.values.map((v,c)=><div role="columnheader" className="v2-axis" key={'x'+c} title={xa.source}>{format(v,0)}</div>)}
    {grid.map((line,r)=><React.Fragment key={r}><div role="rowheader" className="v2-axis" title={ya.source}>{format(ya.values[r])}</div>{line.map((v,c)=>{const i=r*n+c,d=v-stock[offset+i],q=(v-Math.min(...grid.flat()))/Math.max(1,Math.max(...grid.flat())-Math.min(...grid.flat())),read=reads.find(a=>a.address===offset+i+32768)
     return <div role="gridcell" key={c} data-i={i} aria-selected={selected(r,c)} className={(selected(r,c)?'selected ':'')+(i===live?'live':'')} title={`RAW ${v} · сток ${stock[offset+i]} · строка ${r+1}, столбец ${c+1}`} style={{background:tab==='diff'?(d?`hsl(${d>0?195:24} 45% 28%)`:'var(--v2-panel)'):tab==='visits'?(read?'#245e68':'var(--v2-panel)'):`hsl(${202-q*180} 46% ${light?85-q*27:16+q*19}%)`}} onPointerDown={e=>{e.preventDefault();gridRef.current?.focus();drag.current=true;if(!e.shiftKey)setStart(i);setEnd(i);setInput(String(v))}} onPointerEnter={()=>{if(drag.current)setEnd(i)}} onDoubleClick={()=>document.querySelector<HTMLInputElement>('[aria-label="Значение RAW"]')?.focus()}>{tab==='diff'?(d>0?'+':'')+d:tab==='visits'?(read?'●':'·'):show(v)}</div>
    })}</React.Fragment>)}
   </div></div>
   <footer className="v2-selection">Выделено <b>{cellCount(cells.size)}</b><span>{range(ya.values[r0],ya.values[r1])} {axisShort(ya)}</span><span>{range(xa.values[c0],xa.values[c1])} {axisShort(xa)}</span><span>База: {compare}</span><strong>{live>=0?'Текущее чтение стенда':'Рабочая точка не получена'}</strong></footer>
  </section>
  <aside className="v2-inspector"><section><h3>Поверхность <small>перетащите для поворота</small></h3><Surface grid={grid.map(r=>r.map(v=>convert(v,scale)))} selected={end}/><p className="v2-plot-meta">{ya.label}　·　{xa.label.startsWith('Код ')?'шкала нагрузки не доказана':xa.label}</p></section><section><h3>Срез на {format(ya.values[row])} {ya.short}<small>база пунктиром</small></h3><Slice values={grid[row].map(v=>convert(v,scale))} base={grid[row].map((_,c)=>convert(cmp[offset+row*n+c],scale))} labels={xa.values} selected={col}/></section><section className="v2-cell-details"><h3>Ячейка под курсором <small>строка {row+1} · столбец {col+1}</small></h3><dl><div><dt>Значение</dt><dd>{show(bytes[offset+end])} {unit}</dd></div><div><dt>Сток</dt><dd>{show(stock[offset+end])} {unit}</dd></div><div><dt>Изменение RAW</dt><dd>{bytes[offset+end]-stock[offset+end]}</dd></div><div><dt>Чтение стендом</dt><dd>{live===end?'текущее':'не получено'}</dd></div></dl></section></aside>
 </section>
 <section className="v2-gauges" aria-label="Приборы"><button className="v2-gauge-message" onClick={()=>setDash(true)}>{Object.values(gauges).some(g=>g.value!==null)?'Модельные данные · не измерение · открыть приборы ↗':'Нет свежих данных · открыть приборы ↗'}</button><div className="v2-gauge-row">{['rpm','load','lambda','ignition','injection','coolant','intake','battery','iac','knock'].map(k=>{const g=(gauges as Record<string,GaugeValue>)[k];return <button key={k} className="v2-gauge" onClick={()=>setDash(true)} aria-label={g.label}><span>{g.label}</span><b>{g.value===null?'—':format(g.value,g.decimals)}{g.value!==null&&<small>{g.unit}</small>}</b><i><em style={{width:g.value===null?'0':Math.max(0,Math.min(100,(g.value-g.min)/(g.max-g.min)*100))+'%'}}/></i></button>})}</div></section>
 {bench&&<div className={'v2-bench'+(drawer?' open':'')}><button className="v2-bench-toggle" onClick={()=>setDrawer(!drawer)}>Модель · стенд {running?'работает':'остановлен'}　{drawer?'⌄':'⌃'}</button>{drawer&&<div><button className="v2-button primary" disabled={vm.busy} onClick={power}>{running?'Стоп':'Пуск'}</button><label>Педаль　{pedal}% <input aria-label="Педаль стенда" type="range" min="0" max="100" value={pedal} onChange={e=>setPedal(+e.target.value)}/></label><label>Тормоз стенда　{load}% <input aria-label="Нагрузка стенда" type="range" min="0" max="60" value={load} onChange={e=>setLoad(+e.target.value)}/></label><small>Виртуальный стенд. Не данные автомобиля.</small></div>}</div>}
 {notice&&<div className="v2-toast" role="status">{notice}</div>}
 {dash&&<Modal title="Приборы · текущий источник" wide close={()=>setDash(false)}><div className="v2-full-gauges">{Object.values(gauges).map(g=><section key={g.key}><h3>{g.label}</h3><b>{g.value===null?'—':format(g.value,g.decimals)+' '+g.unit}</b><p>{g.value!==null?g.source:g.note||'Нет свежих данных'}</p></section>)}</div></Modal>}
 {tool==='Образ для ПЗУ'&&<Modal title={tool} close={()=>setTool('')}><div className="v2-modal-body"><p>Только файл 32 КБ с пересчитанной контрольной суммой. Studio не прошивает ПЗУ и не отправляет этот образ в ЭБУ.</p><p>Изменено ячеек: {changed.length}</p><div className="v2-change-list" role="table" aria-label="Изменённые ячейки">{changed.map(c=><div role="row" key={c.address}><span>{title(c.map)}</span><span>{c.r+1}:{c.c+1}</span><span>{c.from} → {c.to}</span></div>)}</div><label><input type="checkbox" checked={romAck} onChange={e=>setRomAck(e.target.checked)}/> Проверил изменения. Нужен только файл, не запись в устройство.</label><footer><button className="v2-button" onClick={()=>setTool('')}>Отмена</button><button className="v2-button primary" disabled={!romAck} onClick={()=>{download('B25_32K.bin',corrected(bytes));setTool('')}}>Скачать образ для ПЗУ</button></footer></div></Modal>}
 {tool==='Оси и детали карты'&&<Modal title={tool} wide close={()=>setTool('')}><div className="v2-modal-body"><h3>{title(id)} · {m.tag}</h3><p>Адрес {hex(offset+32768)} · {R} × {n} · {scale?.label||'Физическая шкала ячеек не доказана'}</p>{[[xa,m.xAxis],[ya,m.yAxis]].map(([v,a]:any,i)=><section key={i}><h3>{v.label}</h3><p>{v.source}</p><p>Значения: {v.values.join(' · ')}</p><p>RAW: {a.raw.join(' · ')}</p></section>)}<p>Оси доступны только для просмотра: кодирование приращений ещё не проверено.</p></div></Modal>}
 {tool==='О программе и границы'&&<Modal title={tool} close={()=>setTool('')}><div className="v2-modal-body"><h3>Motronic Studio · Alpha 6</h3><p>Профиль Bosch 405 / 7951 / M50B25. Модельные данные не являются измерением ЭБУ. Физический стенд не испытывался. BLOCKED_NATIVE_PROFILE.</p><p>Правки таблиц хранятся в проекте. Онлайн-отправка карты — отдельная явная операция в параметрах карты. Непроверенные шкалы остаются RAW; XDF — гипотезы.</p><p>React © Meta · MacTuner © leonsuv, MIT. Лицензии включены в сборку.</p></div></Modal>}
 {tools.includes(tool)&&<Modal title={tool+' · экспертный инструмент'} close={()=>setTool('')} wide><ExpertFrame>
  {tool==='Подключение к ЭБУ'&&<p>Подключение выполняется через выбор источника. Новый мастер будет подключён следующим шагом.</p>}
  {tool==='ECU Explorer'&&<EcuExplorer onLocate={entry=>{if(entry.kind==='map'){const a=maps.find(m=>m.dataAddr+32768===entry.start);if(a)pick(a.index);setTool('')}}}/>}
  {tool==='Поля калибровки'&&<EcuExplorer onLocate={()=>{}}/>}
  {tool==='ДМРВ'&&<MafPanel frame={vm.view.frame} close={()=>setTool('')}/>}
  {tool==='HEX'&&<Hex bytes={bytes} cmp={cmp} compare={compare} base={false} toggle={()=>{}} at={offset+end} go={()=>{}} pick={i=>{const a=maps.find(m=>i>=m.dataAddr&&i<m.dataAddr+m.rows*m.cols);if(a){pick(a.index);setTool('')}}} choose={()=>choose('compare')} reset={()=>setCmp(stock)}/>}
  {tool==='Поиск карт'&&<Finder bytes={bytes} cmp={cmp} compare={compare} base={false} toggle={()=>{}} defs={book.defs} jump={()=>{}} pick={i=>{const a=maps.find(m=>i>=m.dataAddr&&i<m.dataAddr+m.rows*m.cols);if(a){pick(a.index);setTool('')}}}/>}
  {tool==='Редактор XDF'&&<Xdf m={m} raw={bytes[offset+end]} defs={book.defs} set={defs=>{setBook({...book,defs});setTool('')}}/>}
  {tool==='Снимки проекта'&&<Versions book={book} update={setBook} bytes={bytes} save={()=>download('B25.studio.json',workspace(bytes,book,{id,open:[id],mode:'Вместе',end}))} revert={replace}/>}
  {tool==='Карта → мотор'&&<FuelLab vm={vm}/>}
  {tool==='Лаборатория карты'&&<MapImpactLab/>}
  {tool==='Калибровки A/B'&&<CalibrationReview/>}
  {tool==='AutoTune'&&<MixtureCorrections/>}
  {tool==='Диагностика · эксперт'&&<Dme31 view={vm.view} linked={linked} catalog={window.MO.dme31Catalog} startBlocked={running||vm.busy} onWorkspaceActivity={setDiagPhase}/>}
  {tool==='Стенд · эксперт'&&<Engine visible light={light} themeSwitch={<span/>} vm={vm} staged={[pedal,load,20,0]} send={v=>{setPedal(v[0]);setLoad(v[1])}} power={power} pick={()=>{}} close={()=>setTool('')} popup={null} dock={()=>{}}/>}
  {tool==='График каналов'&&<Timeline vm samples={vm.samples} save={vm.save} live={!!vm.view.frame}/>}
  {tool==='Диностенд'&&<Dyno log={log} set={setLog}/>}
 </ExpertFrame></Modal>}
 </main>
}
createRoot(document.getElementById('root')!).render(<StudioV2/>)
