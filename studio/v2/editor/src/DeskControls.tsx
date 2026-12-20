import React,{useState,useRef,useEffect} from 'react'
import {pedalPct,beginRamp,position,releaseRamp,PedalRamp,targetRpm,ignoresSpace} from './deskPedal'

type Props={running:boolean,busy:boolean,enabled:boolean,run:string|null,staged:number[],send:(v:number[])=>void,
 frame:{pedal:number,load:number,air:number,rpm:number,model:{holdRpm:number,brakeNm:number}}|null,crank:()=>void}

export default function DeskControls(props:Props){
 const {running,busy,enabled,run,staged,frame,crank}=props
 const latest=useRef(props);latest.current=props
 const nowCfg=useRef(staged);nowCfg.current=staged
 const [goal,setGoal]=useState(staged[3]||3000),[draft,setDraft]=useState(String(staged[3]||3000))
 const [pressed,setPressed]=useState(false)
 const ramp=useRef<(PedalRamp&{run:string,last:number})|null>(null)
 const timer=useRef(0)
 function set(index:number,value:number){
  const p=latest.current,a=nowCfg.current
  if(!p.running||!p.run||a[index]===value)return
  const next=a.slice();next[index]=value;nowCfg.current=next;p.send(next)
 }
 function cancel(restore=false){
  const r=ramp.current
  ramp.current=null;window.clearInterval(timer.current);timer.current=0;setPressed(false)
  if(restore&&r&&r.run===latest.current.run&&latest.current.running)set(0,r.origin)
 }
 function setManual(value:number){cancel();set(0,pedalPct(value))}
 function commitGoal(){
  const value=targetRpm(draft)
  if(value===null){setDraft(String(goal));return goal}
  setGoal(value);setDraft(String(value))
  if(nowCfg.current[3])set(3,value)
  return value
 }
 useEffect(()=>{if(staged[3]){setGoal(staged[3]);setDraft(String(staged[3]))}},[staged[3]])
 useEffect(()=>{
  if(!running||!enabled||!run){cancel(true);return}
  function pulse(){
   const r=ramp.current,p=latest.current
   if(!r||!p.running||!p.enabled||p.run!==r.run){cancel();return}
   const v=position(r,performance.now())
   if(v!==r.last){r.last=v;set(0,v)}
   if(r.down&&v===r.origin)cancel()
  }
  function start(e:KeyboardEvent){
   if(e.code!=='Space'||e.ctrlKey||e.metaKey||e.altKey||e.defaultPrevented)return
   const p=latest.current
   if(!p.running||!p.enabled||!p.run)return
   const el=e.target instanceof HTMLElement?e.target:null
   if(el&&ignoresSpace(el.tagName,(el as HTMLInputElement).type,el.isContentEditable,el.getAttribute('role')||''))return
   e.preventDefault()
   if(e.repeat||ramp.current&&!ramp.current.down)return
   const current=nowCfg.current[0],next=beginRamp(current,performance.now())
   // A second press during return still resumes toward the original base on release.
   if(ramp.current?.down)next.origin=ramp.current.origin
   ramp.current={...next,run:p.run,last:current};setPressed(true)
   if(!timer.current)timer.current=window.setInterval(pulse,60)
  }
  function stop(e:KeyboardEvent){
   const r=ramp.current
   if(e.code!=='Space'||!r||r.down)return
   e.preventDefault()
   ramp.current={...r,...releaseRamp(r,performance.now(),r.last)}
   setPressed(false)
  }
  const blur=()=>cancel(true),hide=()=>{if(document.hidden)blur()}
  window.addEventListener('keydown',start);window.addEventListener('keyup',stop);window.addEventListener('blur',blur);document.addEventListener('visibilitychange',hide)
  return ()=>{window.removeEventListener('keydown',start);window.removeEventListener('keyup',stop);window.removeEventListener('blur',blur);document.removeEventListener('visibilitychange',hide);cancel(true)}
 },[running,enabled,run])
 const hold=staged[3]||0,applied=frame?.model.holdRpm??0
 const braking=!!(hold&&applied&&frame&&frame.rpm>applied+2&&frame.model.brakeNm>=320)
 function pedalPointer(e:React.PointerEvent<SVGSVGElement>,begin=false){
  if(!running||begin&&e.button!==0)return
  const el=e.currentTarget
  if(begin){el.focus();el.setPointerCapture(e.pointerId)}
  else if(!el.hasPointerCapture(e.pointerId))return
  const rect=el.getBoundingClientRect()
  if(rect.height>0)setManual(pedalPct((rect.bottom-e.clientY)/rect.height*100))
 }
 const keySteps:Record<string,number>={ArrowUp:staged[0]+1,ArrowRight:staged[0]+1,ArrowDown:staged[0]-1,ArrowLeft:staged[0]-1,Home:0,End:100,PageUp:staged[0]+10,PageDown:staged[0]-10}
 return <div className="controls deskDyno">
 <div className="deskPedal">
 <svg viewBox="0 0 70 104" className="deskPedalShape" role="slider" aria-label="Интерактивная педаль" aria-valuemin={0} aria-valuemax={100} aria-valuenow={staged[0]} aria-disabled={!running} tabIndex={running?0:-1}
  onPointerDown={e=>pedalPointer(e,true)} onPointerMove={e=>pedalPointer(e)}
  onKeyDown={e=>{if(running&&Object.hasOwn(keySteps,e.key)){e.preventDefault();setManual(keySteps[e.key])}}}>
  <title>Тяни педаль вверх или держи пробел</title>
  <rect x="9" y="7" width="51" height="90" rx="9" fill="#152330" stroke="#4b6475"/>
  <path d="M15 86H26 M15 67H23 M15 49H26 M15 30H23 M15 12H26" stroke="#83adba"/>
  <path d={'M18 86V'+(86-staged[0]*.74)} stroke="#4cdece" strokeWidth="3"/>
  <g transform={'rotate('+(20+staged[0]*.29)+' 43 86)'}>
   <rect x="34" y="26" width="17" height="58" rx="3" fill="#9cabb5" stroke="#d4e2e6"/>
   <path d="M37 34H48 M37 42H48 M37 50H48 M37 58H48 M37 66H48 M37 74H48" stroke="#455968" strokeWidth="2"/>
  </g><circle cx="43" cy="86" r="4" fill="#4cdece"/>
 </svg>
 <div className="deskPedalInputs"><div className="pair"><b>Педаль</b><code>{staged[0]} %</code></div>
 <input aria-label="Педаль" type="range" min={0} max={100} value={staged[0]} disabled={!running} onChange={e=>setManual(+e.target.value)}/>
 <small>{pressed?'Пробел: плавный набор':'Зажми пробел, чтобы дать газ'}</small>
 <small data-id="deskActual">Применено: {frame?frame.pedal+' %':'—'}</small></div></div>
 <div className="deskHold"><button type="button" aria-pressed={!!hold} disabled={!running} onClick={()=>set(3,hold?0:commitGoal())}>{hold?'✓ ':''}Удержание</button>
 <label>Цель <input aria-label="Цель удержания возле карт" type="number" min={800} max={6400} step={1} value={draft} onChange={e=>setDraft(e.target.value)} onBlur={commitGoal} onKeyDown={e=>{if(e.key==='Enter')e.currentTarget.blur()}}/> об/мин</label></div>
 {hold?<div className="pair"><span>{braking?'Тормоз на максимуме':applied!==hold?'Ожидание цели':'Тормоз стенда'}</span><code>{frame&&applied?frame.model.brakeNm.toFixed(1)+' Н·м':'—'}</code></div>:
  <label><div className="pair">Нагрузка <code>{staged[1]} %</code></div><input aria-label="Нагрузка" type="range" min={0} max={60} value={staged[1]} disabled={!running} onChange={e=>set(1,+e.target.value)}/></label>}
 <label><div className="pair">Впуск <code>{staged[2]} °C</code></div><input aria-label="Впуск" type="range" min={0} max={50} value={staged[2]} disabled={!running} onChange={e=>set(2,+e.target.value)}/></label>
 <div className="applied">Применено · {frame?frame.pedal+'% / '+(applied?frame.model.brakeNm.toFixed(1)+' Н·м':frame.load+'%')+' / '+frame.air+' °C':'—'}</div>
 <div className="seg"><button disabled={!running||busy} onClick={()=>setManual(0)}>Газ 0%</button><button disabled={!running||busy} onClick={crank}>Стартер</button></div>
 </div>
}
