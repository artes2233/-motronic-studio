import KlineConnect,{klineCommand,type LinkView} from './KlineConnect'
import NewSession from './NewSession'
import {WriteRomDialog,AxisEditor,ExpertPage,LogAutoTune} from './RedesignPanels'
import {GaugeStrip,Dashboard,gaugeValues,useDashboardConfig,activeAlarms} from './Gauges'
import {useEcuTelemetry} from './liveTelemetry'
import {useAutoTuneStore} from './autotuneStore'
import {changedCells,guardEdit,gridHotkey,readGuards,toggleLock,applyPatch,type GuardSettings} from './editGuards'
import Kw71Connect from './Kw71Connect'
import {startOperation,StartProfile,DraftTemps,preparing,isFrostPrestart,FrostIntake} from './b25Prestart'
import MapImpactLab from './MapImpactLab'
import MixtureCorrections from './MixtureCorrections'
import CalibrationReview from './CalibrationReview'
import FuelLab from './FuelLab'
import ArchiveLogger,{type ArchiveMapSelection} from './ArchiveLogger'
import {F0FC as archiveMap} from '../../tools/datalogger/logger'
import EcuExplorer from './EcuExplorer'
import type {Entry as EcuEntry} from './ecuPassportModel'
import {currentMapReads} from './currentMapEvidence'
import MafPanel from './MafPanel'
import {advanceMapTrail,trailForMap,MapTrail,advanceOperatingTrail,operatingPosition,operatingSegments,OperatingTrail,MapPosition} from './mapTrail'
import DeskControls from './DeskControls'
import {ViewMode,axisView,choices,cellView,convert,shown,label as viewLabel,stockVmRpm} from './mapUnits'
import {stockVmIo} from './stockVmIo'
import Engine from './Engine'
import {Xdf,Versions,Finder,Hex,Dyno,blank} from './Panels'
import {newBook,workspace,unpack,importXdf,linearXdf,tableAt} from './lab'
import React,{useState,useRef,useEffect,useLayoutEffect,useMemo} from 'react'
import {createRoot} from 'react-dom/client'
import {stock,maps,scalars,hex,Table,check,bytesOf,corrected,isProject,download,groups,totals,evidence,coverage,addresses} from './project'
import {TableOps,cellKey,parseCellKey,Cell,diffClusters,countChangedBytes} from './mac'
import {linked,ram,useMonitor} from './runtime'
import {Surface3D} from './components/Surface3D'
import {Curve2D} from './components/Curve2D'
import Timeline from './Timeline'
import Dme31 from './Dme31'
import {StudioBrand,StudioNav,StudioStatus,shellState} from './StudioShell'
import type {StudioArea,Section} from './StudioShell'
import {LayoutMenu,PanelDivider,useWorkspaceLayouts} from './WorkspaceLayout'
const side=['Карты','Поля','Активные']
import {mapPaint,MapPalette} from '../shared/math'
function pref(key:string,values:string[]){
 try{const p=localStorage.getItem('mo4.'+key);if(p&&values.includes(p))return p}catch{}
 return values[0]
}
const plural=(n:number,one:string,few:string,many:string)=>{const a=n%10,b=n%100;return a===1&&b!==11?one:a>=2&&a<=4&&(b<12||b>14)?few:many}
function Glyph({d}:{d:string}){
 return <svg aria-hidden="true" width="16" height="16" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round"><path d={d}/></svg>
}

function OperatingOverlay({trail,cols,rows,decay,showTrail}:{trail:readonly MapPosition[];cols:number;rows:number;decay:number;showTrail:boolean}){
 const overlay=useRef<SVGSVGElement>(null)
 const [geometry,setGeometry]=useState<{w:number;h:number;xs:number[];ys:number[]}|null>(null)
 useLayoutEffect(()=>{
  const root=overlay.current?.parentElement
  if(!root)return
  const measure=()=>{
   const w=root.clientWidth,h=root.clientHeight
   const xs:number[]=[],ys:number[]=[]
   for(let c=0;c<cols;c++){
    const cell=root.querySelector<HTMLElement>('[data-i="'+c+'"]')
    if(!cell)return
    xs.push(cell.offsetLeft+cell.offsetWidth/2)
   }
   for(let r=0;r<rows;r++){
    const cell=root.querySelector<HTMLElement>('[data-i="'+r*cols+'"]')
    if(!cell)return
    ys.push(cell.offsetTop+cell.offsetHeight/2)
   }
   if(w&&h)setGeometry({w,h,xs,ys})
  }
  measure()
  const observer=new ResizeObserver(measure)
  observer.observe(root)
  return ()=>observer.disconnect()
 },[cols,rows])
 const at=(axis:number[],q:number)=>{
  const i=Math.floor(q)
  return axis[i]+((axis[i+1]??axis[i])-axis[i])*(q-i)
 }
 const head=trail.at(-1)
 const g=geometry
 return <svg ref={overlay} aria-hidden="true" data-testid="map-operating-overlay"
  viewBox={g?'0 0 '+g.w+' '+g.h:undefined} preserveAspectRatio="none"
  style={{position:'absolute',inset:0,width:'100%',height:'100%',pointerEvents:'none',zIndex:5}}>
  {g&&showTrail&&operatingSegments(trail,decay).map(({from,to,alpha,width})=>
   <g key={to.tick} opacity={alpha}>
    <line x1={at(g.xs,from.x)} y1={at(g.ys,from.y)} x2={at(g.xs,to.x)} y2={at(g.ys,to.y)} stroke="#331911" strokeWidth={width+2} strokeLinecap="round" vectorEffect="non-scaling-stroke"/>
    <line x1={at(g.xs,from.x)} y1={at(g.ys,from.y)} x2={at(g.xs,to.x)} y2={at(g.ys,to.y)} stroke="#ff805a" strokeWidth={width} strokeLinecap="round" vectorEffect="non-scaling-stroke" data-testid="map-operating-segment"/>
   </g>)}
  {g&&head&&<circle data-testid="map-operating-head" cx={at(g.xs,head.x)} cy={at(g.ys,head.y)} r={5} fill="#ffdf52" stroke="#271b06" strokeWidth={2} vectorEffect="non-scaling-stroke"/>}
 </svg>
}

