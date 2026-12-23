import {B25_SHA,B25_SIZE,catalogConflict,overlaps,span} from './calibrationCompare'
import type {CalibrationEntry,Span} from './calibrationCompare'
import {xdfMath} from './mapUnits'

export const MAX_CAL_XDF=3_000_000
export type ScaledField={factor:number;unit:'об/мин';source:string}
export type XdfMatch={status:string;blockDraft?:boolean;scale?:ScaledField}
export type XdfResult={rows:ReadonlyMap<string,XdfMatch>;definitions:number;unmapped:number;coordinate:string;issues:string[]}
type Definition={range:Span;claim:Span;rows:number;cols:number;bits:number;little:boolean;signed:boolean;packed:boolean;kind:'table'|'field';formula:string|null;unit:string;eligible:boolean}
const unknown='RAW · физическая формула не подтверждена.'
const scales:Readonly<Record<string,ScaledField>>=Object.freeze({
 'map:F7FC':{factor:10,unit:'об/мин',source:'XDF 7951 + точный B25: F802…F805. Целевые обороты, не измерение.'},
 'map:EF24':{factor:40,unit:'об/мин',source:'XDF 7951 + точный B25: EF2A…EF2D. Порог сравнения, не целевые обороты.'},
})
const local=(e:Element,k:string)=>Array.from(e.children).filter(c=>c.tagName===k)
const one=(e:Element,k:string)=>{const found=local(e,k);return found.length===1?found[0]:null}
const num=(x:string|null,missing=NaN)=>x===null?missing:/^(?:0x[\da-f]+|\d+)$/i.test(x.trim())&&Number.isSafeInteger(Number(x))?Number(x):NaN
const rpm=(s:string)=>/^(?:rpm|r\/min|1\/min|об\/мин)$/i.test(s.trim().replace(/\s*/g,''))
const interval=(start:number,length:number)=>Number.isSafeInteger(start)&&Number.isSafeInteger(length)&&start>=0&&length>0&&start+length<=B25_SIZE

