// Bounded client-side trail of observed cells, not an exhaustive read log.
export const MAP_TRAIL_CELLS=8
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
export type MapTrail={run:string|null; tick:number; cells:ReadonlyMap<number,readonly TrailCell[]>}
const integer=(n:number,min:number,max:number)=>Number.isSafeInteger(n)&&n>=min&&n<=max
function isFresh(f:TrailView['frame']):f is NonNullable<TrailView['frame']>{
 return !!f&&integer(f.slot,0,Math.floor((Number.MAX_SAFE_INTEGER-200)/SLOT_TICKS)-1)
  &&integer(f.tick,(f.slot+1)*SLOT_TICKS,(f.slot+1)*SLOT_TICKS+199)
}
export function advanceMapTrail(previous:MapTrail|null,v:TrailView,maps:readonly TrailMap[],stock:ArrayLike<number>):MapTrail{
 const run=v.source==='B25_VM'&&v.run!==null&&/^[0-9a-f]{32}$/.test(v.run)?v.run:null
 const base=previous&&previous.run===run?previous:{run,tick:-1,cells:new Map<number,readonly TrailCell[]>()}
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
 const cells=new Map(base.cells)
 for(const [id,rows] of grouped){
  const byAddress=new Map<number,TrailCell>()
  for(const x of [...(cells.get(id)||[]),...rows]){
   const old=byAddress.get(x.address)
   if(!old||x.tick>old.tick||x.tick===old.tick&&x.pc===old.pc&&old.count===null&&x.count!==null)
    byAddress.set(x.address,x)
  }
  cells.set(id,[...byAddress.values()].sort((a,b)=>b.tick-a.tick||a.address-b.address).slice(0,MAP_TRAIL_CELLS))
 }
 return {run,tick:frame.tick,cells}
}
export function trailForMap(state:MapTrail|null,mapId:number):readonly TrailCell[]{
 return state?.cells.get(mapId)||[]
}
