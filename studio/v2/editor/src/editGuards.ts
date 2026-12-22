// Pure rules for the redesigned editor: edit guards, changed-cell lists, hotkeys,
// alarms and gauge pages. No DOM, no device access; covered by tests/redesign-guards.test.mts.
export type MapRef={index:number;tag:string;dataAddr:number;rows:number;cols:number}
export type GuardSettings={maxStep:number;locked:number[]}
export type ChangedCell={map:number;tag:string;r:number;c:number;address:number;from:number;to:number}

export const defaultGuards:GuardSettings={maxStep:0,locked:[]}

export function readGuards(text:string|null):GuardSettings{
 try{
  const v=JSON.parse(text||'null')
  const maxStep=Number.isInteger(v?.maxStep)&&v.maxStep>=0&&v.maxStep<=255?v.maxStep:0
  const locked=Array.isArray(v?.locked)?v.locked.filter((n:unknown)=>Number.isInteger(n)&&(n as number)>=1&&(n as number)<=999):[]
  return {maxStep,locked:[...new Set<number>(locked)].sort((a,b)=>a-b)}
 }catch{return {...defaultGuards,locked:[]}}
}

export function toggleLock(g:GuardSettings,index:number):GuardSettings{
 return {...g,locked:g.locked.includes(index)?g.locked.filter(i=>i!==index):[...g.locked,index].sort((a,b)=>a-b)}
}

/** Cells of the catalogue whose bytes differ between two images. */
export function changedCells(base:Uint8Array,next:Uint8Array,maps:readonly MapRef[]):ChangedCell[]{
 const out:ChangedCell[]=[]
 for(const m of maps)for(let i=0;i<m.rows*m.cols;i++){
  const a=m.dataAddr+i
  if(base[a]!==next[a])out.push({map:m.index,tag:m.tag,r:Math.floor(i/m.cols),c:i%m.cols,address:a,from:base[a],to:next[a]})
 }
 return out
}

/** Returns a Russian reason when an edit must be refused, otherwise null. */
export function guardEdit(prev:Uint8Array,next:Uint8Array,maps:readonly MapRef[],g:GuardSettings):string|null{
 const cells=changedCells(prev,next,maps)
 const locked=cells.find(c=>g.locked.includes(c.map))
 if(locked)return 'Карта '+locked.tag+' заблокирована от правок. Снимите замок, чтобы изменить её.'
 if(g.maxStep>0){
  const big=cells.find(c=>Math.abs(c.to-c.from)>g.maxStep)
  if(big)return 'Шаг правки '+Math.abs(big.to-big.from)+' RAW больше ограничения '+g.maxStep+' RAW (карта '+big.tag+'). Измените ограничение или правьте меньшими шагами.'
 }
 return null
}

/** Group a changed-cell list by map for confirmation dialogs. */
export function summarize(cells:readonly ChangedCell[]){
 const by=new Map<number,{tag:string;count:number;maxStep:number}>()
 for(const c of cells){const e=by.get(c.map)??{tag:c.tag,count:0,maxStep:0};e.count++;e.maxStep=Math.max(e.maxStep,Math.abs(c.to-c.from));by.set(c.map,e)}
 return [...by.entries()].map(([map,v])=>({map,...v}))
}

export type GridHotkey='increase'|'decrease'|'interpolate'|'smooth'|'follow'
/** TunerStudio-style single-key commands inside the map grid (no modifiers). */
export function gridHotkey(key:string,mods:{ctrl?:boolean;alt?:boolean;meta?:boolean}={}):GridHotkey|null{
 if(mods.ctrl||mods.alt||mods.meta)return null
 switch(key){
  case '+':case '=':case '>':case '.':return 'increase'
  case '-':case '_':case '<':case ',':return 'decrease'
  case 'i':case 'I':case 'ш':case 'Ш':return 'interpolate'
  case 's':case 'S':case 'ы':case 'Ы':return 'smooth'
  case 'f':case 'F':case 'а':case 'А':return 'follow'
  default:return null
 }
}

export type Alarm={lo:number|null;hi:number|null}
export type AlarmState='none'|'ok'|'low'|'high'
export function alarmState(value:number|null|undefined,a:Alarm|undefined):AlarmState{
 if(value==null||!Number.isFinite(value))return 'none'
 if(!a)return 'ok'
 if(a.hi!=null&&value>a.hi)return 'high'
 if(a.lo!=null&&value<a.lo)return 'low'
 return 'ok'
}

export type GaugeKey='rpm'|'load'|'lambda'|'ignition'|'injection'|'coolant'|'intake'|'battery'|'iac'|'knock'|'throttle'|'maf'|'o2'|'vmTime'
export type DashPage={name:string;gauges:GaugeKey[]}
export const gaugeKeys:GaugeKey[]=['rpm','load','lambda','ignition','injection','coolant','intake','battery','iac','knock','throttle','maf','o2','vmTime']
export const defaultPages:DashPage[]=[
 {name:'Основное',gauges:['rpm','load','lambda','ignition','injection','coolant','intake','battery','iac','knock']},
 {name:'Смесь',gauges:['lambda','o2','maf','load','rpm','coolant']},
 {name:'Прогрев',gauges:['coolant','intake','iac','rpm','battery','vmTime']}
]
export const defaultAlarms:Partial<Record<GaugeKey,Alarm>>={rpm:{lo:null,hi:6500},coolant:{lo:null,hi:105},lambda:{lo:.75,hi:1.15},battery:{lo:11.5,hi:15}}

export function readPages(text:string|null):DashPage[]{
 try{
  const v=JSON.parse(text||'null')
  if(!Array.isArray(v)||!v.length||v.length>8)return defaultPages.map(p=>({...p,gauges:[...p.gauges]}))
  const pages=v.filter(p=>typeof p?.name==='string'&&p.name.trim()&&p.name.length<=24&&Array.isArray(p.gauges))
   .map(p=>({name:p.name.trim(),gauges:(p.gauges as unknown[]).filter((g):g is GaugeKey=>gaugeKeys.includes(g as GaugeKey)).slice(0,12)}))
  return pages.length?pages:defaultPages.map(p=>({...p,gauges:[...p.gauges]}))
 }catch{return defaultPages.map(p=>({...p,gauges:[...p.gauges]}))}
}
export function readAlarms(text:string|null):Partial<Record<GaugeKey,Alarm>>{
 try{
  const v=JSON.parse(text||'null'),out:Partial<Record<GaugeKey,Alarm>>={}
  if(!v||typeof v!=='object')return {...defaultAlarms}
  for(const k of gaugeKeys){const a=v[k];if(!a)continue;const n=(x:unknown)=>typeof x==='number'&&Number.isFinite(x)?x:null;out[k]={lo:n(a.lo),hi:n(a.hi)}}
  return out
 }catch{return {...defaultAlarms}}
}

/** Apply a whole-map hex patch read back from ECU RAM onto a project image (K-line "project" diff). */
export function applyPatch(base:Uint8Array,patch:readonly (readonly [number,number])[]):Uint8Array{
 const b=base.slice()
 for(const [address,value] of patch){
  if(!Number.isInteger(address)||!Number.isInteger(value)||value<0||value>255)throw Error('Повреждён снимок ОЗУ')
  const i=address>=0x8000?address-0x8000:address
  if(i<0||i>=b.length)throw Error('Адрес снимка ОЗУ вне образа')
  b[i]=value
 }
 return b
}