export function parseCalibrationXdf(text:string,entries:readonly CalibrationEntry[]):XdfResult{
 if(!text.trim()||text.length>MAX_CAL_XDF||/<!\s*(?:DOCTYPE|ENTITY)/i.test(text))throw Error('XDF пуст, слишком велик или содержит запрещённый DTD/ENTITY.')
 const xml=new DOMParser().parseFromString(text,'application/xml'),root=xml.documentElement
 if(root.tagName!=='XDFFORMAT'||xml.getElementsByTagName('parsererror').length)throw Error('Не удалось прочитать полноценный XDF XML.')
 const header=one(root,'XDFHEADER')
 if(!header)throw Error('Нужен единственный заголовок XDFHEADER.')
 const office=local(header,'MOTRONICPROFILE')
 if(office.length>1||office[0]&&office[0].getAttribute('sha256')?.toLowerCase()!==B25_SHA)throw Error('XDF заявляет несовместимый профиль; данные оставлены в RAW.')
 const offsetNode=one(header,'BASEOFFSET')
 if(local(header,'BASEOFFSET').length>1)throw Error('Конфликт BASEOFFSET.')
 const offset=offsetNode?num(offsetNode.getAttribute('offset')):0
 const subtract=offsetNode?num(offsetNode.getAttribute('subtract'),0):0
 if(!((offset===0&&[0,1].includes(subtract))||(offset===B25_SIZE&&subtract===1)))throw Error('BASEOFFSET не поддерживается: только BIN +0 или CPU −0x8000.')
 const toFile=(a:number)=>a-offset
 const regionNodes=local(header,'REGION')
 if(regionNodes.length>1)throw Error('Несколько областей XDF не поддерживаются.')
 const region=regionNodes[0]
 const regionA=region?num(region.getAttribute('startaddress')):0
 const regionStart=offset&&regionA>=offset?toFile(regionA):regionA
 const regionLength=region?num(region.getAttribute('size')):B25_SIZE
 if(!interval(regionStart,regionLength))throw Error('Диапазон области XDF выходит за профиль 32 КиБ.')
 const defaults=one(header,'DEFAULTS')
 if(local(header,'DEFAULTS').length>1)throw Error('Конфликт настроек DEFAULTS.')
 const defaultBits=defaults?num(defaults.getAttribute('datasizeinbits')):NaN
 const defaultEndian=defaults?num(defaults.getAttribute('lsbfirst'),0):0
 const defaultSigned=defaults?num(defaults.getAttribute('signed'),0):0
 const defaultFloat=defaults?num(defaults.getAttribute('float'),0):0
 if(![defaultEndian,defaultSigned,defaultFloat].every(x=>x===0||x===1))throw Error('Неясные настройки разрядности XDF.')

 const candidates=Array.from(root.children).filter(x=>['XDFTABLE','XDFCONSTANT'].includes(x.tagName))
 if(candidates.length>4096)throw Error('Слишком много элементов XDF.')
 const definitions:Definition[]=[],issues:string[]=[],badClaims:Span[]=[]
 let unsafeStride=false
 for(const node of candidates){
  const kind=node.tagName==='XDFTABLE'?'table':'field'
  const z=kind==='table'?local(node,'XDFAXIS').filter(x=>x.getAttribute('id')==='z'):[node]
  const axes=z.flatMap(x=>local(x,'EMBEDDEDDATA'))
  for(const data of axes){
   const dims=(a:string)=>num(data.getAttribute(a),kind==='field'?1:NaN)
   const rows=dims('mmedrowcount'),cols=dims('mmedcolcount')
   const bits=num(data.getAttribute('mmedelementsizebits'),defaultBits)
   const start=toFile(num(data.getAttribute('mmedaddress')))
   const length=rows*cols*(bits/8)
   if(!Number.isSafeInteger(rows)||!Number.isSafeInteger(cols)||rows<1||cols<1||
      ![8,16,32,64].includes(bits)||!interval(start,length)){
    if(Number.isSafeInteger(start)&&start>=0&&start<B25_SIZE)badClaims.push({start,end:Number.isSafeInteger(length)&&length>0?Math.min(B25_SIZE,start+length):start+1})
    if(issues.length<8)issues.push('Элемент с неверным адресом, размером или разрядностью пропущен.')
    continue
   }
   const flags=num(data.getAttribute('mmedtypeflags'),defaultSigned+2*defaultEndian)
   const layout=[0,1,2,3].includes(flags)&&!defaultFloat
   const major=num(data.getAttribute('mmedmajorstridebits'),0),minor=num(data.getAttribute('mmedminorstridebits'),0)
   // The project's archived XDF explicitly uses one element's width on both stride
   // fields for flat vectors. Independent 1D axes, unit stride, no reordering.
   const packed=(major===0&&minor===0)||((rows===1||cols===1)&&major===bits&&minor===bits)
   if(!Number.isSafeInteger(major)||!Number.isSafeInteger(minor))unsafeStride=true
   // Unsupported positive strides are not read: overestimate the possible span
   // so they cannot silently overlap a different definition we would otherwise trust.
   const extra=!packed&&Number.isFinite(major+minor)?(Math.max(rows,cols)-1)*(major+minor)/8:0
   const claim={start,end:Math.min(B25_SIZE,start+length+Math.ceil(extra))}
   const axis=data.parentElement!
   const math=one(axis,'MATH'),formula=math?.getAttribute('equation')??null
   const variables=math?Array.from(math.children):[]
   const validVar=variables.length<=1&&variables.every(v=>v.tagName==='VAR'&&v.attributes.length===1&&v.getAttribute('id')?.toUpperCase()==='X'&&!v.children.length&&!v.textContent?.trim())
   const unit=one(axis,'units')?.textContent?.trim()??''
   definitions.push({range:{start,end:start+length},claim,rows,cols,bits,little:!!(flags&2),signed:!!(flags&1),packed,kind,
    formula:validVar?formula:null,unit,eligible:layout&&axes.length===1&&z.length===1&&start>=regionStart&&start+length<=regionStart+regionLength})
  }
  if(!axes.length&&issues.length<8)issues.push('Элемент без однозначного адреса данных пропущен.')
 }
 const rows=new Map<string,XdfMatch>(),used=new Set<Definition>()
 for(const e of entries){
  const range=span(e),matches=definitions.filter(x=>overlaps(x.claim,range))
  for(const item of matches)used.add(item)
  if(unsafeStride){rows.set(e.id,{status:'RAW · XDF содержит неплотную раскладку; пересечения не исключены.',blockDraft:true});continue}
  if(badClaims.some(x=>overlaps(x,range))){rows.set(e.id,{status:'RAW · неверное описание занимает этот адрес XDF.',blockDraft:true});continue}
  if(catalogConflict(e,entries)){rows.set(e.id,{status:'RAW · пересечение адресов каталога.',blockDraft:true});continue}
  if(!matches.length){rows.set(e.id,{status:'RAW · в XDF нет совпадающего диапазона.'});continue}
  if(matches.length!==1){rows.set(e.id,{status:'RAW · перекрывающиеся определения XDF.',blockDraft:true});continue}
  const d=matches[0]
  // If a second definition overlaps any part of this definition it cannot own a scale.
  if(definitions.some(x=>x!==d&&overlaps(x.claim,d.claim))){rows.set(e.id,{status:'RAW · перекрывающиеся определения XDF.',blockDraft:true});continue}
  if(!d.packed){rows.set(e.id,{status:'RAW · XDF задаёт неплотную раскладку; диапазон не подтверждён.',blockDraft:true});continue}
  const sameShape=d.rows===e.rows&&d.cols===e.cols
  // A contiguous Z vector has the same byte order as 1xN or Nx1. Never transpose 2D.
  const linear=(d.rows===1||d.cols===1)&&(e.rows===1||e.cols===1)&&d.rows*d.cols===e.rows*e.cols
  if(d.range.start!==range.start||d.range.end!==range.end||!(sameShape||linear)||d.bits!==8*e.width||
    d.signed!==e.signed||e.width===2&&d.little!==e.little||d.kind!==(e.kind==='field'?'field':'table')||!d.eligible||!d.packed){
   rows.set(e.id,{status:'RAW · адрес, форма, диапазон или разрядность не совпали.',blockDraft:true});continue
  }
  const expected=scales[e.id]
  if(!expected){rows.set(e.id,{status:e.kind==='maf'?'RAW · 256×1 LE16 подтверждено; шкала расхода воздуха неизвестна.':unknown});continue}
  const formula=d.formula?xdfMath(d.formula):null
  let matchesProof=!!formula&&rpm(d.unit)
  if(formula)for(let raw=0;raw<256&&matchesProof;raw++)if(!Number.isFinite(formula(raw))||Math.abs(formula(raw)-raw*expected.factor)>1e-8)matchesProof=false
  if(!matchesProof){rows.set(e.id,{status:'RAW · формула или единица XDF расходится с проверенной шкалой.'});continue}
  rows.set(e.id,{status:sameShape?'Совпали профиль, диапазон, форма и шкала XDF.':'Вектор 1×N/N×1 нормализован без перестановки данных.',scale:expected})
 }
 if(definitions.length<candidates.length&&issues.length===0)issues.push('Часть элементов не описывает пригодный для сравнения диапазон.')
 return {rows,definitions:candidates.length,unmapped:definitions.length-used.size,coordinate:offset?'CPU − 0x8000':'файловые адреса',issues}
}
const item=(title:string,addr:string,rows:number,cols:number,bits:number,flags:number,unit:string,formula:string)=>
 `<XDFTABLE><title>${title}</title><XDFAXIS id="z"><EMBEDDEDDATA mmedaddress="${addr}" mmedelementsizebits="${bits}" mmedrowcount="${rows}" mmedcolcount="${cols}" mmedtypeflags="${flags}" mmedmajorstridebits="0" mmedminorstridebits="0"/><units>${unit}</units><MATH equation="${formula}"><VAR id="X"/></MATH></XDFAXIS></XDFTABLE>`
// Minimal independently authored test fixture; not a distribution of somebody else's XDF.
export const exampleCalibrationXdf=`<XDFFORMAT version="1.70"><XDFHEADER><deftitle>Пример 7951 B25</deftitle><MOTRONICPROFILE sha256="${B25_SHA}"/><BASEOFFSET offset="0x8000" subtract="1"/><REGION startaddress="0x8000" size="0x8000"/></XDFHEADER>`+
 item('Целевые обороты ХХ','0xF802',4,1,8,0,'rpm','X * 10')+
 item('Порог ХХ','0xEF2A',4,1,8,0,'rpm','40 * X')+
 item('Лаг форсунок', '0xEF71',5,1,8,0,'ms','X * 0.01')+
 item('ДМРВ','0xEBFC',256,1,16,2,'kg/h','X')+'</XDFFORMAT>'
