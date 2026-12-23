// Bounded client-side trail of observed cells, not an exhaustive read log.
export const MAP_TRAIL_CELLS=8
export const MAP_PATH_SAMPLES=18
const SLOT_TICKS=320000, FIRST_MAP_TICK=25*SLOT_TICKS
export type TrailMap={dataAddr:number; rows:number; cols:number}
export type TrailView={
 source:string; run:string|null; done:boolean
 frame:{tick:number;slot:number}|null
 history:readonly (readonly number[])[]
 hits:readonly (readonly number[])[]
}
export type TrailCell={
 mapId:number; address:number; tick:number; pc:number; raw:number; row:number; col:number
 // The source's per-window count, or null when only the live hit was received.
 count:number|null
}
export type MapTrail={run:string|null; tick:number; cells:ReadonlyMap<number,readonly TrailCell[]>; path:ReadonlyMap<number,readonly TrailCell[]>}
const integer=(n:number,min:number,max:number)=>Number.isSafeInteger(n)&&n>=min&&n<=max
function isFresh(f:TrailView['frame']):f is NonNullable<TrailView['frame']>{
 return !!f&&integer(f.slot,0,Math.floor((Number.MAX_SAFE_INTEGER-200)/SLOT_TICKS)-1)
  &&integer(f.tick,(f.slot+1)*SLOT_TICKS,(f.slot+1)*SLOT_TICKS+199)
}
export function advanceMapTrail(previous:MapTrail|null,v:TrailView,maps:readonly TrailMap[],stock:ArrayLike<number>):MapTrail{
 const run=v.source==='B25_VM'&&v.run!==null&&/^[0-9a-f]{32}$/.test(v.run)?v.run:null
 const base=previous&&previous.run===run?previous:{run,tick:-1,cells:new Map<number,readonly TrailCell[]>(),path:new Map<number,readonly TrailCell[]>()}
 const frame=v.frame
 // OFF, transitional polls, and stale network frames cannot promote a hit or seed a new trail.
 if(run===null||v.done||!isFresh(frame)||frame.tick<base.tick)return base
 const grouped=new Map<number,TrailCell[]>()
 function collect(a:readonly number[],history:boolean){
  if(a.length!==(history?6:9))return
  const [mapId,tick,pc,address,raw,p,q,rate,total]=a
  if(!integer(mapId,1,Math.min(99,maps.length))||!integer(tick,FIRST_MAP_TICK,frame!.tick-1)
   ||!integer(pc,0,65535)||!integer(address,32768,65535)||!integer(raw,0,255))return
  const m=maps[mapId-1],offset=address-32768
  if(!m||!integer(m.dataAddr,0,32767)||!integer(m.rows,1,32768)||!integer(m.cols,1,32768))return
  const pos=offset-m.dataAddr,end=m.dataAddr+m.rows*m.cols
  if(end>32768||offset>=stock.length||pos<0||offset>=end||stock[offset]!==raw)return
  const row=Math.floor(pos/m.cols),col=pos%m.cols
  if(history?!integer(p,1,360000):p!==row||q!==col||!integer(rate,1,Number.MAX_SAFE_INTEGER)
    ||!integer(total,rate,Number.MAX_SAFE_INTEGER)||tick<(frame!.slot-24)*SLOT_TICKS)return
  let rows=grouped.get(mapId)
  if(!rows){rows=[];grouped.set(mapId,rows)}
  rows.push({mapId,address,tick,pc,raw,row,col,count:history?p:null})
 }
 for(const row of v.history.slice(0,50))collect(row,true)
 for(const row of v.hits.slice(0,99))collect(row,false)
 const cells=new Map(base.cells),path=new Map(base.path)
 for(const [id,rows] of grouped){
  const byAddress=new Map<number,TrailCell>()
  for(const x of [...(cells.get(id)||[]),...rows]){
   const old=byAddress.get(x.address)
   if(!old||x.tick>old.tick||x.tick===old.tick&&x.pc===old.pc&&old.count===null&&x.count!==null)
    byAddress.set(x.address,x)
  }
  const samples=new Map<string,TrailCell>()
  for(const p of [...(path.get(id)||[]),...rows]){
   const key=p.tick+':'+p.address+':'+p.pc
   const prev=samples.get(key)
   if(!prev||prev.count===null&&p.count!==null)samples.set(key,p)
  }
  path.set(id,[...samples.values()].sort((a,b)=>a.tick-b.tick||a.address-b.address).slice(-MAP_PATH_SAMPLES))
  cells.set(id,[...byAddress.values()].sort((a,b)=>b.tick-a.tick||a.address-b.address).slice(0,MAP_TRAIL_CELLS))
 }
 return {run,tick:frame.tick,cells,path}
}
export function trailForMap(state:MapTrail|null,mapId:number):readonly TrailCell[]{
 return state?.cells.get(mapId)||[]
}

