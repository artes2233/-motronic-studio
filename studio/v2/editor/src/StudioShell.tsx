import React,{useRef} from 'react'

export type StudioArea='maps'|'engine'|'diagnostics'|'logs'
// Product sections of the redesigned shell. Layout presets stay keyed by StudioArea.
export type Section='dash'|'maps'|'live'|'engine'|'diagnostics'|'logs'|'autotune'|'expert'
const areas:readonly (readonly [Section,string,string,string])[]=[
 ['dash','Панель','Панель приборов','M3 13a7 7 0 1 1 14 0M10 13l3-4M3 16h14'],
 ['maps','Карты','Карты','M3 3h14v14H3Zm0 5h14M3 12h14M8 3v14m4-14v14'],
 ['live','Онлайн-настройка','Онлайн-настройка','M2 10h3l2-5 3 10 2-5h6'],
 ['engine','Стенд','Виртуальный стенд','M6 6h7l2 3h3v5h-3l-2 2H7l-3-3H2V8h4Zm1-3h6M10 3v3'],
 ['diagnostics','Диагностика','Диагностика DME31','M3 3h14v14H3Zm2 7h3l2-4 2 8 2-4h1'],
 ['logs','Журнал','Журнал · архив','M5 2h8l3 3v13H5ZM8 7h5m-5 4h5m-5 4h5'],
 ['autotune','AutoTune','AutoTune','M4 14l4-4 3 3 5-6M13 7h3v3'],
 ['expert','ECU Explorer','ECU Explorer','M3 4h14v9H3Zm4 13h6M10 13v4M6 8h3m2 0h3']
]
export const sectionTitle=Object.fromEntries(areas.map(([id,label])=>[id,label])) as Record<Section,string>
export function StudioBrand({compact=false}:{compact?:boolean}){
 return <div className={'studioWordmark'+(compact?' studioWordmarkCompact':'')} aria-label="Motronic Studio">
  <span className="studioWordmarkMark" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none"><path d="M3 17V7l4 7 4-7v10m3-2 2-5 2 4 3-7" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"/></svg></span>
  <span className="studioWordmarkText"><strong>Motronic Studio</strong>{!compact&&<small>405 / M50B25 / 7951</small>}</span>
 </div>
}
export function StudioNav({area,go,docked=false}:{area:Section,go:(area:Section)=>void,docked?:boolean}){
 const refs=useRef<(HTMLButtonElement|null)[]>([])
 return <nav className="studioAreaNav" data-studio-chrome="nav" aria-label="Рабочие зоны Studio">
  {areas.map(([id,label,name,icon],i)=><button type="button" key={id} ref={b=>{refs.current[i]=b}}
   className="studioArea" data-studio-area={id} aria-current={area===id?'page':undefined} aria-label={docked&&id==='maps'?'← Карты':name}
   onClick={()=>go(id)} onKeyDown={e=>{
    const next=e.key==='ArrowRight'?(i+1)%areas.length:e.key==='ArrowLeft'?(i+areas.length-1)%areas.length:e.key==='Home'?0:e.key==='End'?areas.length-1:null
    if(next===null)return
    e.preventDefault();e.stopPropagation();refs.current[next]?.focus()
   }}><svg viewBox="0 0 20 20" aria-hidden="true"><path d={icon}/></svg><span>{docked&&id==='maps'?'← Карты':label}</span></button>)}
 </nav>
}

export type ShellSignal={
 archive:boolean,archivePin:boolean,engineModel:boolean,engineOn:boolean,engineLabel?:string,
 linked:boolean,running:boolean,frame:boolean,receipt:boolean,pair:boolean,run:string|null,busy:boolean
}
type ShellMode='ARCHIVE'|'MODEL'|'LIVE'|'WAIT'|'OFF'
export type ShellState={mode:ShellMode,title:string,reason:string,run?:string}
export function shellState(s:ShellSignal):ShellState{
 if(s.archive||s.archivePin)return {mode:'ARCHIVE',title:'АРХИВ',reason:s.archivePin?'Архивная ячейка, не текущее чтение VM':'Данные сохранённого журнала, не текущий сеанс'}
 if(s.engineModel)return s.engineOn?{mode:'MODEL',title:'МОДЕЛЬ',reason:'Автономная модель · без ЭБУ'+(s.engineLabel?' · '+s.engineLabel:'')}:
  {mode:'OFF',title:'OFF',reason:'Автономная модель выключена'}
 if(s.linked&&s.running&&s.frame&&s.receipt&&s.run&&!s.pair)return {mode:'LIVE',title:'LIVE',reason:'Свежие наблюдения виртуального 405 · не DIS',run:s.run}
 if(s.linked&&s.running&&s.frame&&s.run&&s.pair)return {mode:'WAIT',title:'ЭКСПЕРИМЕНТ',reason:'Сток / опыт F0FC · отдельный парный сеанс',run:s.run}
 if(s.linked&&s.running&&s.frame&&s.run)return {mode:'MODEL',title:'МОДЕЛЬ',reason:'Есть кадр модели, но нет свежего наблюдения 405',run:s.run}
 if(s.linked&&(s.running&&s.run||s.busy))return {mode:'WAIT',title:'ОЖИДАНИЕ',reason:'Стенд карт · нет свежего наблюдения виртуального 405',run:s.running?s.run??undefined:undefined}
 return {mode:'OFF',title:'OFF',reason:s.linked?'Стенд карт выключен':'Офлайн-редактор · без VM'}
}

export function StudioStatus({state,changes,compare,dirty=false,compact=false}:{state:ShellState,changes:number,compare:string,dirty?:boolean,compact?:boolean}){
 return <div className={'studioStatus'+(compact?' studioStatusCompact':'')} data-studio-chrome="status" data-source-status={state.mode} role="group" aria-label="Источник показаний Studio">
  <span className="studioStatusBadge" role="status"><i aria-hidden="true"/>{state.title}</span>
  <span className="studioStatusReason" title={state.reason}>{state.reason}</span>
  {state.run&&!compact&&<code className="studioStatusRun" title={'Виртуальный сеанс '+state.run}>VM {state.run.slice(0,8)}</code>}
  {!compact&&<span className="studioStatusProject"><span>{changes} изм.{dirty?' · не сохранено':''}</span><span title={compare}>База: {compare}</span></span>}
 </div>
}
