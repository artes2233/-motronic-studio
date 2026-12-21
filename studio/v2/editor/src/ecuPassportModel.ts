import {proofs,sources,zeroCal} from './ecuExplorerEvidence'
import type {Proof} from './ecuExplorerEvidence'
export type MapEntry={index:number;tag:string;title:string;legacy:boolean;category:string;dataAddr:number;rows:number;cols:number;xAxis:{varId:number|null};yAxis:{varId:number|null}}
export type Field=[string,string,number,number]
export type Entry={id:string;mapId?:number;kind:'map'|'field'|'maf';tag:string;title:string;category:string;start:number;end:number;rows?:number;cols?:number;bits?:number;cdAxis:boolean;description:'evidence'|'label'|'layout';proof?:Proof}
export type Mode={id:string;run:string;pedal:number;load:number;iat:number;windows:number;eligible:number}
export type Hit={mode:Mode;windows:number;reads:number}
export type Explorer={entries:Entry[];modes:Mode[];hits:Map<number,Hit[]>;archiveStatus:'valid'|'unavailable'}
export const fmt=(x:number)=>x.toString(16).toUpperCase().padStart(4,'0')
export const header='run_id,ui_pid,applied_pedal_percent,applied_model_load_percent,applied_model_IAT_deg_C,all_mode_windows,eligible_mode_windows,map_id,map_header_cpu,status,observed_windows,recorded_map_byte_reads,first_model_tick,last_model_tick'
const nonneg=(s:string)=>/^\d+$/.test(s)&&Number.isSafeInteger(+s)&&+s>=0
const signed=(s:string)=>/^-?\d+$/.test(s)&&Number.isSafeInteger(+s)
const invalid=()=>{throw Error('Неполный или несовместимый архив покрытия B25')}
export function readCoverage(csv:string,maps:readonly MapEntry[]){
 if(csv.length>1_000_000)invalid()
 const lines=csv.trim().split(/\r?\n/),byId=new Map(maps.map(m=>[m.index,m]))
 if(lines.shift()!==header||!lines.length)invalid()
 const runAliases=new Map<string,string>(), seen=new Map<string,Set<number>>(), modes=new Map<string,Mode>(), hits=new Map<number,Hit[]>()
 for(const line of lines){
  const a=line.split(',')
  if(a.length!==14||!/^[a-f0-9]{32}$/.test(a[0])||!a.slice(1,4).every(nonneg)||!signed(a[4])||!a.slice(5,8).every(nonneg)||!a.slice(10,12).every(nonneg))invalid()
  const [pedal,load,iat,windows,eligible,id]=a.slice(2,8).map(Number)
  const [hitWindows,reads]=a.slice(10,12).map(Number)
  if(pedal>100||load>100||iat < -100||iat>150||windows<1||eligible>windows||hitWindows>eligible||reads<hitWindows||byId.get(id)?.tag!==a[8])invalid()
  if(a[9]==='OBSERVED'){
   if(hitWindows<1||!a.slice(12,14).every(nonneg)||+a[12]>+a[13])invalid()
  }else if(a[9]!=='NOT_OBSERVED'||hitWindows!==0||reads!==0||a[12]||a[13])invalid()
  const runKey=a[0]
  if(!runAliases.has(runKey))runAliases.set(runKey,'A'+String(runAliases.size+1).padStart(2,'0'))
  const run=runAliases.get(runKey)!, key=[run,pedal,load,iat,windows,eligible].join(':')
  if(!modes.has(key)){
   const i=[...modes.values()].filter(x=>x.run===run).length+1
   modes.set(key,{id:run+'.S'+String(i).padStart(2,'0'),run,pedal,load,iat,windows,eligible})
   seen.set(key,new Set())
  }
  const ids=seen.get(key)!
  if(ids.has(id))invalid()
  ids.add(id)
  if(hitWindows)hits.set(id,[...(hits.get(id)??[]),{mode:modes.get(key)!,windows:hitWindows,reads}])
 }
 if([...seen.values()].some(ids=>ids.size!==maps.length))invalid()
 return {modes:[...modes.values()],hits}
}
export function makeExplorer(maps:readonly MapEntry[],scalars:readonly Field[],csv:string):Explorer{
 if(maps.length!==99||scalars.length!==51||new Set(maps.map(m=>m.index)).size!==99||new Set(scalars.map(r=>r[0])).size!==51)throw Error('Ожидаются 99 карт и 51 статическое поле B25')
 const entries:Entry[]=maps.map(m=>{
  const proof=proofs[m.tag]
  return {id:'map:'+m.tag,mapId:m.index,kind:'map',tag:m.tag,title:proof?.role??m.title,category:m.category,start:0x8000+m.dataAddr,end:0x8000+m.dataAddr+m.rows*m.cols-1,
   rows:m.rows,cols:m.cols,bits:8,cdAxis:m.xAxis.varId===0xcd||m.yAxis.varId===0xcd,description:proof?'evidence':'label',proof}
 })
 for(const [tag,title,width] of scalars){
  const addr=parseInt(tag,16)
  entries.push({id:'field:'+tag,kind:'field',tag,title,category:'Статическое поле',start:addr,end:addr+width-1,bits:width*8,cdAxis:false,description:title==='Поле RAW'?'layout':'label'})
 }
 entries.push({id:'maf:EBFC',kind:'maf',tag:'EBFC',title:proofs.EBFC.role,category:'Вне каталога',start:0xebfc,end:0xedfb,rows:256,cols:1,bits:16,cdAxis:false,description:'evidence',proof:proofs.EBFC})
 try{return {entries,...readCoverage(csv,maps),archiveStatus:'valid'}}
 catch{return {entries,modes:[],hits:new Map(),archiveStatus:'unavailable'}}
}
export function describe(e:Entry,x:Explorer){
 const hits=e.mapId?x.hits.get(e.mapId)??[]:[]
 const z=e.mapId?zeroCal(e.mapId):null
 const sourceBacked=!!e.proof
 return {hits,z,sourceBacked,observed:!!hits.length||sourceBacked,
  causal:e.proof?.effect??false,units:e.kind==='maf'?'input_voltage_only':e.cdAxis?'rpm_axis_only':'not_confirmed'} as const
}
export function filterEntries(x:Explorer,query:string,kind:string,only:string){
 const plain=query.toLowerCase().trim().replace(/ё/g,'е')
 const m=/^(?:(cpu|bin):?\s*)?(?:0x|\$)?([a-f0-9]{4})$/.exec(plain)
 const target=m?parseInt(m[2],16)+(m[1]==='bin'?0x8000:0):null
 const found=x.entries.filter(e=>{
  if(kind!=='all'&&kind!==e.kind)return false
  const d=describe(e,x)
  if(only==='read'&&!d.observed||only==='causal'&&!d.causal||only==='units'&&d.units==='not_confirmed')return false
  if(target!==null)return (!m?.[1]||m[1]==='cpu')&&e.tag===fmt(target)||target>=e.start&&target<=e.end||
   !m?.[1]&&target>=e.start-0x8000&&target<=e.end-0x8000
  if(!plain)return true
  const h=[e.title,e.tag,e.category,e.mapId!==undefined?'#'+e.mapId:'',fmt(e.start),fmt(e.end),
   e.proof?.reference||'',e.proof?.role||'',...d.hits.flatMap(r=>[r.mode.id,r.mode.run]),
   d.z?.naturalRead?'ZERO-CAL':'',e.kind==='maf'?'ДМРВ maf расходомер ADC0':''].join(' ').toLowerCase().replace(/ё/g,'е')
  return plain.split(/\s+/).every(token=>h.includes(token))
 })
 if(['дмрв','maf','расходомер'].includes(plain))found.sort((a,b)=>Number(b.kind==='maf')-Number(a.kind==='maf'))
 return found
}
export function summary(x:Explorer){
 const maps=x.entries.filter(e=>e.kind==='map')
 return {maps:maps.length,fields:x.entries.filter(e=>e.kind==='field').length,separate:x.entries.filter(e=>e.kind==='maf').length,
  stockMatrixMaps:x.archiveStatus==='valid'?maps.filter(e=>x.hits.has(e.mapId!)).length:null,
  stockMatrixModes:x.modes.length,provenCausalMaps:maps.filter(e=>describe(e,x).causal).length,
  zeroCalObservedMaps:maps.filter(e=>zeroCal(e.mapId!).naturalRead).length}
}
export function exportCoverage(x:Explorer){
 return JSON.stringify({schema:'studio-b25-ecu-passport/1',scope:'VIRTUAL_ARCHIVE_ONLY',profile:'Bosch 405 · B25 7951',
  limitations:['Описание не равно чтению. Чтение не равно причинному эффекту.','Zero Cal — отдельная прошивка; результаты не переносятся на сток.','Физический ЭБУ, байты ROM, RAW ячеек, PID, оригинальные идентификаторы и журналы не экспортируются.'],
  sources,summary:summary(x),archiveStatus:x.archiveStatus,scenarios:x.modes,
  entries:x.entries.map(e=>{
   const d=describe(e,x)
   return {id:e.id,kind:e.kind,name:e.title,header:e.tag,cpuStart:fmt(e.start),cpuEnd:fmt(e.end),binStart:fmt(e.start-0x8000),binEnd:fmt(e.end-0x8000),
    description:e.description,units:d.units,causalVirtual:d.causal,stockMatrixReads:d.hits.map(h=>({scenario:h.mode.id,observedWindows:h.windows,recordedReads:h.reads})),
    otherStockWitness:e.proof?{reference:e.proof.reference,scope:e.proof.scope,links:e.proof.links}:null,zeroCal:d.z}
  })},null,2)
}
