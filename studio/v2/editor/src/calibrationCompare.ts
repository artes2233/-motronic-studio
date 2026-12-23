export const B25_SHA='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
export const B25_SIZE=0x8000
export const MAX_LOCAL_BIN=0x100000
export type EntryKind='map'|'field'|'maf'
export type Axis={varId:number|null;raw:readonly number[]}
export type CalibrationEntry={
 id:string;title:string;kind:EntryKind;tag:string;start:number;rows:number;cols:number;width:1|2;little:boolean;signed:boolean
 axes?:{x:Axis;y:Axis};historical?:boolean
}
export type MapSource={
 index:number;title:string;tag:string;dataAddr:number;rows:number;cols:number;bits:8|16;lsbFirst:boolean;signed:boolean;legacy:boolean
 xAxis:Axis;yAxis:Axis
}
export type ScalarSource=readonly [string,string,number,number]
export type ImageProfile={
 kind:'STOCK_B25'|'CAL_B25'|'UNKNOWN';bytes:Uint8Array;original:Uint8Array;mirror:boolean;reason:string
}
export type Span={start:number;end:number}
export const span=(e:CalibrationEntry):Span=>({start:e.start,end:e.start+e.rows*e.cols*e.width})
export const overlaps=(a:Span,b:Span)=>a.start<b.end&&b.start<a.end
export const hex=(address:number,width=4)=>address.toString(16).toUpperCase().padStart(width,'0')
export function calibrationCatalog(maps:readonly MapSource[],fields:readonly ScalarSource[]){
 const calMap=maps.map((m):CalibrationEntry=>({
  id:'map:'+m.tag,title:m.tag==='F7FC'?'Целевые обороты ХХ (базовая карта)':m.tag==='EF24'?'Температурозависимый порог ХХ (не целевые обороты)':m.title,
  kind:'map',tag:m.tag,start:m.dataAddr,rows:m.rows,cols:m.cols,width:m.bits===16?2:1,little:m.lsbFirst,signed:m.signed,
  axes:{x:m.xAxis,y:m.yAxis},historical:m.tag!=='F7FC'&&m.tag!=='EF24'&&m.legacy,
 }))
 const scalars=fields.map(([tag,title,width],i):CalibrationEntry=>({
  id:'field:'+tag+':'+i,title,kind:'field',tag,start:Number.parseInt(tag,16)-B25_SIZE,
  rows:1,cols:1,width:width===2?2:1,little:true,signed:false,
 }))
 const maf:CalibrationEntry={id:'maf:EBFC',tag:'EBFC',title:'ДМРВ · таблица преобразования',kind:'maf',start:0x6bfc,rows:256,cols:1,width:2,little:true,signed:false}
 return [...calMap,...scalars,maf]
}
export function catalogConflict(entry:CalibrationEntry,entries:readonly CalibrationEntry[]){
 return entries.some(e=>e.id!==entry.id&&overlaps(span(e),span(entry)))
}
export function canDraft(entry:CalibrationEntry,entries:readonly CalibrationEntry[]){
 const r=span(entry)
 return entry.kind!=='field'&&!entry.signed&&r.start>=0&&r.end<=B25_SIZE&&!catalogConflict(entry,entries)
}
// Recognize only profile-identical storage and code. Changing out-of-profile bytes, including
// a pointer or an axis, never earns the B25 label just because file size or signature agrees.
export function classifyImage(input:Uint8Array,reference:Uint8Array,entries:readonly CalibrationEntry[]):ImageProfile{
 const raw=input.slice()
 let image=raw,mirror=false
 const unknown=(reason:string):ImageProfile=>({kind:'UNKNOWN',bytes:raw,original:raw,mirror:false,reason})
 if(raw.length===B25_SIZE*2){
  if(raw.subarray(0,B25_SIZE).some((x,i)=>x!==raw[i+B25_SIZE]))return unknown('Банки 64 КиБ различаются; сравнивается исходный файл целиком.')
  image=raw.slice(0,B25_SIZE);mirror=true
 }
 if(image.length!==B25_SIZE||reference.length!==B25_SIZE)return unknown('Размер не совпадает с профилем B25 7951.')
 const mask=new Uint8Array(B25_SIZE)
 for(const e of entries)if(canDraft(e,entries)){const r=span(e);mask.fill(1,r.start,r.end)}
 // These are checksum storage bytes, not editable data. Identification is not checksum verification.
 mask[0x799c]=mask[0x799d]=1
 let difference=false
 for(let i=0;i<B25_SIZE;i++)if(image[i]!==reference[i]){
  if(!mask[i])return unknown('Различие вне подтверждённых тел калибровок: BIN '+hex(i)+'.')
  difference=true
 }
 return {kind:difference?'CAL_B25':'STOCK_B25',bytes:image,original:raw,mirror,
  reason:difference?'Совпали код, каталог и оси. Отличия только в признанных телах/поле CAL; контрольная сумма не проверялась.':
   'Побайтовое совпадение с закреплённым 7951 B25.'}
}
export function compareBuffers(a:Uint8Array,b:Uint8Array){
 const changed:number[]=[],ranges:Span[]=[]
 for(let i=0;i<Math.max(a.length,b.length);i++)if(a[i]!==b[i]){
  changed.push(i)
  const last=ranges.at(-1)
  if(last?.end===i)last.end=i+1
  else ranges.push({start:i,end:i+1})
 }
 return {changed,ranges}
}
export function comparablePair(a:ImageProfile,b:ImageProfile){return a.kind!=='UNKNOWN'&&b.kind!=='UNKNOWN'}
export function rawValue(image:Uint8Array,e:CalibrationEntry,index:number){
 const pos=e.start+index*e.width
 if(index<0||index>=e.rows*e.cols||pos<0||!Number.isInteger(index)||pos+e.width>image.length)return null
 if(e.width===1)return e.signed&&image[pos]>=128?image[pos]-256:image[pos]
 const raw=e.little?image[pos]+image[pos+1]*256:image[pos]*256+image[pos+1]
 return e.signed&&raw>=32768?raw-65536:raw
}
export type Overlay=ReadonlyMap<number,number>
export function cellBytes(image:Uint8Array,e:CalibrationEntry,index:number,overlay:Overlay=new Map()){
 const pos=e.start+index*e.width
 const raw=rawValue(image,e,index)
 if(raw===null||!overlay.has(pos))return raw
 return overlay.get(pos)!
}
export function addDraft(prior:Overlay,b:ImageProfile,a:ImageProfile,entries:readonly CalibrationEntry[],id:string,index:number,value:number):Overlay{
 const e=entries.find(row=>row.id===id)
 if(!e||!comparablePair(a,b)||!canDraft(e,entries))throw Error('Черновик доступен только для неподвижных тел признанных карт B25.')
 if(!Number.isInteger(index)||index<0||index>=e.rows*e.cols||!Number.isInteger(value)||value<0||value>2**(8*e.width)-1)throw Error('Вне диапазона RAW ячейки.')
 const next=new Map(prior),pos=e.start+index*e.width
 if(rawValue(b.bytes,e,index)===value)next.delete(pos)
 else next.set(pos,value)
 return next
}