export type Segment={a:TrailCell,b:TrailCell,opacity:number}
export function lineSegments(state:MapTrail|null,mapId:number):Segment[]{
 const seq=state?.path.get(mapId)||[]
 const out:Segment[]=[]
 for(let i=1;i<seq.length;i++){
  const a=seq[i-1],b=seq[i],dt=b.tick-a.tick
  // Samples are not a continuous reconstruction. Don't draw across a missing
  // observation window, simultaneous ambiguous ticks, or across unread cells.
  if(dt<=0||dt>SLOT_TICKS*1.45||Math.floor(b.tick/SLOT_TICKS)-Math.floor(a.tick/SLOT_TICKS)>1||
     a.address===b.address||Math.abs(a.row-b.row)>1||Math.abs(a.col-b.col)>1)continue
  out.push({a,b,opacity:.14+.72*i/Math.max(1,seq.length-1)})
 }
 return out
}

/** A continuous visual estimate of the current operating point, not ROM read addresses. */
type PositionAxis={varId:number|null;raw:readonly number[]}
type PositionMap={index:number;cols:number;rows:number;xAxis:PositionAxis;yAxis:PositionAxis}
export type MapPosition={x:number;y:number;slot:number;tick:number}
export type OperatingTrail={key:string;points:readonly MapPosition[]}
const POSITION_HZ=12000000
const GAP_SLOTS=4 // 70ms IPC polling can skip VM windows; never bridge a long blind interval.
const MAX_AGE=5*POSITION_HZ

/** Interpolate raw knots, including decreasing axes; reject ambiguous duplicate breaks. */
export function fractionalAxis(raw:readonly number[],value:number):number|null{
 if(!integer(value,0,255)||!raw.length||raw.some(x=>!integer(x,0,255)))return null
 if(raw.length===1)return 0
 const direction=Math.sign(raw[1]-raw[0])
 if(!direction||raw.some((x,i)=>i&&direction*(x-raw[i-1])<=0))return null
 if(direction*(value-raw[0])<=0)return 0
 for(let i=1;i<raw.length;i++){
  if(direction*(value-raw[i])<=0)return i-1+(value-raw[i-1])/(raw[i]-raw[i-1])
 }
 return raw.length-1
}

export function operatingPosition(map:PositionMap,ram:readonly number[],slot:number,tick:number):MapPosition|null{
 if(!integer(slot,0,Math.floor((Number.MAX_SAFE_INTEGER-200)/480000)-1)||
    !integer(tick,(slot+1)*480000,(slot+1)*480000+199)||ram.length!==8)return null
 const raw=(axis:PositionAxis,count:number)=>{
  if(count===1)return 0
  // Only the two raw coordinates validated in the Trail prototype. Never
  // substitute model RPM, displayed units, unrelated RAM, or read-cell index.
  if(axis.raw.length!==count)return null
  const k=axis.varId===0xCD?0:axis.varId===0xD2?1:-1
  return k<0?null:fractionalAxis(axis.raw,ram[k])
 }
 const x=raw(map.xAxis,map.cols),y=raw(map.yAxis,map.rows)
 return x===null||y===null?null:{x,y,slot,tick}
}

export function advanceOperatingTrail(previous:OperatingTrail|null,key:string,point:MapPosition|null):OperatingTrail|null{
 if(!point)return null
 const list=previous?.key===key?previous.points:[]
 const last=list.at(-1)
 if(!last)return {key,points:[point]}
 if(point.slot===last.slot)return point.tick===last.tick?previous:null
 if(point.slot<last.slot||point.tick<=last.tick)return null
 if(point.slot-last.slot>GAP_SLOTS)return {key,points:[point]}
 return {key,points:[...list.filter(p=>point.tick-p.tick<=MAX_AGE),point].slice(-126)}
}

export function operatingSegments(points:readonly MapPosition[],seconds:number){
 const end=points.at(-1)
 if(!end||seconds<=0||!Number.isFinite(seconds))return []
 const cutoff=end.tick-Math.min(5,seconds)*POSITION_HZ
 return points.slice(1).flatMap((b,i)=>{
  const a=points[i]
  if(b.tick<=cutoff||b.tick<=a.tick||a.x===b.x&&a.y===b.y)return []
  // Clip the first segment at the selected retention limit instead of drawing
  // either side of it as a jump.
  const u=Math.max(0,(cutoff-a.tick)/(b.tick-a.tick))
  const from={x:a.x+(b.x-a.x)*u,y:a.y+(b.y-a.y)*u}
  const alpha=(1-(end.tick-b.tick)/(end.tick-cutoff))**2
  return [{from,to:b,alpha,width:1+2.5*alpha}]
 })
}
