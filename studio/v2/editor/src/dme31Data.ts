export type Dme31Job={id:string,name:string,category:string,label:string,conditions:string,evidence:string,proof:string,scope:string,sourceRefs:string[],archiveUnit:string|null,archiveEvidence:{code:string,archive:string,capture?:string,reply_tick?:number,raw?:number,control_raw?:number}[]}
export type Dme31Catalog={sha256:string,origin:string,sourceHashes:Record<string,string>,jobs:Dme31Job[]}
export type Dme31Sample={job:string,run:string,epoch:number,slot:number,requestTick:number,responseTick:number,raw:number,display:string,unit:string,wireLine:number}
export type Dme31Wire={status:'UNAVAILABLE'|'READY',reason:string,kind:'NONE'|'DME31_VM'|'FIXTURE',run:string|null,samples:unknown[]}
type Block={kind:'NONE'|'DME31_VM'|'FIXTURE',reason:string,samples:Dme31Sample[]}
type Reported={run:string|null,done:boolean,frame:{tick:number}|null,diagnostics?:unknown}
const checks={
 STATUS_MOTORDREHZAHL:{title:'Обороты',unit:'1/min',displayUnit:'об/мин',max:255},
 STATUS_MOTORTEMPERATUR:{title:'ОЖ',unit:'Grad C',displayUnit:'°C',max:1023},
 STATUS_AN_LUFTTEMPERATUR:{title:'Впуск',unit:'Grad C',displayUnit:'°C',max:1023},
 STATUS_LMM_VOLT:{title:'ДМРВ',unit:'V',displayUnit:'В',max:1023},
 STATUS_DKP_VOLT:{title:'Положение дросселя',unit:'V',displayUnit:'В',max:1023},
 STATUS_ZUENDWINKEL:{title:'Диагностический угол (не импульс катушки)',unit:'Grad KW',displayUnit:'° коленвала',max:255},
 STATUS_UBATT:{title:'Напряжение питания',unit:'V',displayUnit:'В',max:1023},
 STATUS_L_SONDE:{title:'Лямбда-зонд',unit:'V',displayUnit:'В',max:1023}
} as const
export const diagnosticLoadJob='STATUS_LAST'
// Definition for the optional named result on the current session. This does
// not register a channel or add it to the diagnostic poller.
const diagnosticLoad={title:'Диагностическая нагрузка (не время впрыска)',unit:'ms',displayUnit:'мс',max:255} as const
export const namedJob=(name:string)=>name===diagnosticLoadJob?diagnosticLoad:Object.hasOwn(checks,name)?checks[name as keyof typeof checks]:undefined
const runId=(id:unknown):id is string=>typeof id==='string'&&/^[0-9a-f]{32}$/.test(id)
const uint=(n:unknown,max=Number.MAX_SAFE_INTEGER):n is number=>typeof n==='number'&&Number.isSafeInteger(n)&&n>=0&&n<=max
const intact=(s:Dme31Sample)=>{
 const proof=namedJob(s?.job)
 // The generic monitor/legacy CSV cannot carry optional live-channel proof.
 return s?.job!==diagnosticLoadJob&&!!proof&&runId(s.run)&&uint(s.epoch)&&s.epoch>0&&uint(s.slot)&&uint(s.requestTick)&&uint(s.responseTick)&&s.responseTick>s.requestTick
  &&uint(s.raw,proof.max)&&typeof s.display==='string'&&/^-?\d{1,6}(?:\.\d{1,9})?$/.test(s.display)
  &&(s.job!=='STATUS_MOTORDREHZAHL'||Number(s.display)===s.raw*40)
  &&s.unit===proof.unit&&uint(s.wireLine)&&s.wireLine>0
}
const csvHeader='run_id,epoch,slot,sequence,job,request_tick,response_tick,raw,diagnostic_display,unit,native_wire_line,host_elapsed_ns'
export function archiveSamples(text:string):Dme31Sample[]{
 const rows=text.trim().split(/\r?\n/)
 if(rows[0]!==csvHeader||rows.length>12001)return []
 const out:Dme31Sample[]=[]
 for(const line of rows.slice(1)){
  const x=line.split(',')
  if(x.length!==12||[1,2,3,5,6,7,10,11].some(i=>!/^\d+$/.test(x[i])))return []
  const s={run:x[0],epoch:+x[1],slot:+x[2],job:x[4],requestTick:+x[5],responseTick:+x[6],raw:+x[7],display:x[8],unit:x[9],wireLine:+x[10]}
  if(!intact(s))return []
  const last=out.at(-1)
  if(last&&(last.run!==s.run||last.slot>=s.slot||last.responseTick>=s.responseTick||last.epoch>s.epoch))return []
  out.push(s)
 }
 return out
}
export function diagnosticSamples(view:Reported,linked:boolean):Block{
 const no=(reason:string):Block=>({kind:'NONE',reason,samples:[]})
 if(!linked)return no('Офлайн. Именованные ответы ЭБУ недоступны.')
 const d=view.diagnostics as Dme31Wire|undefined
 if(!d||d.run!==view.run||d.status==='UNAVAILABLE'&&d.kind!=='NONE')return no('Не подключён подтверждённый источник DME31 для этого сеанса.')
 if(d.status==='UNAVAILABLE')return no(d.reason==='BLOCKED_NATIVE_PROFILE'?
  'Текущий профиль VM не предоставляет именованные ответы DME31. RAM и показания модели не подставляются.':
  'Именованный ответ DME31 недоступен в текущем сеансе.')
 if(d.status!=='READY'||!runId(view.run)||view.done||!view.frame||!uint(view.frame.tick)||!(d.kind==='DME31_VM'||d.kind==='FIXTURE')||
    !Array.isArray(d.samples)||d.samples.length>32)return no('Нет свежего диагностического кадра.')
 const seen=new Set<string>(),samples:Dme31Sample[]=[]
 for(const row of d.samples){
  if(!row||typeof row!=='object')return no('Некорректный формат диагностического кадра.')
  const sample={run:d.run,...row} as Dme31Sample
  if(!intact(sample)||sample.run!==view.run||sample.responseTick>view.frame.tick||seen.has(sample.job))return no('Чужой, повторный или некорректный диагностический ответ.')
  seen.add(sample.job)
  if(view.frame.tick-sample.responseTick<=6800000)samples.push(sample)
 }
 if(!samples.length)return no('Нет свежего диагностического кадра.')
 if(new Set(samples.map(s=>s.epoch)).size!==1)return no('Ответы из разных диагностических эпох.')
 return {kind:d.kind,reason:d.kind==='FIXTURE'?'Тестовый источник. Это не данные ЭБУ.':'Свежие именованные ответы того же виртуального сеанса.',samples}
}
