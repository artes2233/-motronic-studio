import React,{useLayoutEffect,useRef,useState} from 'react'
import type {Segment} from './mapTrail'
type XY=[number,number]
export default function MapTraceLine({segments,offset,live}:{segments:Segment[],offset:number,live:boolean}){
 const svg=useRef<SVGSVGElement>(null)
 const [shape,paint]=useState({w:1,h:1,edges:[] as {from:XY,to:XY,opacity:number}[]})
 useLayoutEffect(()=>{
  const root=svg.current?.parentElement
  if(!root||!segments.length)return
  const update=()=>{
   const w=root.clientWidth,h=root.clientHeight
   if(!w||!h)return
   const point=(address:number):XY|null=>{
    const c=root.querySelector<HTMLElement>('[data-i="'+(address-32768-offset)+'"]')
    return c?[c.offsetLeft+c.offsetWidth/2,c.offsetTop+c.offsetHeight/2]:null
   }
   paint({w,h,edges:segments.flatMap(s=>{
    const from=point(s.a.address),to=point(s.b.address)
    return from&&to?[{from,to,opacity:s.opacity}]:[]
   })})
  }
  update()
  const ro=new ResizeObserver(update);ro.observe(root)
  return ()=>ro.disconnect()
 },[segments,offset])
 if(!segments.length)return null
 return <svg ref={svg} className={'mapTraceLine'+(live?'':' archivedTrace')} viewBox={'0 0 '+shape.w+' '+shape.h} preserveAspectRatio="none" aria-hidden="true"
  data-testid="map-history-line">
  {shape.edges.map((e,i)=><g key={i} opacity={e.opacity}>
   <line x1={e.from[0]} y1={e.from[1]} x2={e.to[0]} y2={e.to[1]} stroke="#17263a" strokeWidth="6" vectorEffect="non-scaling-stroke"/>
   <line x1={e.from[0]} y1={e.from[1]} x2={e.to[0]} y2={e.to[1]} stroke={live?'#83fff0':'#b4acff'} strokeWidth="2.5" vectorEffect="non-scaling-stroke"/>
  </g>)}
 </svg>
}
