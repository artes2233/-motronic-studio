export const MAP='F0FC', CLOCK=12_000_000, MAX_ARCHIVE=4*1024*1024
export const BODY=Object.freeze({start:0xf11c,end:0xf1db})
export const phases=['A1','B','A2'] as const
export type Phase=typeof phases[number]
const names=['rpm','load','pedal','iat','ect'] as const
export type Input=typeof names[number]
export type Inputs=Record<Input,number|null>
export type Limits={rpm:number;load:number;pedal:number;iat:number;ect:number;windows:number;word:number;delayMs:number}
export const defaults:Limits={rpm:40,load:1,pedal:1,iat:1,ect:1,windows:3,word:2,delayMs:10}
export const inputLabels:Record<Input,string>={rpm:'Обороты, об/мин',load:'Заданная нагрузка, %',pedal:'Педаль, %',iat:'Воздух IAT, °C',ect:'ОЖ ECT, °C'}
type Signal={address:number;pc:number;raw:number;tick:number}
type Output={word:number;latch:number;accepted:number}
type Row={key:number;start:number;end:number;applied:number|null;inputs:Inputs;read:Signal|null;out:Output|null}
export type Archive={phase:Phase;study:string;rows:Row[]}
export type ResultStatus='NEED_PHASES'|'SOURCE_MISMATCH'|'NO_READ'|'READ_UNRESOLVED'|'RETURN_NOT_PROVEN'|'EFFECT_AND_RESTORED'
export const findings={
 absent:'Нет соответствующего окна второй фазы',
 unread:'Нет сохранённого чтения карты в одной из фаз',
 inputsMissing:'Нет одного или нескольких подтверждённых входов',
 inputsDiffer:'Различаются обороты, нагрузка, педаль, IAT или ОЖ',
 cell:'Не совпала ячейка карты или PC её чтения',
 output:'Не записано принятое слово 6040',
 order:'Нарушен порядок «вход → чтение → выход»',
 delay:'Выход находится вне заданного окна задержки',
 unchanged:'Прочитанный байт B не изменился',
 tooSmall:'Изменение слова меньше порога',
 unstable:'Не набрано устойчивое непрерывное окно',
 disagreement:'Устойчивые изменения имеют разные знаки',
 notRestored:'В A2 не восстановились RAW ячейки и/или слово 6040',
} as const
type Reason=keyof typeof findings
type TestPair={a:Row;b:Row;delta:number;delay:number}
type Qualified={keys:number[];direction:number}
type Range={min:number;max:number;available:number}
type PhaseStats={slots:number;reads:number;outputs:number;inputs:Partial<Record<Input,Range>>}
export type Analysis={
 status:ResultStatus;reasons:Partial<Record<Reason,number>>;returnReasons:Partial<Record<Reason,number>>;
 observed:Record<Phase,PhaseStats|null>;compared:number;stable:number;restored:number;maxDelayMs:number|null;
 delta:Range|null;groups:Qualified[];witnesses:{key:number;cpu:number;delta:number;delayMs:number;restored:boolean}[]
}
function check(ok:unknown,reason:string):asserts ok{if(!ok)throw Error(reason)}
function object(x:unknown):Record<string,unknown>{check(x!==null&&typeof x==='object'&&!Array.isArray(x),'Ожидается объект архива');return x as Record<string,unknown>}
function int(x:unknown,lo:number,hi:number){
 check(typeof x==='number'&&Number.isSafeInteger(x)&&x>=lo&&x<=hi,'Число вне диапазона квитанции')
 return x
}
function input(k:Input,v:unknown):number|null{
 if(v===null||v===undefined)return null
 const p=object(v)
 check(typeof p.value==='number'&&Number.isFinite(p.value),'Неверная величина '+k)
 let n=p.value
 if(k==='rpm'){
  check(p.unit==='rpm'||p.unit==='rev/s','Обороты: используйте rpm или rev/s')
  n*=p.unit==='rev/s'?60:1
  check(n>=0&&n<=12000,'Обороты вне диапазона')
 }else if(k==='load'||k==='pedal'){
  check(p.unit==='%'||p.unit==='fraction','Нагрузка и педаль: используйте % или fraction')
  n*=p.unit==='fraction'?100:1
  check(n>=0&&n<=100,'Процент вне диапазона')
 }else{
  check(p.unit==='C'||p.unit==='K','Температура: используйте C или K')
  n-=p.unit==='K'?273.15:0
  check(n>=-60-1e-8&&n<=160+1e-8,'Температура вне диапазона')
 }
 return Math.round(n*1e6)/1e6
}
export function parsePhase(text:string,expected:Phase):Archive{
 check(text.length<=MAX_ARCHIVE,'Архив больше 4 МиБ')
 const p=object(JSON.parse(text.replace(/^\uFEFF/,'')))
 check(p.schema==='studio-map-impact-phase/v1'&&p.source==='ARCHIVED_NATIVE_VIRTUAL'&&p.profile==='B25_7951_12MHZ'&&
  p.clockHz===CLOCK&&p.map===MAP&&p.metric==='6040_RAW16'&&p.phase===expected&&p.cleanEnd===true,
  'Источник, карта, фаза или завершение не согласованы: нужен завершённый виртуальный B25/F0FC (12 МГц).')
 check(p.fixture===undefined||p.fixture===false,'Изолированный синтетический набор не принимается как архив')
 check(typeof p.study==='string'&&/^[a-z0-9][a-z0-9._-]{0,79}$/i.test(p.study),'Нет допустимого идентификатора исследования')
 check(Array.isArray(p.windows)&&p.windows.length>=1&&p.windows.length<=2000,'Нужны 1–2000 окон')
 const max=Number.MAX_SAFE_INTEGER
 let prevKey=-1, prevEnd=-1
 const rows=p.windows.map(value=>{
  const w=object(value),key=int(w.key,0,1000000),start=int(w.startTick,0,max-1),end=int(w.endTick,start+1,max)
  check(key>prevKey&&start>=prevEnd&&end-start<=2*CLOCK,'Нарушен порядок или размер окон')
  prevKey=key;prevEnd=end
  const v=w.inputs===null||w.inputs===undefined?{}:object(w.inputs)
  const inputs={rpm:input('rpm',v.rpm),load:input('load',v.load),pedal:input('pedal',v.pedal),iat:input('iat',v.iat),ect:input('ect',v.ect)}
  let read:Signal|null=null,out:Output|null=null
  if(w.read!==null&&w.read!==undefined){
   const q=object(w.read)
   read={address:int(q.address,BODY.start,BODY.end),pc:int(q.pc,0,0xffff),raw:int(q.raw,0,255),tick:int(q.tick,start,end-1)}
  }
  if(w.output!==null&&w.output!==undefined){
   const q=object(w.output)
   check(q.type==='6040_RAW16','Недопустимый тип наблюдаемого выхода')
   out={word:int(q.word,0,65535),latch:int(q.latchTick,start,end-1),accepted:int(q.acceptedTick,start,end-1)}
  }
  return {key,start,end,applied:w.appliedTick===null||w.appliedTick===undefined?null:int(w.appliedTick,start,end-1),inputs,read,out}
 })
 return {phase:expected,study:p.study,rows}
}
export function validLimits(l:Limits){
 return names.every(k=>Number.isFinite(l[k])&&l[k]>=0&&l[k]<=(k==='rpm'?1000:20))&&
  Number.isInteger(l.windows)&&l.windows>=2&&l.windows<=100&&Number.isInteger(l.word)&&l.word>=1&&l.word<=65535&&
  Number.isFinite(l.delayMs)&&l.delayMs>=.01&&l.delayMs<=40
}
const count=(out:Partial<Record<Reason,number>>,r:Reason,value=1)=>out[r]=(out[r]??0)+value
const close=(a:Inputs,b:Inputs,l:Limits)=>names.every(k=>a[k]!==null&&b[k]!==null&&Math.abs(a[k]!-b[k]!)<=l[k]+1e-8)
const compare=(a:Row|undefined,b:Row|undefined,l:Limits):TestPair|Reason=>{
 if(!a||!b)return 'absent'
 if(!a.read||!b.read)return 'unread'
 if(names.some(k=>a.inputs[k]===null||b.inputs[k]===null)||a.applied===null||b.applied===null)return 'inputsMissing'
 if(!close(a.inputs,b.inputs,l))return 'inputsDiffer'
 if(a.read.address!==b.read.address||a.read.pc!==b.read.pc)return 'cell'
 if(!a.out||!b.out)return 'output'
 if(a.applied>a.read.tick||b.applied>b.read.tick||a.out.latch<=a.read.tick||b.out.latch<=b.read.tick||
    a.out.accepted<a.out.latch||b.out.accepted<b.out.latch)return 'order'
 const delay=Math.max(a.out.latch-a.read.tick,b.out.latch-b.read.tick)*1000/CLOCK
 if(delay>l.delayMs+1e-9)return 'delay'
 return {a,b,delta:b.out.word-a.out.word,delay}
}
const adjacent=(a:TestPair,b:TestPair)=>b.a.key===a.a.key+1&&b.a.start===a.a.end&&b.b.start===a.b.end
const ranges=(values:number[]):Range|undefined=>values.length?{min:Math.min(...values),max:Math.max(...values),available:values.length}:undefined
const stats=(run:Archive|undefined):PhaseStats|null=>{
 if(!run)return null
 const inputs:PhaseStats['inputs']={}
 for(const k of names){
  const group=ranges(run.rows.map(r=>r.inputs[k]).filter((x):x is number=>x!==null))
  if(group)inputs[k]=group
 }
 return {slots:run.rows.length,reads:run.rows.filter(r=>r.read).length,outputs:run.rows.filter(r=>r.out).length,inputs}
}
export function inspectPhases(by:Partial<Record<Phase,Archive>>,l:Limits):Analysis{
 const result:Analysis={status:'NEED_PHASES',reasons:{},returnReasons:{},observed:{A1:stats(by.A1),B:stats(by.B),A2:stats(by.A2)},
  compared:0,stable:0,restored:0,maxDelayMs:null,delta:null,groups:[],witnesses:[]}
 check(validLimits(l),'Пороги вне допустимого диапазона')
 if(!by.A1||!by.B||!by.A2)return result
 if(phases.some(p=>by[p]!.study!==by.A1!.study||by[p]!.phase!==p)){result.status='SOURCE_MISMATCH';return result}
 const a1=new Map(by.A1.rows.map(row=>[row.key,row])), b=new Map(by.B.rows.map(row=>[row.key,row])), a2=new Map(by.A2.rows.map(row=>[row.key,row]))
 const keys=[...new Set([...a1.keys(),...b.keys()])].sort((a,b)=>a-b),groups:TestPair[][]=[]
 let pending:TestPair[]=[]
 const flush=()=>{if(pending.length>=l.windows)groups.push(pending);else if(pending.length)count(result.reasons,'unstable',pending.length);pending=[]}
 for(const key of keys){
  const w=compare(a1.get(key),b.get(key),l)
  if(typeof w==='string'){count(result.reasons,w);flush();continue}
  result.compared++
  if(w.a.read!.raw===w.b.read!.raw){count(result.reasons,'unchanged');flush();continue}
  if(Math.abs(w.delta)<l.word){count(result.reasons,'tooSmall');flush();continue}
  if(pending.length&&(!adjacent(pending.at(-1)!,w)||Math.sign(pending[0].delta)!==Math.sign(w.delta)||
      !close(pending[0].a.inputs,w.a.inputs,l)||!close(pending[0].b.inputs,w.b.inputs,l)))flush()
  pending.push(w)
 }
 flush()
 const samples=groups.flat()
 if(!samples.length){result.status=Object.values(result.observed).some(s=>s&&s.reads>0)?'READ_UNRESOLVED':'NO_READ';return result}
 if(new Set(samples.map(s=>Math.sign(s.delta))).size!==1){count(result.reasons,'disagreement',samples.length);result.status='READ_UNRESOLVED';return result}
 result.stable=samples.length;result.delta=ranges(samples.map(s=>s.delta))??null
 result.groups=groups.map(group=>({keys:[group[0].a.key,group.at(-1)!.a.key],direction:Math.sign(group[0].delta)}))
 for(const item of samples){
  const back=compare(item.a,a2.get(item.a.key),l)
  let restored=false
  if(typeof back==='string')count(result.returnReasons,back)
  else if(back.delta!==0||back.b.read!.raw!==back.a.read!.raw)count(result.returnReasons,'notRestored')
  else{restored=true;result.restored++}
  const delay=typeof back==='string'?item.delay:Math.max(item.delay,back.delay)
  result.maxDelayMs=Math.max(result.maxDelayMs??0,delay)
  if(result.witnesses.length<12)result.witnesses.push({key:item.a.key,cpu:item.a.read!.address,delta:item.delta,delayMs:delay,restored})
 }
 result.status=result.restored===samples.length?'EFFECT_AND_RESTORED':'RETURN_NOT_PROVEN'
 return result
}