function App(){
 const [klineStatus,setKlineStatus]=useState('K-line · DISCONNECTED · RAM ≠ ROM: —')
 const [light,theme]=useState(()=>pref('theme',['dark','classic'])==='classic')
 const [section,setSection]=useState<Section>(()=>pref('section',['maps','dash','live','logs','expert']) as Section)
 const [link,setLink]=useState<LinkView|null>(null)
 const [sessionOpen,setSessionOpen]=useState(false),[romOpen,setRomOpen]=useState(false),[axisOpen,setAxisOpen]=useState(false)
 const [guards,setGuardsState]=useState<GuardSettings>(()=>{try{return readGuards(localStorage.getItem('mo5.guards'))}catch{return readGuards(null)}})
 const setGuards=(g:GuardSettings)=>{setGuardsState(g);try{localStorage.setItem('mo5.guards',JSON.stringify(g))}catch{}}
 const [edits,setEdits]=useState<{at:string;label:string;cells:number;map:string}[]>([])
 const [logStart]=useState(()=>Date.now())
 const telemetry=useEcuTelemetry(),autotune=useAutoTuneStore(),dash=useDashboardConfig()
 useEffect(()=>{try{localStorage.setItem('mo4.section',section==='engine'||section==='diagnostics'||section==='autotune'?'maps':section)}catch{}},[section])
 const [palette,paint]=useState<MapPalette>(()=>pref('palette',['spectrum','blue','mono']) as MapPalette)
 const layouts=useWorkspaceLayouts(), mapLayout=layouts.book.maps.current
 const [catalogShown,plotShown,metersShown]=mapLayout.panes
 const catalogVisible=catalogShown&&mapLayout.view!=='focus',metersVisible=metersShown&&mapLayout.view!=='focus'
 const changeLayoutPanel=(index:number)=>layouts.change('maps',{panes:mapLayout.panes.map((v,i)=>i===index?!v:v) as typeof mapLayout.panes})
 const [diagnosticMounted,mountDiagnostic]=useState(false),[diagPhase,setDiagPhase]=useState<'OFF'|'WAIT'|'OPEN'>('OFF')
 const diagActive=diagPhase!=='OFF'
 useEffect(()=>{try{localStorage.setItem('mo4.theme',light?'classic':'dark');localStorage.setItem('mo4.palette',palette)}catch{}},[light,palette])
 const tint=(v:number)=>mapPaint(v,palette,light)
 const themeSwitch=<button className="themeBtn" type="button" aria-label="Сменить тему" title={light?'Включить тёмную тему':'Включить светлую тему'} onClick={()=>theme(!light)}><Glyph d={light?'M17 12A8 8 0 1 1 8 2a7 7 0 0 0 9 10Z':'M14 10a4 4 0 1 1-8 0 4 4 0 1 1 8 0M10 1v2m0 14v2M1 10h2m14 0h2M4 4l1 1m10 10 1 1M4 16l1-1M15 5l1-1'}/>{light?'Тёмная':'Светлая'}</button>
 const [engine,display]=useState(!linked),[popup,dock]=useState<Window|null>(null)
 const [engineMounted,setEngineMounted]=useState(!linked)
 const vm=useMonitor(),{view,running,busy,call}=vm,f=view.frame,ecuRpm=stockVmRpm(view),ecuIo=stockVmIo(view)
 const [bytes,setBytes]=useState<Uint8Array>(stock),[cmp,setCmp]=useState<Uint8Array>(stock)
 const [compare,setCompare]=useState('Сток B25')
 const [book,update]=useState(newBook),[lastBook,remember]=useState(newBook),[other,toggle]=useState(false),[log,setLog]=useState(blank)
 const labels=useMemo(()=>Object.fromEntries(Object.entries(book.defs).map(([key,d])=>[key,d.title])),[book])
 const [back,undo]=useState<Uint8Array[]>([]),[forward,redo]=useState<Uint8Array[]>([])
 const [mafOpen,setMafOpen]=useState(false)
 const archiveOpen=section==='logs'
 const setArchiveOpen=(v:boolean)=>setSection(old=>v?'logs':old==='logs'?'maps':old)
 const [archiveFocus,setArchiveFocus]=useState<ArchiveMapSelection|null>(null)
 const [id,select]=useState(27),[open,tabs]=useState([27,58,57]),[page,setPage]=useState(0),[query,search]=useState('')
 const [start,anchor]=useState(0),[end,point]=useState(0),[mode,show]=useState('Вместе'),[delta,showDelta]=useState(false)
 const [note,notify]=useState(''),[follow,auto]=useState(false),[tools,panel]=useState(''),[known,setKnown]=useState(false)
 const [staged,stage]=useState([0,11,20,0]),[resize,layout]=useState(0)
 const [op,action]=useState('='),[input,enter]=useState('128'),[inspect,scope]=useState(0)
 const [saved,mark]=useState(stock as Uint8Array)
 const file=useRef<HTMLInputElement>(null),purpose=useRef(''),table=useRef<HTMLDivElement>(null),lastFollow=useRef(0)
 const [viewMode,chooseView]=useState<ViewMode>('verified')
 const gridRanges=useRef(new Map<number,{start:number;end:number}>())
 const drag=useRef<{pointer:number;last:number}|null>(null),rawInput=useRef<HTMLInputElement>(null)
 const m=maps[id-1],n=m.cols,rows=m.rows,offset=m.dataAddr,at=offset+end,one=n===1
 const archiveIndex=archiveFocus?.map===m.tag&&!mafOpen?archiveFocus.address-32768-offset:-1
 const [trailOn,setTrailOn]=useState(true)
 const [trailState,setTrailState]=useState<MapTrail|null>(null)
 useEffect(()=>setTrailState(prev=>advanceMapTrail(prev,view,maps,stock)),[view])
 const [decay,setDecay]=useState(3)
 const stockShown=useMemo(()=>bytes===stock||countChangedBytes(bytes,stock)===0,[bytes])
 const trailCells=new Map((archiveIndex<0&&stockShown&&trailState?.run===view.run?trailForMap(trailState,id):[])
  .filter(p=>!f||f.tick>=p.tick&&f.tick-p.tick<=decay*8e6)
  .map(p=>[p.address-32768-offset,p]))
 const fresh=useMemo(()=>stockShown?currentMapReads(view,maps,stock):[],[view,stockShown])
 const vhit=archiveIndex<0?fresh.find(x=>x.map===id):undefined,lit=vhit?vhit.address-32768-offset:-1
 const operatingKey=view.run+':'+id
 const operating=useMemo(()=>f&&vhit&&f.nativeTick!==undefined?operatingPosition(m,f.ram,f.slot,f.nativeTick):null,[m,f,vhit])
 const [operatingState,setOperatingState]=useState<OperatingTrail|null>(null)
 useEffect(()=>setOperatingState(prev=>advanceOperatingTrail(prev,operatingKey,operating)),[operatingKey,operating])
 const track=operating?(operatingState?.key===operatingKey&&operatingState.points.at(-1)?.tick===operating.tick?operatingState.points:[operating]):[]
 const strength=(tick:number,count:number|null)=>f?Math.min(1,.18+.70*(1-Math.min(1,Math.max(0,f.tick-tick)/(decay*8e6)))**2+.025*Math.log2(count||1)):.24
 const dots=trailOn?[...trailCells].filter(([i])=>i!==lit).map(([,p])=>({x:p.col,y:p.row,a:strength(p.tick,p.count)})):[]
 const row=Math.floor(end/n),col=end%n
 const c0=Math.min(start%n,col),c1=Math.max(start%n,col),r0=Math.min(Math.floor(start/n),row),r1=Math.max(Math.floor(start/n),row)
 const cells=new Set<string>();for(let r=r0;r<=r1;r++)for(let c=c0;c<=c1;c++)cells.add(cellKey({r,c}))
 const changed=useMemo(()=>addresses.filter(i=>bytes[i]!==stock[i]),[bytes])
 const source={bytes,cmp,compare,base:other,toggle}
 const dirty=(book!==lastBook&&JSON.stringify(book)!==JSON.stringify(lastBook))||bytes!==saved&&countChangedBytes(bytes,saved)>0
 useEffect(()=>{if(table.current&&end>=0)table.current.querySelector('[data-i="'+end+'"]')?.scrollIntoView({block:'nearest',inline:'nearest'})},[end,id,mode,mafOpen])
 useEffect(()=>{if(!archiveOpen&&archiveIndex>=0)table.current?.querySelector('[data-i="'+archiveIndex+'"]')?.scrollIntoView({block:'nearest',inline:'nearest'})},[archiveOpen,archiveIndex,id])
 const grid=useMemo(()=>Array.from({length:rows},(_,r)=>Array.from({length:n},(_,c)=>bytes[offset+r*n+c])),[bytes,id])
 const lo=Math.min(...grid.flat()),hi=Math.max(...grid.flat())
 const h=(a:Table)=>labels[a.index]||a.title
 const value=({r,c}:Cell)=>grid[r]?.[c]??null
 const x=({c}:Cell)=>m.xAxis.raw[c],y=({r}:Cell)=>m.yAxis.raw[r]
 const valid=(cb:()=>void)=>{try{cb()}catch(e){notify((e as Error).message)}}
 const move=(i:number,extend=false)=>{if(!extend)anchor(i);point(i);enter(String(bytes[offset+i]));action('=')}
 const cursorId=(i:number)=>'maps-cursor-'+id+'-'+i
 function focusRaw(){rawInput.current?.focus();rawInput.current?.select()}
 function gridKey(e:React.KeyboardEvent<HTMLDivElement>){
  if(e.altKey||e.nativeEvent.isComposing)return
  const cmd=e.ctrlKey||e.metaKey
  if(cmd&&e.key.toLowerCase()==='a'){e.preventDefault();auto(false);anchor(0);move(rows*n-1,true);return}
  if(cmd||e.shiftKey&&(e.key==='Enter'||e.key==='F2'))return
  const hot=gridHotkey(e.key,{ctrl:e.ctrlKey,alt:e.altKey,meta:e.metaKey})
  if(hot){
   e.preventDefault()
   if(hot==='increase')edit('inc');else if(hot==='decrease')edit('dec')
   else if(hot==='interpolate'){if(canInterpolate)edit('interp');else notify('Для интерполяции выделите не меньше 3 ячеек по одной оси')}
   else if(hot==='smooth')edit('smooth')
   else if(hot==='follow'){if(running){auto(!follow);notify(follow?'Следование за картой выключено':'Следование за рабочей точкой включено')}else notify('Следование доступно при работающем стенде или ЭБУ')}
   return
  }
  let r=row,c=col
  switch(e.key){
   case 'ArrowLeft': c--;break
   case 'ArrowRight': c++;break
   case 'ArrowUp': r--;break
   case 'ArrowDown': r++;break
   case 'Home': c=0;break
   case 'End': c=n-1;break
   case 'Enter':
   case 'F2': e.preventDefault();focusRaw();return
   default:return
  }
  e.preventDefault();auto(false)
  move(Math.max(0,Math.min(rows-1,r))*n+Math.max(0,Math.min(n-1,c)),e.shiftKey)
 }
 function gridDrag(e:React.PointerEvent<HTMLDivElement>){
  const active=drag.current
  if(!active||active.pointer!==e.pointerId||!(e.buttons&1))return
  const cell=document.elementFromPoint(e.clientX,e.clientY)?.closest<HTMLElement>('[data-i]')
  if(!cell||!e.currentTarget.contains(cell))return
  const i=Number(cell.dataset.i)
  if(i!==active.last){active.last=i;move(i,true)}
 }
 function gridRelease(e:React.PointerEvent<HTMLDivElement>){if(drag.current?.pointer===e.pointerId)drag.current=null}
 function pick(i:number,manual=true){
  setMafOpen(false)
  if(manual)setArchiveFocus(null)
  if(manual)auto(false)
  if(i===id)return
  if(maps[i-1].cols===1&&mode==='3D')show('2D');
  gridRanges.current.set(id,{start,end});drag.current=null
  const range=gridRanges.current.get(i)??{start:0,end:0}
  select(i);tabs(prev=>prev.includes(i)?prev:[...prev.slice(-6),i]);point(range.end);anchor(range.start);enter(String(bytes[maps[i-1].dataAddr+range.end]));action('=')
  if(table.current)table.current.scrollTop=0
 }
 useEffect(()=>{if(!archiveOpen&&!archiveFocus&&!tools&&follow&&f&&!vhit&&fresh.length&&f.slot-lastFollow.current>=25){
   const recent=fresh.reduce((a,b)=>a.nativeTick>b.nativeTick?a:b)
   pick(recent.map,false);lastFollow.current=f.slot
 }},[f?.slot,follow,tools,archiveOpen,archiveFocus])
 useEffect(()=>{if(!running){auto(false);lastFollow.current=-25}},[running])
 useEffect(()=>{if(note){const t=setTimeout(()=>notify(''),4800);return()=>clearTimeout(t)}},[note])
 useEffect(()=>{const onResize=()=>layout(v=>v+1);window.addEventListener('resize',onResize);return()=>window.removeEventListener('resize',onResize)},[])
 useEffect(()=>{const guard=(e:BeforeUnloadEvent)=>{if(dirty){e.preventDefault();e.returnValue=true}};window.addEventListener('beforeunload',guard);return()=>window.removeEventListener('beforeunload',guard)},[dirty])
 function replace(b:Uint8Array,label='Правка'){
  if(!countChangedBytes(bytes,b)){notify('Изменений нет');return}
  const refused=guardEdit(bytes,b,maps,guards)
  if(refused){notify(refused);return}
  const touched=changedCells(bytes,b,maps)
  setEdits(e=>[...e.slice(-199),{at:new Date().toLocaleTimeString('ru-RU'),label,cells:touched.length,map:[...new Set(touched.map(c=>c.tag))].join(', ')}])
  undo([...back.slice(-98),bytes]);redo([]);setBytes(b);enter(String(b[at]));action('=')
 }
 function history(reverse:boolean){
  const source=reverse?back:forward,dest=reverse?forward:back
  if(!source.length)return
  const b=source.at(-1)!
  ;(reverse?undo:redo)(source.slice(0,-1));(reverse?redo:undo)([...dest,bytes]);setBytes(b);enter(String(b[at]));action('=')
 }
 function apply(vals:Map<string,number>){
  const next=bytes.slice()
  check(vals.size>0,'Для этой операции выделите диапазон ячеек')
  for(const [k,v] of vals){
   const {r,c}=parseCellKey(k)
   check(r>=0&&c>=0&&r<rows&&c<n&&Number.isFinite(v)&&v>=0&&v<=255,'Правка выходит за пределы карты или RAW 0…255')
   next[offset+r*n+c]=Math.round(v)
  }
  replace(next,editLabel.current)
 }
 const editLabel=useRef('Правка')
 function edit(kind:string){
  editLabel.current=kind==='smooth'?'Сглаживание':kind==='interp'?'Интерполяция':kind==='reset'?'Вернуть сток':kind==='step'?'Шаг ±':op==='+'?'Прибавить '+input:op==='%'?'Процент '+input:'Значение '+input
  valid(()=>{
   if(kind==='smooth')return apply(TableOps.smooth(cells,value,x,y))
   if(kind==='interp')return apply(TableOps.interpolate(cells,r0===r1?'horizontal':c0===c1?'vertical':'bilinear',value,x,y))
   if(kind==='inc'||kind==='dec'){
    const vals=new Map<string,number>()
    cells.forEach(k=>{const {r,c}=parseCellKey(k),i=offset+r*n+c;vals.set(k,Math.max(0,Math.min(255,bytes[i]+(kind==='inc'?1:-1))))})
    editLabel.current=kind==='inc'?'+1 RAW':'−1 RAW';return apply(vals)
   }
   const arg=Number(input.replace(',','.'))
   check(kind==='reset'||(input.trim()&&Number.isFinite(arg)),'Введите число')
   const vals=new Map<string,number>()
   cells.forEach(k=>{const {r,c}=parseCellKey(k),i=offset+r*n+c
    vals.set(k,kind==='reset'?stock[i]:op==='+'?bytes[i]+arg:op==='%'?bytes[i]*(1+arg/100):arg)})
   apply(vals)
  })
 }
 function paste(s:string){
  valid(()=>{
   check(s.length<30000,'Слишком большой диапазон')
   const vals=new Map<string,number>(),g=TableOps.parseGrid(s)
   check(g.every(a=>a.length===g[0].length),'Вставьте прямоугольную область');editLabel.current='Вставка'
   g.forEach((line,r)=>line.forEach((z,c)=>{check(/^\d{1,3}$/.test(z),'Вставьте целые RAW');vals.set(cellKey({r:r0+r,c:c0+c}),+z)}))
   apply(vals)
  })
 }
 function choose(kind:string){
  purpose.current=kind;const el=file.current!
  el.accept=kind==='xdf'?'.xdf,.xml':kind==='project'?'.json,.bin':'.bin'
  el.value='';el.click()
 }
 async function read(item:File){
  const p=purpose.current
  try{
   check(item.size<=3000000,'Слишком большой файл')
   if(p==='xdf'){
    const {defs,count,full,xdf}=importXdf(await item.text(),book.defs,item.name)
    const scales=Object.keys(xdf).length
    update({...book,defs,xdf});if(!full&&scales)chooseView('xdf-file')
    notify(full?'Подписи и шкалы Studio · '+count:'XDF: совпало карт '+count+' · импортировано шкал '+scales);return
   }
   const info=item.name.toLowerCase().endsWith('.json')?unpack(await item.text()):null
   const b=info?info.bytes:bytesOf(new Uint8Array(await item.arrayBuffer()))
   if(p==='compare'||!isProject(b)){
    toggle(true);setCmp(b);setCompare(item.name);panel('Сравнение BIN');scope(diffClusters(bytes,b,0)[0]?.start||0)
    if(p!=='compare')notify('Профиль отличается от B25. Доступно только сравнение.')
    return
   }
   if(dirty&&!confirm('Заменить несохранённый проект?'))return
   b[0x799c]=stock[0x799c];b[0x799d]=stock[0x799d]
   const next=info?.book||newBook(),v=info?.view||{id:27,open:[27,58,57],mode:'Вместе',end:0}
   update(next);remember(next);chooseView(Object.keys(next.xdf||{}).length?'xdf-file':'verified');select(v.id);tabs(v.open);show(v.mode);point(v.end);anchor(v.end);action('=')
   gridRanges.current.clear();drag.current=null
   auto(false);setMafOpen(false);setArchiveFocus(null);setArchiveOpen(false);search('');setPage(0);setKnown(false);showDelta(false);toggle(false);setCmp(stock);setCompare('Сток B25');panel('')
   setBytes(b);undo([]);redo([]);mark(b);enter(String(b[maps[v.id-1].dataAddr+v.end]));notify('Открыт проект B25 • '+item.name)
  }catch(e){notify((e as Error).message)}
 }
 const save=()=>{download('B25.studio.json',workspace(bytes,book,{id,open,mode,end}));mark(bytes);remember(book);notify('Проект сохранён • JSON')}
 const saveBin=()=>{if(confirm('Экспортировать копию B25 для офлайн-анализа с пересчитанной суммой CAL? Работа с реальным ЭБУ не проверялась.'))download('B25_offline_32K.bin',corrected(bytes))}
 useEffect(()=>{
  const key=(e:KeyboardEvent)=>{
   if(engine&&!popup)return
   if(e.defaultPrevented)return
   if(e.key==='Escape'&&tools){closePanel();return}
   if((e.target as Element|null)?.closest?.('[data-studio-chrome]'))return
   if(archiveOpen||tools||/TEXTAREA|INPUT|SELECT/.test((e.target as HTMLElement).tagName))return
   const cmd=e.ctrlKey||e.metaKey,k=e.key.toLowerCase()
   if(cmd&&['z','y','s'].includes(k)){e.preventDefault()
    if(k==='s')save();else history(k==='z'&&!e.shiftKey)
   }
  }
  window.addEventListener('keydown',key);return()=>window.removeEventListener('keydown',key)
 })
 const q=query.toLowerCase().trim()
 const list=maps.filter(a=>(!q||(h(a)+' '+a.tag+' '+hex(a.dataAddr)+' '+a.index).toLowerCase().includes(q))&&(page!==2||view.hits.some(z=>z[0]===a.index))&&(!known||changed.some(i=>i>=a.dataAddr&&i<a.dataAddr+a.rows*a.cols)))
 const allGroups=Array.from(new Set([...Object.keys(groups),...maps.map(a=>a.category)]))
 const queued=useRef<{run:string,v:number[]}|null>(null)
 const vmNow=useRef(vm);vmNow.current=vm
 const frostUi=running&&isFrostPrestart(view.prestart,view.run)
 const send=(v:number[])=>{if(running&&(preparing(view.prestart)||frostUi))return;stage(v);if(running&&view.run)queued.current={run:view.run,v}}
 useEffect(()=>{
  if(!running){queued.current=null;return}
  const t=window.setInterval(()=>{
   const next=queued.current,monitor=vmNow.current
   if(!next||monitor.busy)return
   queued.current=null
   if(monitor.running&&!monitor.view.pair&&next.run===monitor.view.run)monitor.call('inputs/'+next.run+'/'+next.v.join('/'))
  },60)
  return ()=>clearInterval(t)
 },[running,view.run])
 const openEngine=()=>{if(running&&view.pair){panel("Карта → мотор");return}if(popup&&!popup.closed)popup.focus();else{setEngineMounted(true);display(true)}}
 function power(profile:StartProfile='start',temperatures?:DraftTemps,frostIntake?:FrostIntake){
  if(!linked){openEngine();return}
  if(diagActive&&!running){notify('Сначала отключите диагностику.');return}
  queued.current=null
  if(running){call('stop/'+view.run);return}
  const next=startOperation(profile,temperatures,frostIntake)
  if(!next)return
  stage([0,11,next.air,0]);setKnown(false);call(next.path)
 }
 const active=!!view.run
 const jump=(i:number)=>{scope(i);panel('Сравнение BIN')}
 const openHex=()=>{toggle(false);jump(at)}
 function openCell(i:number){
  const a=tableAt(i);if(!a)return
  pick(a.index);point(i-a.dataAddr);anchor(i-a.dataAddr);enter(String(bytes[i]));action('=')
  if(mode==='3D'||mode==='2D')show('Вместе')
  panel('')
 }
 function openArchiveCell(mark:ArchiveMapSelection){
  const target=tableAt(mark.address-32768)
  if(!target||target.tag!==archiveMap.tag||target.dataAddr+32768!==archiveMap.base||target.rows!==archiveMap.rows||target.cols!==archiveMap.cols){
   notify('Позиция архива не совпадает с каталогом B25');return
  }
  pick(target.index)
  if(mode==='3D'||mode==='2D')show('Вместе')
  setArchiveFocus(mark);setArchiveOpen(false)
 }
 function showArchive(){
  auto(false);panel('');setArchiveFocus(null);setArchiveOpen(true)
 }
 function openPassportEntry(entry:EcuEntry){
  auto(false);setArchiveFocus(null);setArchiveOpen(false);setSection('maps')
  if(entry.kind==='map'){openCell(entry.start-32768);return}
  if(entry.kind==='field'){toggle(false);jump(entry.start-32768);return}
  setMafOpen(true);panel('')
 }
 const xdfScale=book.xdf?.[id],modes=choices(m.tag,book.defs[id],xdfScale),scaleMode=modes.includes(viewMode)?viewMode:'verified'
 const scale=cellView(m.tag,scaleMode,book.defs[id],xdfScale,scaleMode==='xdf-file'?[...bytes.slice(offset,offset+rows*n),...cmp.slice(offset,offset+rows*n)]:[])
 const yAxis=axisView(m.yAxis.varId,m.yAxis.raw,scaleMode),xAxis=axisView(m.xAxis.varId,m.xAxis.raw,scaleMode)
 const showValue=(v:number)=>shown(v,scale)
 const valueUnit=scale?.unit||'RAW'
 const plot=mode==='3D'&&!one||mode==='Вместе'&&!one
 const plotRow=row
 const curveLive=lit<0?-1:one?lit:Math.floor(lit/n)===plotRow?lit%n:-1
 const chart=one?grid.map(g=>g[0]):grid[plotRow]
 const refCurve=chart.map((_,i)=>convert(cmp[offset+(one?i:plotRow*n+i)],scale))
 const gridRows=Array.from({length:rows},(_,i)=>i)
 const gridCols=Array.from({length:n},(_,i)=>i)
 const scaleHint=scale?.label||(scaleMode==='xdf-file'?'Формула XDF неприменима: показаны RAW.':scaleMode==='raw'?'Байты без пересчёта':'Значения ячеек без доказанной шкалы показываются в RAW. Ось CD: об/мин.')
 const deltaTable=delta&&(mode==='Таблица'||mode==='Вместе')
 const canInterpolate=r1-r0>1||c1-c0>1
 const diagnosticsOpen=tools==='Диагностика DME31'
 const namedDialog=tools==='Поправки по смеси'||tools==='Калибровки A/B'||tools==='Паспорт ЭБУ'||tools==='Лаборатория карты'
 const diagnosticDialog=useRef<HTMLElement|null>(null)
 useEffect(()=>{if(diagnosticsOpen)diagnosticDialog.current?.focus({preventScroll:true})},[diagnosticsOpen])
 const workspaceArea:StudioArea=diagnosticsOpen?'diagnostics':archiveOpen?'logs':'maps'
 const currentSection:Section=diagnosticsOpen?'diagnostics':tools==='Поправки по смеси'?'autotune':section
 function focusArea(area:Section){
  requestAnimationFrame(()=>document.querySelector<HTMLButtonElement>('.studioHeader [data-studio-area="'+area+'"]')?.focus({preventScroll:true}))
 }
 function closePanel(){panel('');if(diagnosticsOpen)focusArea('diagnostics')}
 function goArea(area:Section){
  if(area==='engine'){panel('');openEngine();return}
  if(area==='logs'){showArchive();return}
  if(area==='diagnostics'){setArchiveOpen(false);mountDiagnostic(true);panel('Диагностика DME31');return}
  if(area==='autotune'){panel('Поправки по смеси');return}
  panel('');setSection(area)
 }
 const signal={linked,running,frame:!!f,receipt:!!ecuRpm||!!ecuIo||fresh.length>0,pair:!!view.pair,run:view.run,busy}
 const mainState=shellState({...signal,archive:archiveOpen,archivePin:archiveIndex>=0,engineModel:false,engineOn:false})
 const activeLayout=layouts.book[workspaceArea].current,diagnosticLayout=layouts.book.diagnostics.current
 const dividerProps=(side:'catalog'|'meters')=>({side,width:mapLayout[side],change:(value:number)=>layouts.change('maps',{[side]:value})})
 const tsv=()=>TableOps.tsv(grid.slice(r0,r1+1).map(g=>g.slice(c0,c1+1).map(String)))
 const linkActive=!!link&&(link.state==='ONLINE'||link.state==='READ_ONLY')
 const kw71Live=Object.values(telemetry).some(v=>v?.source==='ЭБУ · KW71')
 const sourceLabel=linkActive?(link!.source==='VIRTUAL_MODEL'?'Модель · K-line':'ЭБУ · K-line'):kw71Live?'Стоковый ЭБУ · чтение':running?'Виртуальный стенд':linked?'Новый сеанс':'Офлайн-редактор'
 const unsavedCount=linkActive?(link!.differs??0):changed.length
 const logging=running||linkActive||kw71Live
 const [nowTick,setNowTick]=useState(0)
 useEffect(()=>{if(!logging)return;const t=setInterval(()=>setNowTick(Date.now()),1000);return()=>clearInterval(t)},[logging])
 const [logSince,setLogSince]=useState(0)
 useEffect(()=>{if(logging)setLogSince(Date.now());else setLogSince(0)},[logging])
 const elapsed=logSince&&nowTick>logSince?Math.floor((nowTick-logSince)/1000):0
 const clockText=String(Math.floor(elapsed/60)).padStart(2,'0')+':'+String(elapsed%60).padStart(2,'0')
 const gauges=gaugeValues(f,ecuIo,telemetry,autotune.wideband)
 const alarmsNow=activeAlarms(gauges,dash.alarms)
 const changedList=useMemo(()=>changedCells(stock,bytes,maps),[bytes])
 const mapLocked=guards.locked.includes(id)
 const scaleProof=scale?(scale.proof==='XDF_HYPOTHESIS'?'hypothesis':'proven'):'raw'
 async function compareWith(kind:string){
  if(kind==='stock'){setCmp(stock);setCompare('Сток B25');toggle(false);return}
  if(kind==='saved'){setCmp(saved);setCompare('Сохранённый проект');toggle(true);return}
  if(kind==='ram'){
   const r=await klineCommand('project')
   if(!r.ok){notify(r.error||'ОЗУ недоступно');return}
   try{setCmp(applyPatch(stock,r.data.patch));setCompare('ОЗУ ЭБУ');toggle(true);notify('ОЗУ ЭБУ прочитано для сравнения')}catch(e){notify((e as Error).message)}
   return
  }
  choose('compare')
 }

 return <><main className={(light?'classic':'night')+' studioMain'+(section==='expert'?' rdExpertMode':'')} inert={engine&&!popup}
  data-workspace-area={workspaceArea} data-workspace-view={activeLayout.view} data-workspace-density={activeLayout.density}>
 <header className="studioHeader rdTop" data-studio-chrome="header">
  <StudioBrand compact/>
  <div className="rdStatus" role="group" aria-label="Состояние сеанса">
   <button type="button" className="rdPill rdSource" title="Новый сеанс: источник, порт, проверка прошивки, режим" onClick={()=>setSessionOpen(true)}><Glyph d="M2 6h16v8H2ZM6 10h2m3 0h3"/>{sourceLabel}<small>▾</small></button>
   <span className="rdPill" data-link-state={linkActive?'online':'off'} title={klineStatus}><i className={'rdDot '+(linkActive?'ok':running?'acc':'')}/>{linkActive?<><b>На связи</b> {link!.source==='VIRTUAL_MODEL'?'модель протокола':'K-line'} · {link!.state==='ONLINE'?'онлайн-правка':'только чтение'}</>:running?<><b>Стенд</b> виртуальный ЭБУ</>:'Нет связи с ЭБУ'}</span>
   <span className="rdSpacer"/>
   <span className={'rdPill'+(unsavedCount?' rdUnsaved':'')} data-unsaved={unsavedCount}><i className={'rdDot '+(unsavedCount?'warn':'')}/>{linkActive?'ОЗУ ≠ ПЗУ: '+(link!.differs??'—')+' байт':'Не записано в ПЗУ: '+changed.length+' '+plural(changed.length,'ячейка','ячейки','ячеек')}</span>
   <button type="button" className="rdBtn" onClick={()=>setRomOpen(true)}>Записать в ПЗУ</button>
   <span className="rdSep"/>
   <button type="button" className={'rdBtn'+(logging?' rec':' ghost')} onClick={()=>goArea('logs')} title="Журнал сеанса и архив заездов"><i className={'rdDot '+(logging?'rec':'')}/>Журнал{logging?' '+clockText:''}</button>
   <button type="button" className={'rdPill'+(alarmsNow.length?' rdUnsaved':'')} aria-label={'Ошибки и тревоги: '+alarmsNow.length} title={alarmsNow.length?alarmsNow.join('\n'):'Тревог нет. Коды ошибок ЭБУ — в «Диагностике»'} onClick={()=>goArea('diagnostics')}><Glyph d="M10 2 19 18H1ZM10 8v4m0 3v.5"/>{alarmsNow.length||'0'}</button>
   {themeSwitch}{linked&&<button className={running?'stop':'run'} disabled={busy||diagActive&&!running} title={diagActive?'Сначала отключите диагностику':undefined} onClick={()=>power()}>{running?'■  Стоп стенда':'▶  Пуск стенда'}</button>}
  </div>
  <StudioNav area={currentSection} go={goArea}/>
 </header>
 <nav className="bar studioActionRail" aria-label="Файлы и инструменты проекта" data-studio-chrome="actions">
  <input hidden ref={file} type="file" onChange={e=>{if(e.target.files?.[0])read(e.target.files[0])}}/>
  <div className="studioActionGroup" role="group" aria-label="Проект">
   <button onClick={()=>choose('project')}><Glyph d="M2 15V4h6l2 2h7v3M2 16l3-7h14l-3 7Z"/>Открыть</button><button onClick={save}><Glyph d="M3 3h11l3 3v11H3ZM6 3v5h7V3M6 17v-6h8v6"/>Сохранить{dirty?' •':''}</button>
   <button onClick={saveBin}><Glyph d="M3 12v5h14v-5M10 2v11m-4-4 4 4 4-4"/>Экспорт BIN</button><button onClick={()=>choose('compare')}><Glyph d="M2 4h6v12H2ZM12 4h6v12h-6ZM10 2v16"/>Сравнить…</button>
  </div><div className="studioActionGroup" role="group" aria-label="XDF">
   <button onClick={()=>choose('xdf')}>Импорт XDF</button><button onClick={()=>download('B25_Studio.xdf',linearXdf(book.defs))}>↓ XDF</button>
  </div><div className="studioActionGroup" role="group" aria-label="Изменения">
   <button disabled={!back.length} onClick={()=>history(true)}>↶ Отмена</button><button disabled={!forward.length} onClick={()=>history(false)}>↷ Повтор</button>
   {archiveOpen&&<button aria-pressed={false} onClick={()=>goArea('maps')}>Редактор</button>}
  </div>
  <div className="space"/>
  <div className="studioActionGroup" role="group" aria-label="Подключения">
   <KlineConnect id={id} bytes={bytes} onStatus={setKlineStatus} onView={setLink} apply={(mapId,data)=>{const map=maps[mapId-1];if(!map||data.length!==map.rows*map.cols||!data.every(v=>Number.isInteger(v)&&v>=0&&v<=255))throw Error("Неполное тело карты");setBytes(previous=>{const next=previous.slice();next.set(data,map.dataAddr);return next})}}/>
   <Kw71Connect/>
  </div>
  <LayoutMenu area={workspaceArea} layouts={layouts}/>
  <div className="panelTools studioDisplayTools" role="group" aria-label="Панели карт">
   {['Каталог карт','График каналов','Приборы VM'].map((name,i)=><button key={name} title={name} aria-label={name} aria-pressed={i===0?catalogVisible:i===1?plotShown:metersVisible} disabled={i!==1&&mapLayout.view==='focus'} onClick={()=>changeLayoutPanel(i)}><Glyph d={'M2 3h16v14H2Z '+['M8 3v14M4 6h2M4 9h2M4 12h2','M2 12h16M4 9l4-3 4 3 4-4','M12 3v14M14 6h2M14 9h2M14 12h2'][i]}/></button>)}
  </div>
  <button className="tool" onClick={()=>panel('Поиск карт')}>Поиск карт</button>
  <details className="studioExtra"><summary>Ещё ▾</summary><div>
   {['Проект','Редактор XDF','Диностенд','О программе'].map(t=><button type="button" key={t} onClick={e=>{
     e.currentTarget.closest('details')?.removeAttribute('open');panel(t)
    }}>{t==='О программе'?'Справка':t}</button>)}
  </div></details>
  <button className={changed.length?'gold':''} onClick={()=>panel('Правки')}>Правки · {changed.length}</button>
 </nav>
 <div className="rdLogger" hidden={!archiveOpen}><ArchiveLogger visible={archiveOpen} onLocate={openArchiveCell}/>{archiveOpen&&<LogAutoTune goAutoTune={()=>goArea('autotune')}/>}</div>
 {section==='dash'&&!archiveOpen&&<Dashboard values={gauges} config={dash}/>}
 {section==='expert'&&<ExpertPage bytes={bytes} link={link} tools={[
  {name:'Паспорт ЭБУ',note:'Адреса карт, полей и ДМРВ',run:()=>panel('Паспорт ЭБУ')},
  {name:'Карта → мотор',note:'Предпросмотр влияния правки F0FC на двух VM',run:()=>panel('Карта → мотор')},
  {name:'Лаборатория карты',note:'Исследование влияния отдельной карты',run:()=>panel('Лаборатория карты')},
  {name:'Калибровки A/B',note:'Сопоставление калибровок XDF A/B',run:()=>panel('Калибровки A/B')},
  {name:'HEX',note:'Байты образа и сравнение BIN',run:openHex},
  {name:'Поиск карт',note:'Поиск по шаблону байтов',run:()=>panel('Поиск карт')},
  {name:'Редактор XDF',note:'Шкалы, единицы и подписи',run:()=>panel('Редактор XDF')},
  {name:'Покрытие карт',note:'Архив чтений виртуального B25',run:()=>panel('Покрытие карт')},
  {name:'Проект',note:'Снимки RAW и заметки',run:()=>panel('Проект')},
  {name:'Диностенд',note:'Журнал виртуального диностенда',run:()=>panel('Диностенд')},
  {name:'Оси карты',note:'Точки осей текущей карты: RAW и единицы',run:()=>setAxisOpen(true)}
 ]}><p className="rdNote" style={{padding:'0 14px 14px'}}>Подключения для инженеров: «Подключение» (Zero Cal, полный протокол) и «Стоковая прошивка · KW71» — на панели проекта сверху.</p></ExpertPage>}
 <div hidden={archiveOpen||!(section==='maps'||section==='live')} className={'desk workspaceDesk'+(catalogVisible?'':' noTree')+(plotShown?'':' noPlot')+(metersVisible?'':' noMeters')}
  style={{'--studio-catalog-width':mapLayout.catalog+'px','--studio-meters-width':mapLayout.meters+'px'} as React.CSSProperties}>
  <aside className="maps-catalog" aria-label="Каталог калибровок"><div className="maps-catalog-heading"><div><span className="maps-kicker">Калибровки</span><strong>Каталог B25</strong></div><span className="maps-count">{maps.length} карт · {scalars.length} полей</span></div>
   <div className="seg">{side.map((v,i)=><button key={v} className={page===i?'on':''} onClick={()=>{setPage(i);setKnown(false);search('')}}>{v}{i===2?' '+view.hits.length:''}</button>)}</div>
   <div className="find"><input type="search" aria-label="Найти карту по имени или адресу" value={query} placeholder="Карта, адрес, №…" onChange={e=>search(e.target.value)}/>{page!==1&&<label><input type="checkbox" checked={known} onChange={e=>setKnown(e.target.checked)}/> Только изменённые</label>}</div>
      {page===0&&(!q||['дмрв','maf','lmm','ebfc','6bfc','256','расходомер'].some(x=>x.includes(q)))&&<button className="mafTreeButton" aria-pressed={mafOpen} onClick={()=>{auto(false);setArchiveFocus(null);setMafOpen(true)}}>ДМРВ · 256×1 <code>EBFC</code></button>}
   <div className="tree">
   {page===1?scalars.filter(a=>(a[0]+a[1]).toLowerCase().includes(q)).map(([a,title,width,v])=><button key={a} title={title+' · '+width+' Б'} onClick={()=>{toggle(false);scope(parseInt(a,16)-32768);panel('Сравнение BIN')}}><code>{a}</code><span>{title}</span><small>{v}</small></button>):
   allGroups.map(group=>{const arr=list.filter(a=>a.category===group);return !!arr.length&&<details key={group} open><summary>{groups[group]||group} <small>{arr.length}</small></summary>
   {arr.map(a=>{const hit=view.hits.find(z=>z[0]===a.index)
    return <button title={h(a)+(a.legacy?' • историческая подпись':'')} aria-current={!mafOpen&&id===a.index} className={(!mafOpen&&id===a.index?'picked':'')+(guards.locked.includes(a.index)?' rdLocked':'')} key={a.index} onClick={()=>pick(a.index)}>
    <code>{a.tag}</code><span>{h(a)}</span><small className={hit?'green':''}>{hit?hit[7]+'/с':a.rows+'×'+a.cols}</small></button>})}</details>})}
   {page!==1&&!list.length&&<p>{page===2?'Нет текущих чтений VM':'Совпадений нет'}</p>}
   </div><button className="arch" onClick={()=>panel('Покрытие карт')}>Архив B25 · 61 из 99 карт ↗</button>
  </aside>
  <PanelDivider {...dividerProps('catalog')} visible={catalogVisible}/>
  <article className="maps-editor" aria-label="Редактор карт">
   {section==='live'&&<div className="rdLiveBanner" role="status" aria-label="Онлайн-настройка"><i className={'rdDot '+(linkActive?'ok':running?'acc':'')}/>
    {linkActive?<span><b>{link!.state==='ONLINE'?'Онлайн-правка ОЗУ':'Только чтение'}</b> · правьте тело карты и отправляйте кнопкой «Записать → прочитать → сравнить» в окне «Подключение».</span>
     :running?<span><b>Виртуальный стенд</b> · рабочая точка и след показаны на карте; педаль и нагрузка — справа.</span>
     :<span><b>Нет источника</b> · подключите ЭБУ или запустите виртуальный стенд.</span>}
    <span className="space"/><button className="rdBtn pri" onClick={()=>setSessionOpen(true)}>Новый сеанс…</button>
    <label className="rdCheck"><input type="checkbox" disabled={!running} checked={follow} onChange={e=>auto(e.target.checked)}/> Следовать за рабочей точкой (F)</label></div>}
   {mafOpen?<MafPanel frame={f} close={()=>setMafOpen(false)}/>:<>
   <div className="tabs" role="group" aria-label="Открытые карты">{open.map(i=><div className={id===i?'sel':''} key={i}><button aria-pressed={i===id} title={h(maps[i-1])} onClick={()=>pick(i)}>{maps[i-1].tag}</button>{open.length>1&&<button aria-label={'Закрыть '+maps[i-1].tag} onClick={()=>{const next=open.filter(a=>a!==i);tabs(next);if(i===id)pick(next.at(-1)!)}}>×</button>}</div>)}</div>
   <div className="caption maps-heading"><code className="maps-id" title="Адрес заголовка карты">{m.tag}</code><div className="maps-name"><h2 title={h(m)}>{h(m)}</h2><small>{labels[id]?'Подпись XDF':m.legacy?'Историческая подпись':'Каталог B25'} · {m.rows} × {n} · 8 бит · {hex(offset+32768)}–{hex(offset+32768+rows*n-1)}</small></div>
    <div className="seg" role="group" aria-label="Представление карты">{['Таблица','2D','3D','Вместе'].map(s=><button key={s} disabled={s==='3D'&&one} aria-pressed={mode===s} className={mode===s?'on':''} onClick={()=>show(s)}>{s}</button>)}</div></div>
   {archiveIndex>=0&&archiveFocus?<div className="archiveLocator" aria-label="Архивное чтение карты">
    <b>АРХИВ · F0FC</b><span>Заезд {archiveFocus.capture} · {archiveFocus.side==='control'?'контроль':'опыт'} · {archiveFocus.t.toFixed(3)} с · окно {archiveFocus.slot}</span>
    <code>CPU {hex(archiveFocus.address)} · {archiveFocus.raw} RAW · run {archiveFocus.run.slice(0,8)}</code>
    <span>Данные файла, не LIVE</span><span className="space"/>
    <button onClick={showArchive}>К журналу</button><button onClick={()=>setArchiveFocus(null)}>Снять отметку</button>
   </div>:<div className="trackingBar" aria-label="Трекинг карты">
    <span data-origin={vhit?'read':!stockShown?'draft':'none'} className={'maps-evidence '+(vhit?'trackLiveBadge':'')}>{vhit?'Чтение VM · '+hex(vhit.address)+' · '+vhit.raw+' RAW · R'+(1+Math.floor(lit/n))+' C'+(1+lit%n):!stockShown?'Трекинг скрыт: VM читает сток, открыт черновик':f?'Нет свежего чтения этой карты':'Нет свежих данных VM'}</span>
    {operating&&<small className="maps-position" title="Расчёт по кодам осей в конце окна, не адрес чтения">Позиция по RAM</small>}
    <span className="space"/>
    <label><input type="checkbox" checked={trailOn} onChange={e=>setTrailOn(e.target.checked)}/> След</label>
    <select aria-label="Длительность следа" value={decay} disabled={!trailOn} onChange={e=>setDecay(+e.target.value)}>{[1,3,5].map(a=><option key={a} value={a}>{a} с</option>)}</select>
    <small className="trackLegend">{trailCells.size?(f?'История сеанса: ':'История · VM не активна: ')+trailCells.size:'История: —'}</small>
   </div>}
   <div className={'mapUnits'+(scaleMode==='xdf-file'||scale?.proof==='XDF_HYPOTHESIS'?' maps-xdf-source':'')} data-scale-proof={scaleProof}>
    <span className={'rdProv'+(scaleProof==='proven'?'':' h')} title={scaleHint}><i/>{scaleProof==='proven'?'Шкала подтверждена':scaleProof==='hypothesis'?'Шкала XDF · гипотеза':'RAW · шкала не доказана'}</span>
    <span className="rdProv" title={yAxis.source}><i/>{yAxis.label}</span><label>Отображение <select aria-label="Шкала карты" value={scaleMode} onChange={e=>chooseView(e.target.value as ViewMode)}>{modes.map(k=><option key={k} value={k}>{viewLabel[k]}</option>)}</select></label>
    <span className="maps-units-chip" title={deltaTable?'Разность байтов таблицы относительно базы: '+compare:scaleHint}>{deltaTable?'Δ RAW':valueUnit}</span><small className="scaleInfo">{scaleHint}</small>
    <span className="space"/><div className="colorKey" title={'Диапазон карты · '+valueUnit}><b>{showValue(lo)}</b><i style={{background:'linear-gradient(to right,'+[0,.2,.4,.6,.8,1].map(t=>mapPaint(t,palette,true,true)).join(',')+')'}}/><b>{showValue(hi)}</b></div>
    <select aria-label="Палитра карты" value={palette} onChange={e=>paint(e.target.value as MapPalette)}><option value="spectrum">Спектр</option><option value="blue">Синяя</option><option value="mono">Моно</option></select></div>
   <div className="editing bar maps-edits" role="group" aria-label="Редактирование выделения в RAW"><span className="maps-op"><small>RAW</small><select value={op} aria-label="Операция" onChange={e=>action(e.target.value)}><option>=</option><option>+</option><option>%</option></select>
   <input ref={rawInput} onFocus={()=>auto(false)} aria-label="Значение RAW" value={input} onChange={e=>enter(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&!e.nativeEvent.isComposing){edit('change');table.current?.focus({preventScroll:true})}else if(e.key==='Escape'){e.stopPropagation();enter(String(bytes[at]));table.current?.focus({preventScroll:true})}}}/><button className="apply" onClick={()=>edit('change')}>Применить</button></span>
   <span title={canInterpolate?'Заполнить внутренние ячейки между краями выделения':'Для интерполяции нужно не меньше 3 ячеек по одной оси'}><button disabled={!canInterpolate} onClick={()=>edit('interp')}>Интерполяция</button></span>
   <button title="Сгладить выделение, используя соседние значения" disabled={rows*n===1} onClick={()=>edit('smooth')}>Сгладить</button>
   <button onClick={()=>edit('reset')}>Вернуть сток</button>
   <span className="maps-history" role="group" aria-label="История локального черновика"><button title="Отменить правку (Ctrl+Z)" aria-label="Отменить правку" disabled={!back.length} onClick={()=>history(true)}>↶</button><button title="Повторить правку (Ctrl+Y)" aria-label="Повторить правку" disabled={!forward.length} onClick={()=>history(false)}>↷</button></span><span className="space"/>
   <button aria-pressed={delta} className={delta?'on':''} title={compare} onClick={()=>showDelta(!delta)}>Δ RAW</button></div>
   <div className="rdGuardBar" role="group" aria-label="Защита правок и сравнение">
    <button type="button" aria-pressed={mapLocked} onClick={()=>setGuards(toggleLock(guards,id))} title="Запретить правки этой карты">{mapLocked?'🔒 Карта заблокирована':'Заблокировать карту'}</button>
    <label>Макс. шаг <input aria-label="Максимальный шаг правки, RAW" inputMode="numeric" value={guards.maxStep||''} placeholder="нет" onChange={e=>{const v=Number(e.target.value||0);if(Number.isInteger(v)&&v>=0&&v<=255)setGuards({...guards,maxStep:v})}}/> RAW</label>
    <label>Сравнить с <select aria-label="Сравнить с" value={compare==='Сток B25'?'stock':compare==='Сохранённый проект'?'saved':compare==='ОЗУ ЭБУ'?'ram':'file'} onChange={e=>void compareWith(e.target.value)}>
     <option value="stock">Стоком</option><option value="saved">Сохранённым проектом</option><option value="ram" disabled={!linkActive}>ОЗУ ЭБУ</option><option value="file">{compare!=='Сток B25'&&compare!=='Сохранённый проект'&&compare!=='ОЗУ ЭБУ'?compare:'Другим BIN…'}</option></select></label>
    <button type="button" onClick={()=>setAxisOpen(true)}>Оси</button>
    <span className="space"/><small title="Горячие клавиши в таблице">+ / − шаг · I интерполяция · S сглаживание · F следование · Ctrl+Z отмена</small>
   </div>
   <div className={'work '+(mode==='Вместе'?'dual':'')}>
    {(mode==='Таблица'||mode==='Вместе')&&<div className="grid" ref={table} role="grid" aria-label={'Ячейки карты '+m.tag+' · '+(deltaTable?'Δ RAW':valueUnit)} aria-describedby="maps-grid-help" aria-activedescendant={cursorId(end)} aria-multiselectable="true" tabIndex={0} onKeyDown={gridKey} onPointerMove={gridDrag} onPointerUp={gridRelease} onPointerCancel={gridRelease} onLostPointerCapture={gridRelease} onCopy={e=>{e.preventDefault();e.clipboardData.setData('text/plain',tsv())}} onPaste={e=>{e.preventDefault();paste(e.clipboardData.getData('text'))}}>
     <div key={id} className="matrix traceMatrix" role="presentation" style={{gridTemplateColumns:'minmax(36px,1.2fr) repeat('+n+',minmax(25px,1fr))',gridTemplateRows:'repeat('+(rows+1)+',minmax(13px,1fr))'}}>
      <div className="maps-row" role="row"><div className="axis" role="columnheader">{yAxis.short}{one?'':'/'+xAxis.short}</div>
      {gridCols.map(k=><div role="columnheader" key={k} className={lit>=0&&k===lit%n?'axis hotAxis':'axis'} title={one?valueUnit:xAxis.source}>{one?(deltaTable?'Δ RAW':valueUnit):xAxis.values[k]}</div>)}</div>
      {gridRows.map(r=><div className="maps-row" role="row" key={r}><div role="rowheader" className={lit>=0&&r===Math.floor(lit/n)?'axis hotAxis':'axis'} title={yAxis.source}>{yAxis.values[r]}</div>
       {gridCols.map(c=>{const i=r*n+c,idx=offset+i,v=bytes[idx],d=v-cmp[idx],trailHit=trailOn?trailCells.get(i):undefined
       return <div key={c} id={cursorId(i)} role="gridcell" aria-selected={cells.has(cellKey({r,c}))} data-active={i===end?'true':undefined} data-i={i} data-archive-pin={archiveIndex===i?hex(idx+32768):undefined} title={'CPU '+hex(idx+32768)+' · RAW '+v+ (scale?' · '+showValue(v)+' '+valueUnit:'')+' · '+compare+' RAW '+cmp[idx]+(trailHit?' · История VM; последнее чтение '+(trailHit.tick/8000000).toFixed(3)+' с':'')} className={'cell '+(cells.has(cellKey({r,c}))?'chosen ':'')+(stock[idx]!==v?'edit ':'')+(archiveIndex===i?'archivePin':lit===i?'lit':trailHit?'trailCell':'')} style={{...trailHit?{'--heat':strength(trailHit.tick,trailHit.count)}:{},background:delta?(light?(d===0?'#f3f6fa':d<0?'#ffb4ab':'#93e6cc'):(d===0?'#1c2837':d<0?'#7f4249':'#126461')):tint((v-lo)/Math.max(1,hi-lo))}}
        onPointerDown={e=>{
         if(e.button!==0||!e.isPrimary)return
         e.preventDefault();auto(false);move(i,e.shiftKey);table.current?.focus({preventScroll:true})
         drag.current={pointer:e.pointerId,last:i};e.currentTarget.setPointerCapture(e.pointerId)
        }} onDoubleClick={focusRaw}>
       {delta?(d>0?'+':'')+d:showValue(v)}{lit===i&&<i className="traceHead" aria-hidden="true"/>}{lit!==i&&trailHit&&<i className="trailDot" aria-hidden="true"/>}</div>})}</div>)}

      {operating&&<OperatingOverlay trail={track} cols={n} rows={rows} decay={decay} showTrail={trailOn}/>}
     </div>
    </div>}
    {mode!=='Таблица'&&<div key={mode+resize+id+scaleMode} className="chart" data-maps-row={plot?undefined:plotRow+1} data-maps-curve-read={plot||curveLive<0?undefined:curveLive+1}>{plot?<Surface3D grid={grid.map(line=>line.map(v=>convert(v,scale)))} xLabels={xAxis.values} yLabels={yAxis.values} xName={xAxis.label} yName={yAxis.label} zUnit={valueUnit} scheme={palette} light={light} selectedCell={{r:row,c:col}} trail={dots} livePoint={lit<0?null:{x:lit%n,y:Math.floor(lit/n)}}/>:<Curve2D light={light} values={chart.map(v=>convert(v,scale))} compareValues={refCurve} labels={one?yAxis.values:xAxis.values} xLabel={(one?yAxis.label:xAxis.label)+(one?'':' · строка '+(plotRow+1))} yUnit={valueUnit} highlightIndex={one?row:plotRow===row?col:-1} liveIndex={curveLive} trail={dots.filter(p=>one||p.y===plotRow).map(p=>({i:one?p.y:p.x,a:p.a}))}/>}</div>}
   </div>
   <div className="strip maps-selection"><span className="maps-cell-index" title="Строка и столбец выделенной ячейки">R{row+1} · C{col+1}</span><code>CPU {hex(at+32768)} / BIN {hex(at)}</code><span>RAW <b>{bytes[at]}</b> · База {cmp[at]}</span>{scale&&<span className="green" title={scale.label}>{showValue(bytes[at])} {valueUnit}</span>}<span>Выделено {cells.size}</span><span className="space"/><span className="maps-keyhelp" id="maps-grid-help" title="Стрелки: переместить курсор. Shift + стрелки или перетаскивание: выделить диапазон. Enter или F2: правка RAW.">Shift + стрелки · F2</span><span className="maps-origin" title="Источник значений таблицы; операции не отправляются в ЭБУ">{stockShown?'Сток B25':'Локальный черновик'}</span><span className={vhit?'green':''}>{vhit?'VM '+hex(vhit.address)+' · '+vhit.count+' чт. за окно':'VM —'}</span></div>
   <Timeline samples={vm.samples} vm={active} live={!!f} save={vm.save}/>
   </>}
  </article>
  <PanelDivider {...dividerProps('meters')} visible={metersVisible}/>
  <aside className="right">
   <div className="bar"><button onClick={openEngine}>Стенд M50B25 ↗</button><span className="space"/><small>Виртуальный стенд</small></div>
   <div className="scroll"><div className="meter"><small>ОБОРОТЫ МОДЕЛИ</small><div><b>{f?Math.round(f.rpm):'—'}</b> об/мин</div><div className="track"><i style={{width:(f?f.rpm/68:0)+'%'}}/></div>
   <div className="pair mainMaf" title="Расчётное напряжение датчика, не ответ ЭБУ">ДМРВ модели <code>{f?f.model.mafV.toFixed(3)+' В':'—'}</code></div>
   <div className="state">{view.state}</div>
   <div className="pair">ОЖ модели <code>{f?f.ect.toFixed(1)+' °C':'—'}</code></div>
   <div className="pair">Время VM <code>{f?(f.tick/8e6).toFixed(2)+' с':'—'}</code></div></div>
   <DeskControls running={running&&!view.pair&&!frostUi} busy={busy} enabled={!archiveOpen&&!archiveFocus&&!engine&&!tools&&!view.pair&&!frostUi} staged={staged} run={view.run} send={send} frame={f} crank={()=>call('crank/'+view.run)}/>
   <label className="deskFollow"><input type="checkbox" disabled={!running} checked={follow} onChange={e=>auto(e.target.checked)}/> Следовать за картой</label>
   <div className="bar"><strong>Датчики модели</strong><span className="space"/><small>не ответ ЭБУ</small></div>
   <div className="sensorValues">
   <div className="pair">ДПДЗ <code>{f?f.model.tpsV.toFixed(3)+' В':'—'}</code></div>
   <div className="pair">Лямбда-зонд <code>{f?f.model.o2.toFixed(3)+' В':'—'}</code></div>
   <div className="pair">Воздух на впуске <code>{f?f.air.toFixed(1)+' °C':'—'}</code></div></div>
   <div className="bar"><strong>Наблюдение VM</strong><span className="space"/><small>Снимок RAM · не ответ DIS</small></div>
   <div className="sensorValues"><div className="pair" data-id="ecu-rpm-sidebar" title="Свежий снимок RAM виртуального B25: CD × 40. Не штатный ответ диагностики.">Обороты ЭБУ (VM RAM) <code>{ecuRpm?ecuRpm.rpm+' об/мин':'—'}</code></div>
   <div className="pair" data-id="ecu-fuel-sidebar" title="Снимок RAM виртуального B25: расчётное слово впрыска, не длительность импульса">Слово впрыска 44D8 <code>{ecuIo?ecuIo.fuelRaw+' RAW':'—'}</code></div>
   <div className="pair" data-id="ecu-angle-sidebar" title="Снимок RAM виртуального B25: AE × (−0,75) + 78; не фронт катушки">Расчётный угол AE <code>{ecuIo?ecuIo.angleDegrees.toFixed(2)+'°':'—'}</code></div>
   <div className="pair" title="RAM не подтверждает срабатывание драйверов">Импульсы форсунок и катушек <code>Не наблюдаются</code></div></div>
   <div className="bar"><strong>RAM · HEX</strong><span className="space"/><small>405 VM</small></div>
   <div className="ram">{ram.map((a,k)=><div key={a}>{a}<b>{f?hex(f.ram[k],2):'—'}</b></div>)}</div>
   <div className="bar"><strong>Чтения VM</strong><span className="space"/><small>{view.hits.length} карт</small></div>
   <div className="hist">{view.history.length?<><small>{f?'Последние события':'История сеанса'} · {view.run?.slice(0,8)}</small>{view.history.map(([a,t,pc,addr,v],i)=><button key={i} title={'PC '+hex(pc)+' · Такт '+t} onClick={()=>openCell(addr-32768)}><code>{maps[a-1].tag}</code><span>{hex(addr)}</span><b>{v}</b></button>)}</>:<p>Здесь появятся фактические чтения виртуального 405.</p>}</div></div>
  </aside>
 </div>
 {(section==='maps'||section==='live'||section==='dash')&&!archiveOpen&&<GaugeStrip values={gauges} alarms={dash.alarms} keys={dash.pages[0]?.gauges.length?dash.pages[0].gauges:['rpm','load','lambda','ignition','injection','coolant','intake','battery','iac','knock']}/>}
 <footer className="studioFooter"><span className="klineFooter" role="status">{klineStatus}</span><StudioStatus state={mainState} changes={changed.length} compare={compare} dirty={dirty}/>
  {diagActive&&<button type="button" className="studioDiagActive" data-diagnostic-workspace="active" onClick={()=>goArea('diagnostics')}>{diagPhase==='WAIT'?'DIS · операция выполняется':diagnosticsOpen?'DIS · сеанс открыт':'Вернуться: DIS · сеанс открыт'}</button>}
 </footer>
 {note&&<div className="toast" role="status" onClick={()=>notify('')}>{note}</div>}
 <NewSession open={sessionOpen} close={()=>setSessionOpen(false)} linked={linked} link={link} changed={changedList} bytes={bytes} benchRunning={running} startBench={()=>{if(!running)power()}}/>
 <WriteRomDialog open={romOpen} close={()=>setRomOpen(false)} changed={changedList} download={()=>{download('B25_ROM_32K.bin',corrected(bytes));mark(bytes);notify('Образ для ПЗУ сохранён · '+changedList.length+' '+plural(changedList.length,'ячейка','ячейки','ячеек'))}}/>
 <AxisEditor open={axisOpen} close={()=>setAxisOpen(false)} map={m} axisLabels={{x:xAxis.values.map(String),y:yAxis.values.map(String),xName:xAxis.label,yName:yAxis.label}}/>
 {diagnosticMounted&&<div className="shade studioDiagnosticShade" hidden={!diagnosticsOpen} inert={!diagnosticsOpen}
   data-workspace-view={diagnosticLayout.view} data-workspace-density={diagnosticLayout.density} onMouseDown={e=>{if(e.target===e.currentTarget)closePanel()}}>
  <section ref={diagnosticDialog} tabIndex={-1} className="dialog disWindow" role="dialog" aria-label="Диагностика DME31">
   <div className="bar studioDiagnosticHeader"><strong>Диагностика DME31</strong>
    {diagPhase==='OPEN'&&<small>Сеанс остаётся активным после сворачивания. Для завершения нажмите «Отключиться».</small>}
    <div className="space"/><LayoutMenu area="diagnostics" layouts={layouts}/><button type="button" onClick={closePanel}>Свернуть</button>
   </div>
   <div className="inside"><Dme31 view={view} linked={linked} catalog={window.MO.dme31Catalog} startBlocked={running||busy} onWorkspaceActivity={setDiagPhase}/></div>
  </section>
 </div>}
 {tools&&!diagnosticsOpen&&<div className="shade" onMouseDown={e=>{if(e.target===e.currentTarget)closePanel()}}><section className={tools==='Карта → мотор'?'dialog fuelWindow':tools==='Поправки по смеси'?'dialog mixtureWindow':tools==='Калибровки A/B'?'dialog calibrationWindow':tools==='Паспорт ЭБУ'?'dialog ecuExplorerDialog':tools==='Лаборатория карты'?'dialog mapImpactDialog':'dialog'} role={namedDialog?'dialog':undefined} aria-label={namedDialog?tools:undefined}>
  <div className="bar"><strong>{tools}</strong><div className="space"/><button onClick={closePanel}>Закрыть ×</button></div><div className="inside">
  {tools==='Карта → мотор'&&<FuelLab vm={diagActive?{...vm,busy:true}:vm}/>}
  {tools==='Поправки по смеси'&&<MixtureCorrections/>}
  {tools==='Калибровки A/B'&&<CalibrationReview/>}
  {tools==='Паспорт ЭБУ'&&<EcuExplorer onLocate={openPassportEntry}/>}
  {tools==='Лаборатория карты'&&<MapImpactLab/>}
  {tools==='Подключение VM'&&<><h3>Открыт автономный редактор</h3><p>Для работы с виртуальным 405 запустите MotronicStudio2.exe из распакованного комплекта Windows. Нажмите «Пуск стенда» в открывшейся вкладке. Проект можно перенести через «Сохранить» и «Открыть».</p></>}
  {tools==='О программе'&&<><h3>Motronic Studio 2.0 · Alpha 6 · кандидат</h3><p>Редактор профиля 7951. Подтверждённая ось CD показана в об/мин. Для отдельных карт шкалы XDF доступны как гипотезы; редактирование и буфер обмена используют только RAW. Исторические подписи и названия из XDF требуют проверки. Studio XDF сохраняет линейные шкалы, единицы, названия и описания. Из стороннего XDF импортируются названия и поддерживаемые формулы ячеек для совпавших карт. Шкала из файла помечена как неподтверждённая и не меняет RAW и работу ЭБУ. В проект JSON входят также снимки RAW и заметки.</p>
  <p>Выделите прямоугольник мышью или с Shift. Ctrl+C и Ctrl+V работают с таблицами. Двойной щелчок переводит фокус на ввод RAW. Доступны замена, прибавление, процент, интерполяция и сглаживание. Ctrl+Z и Ctrl+Y отменяют и повторяют правки.</p>
  <p>Кнопка «Сохранить» выгружает JSON. «Экспорт BIN» создаёт копию 32 КБ с пересчётом CAL. Сравнение и счётчик правок работают до пересчёта. Все изменения остаются в проекте. Подключения к автомобилю нет.</p>
  <p>Янтарная рамка обозначает выделение, яркая салатовая ячейка показывает последнее чтение штатного B25 за окно 40 мс. Голубые отметки показывают историю. Стенд не получает изменения редактора. До первого пуска график воспроизводит архив DME31. В режиме VM график показывает данные модели. CSV содержит до 12 000 наблюдений интерфейса. Для остановки закройте локальный сервер.</p>
  <p>Операции над таблицами, сравнение и поиск карт • MacTuner © 2026 leonsuv, MIT. React © Meta Platforms, Inc. Лицензии включены в Studio.html.</p></>}
  {tools==='Правки'&&<><h3>История правок · {edits.length}</h3>
   {edits.length?<div className="rdHistory" aria-label="История правок">{edits.slice().reverse().map((e,i)=><div key={i}><span>{e.at}</span><b>{e.map}</b><span>{e.label}</span><span>{e.cells} яч.</span></div>)}</div>:<p>Правок в этом сеансе ещё не было.</p>}
   <p>Защита: {guards.maxStep?'шаг не больше '+guards.maxStep+' RAW':'шаг не ограничен'} · заблокировано карт: {guards.locked.length}{guards.locked.length?' ('+guards.locked.map(i=>maps[i-1]?.tag).join(', ')+')':''}</p>
   <p>Изменено ячеек относительно B25 · {changed.length}</p>{changed.map(i=>{const a=maps.find(z=>z.dataAddr<=i&&z.dataAddr+z.rows*z.cols>i)!;return <button className="diff" key={i} onClick={()=>{pick(a.index);point(i-a.dataAddr);anchor(i-a.dataAddr);enter(String(bytes[i]));panel('')}}>{a.tag}　 CPU {hex(i+32768)}　 {stock[i]} → {bytes[i]}</button>})}</>}
  {tools==='Сравнение BIN'&&<Hex {...source} at={inspect} go={scope} pick={openCell} choose={()=>choose('compare')} reset={()=>{setCmp(stock);setCompare('Сток B25')}}/>}
  {tools==='Редактор XDF'&&<Xdf m={m} raw={bytes[at]} defs={book.defs} set={defs=>{update({...book,defs});panel('');notify('Описание и шкала обновлены · '+m.tag)}}/>}
  {tools==='Проект'&&<Versions book={book} update={update} bytes={bytes} save={save} revert={b=>{replace(b);panel('');notify('Снимок RAW восстановлен. Доступна отмена.')}}/>}
  {tools==='Поиск карт'&&<Finder {...source} defs={book.defs} jump={jump} pick={openCell}/>}
  {tools==='Диностенд'&&<Dyno log={log} set={setLog}/>}
  {tools==='Покрытие карт'&&<><h3>Архив виртуального B25 · 662,04 с</h3><p>6 305 111 чтений байтов в 8 режимах. Отсутствие чтений в этом прогоне не исключает работу карты в других условиях.</p><button onClick={()=>download('B25_coverage.csv',coverage)}>↓ CSV · 792 строки</button>
   <table><thead><tr><th>Карта</th><th>Название</th><th>Байт</th><th>Режимов</th></tr></thead><tbody>{maps.map((a,i)=><tr key={a.tag} onClick={()=>{pick(i+1);panel('')}}><td>{a.tag}</td><td>{h(a)}</td><td>{totals[i].toLocaleString('ru')}</td><td>{evidence.filter(r=>r[8]===a.tag&&+r[11]>0).length}/8</td></tr>)}</tbody></table></>}
  </div></section></div>}
 </main>
 {engineMounted&&<Engine visible={engine} light={light} themeSwitch={themeSwitch} vm={vm} staged={staged} send={send} power={power} pick={openCell} close={()=>{dock(null);display(false)}} popup={popup} dock={dock}
  workspaceLayout={{view:layouts.book.engine.current.view,density:layouts.book.engine.current.density,blockVmStart:diagActive}}
  workspaceNavigation={leave=><><StudioBrand compact/><StudioNav area="engine" docked go={(area:Section)=>{
    if(area==='engine')return
    leave();goArea(area);if(popup)window.focus();if(area!=='diagnostics')focusArea(area)
   }}/><LayoutMenu area="engine" layouts={layouts}/>
   {diagActive&&<small className="studioDiagActive">{diagPhase==='WAIT'?'DIS · операция выполняется':'DIS · сеанс свёрнут'}</small>}</>}
  workspaceStatus={(engineModel,engineOn,engineLabel)=><StudioStatus compact changes={changed.length} compare={compare}
   state={shellState({...signal,archive:false,archivePin:false,engineModel,engineOn,engineLabel})}/>}/>}</>
}
createRoot(document.getElementById('root')!).render(<App/>)
