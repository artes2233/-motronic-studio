import {Table,maps,stock,project,restore,check,readNames} from './project'
import {exportXdf} from '../server/xdf'
import {scanMaps} from './mapFinder'
import {XdfScale,xdfMath} from './mapUnits'

export type Def={title:string,description:string,unit:string,k:number,b:number,decimals:number}
export type Defs=Record<number,Def>
export type Book={defs:Defs,xdf?:Record<number,XdfScale>,notes:string,versions:{name:string,data:string}[]}
export type View={id:number,open:number[],mode:string,end:number}
export const newBook=():Book=>({defs:{},notes:'',versions:[]})
export function initial(m:Table):Def{return {title:m.title,description:m.description,unit:'RAW',k:1,b:0,decimals:0}}
function clean(s:string,max:number,required=false){
 check(typeof s==='string'&&s.length<=max&&!/[\x00-\x08\x0B\x0C\x0E-\x1F\uD800-\uDFFF\uFFFE\uFFFF]/u.test(s)&&(!required||s.trim()),'Недопустимый текст или длина поля')
 return s
}
export function definition(d:Def):Def{
 const {k,b,decimals}=d
 check(Number.isFinite(k)&&Math.abs(k)>=0.000001&&Math.abs(k)<=1e6&&Number.isFinite(b)&&Math.abs(b)<=1e6&&Number.isInteger(decimals)&&decimals>=0&&decimals<=6,'Проверьте K, смещение и точность')
 return {title:clean(d.title,120,true).trim(),description:clean(d.description,800),unit:clean(d.unit,24,true).trim(),k,b,decimals}
}
export const scaled=(d:Def,v:number)=>(v*d.k+d.b).toFixed(d.decimals)+' '+d.unit
const title='Studio 2 / B25 Linear v1'
export function linearXdf(defs:Defs){
 return exportXdf(maps.map(m=>{
  const d=definition(defs[m.index]||initial(m))
  const a=d.b,z=d.b+d.k*255
  return {...m,...d,eq:'X*'+d.k+(a<0?'':'+')+a,min:Math.min(a,z),max:Math.max(a,z),outputType:'dec' as const}
 }),title,0x6a00,0x799b,0x799c)
}
function exactScale(d:XdfScale):XdfScale {
 const equation=clean(d.equation,120,true).trim()
 check(xdfMath(equation)&&Number.isInteger(d.decimals)&&d.decimals>=0&&d.decimals<=6,'Неподдерживаемая формула XDF')
 return {equation,source:clean(d.source,120,true).trim(),unit:clean(d.unit,28,true).trim(),decimals:d.decimals}
}
function unsigned(a:string|null,empty:number){return a===null?empty:/^(0x[0-9a-f]+|[0-9]+)$/i.test(a.trim())?Number(a):NaN}
// XDF display only: match the existing RAW body and accept simple unsigned byte tables.
function externalXdf(xml:Document,source:string){
 const out:Record<number,XdfScale>={},seen=new Set<number>()
 const offset=xml.querySelector('BASEOFFSET')
 if(offset&&unsigned(offset.getAttribute('offset'),NaN)!==0)return out
 const defaults=Array.from(xml.querySelectorAll('XDFHEADER DEFAULTS'))
 if(defaults.length>1||defaults.some(d=>['signed','float'].some(k=>unsigned(d.getAttribute(k),0)!==0)))return out
 const tables=Array.from(xml.querySelectorAll('XDFTABLE'))
 for(const t of tables){
  const axis=t.querySelector('XDFAXIS[id="z"]'),a=axis?.querySelector('EMBEDDEDDATA')
  if(!a||!axis)continue
  const m=maps.find(x=>x.dataAddr===unsigned(a.getAttribute('mmedaddress'),NaN)&&x.rows===unsigned(a.getAttribute('mmedrowcount'),1)&&x.cols===unsigned(a.getAttribute('mmedcolcount'),1)&&x.bits===unsigned(a.getAttribute('mmedelementsizebits'),NaN))
  if(!m)continue
  if(seen.has(m.index)){delete out[m.index];continue}
  seen.add(m.index)
  if(m.bits!==8||![0,2].includes(unsigned(a.getAttribute('mmedtypeflags'),0))||
    unsigned(a.getAttribute('mmedmajorstridebits'),0)!==0||unsigned(a.getAttribute('mmedminorstridebits'),0)!==0)continue
  const maths=Array.from(axis.children).filter(node=>node.tagName==='MATH')
  if(maths.length!==1)continue
  const math=maths[0],formula=math.getAttribute('equation')
  const variables=Array.from(math.children)
  // Apply only a simple unbound X to the unsigned B25 cell byte.
  if(!formula||variables.length>1||variables.some(v=>v.tagName!=='VAR'||v.attributes.length!==1||v.children.length!==0||v.textContent?.trim()||v.getAttribute('id')?.toUpperCase()!=='X'))continue
  const decimals=unsigned(axis.querySelector('decimalpl')?.textContent?.trim()??null,3)
  try{out[m.index]=exactScale({equation:formula,source,unit:axis.querySelector('units')?.textContent?.trim()||'ед. XDF',decimals})}catch{/* RAW stays available */}
 }
 return out
}