const publicBase='https://github.com/artes2233/-motronic-studio/blob/cf3ff498029e8e5c77d8a135f3bd8d2797e64523/research/Alpha5_Native_F0FC_ABA/'
export const reference={
 title:'F0FC · 3000 об/мин', map:MAP, source:'ALPHA5_PUBLIC_ARCHIVE_AGGREGATE',profile:'VIRTUAL_B25_7951_12MHZ',
 mode:'3000-fixed300', clockHz:CLOCK, total:350, certifiedMaxReadToLatchMs:111152/CLOCK*1000,
 comparisons:[{stage:'A1',window:'0–149',matched:4,changedRead:0,changedWord:0},{stage:'B',window:'150–249',matched:77,changedRead:77,changedWord:77},{stage:'A2',window:'250–349',matched:77,changedRead:0,changedWord:0}],
 inputs:{rpm:3000,load:null,pedal:null,iat:null,ect:null},
 samples:[{stage:'A1',windowSlot:149,cpu:'F171',pc:'3722',bytes:[130,130],words:[1811,1811]},
  {stage:'B',windowSlot:150,cpu:'F171',pc:'3722',bytes:[130,138],words:[1811,1922]},
  {stage:'A2',windowSlot:250,cpu:'F171',pc:'3722',bytes:[130,130],words:[1743,1743]}],
 sources:{summary:publicBase+'native_f0fc_fixed_plateau.json',notes:publicBase+'README_RU.md',inputTape:publicBase+'tape-3000-fixed300.txt'},
} as const
export function evidenceExport(result:Analysis,limits:Limits){
 return JSON.stringify({schema:'studio-map-impact-analysis/v1',scope:'SUPPLIED_VIRTUAL_ARCHIVE_ONLY',map:MAP,metric:'6040_RAW16',
  limits,summary:result,notes:['Анализ предоставленных квитанций, без независимой проверки подлинности.','Не ответ физического ЭБУ и не мс впрыска.','Идентификатор исследования, имена файлов и исходные ряды не экспортируются.']},null,2)
}
export function referenceExport(){
 return JSON.stringify({schema:'studio-map-impact-reference/v1',scope:'PUBLISHED_VIRTUAL_AGGREGATE_ONLY',...reference,
  notes:['Сводка опубликованного эксперимента, не полная трасса.','A1/B/A2 сравнивались с синхронным немодифицированным контролем в каждом окне.',
  'Обороты заданы входной лентой. Нагрузка, педаль, IAT и ОЖ в нормализованных единицах не опубликованы.','Физический ЭБУ, импульс форсунки и AFR не подтверждены.']},null,2)
}
