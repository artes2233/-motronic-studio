import React,{useState,useEffect} from 'react'
import {archive,download} from './project'
import type {Frame} from './runtime'
const rows=archive.trim().split(/\r?\n/).slice(1).map(q=>q.split(','))
const channels:Record<string,string>={MOTORDREHZAHL:'Обороты, об/мин',DKP_VOLT:'Дроссель, В',LMM_VOLT:'ДМРВ, В',ZUENDWINKEL:'УОЗ, °',MOTORTEMPERATUR:'ОЖ, °C',AN_LUFTTEMPERATUR:'Впуск, °C',UBATT:'Напряжение, В',L_SONDE:'Лямбда-зонд, В'}
const series=Object.keys(channels).map(key=>rows.filter(x=>x[4]==='STATUS_'+key).map(r=>[+r[6]/8e6,+r[8],+r[1]]))
const duration=+rows.at(-1)![6]/8e6
export default function Timeline({samples,vm,save,live}:{samples:Frame[],vm:boolean,save:()=>void,live:boolean}){
 const [i,setI]=useState(0),[j,setJ]=useState(1),[cursor,seek]=useState(15),[play,toggle]=useState(false)
 const [a,setA]=useState(0),[b,setB]=useState(1)
 useEffect(()=>{if(!play||vm)return;const handle=setInterval(()=>seek(t=>t>=duration?0:t+0.1),100);return()=>clearInterval(handle)},[play,vm])
 const names=vm?['Обороты модели','Газ, %','Нагрузка, %','ОЖ модели, °C','Впуск, °C']:Object.values(channels)
 const end=vm?(samples.at(-1)?.tick||8000000)/8e6:duration,begin=vm?Math.max(0,end-30):0,span=Math.max(1,end-begin)
 const pos=vm?end:Math.min(cursor,end)
 const data=(idx:number)=>vm?samples.slice(-300).filter(f=>f.tick/8e6>=begin).map(f=>[f.tick/8e6,[f.rpm,f.pedal,f.load,f.ect,f.air][idx],0]):series[idx]
 const traces=[vm?a:i,vm?b:j].map((idx,k)=>{
  const pts=data(idx),min=Math.min(0,...pts.map(r=>r[1])),max=Math.max(1,...pts.map(r=>r[1]))
  const path=pts.map(([x,y,epoch],n)=>((n===0||epoch!==pts[n-1][2]||x-pts[n-1][0]>(vm ? .85 : 4))?'M':'L')+((x-begin)*1000/span).toFixed(2)+','+(94-86*(y-min)/(max-min)).toFixed(2)).join(' ')
  const nearest=pts.filter(p=>p[0]<=pos).at(-1)
  const ok=nearest&&pos-nearest[0]<(vm ? .85 : 3.5)&&(!vm||live)&&(!vm?String(nearest[2])===rows.filter(r=>+r[6]/8e6<=pos).at(-1)?.[1]:true)
  return {idx,path,val:ok?nearest[1].toFixed(idx===0?0:2):'—',color:k?'#f1b753':'#41dac4'}
 })
 return <section className="timeline">
  <div className="bar"><strong>{vm?(live?'Поток VM':'Журнал VM'):'Архив DME31'}</strong>
  {!vm&&<button onClick={()=>toggle(!play)}>{play?'Ⅱ Пауза':'▶ Повтор'}</button>}
  {traces.map((t,k)=><label key={k} style={{color:t.color}}><select aria-label={'Канал '+(k+1)} style={{color:t.color}} value={t.idx} onChange={e=>(vm?k?setB:setA:k?setJ:setI)(+e.target.value)}>{names.map((n,m)=><option key={n} value={m}>{n}</option>)}</select> <b>{t.val}</b></label>)}
  <span className="space"/><code>{pos.toFixed(2)} с</code>
  <button onClick={()=>vm?save():download('DME31_archive.csv',archive)}>↓ CSV</button></div>
  <div className="plot" onPointerDown={e=>{if(!vm){e.currentTarget.setPointerCapture(e.pointerId);toggle(false);let r=e.currentTarget.getBoundingClientRect();seek((e.clientX-r.left)/r.width*duration)}}} onPointerMove={e=>{if(!vm&&e.buttons){let r=e.currentTarget.getBoundingClientRect();seek(Math.min(duration,Math.max(0,(e.clientX-r.left)/r.width*duration)))}}}>
  <svg viewBox="0 0 1000 100" preserveAspectRatio="none">
  {traces.map((t,k)=><path key={k} d={t.path} fill="none" stroke={t.color} strokeWidth="1.8" vectorEffect="non-scaling-stroke"/>)}
  <path d={'M'+(pos-begin)*1000/span+' 0v100'} stroke="#abbdd0" strokeDasharray="4 3" vectorEffect="non-scaling-stroke"/>
  </svg></div>
  <div className="scale">{[0,1,2,3,4,5,6,7,8].map(x=><span key={x}>{(begin+x*span/8).toFixed(1)}</span>)}</div>
 </section>
}