export function importXdf(s:string,old:Defs,source="XDF"){
 check(s.length<=3000000,"Слишком большой XDF")
 const names=readNames(s),defs={...old}
 const xml=new DOMParser().parseFromString(s,'application/xml')
 const full=xml.querySelector('XDFHEADER deftitle')?.textContent===title
 if(full){
  check(xml.querySelector('BASEOFFSET')?.getAttribute('offset')==='0'&&Object.keys(names).length===99&&xml.querySelectorAll('XDFTABLE').length===99,'Повреждён профиль Studio XDF')
  for(const table of xml.querySelectorAll('XDFTABLE')){
   const axis=table.querySelector('XDFAXIS[id="z"]')!,data=axis.querySelector('EMBEDDEDDATA')!
   const m=maps.find(x=>x.dataAddr===Number(data.getAttribute('mmedaddress')))!
   const eq=axis.querySelector('MATH')?.getAttribute('equation')?.match(/^X\*(-?\d+(?:\.\d+)?(?:e[+-]?\d+)?)([+-]\d+(?:\.\d+)?(?:e[+-]?\d+)?)$/i)
   check(eq&&Number(data.getAttribute('mmedtypeflags'))===(m.lsbFirst?2:0)&&data.getAttribute('mmedmajorstridebits')==='0'&&data.getAttribute('mmedminorstridebits')==='0','Поддерживаются линейные шкалы Studio и исходная геометрия B25')
   defs[m.index]=definition({title:table.querySelector('title')!.textContent!,description:table.querySelector('description')?.textContent||'',unit:axis.querySelector('units')?.textContent||'',k:+eq[1],b:+eq[2],decimals:Number(axis.querySelector('decimalpl')?.textContent??-1)})
  }
 }else for(const m of maps)if(names[m.index])defs[m.index]=definition({...defs[m.index]||initial(m),title:names[m.index]})
 const xdf=full?{}:externalXdf(xml,source.slice(0,120))
 return {defs,count:Object.keys(names).length,full,xdf}
}
export function workspace(bytes:Uint8Array,book:Book,view:View){
 return JSON.stringify({...JSON.parse(project(bytes)),workspace:2,book,view})
}
export function unpack(s:string){
 check(s.length<=3000000,'Слишком большой проект')
 const bytes=restore(s),p=JSON.parse(s),book=newBook()
 let view:View={id:27,open:[27,58,57],mode:'Вместе',end:0}
 if(p.workspace===undefined){check(!('book' in p||'view' in p),'Версия проекта отсутствует');return {bytes,book,view}}
 check(p.workspace===2&&p.book&&p.view,'Чужая версия проекта')
 const {id,open,mode,end}=p.view
 check(Array.isArray(open)&&open.length<=7&&open.includes(id)&&open.every(v=>Number.isInteger(v)&&v>0&&v<=99)&&open.length===new Set(open).size,'Ошибка вкладок')
 const m=maps[id-1]
 check(['Таблица','2D','3D','Вместе'].includes(mode)&&!(mode==='3D'&&m.cols===1)&&Number.isInteger(end)&&end>=0&&end<m.cols*m.rows,'Ошибка выделения')
 view={id,open,mode,end}
 book.notes=clean(p.book.notes,4000)
 check(p.book.defs&&typeof p.book.defs==='object'&&!Array.isArray(p.book.defs),'Ошибка шкал')
 for(const [key,d] of Object.entries(p.book.defs)){
  check(/^[1-9]\d?$/.test(key),'Неверный номер карты')
  book.defs[+key]=definition(d as Def)
 }
 if(p.book.xdf!==undefined){
  check(p.book.xdf&&typeof p.book.xdf==='object'&&!Array.isArray(p.book.xdf),'Ошибка файла шкал XDF')
  book.xdf={}
  for(const [key,scale] of Object.entries(p.book.xdf)){
   check(/^[1-9]\d?$/.test(key),'Неверный номер карты XDF')
   book.xdf[+key]=exactScale(scale as XdfScale)
  }
 }
 check(Array.isArray(p.book.versions)&&p.book.versions.length<=12,'Максимум 12 снимков')
 for(const v of p.book.versions){
  check(typeof v.data==='string','Снимок повреждён')
  book.versions.push({name:clean(v.name,70,true),data:project(restore(v.data))})
 }
 return {bytes,book,view}
}

