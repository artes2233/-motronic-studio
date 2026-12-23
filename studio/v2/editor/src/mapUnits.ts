// B25/7951 presentation only: do not use these transforms to write ROM bytes.
export type Scale={k:number,b:number,unit:string,decimals:number}
export type XdfScale={equation:string,unit:string,decimals:number,source:string}
export type ViewScale={unit:string,decimals:number,label:string,proof:'B25_DME31'|'XDF_HYPOTHESIS'|'USER',evaluate:(x:number)=>number}
export type ViewMode='verified'|'raw'|'user'|'xdf-angle'|'xdf-ratio'|'xdf-offset'|'xdf-file'
const byte=(x:number)=>Number.isInteger(x)&&x>=0&&x<=255
export const rpmCd=(x:number)=>byte(x)?x*40:null
type CdView={source:string;run:string|null;done:boolean;frame:{slot:number;nativeTick?:number;ram:readonly number[];rpmEvidence?:unknown}|null}
type CdReceipt={schema?:unknown;source?:unknown;run?:unknown;slot?:unknown;nativeTick?:unknown;nativeHz?:unknown;address?:unknown;raw?:unknown}
// Sampled stock-VM RAM, not a named diagnostic reply.
export function stockVmRpm(v:CdView){
 const f=v.frame, r=f?.rpmEvidence as CdReceipt|null|undefined
 if(v.done||v.source!=='B25_VM'||!v.run||!/^[a-f0-9]{32}$/.test(v.run)||!f||!r||
    r.schema!=='studio-v2-b25-cd/v1'||r.source!=='STOCK_B25_VM_RAM'||r.run!==v.run||
    !Number.isSafeInteger(f.slot)||f.slot<0||f.slot>=Math.floor((Number.MAX_SAFE_INTEGER-200)/480000)||
    typeof f.nativeTick!=='number'||!Number.isSafeInteger(f.nativeTick)||
    f.nativeTick<(f.slot+1)*480000||f.nativeTick>=(f.slot+1)*480000+200||
    r.slot!==f.slot||r.nativeHz!==12000000||r.nativeTick!==f.nativeTick||r.address!==0xcd||
    typeof r.raw!=='number'||!byte(r.raw)||!Array.isArray(f.ram)||f.ram.length!==8||r.raw!==f.ram[0])return null
 return {rpm:r.raw*40,raw:r.raw,nativeTick:f.nativeTick}
}
export const angleAe=(x:number)=>byte(x)?78-.75*x:null
export function axisView(varId:number|null|undefined,raw:number[],mode:ViewMode){
 if(mode!=='raw'&&varId===0xcd&&raw.every(byte))return {label:'Обороты, об/мин',short:'об/мин',values:raw.map(x=>rpmCd(x)!),source:'B25 CD × 40 · шкала DME31, подтверждена в архиве VM'}
 if(varId===null||varId===undefined)return {label:'Без оси',short:'—',values:raw,source:'Ось отсутствует в структуре карты'}
 const a=varId.toString(16).toUpperCase().padStart(2,'0')
 return {label:'Код '+a,short:a,values:raw,source:'Код оси, физическая шкала не подтверждена'}
}
// Treat imported formulas as pure data. No JavaScript evaluation, calls or external variables.
export function xdfMath(source:string):((x:number)=>number)|null{
 if(typeof source!=='string'||!source.trim()||source.length>120)return null
 const token=/\s*(\d+(?:\.\d*)?(?:e[+-]?\d+)?|\.\d+(?:e[+-]?\d+)?|X|[+*/()\-])/iy
 const t:string[]=[];let at=0
 while(at<source.length&&source.slice(at).trim()){
  token.lastIndex=at
  const m=token.exec(source)
  if(!m||t.length>=64)return null
  t.push(m[1].toUpperCase());at=token.lastIndex
 }
 type F=(x:number)=>number
 let i=0
 const bad=()=>{throw new Error('XDF math')}
 function atom(d:number):F{
  if(d>16)bad()
  const v=t[i++]
  if(v==='('){const e=sum(d+1);if(t[i++]!==')')bad();return e}
  if(v==='X')return x=>x
  if(v==='+'||v==='-'){const f=atom(d+1);return v==='+'?f:x=>-f(x)}
  const n=Number(v)
  if(!Number.isFinite(n)||Math.abs(n)>1e9)bad()
  return ()=>n
 }
 function product(d:number):F{
  let f=atom(d)
  while(t[i]==='*'||t[i]==='/'){
   const op=t[i++],a=f,b=atom(d)
   f=op==='*'?x=>a(x)*b(x):x=>a(x)/b(x)
  }
  return f
 }
 function sum(d:number):F{
  let f=product(d)
  while(t[i]==='+'||t[i]==='-'){
   const op=t[i++],a=f,b=product(d)
   f=op==='+'?x=>a(x)+b(x):x=>a(x)-b(x)
  }
  return f
 }
 try{const f=sum(0);return i===t.length?f:null}catch{return null}
}
function display(s:Scale,label:string,proof:ViewScale['proof']):ViewScale{
 return {unit:s.unit,decimals:s.decimals,label,proof,evaluate:x=>x*s.k+s.b}
}
export function choices(tag:string,user?:Scale,xdf?:XdfScale):ViewMode[]{
 const list:ViewMode[]=['verified','raw']
 if(user)list.push('user')
 if(xdf)list.push('xdf-file')
 if(tag==='F425'||tag==='F337')list.push('xdf-angle')
 if(tag==='F0FC')list.push('xdf-ratio','xdf-offset')
 return list
}
export const label:Record<ViewMode,string>={verified:'Подтверждённые единицы',raw:'RAW',user:'Шкала пользователя','xdf-file':'Шкала из файла XDF','xdf-angle':'XDF: поправка, °','xdf-ratio':'XDF: коэффициент X/128','xdf-offset':'XDF: поправка X−128'}
export function cellView(tag:string,requested:ViewMode,user?:Scale,xdf?:XdfScale,body:number[]=[]):ViewScale|null{
 const mode=choices(tag,user,xdf).includes(requested)?requested:'verified'
 switch(mode){
 case 'user':return user?display(user,'Шкала пользователя','USER'):null
 case 'xdf-file':{
  if(!xdf)return null
  const evalXdf=xdfMath(xdf.equation)
  if(!evalXdf||!body.every(x=>{const n=evalXdf(x);return Number.isFinite(n)&&Math.abs(n)<=1e9}))return null
  return {unit:xdf.unit,decimals:xdf.decimals,label:'Шкала XDF, не подтверждена ЭБУ: '+xdf.equation+' · '+xdf.source,proof:'XDF_HYPOTHESIS',evaluate:evalXdf}
 }
 case 'xdf-angle':return display({k:.75,b:-22.5,unit:'° XDF',decimals:2},'Гипотеза XDF: вклад карты, не конечный УОЗ','XDF_HYPOTHESIS')
 case 'xdf-ratio':return display({k:1/128,b:0,unit:'× XDF',decimals:3},'Гипотеза XDF: X/128, не AFR и не длительность впрыска','XDF_HYPOTHESIS')
 case 'xdf-offset':return display({k:1,b:-128,unit:'ед. XDF',decimals:0},'Гипотеза XDF: X−128, не AFR и не длительность впрыска','XDF_HYPOTHESIS')
 default:return null
 }
}
export const convert=(v:number,scale:ViewScale|null)=>scale?scale.evaluate(v):v
export const shown=(v:number,scale:ViewScale|null)=>scale?convert(v,scale).toFixed(scale.decimals):String(v)