export function locate(buf:Uint8Array,s:string){
 const q=s.replace(/\s+/g,'')
 check(/^(?:[0-9a-fA-F]{2}|\?\?){1,64}$/.test(q)&&/[0-9A-Fa-f]/.test(q),'Введите от 1 до 64 байтов HEX. Маска байта — ??')
 const p=q.match(/../g)!.map(x=>x==='??'?-1:parseInt(x,16)),out:number[]=[]
 outer:for(let i=0;i<=buf.length-p.length;i++){
  for(let j=0;j<p.length;j++)if(p[j]>=0&&p[j]!==buf[i+j])continue outer
  out.push(i)
 }
 return out
}
export const tableAt=(i:number)=>maps.find(m=>i>=m.dataAddr&&i<m.dataAddr+m.rows*m.cols)
export function catalog(buf:Uint8Array){
 check(buf.length===32768,'Ожидается образ B25')
 const same=(a:number,z:number)=>a>=0&&z>a&&buf.subarray(a,z).every((v,k)=>v===stock[a+k])
 return maps.filter(m=>same(m.ptrSlot!-32768,m.ptrSlot!-32766)&&same(m.headerAddr!-32768,m.dataAddr))
}
export function candidates(buf:Uint8Array,format:string){
 const covered=catalog(buf).map(m=>[m.headerAddr!-32768,m.dataAddr+m.rows*m.cols] as [number,number])
 return scanMaps(buf,covered,{bits:format==='U8'?8:16,lsbFirst:format!=='BE16'}).filter(c=>c.bits===(format==='U8'?8:16)&&(c.bits===8||c.lsbFirst===(format==='LE16'))&&c.address>=0&&c.address+c.rows*c.cols*c.bits/8<=buf.length)
}

// Flat road, one gear. Estimate only from explicit speed and timestamps.
export const demo='time_s,rpm,speed_kmh\n'+Array.from({length:61},(_,i)=>{
 const speed=40+i*1.35-i*i*0.004
 return [(i/10).toFixed(1),Math.round(speed*48),speed.toFixed(3)].join(',')
}).join('\n')
export function dyno(s:string,mass:number,cda:number,rolling:number){
 check(Number.isFinite(mass)&&mass>=300&&mass<=5000&&Number.isFinite(cda)&&cda>=0.1&&cda<=3&&Number.isFinite(rolling)&&rolling>=0&&rolling<=0.08,'Масса 300…5000 кг, CdA 0,1…3 м², Crr 0…0,08')
 check(s.length<=2000000,'CSV слишком велик')
 const lines=s.trim().split(/\r?\n/),head=lines.shift()!.toLowerCase()
 const sep=head.includes(';')?';':head.includes('\t')?'\t':','
 const fields=head.split(sep).map(x=>x.trim())
 const idx=['time_s','rpm','speed_kmh'].map(k=>fields.indexOf(k))
 check(idx.every(i=>i>=0)&&new Set(fields).size===fields.length,'Нужны колонки time_s, rpm, speed_kmh. Скорость обязательна.')
 check(lines.length>=7&&lines.length<=20000,'Нужно от 7 до 20 000 точек одного разгона')
 let last=-Infinity,ratio=0
 const samples=lines.map((line,i)=>{
  const a=line.split(sep)
  const [t,r,v]=idx.map(j=>{
   const q=a[j]?.trim().replace(',','.')
   check(q&&/^\d+(\.\d+)?$/.test(q)&&Number.isFinite(+q),'Проверьте строку '+(i+2))
   return +q
  })
  check(t<=1e9&&t>last&&(!i||t-last<=0.5)&&r>=400&&r<=15000&&v>=5&&v<=400,'Разрыв времени или неверные показания в строке '+(i+2))
  last=t
  if(!i)ratio=r/v
  check(Math.abs(r/v/ratio-1)<=0.08,'Выберите разгон на одной передаче без пробуксовки')
  return {t,r,v:v/3.6}
 })
 check(last-samples[0].t>=1&&samples.at(-1)!.v>samples[0].v,'Нужен разгон длительностью от 1 секунды')
 const out=[]
 for(let i=2;i<samples.length-2;i++){
  const {t,r,v}=samples[i],w=samples.slice(i-2,i+3)
  const mean=w.reduce((s,x)=>s+x.t,0)/5
  const a=w.reduce((s,x)=>s+(x.t-mean)*(x.v-v),0)/w.reduce((s,x)=>s+(x.t-mean)**2,0)
  check(w[4].t-w[0].t>=0.0799999&&Number.isFinite(a),'Слишком частые замеры. Приведите лог к частоте до 50 Гц.')
  const kw=(mass*(a+rolling*9.80665)+0.5*1.225*cda*v*v)*v/1000
  out.push({t,r,v:v*3.6,kw,ps:kw/0.73549875,nm:kw*30000/(Math.PI*r)})
 }
 return out
}
