export type Fault={code:string,raw:number[],modelTick:number}
export type FaultResult={status:'READ'|'VERIFIED_EMPTY'|'UNAVAILABLE'|'PENDING',records:Fault[],reason:string}
const uint=(x:unknown):x is number=>Number.isSafeInteger(x)&&Number(x)>=0
const running=(v:any)=>v?.source==='STOCK_B25_DME31_WINDOWS'&&v.kind==='DME31_VM'&&['IDENTIFIED','LIVE'].includes(v.status)
export function canReadDtc(v:any,run:string|null){
 return !!run&&running(v)&&v.run===run&&v.capabilities?.readDtc===true
}
export function checkedFaults(v:any,run:string|null,epoch:number|undefined):FaultResult{
 const d=v?.dtc
 const unavailable=(reason:string):FaultResult=>({status:'UNAVAILABLE',records:[],reason})
 if(!canReadDtc(v,run))return unavailable(d?.status==='UNAVAILABLE'&&typeof d.reason==='string'?d.reason:'Этот профиль не подтвердил чтение памяти ошибок.')
 if(!d||d.status==='UNAVAILABLE')return unavailable(typeof d?.reason==='string'?d.reason:'Ещё нет полного ответа.')
 if(d.status==='PENDING')return {status:'PENDING',records:[],reason:''}
 if(d.run!==run||epoch===undefined||d.epoch!==epoch||typeof d.readId!=='string'||!d.readId.trim()||!uint(d.responseTick)||d.responseTick<=0||!Array.isArray(d.records))return unavailable('Не подтверждены сеанс, эпоха или окончание чтения.')
 if(d.status==='VERIFIED_EMPTY'&&!d.records.length)return {status:'VERIFIED_EMPTY',records:[],reason:''}
 if(!['COMPLETE_WITH_RECORDS','READ'].includes(d.status)||!d.records.length)return unavailable('Нет доказанного результата чтения.')
 const records:Fault[]=[]
 for(const r of d.records){
  const code=typeof r?.code==='number'&&uint(r.code)&&r.code<=255?r.code.toString(16).toUpperCase().padStart(2,'0'):r?.code
  const bytes:string|null=typeof r?.raw==='string'?r.raw.trim().replace(/\s+/g,''):null
  if(typeof code!=='string'||!(/^[0-9a-fA-F]{2}$/.test(code))||!bytes||!(/^[0-9a-fA-F]{10}$/.test(bytes))||bytes.slice(0,2).toUpperCase()!==code.toUpperCase())return unavailable('Запись ошибки не прошла проверку.')
  records.push({code,modelTick:d.responseTick,raw:bytes.match(/../g)!.map(x=>parseInt(x,16))})
 }
 return {status:'READ',records,reason:''}
}

// Render only the current accepted route reply. This never initiates a read.
export function currentDiagnosticReply<T extends {run:string|null,status:string,source:string,kind:string}>(v:T|null,run:string|null,linked:boolean,busy:boolean):T|null{
 return linked&&!busy&&run&&v?.run===run&&running(v)?v:null
}

type ReportSample={job:string,run:string,slot:number,epoch:number,appliedTick:number,requestTick:number,responseTick:number,wireLine:number,raw:number,encoding:string,display:string,unit:string,fresh:boolean}
export function shortTestReport(reply:any,run:string|null,linked:boolean,busy:boolean,samples:ReportSample[],capturedAt:string){
 const v=currentDiagnosticReply(reply,run,linked,busy)
 if(!v||v.status!=='LIVE'||!v.run||!/^[a-f0-9]{32}$/.test(v.run)||!samples.length||!Array.isArray(reply.samples))return null
 const i=reply.identity,epoch=samples[0]?.epoch
 if(!uint(epoch)||!i||typeof i.value!=='string'||!i.value.trim()||i.value.length>240||!uint(i.modelTick)||!uint(i.wireLine)||i.wireLine===0)return null
 const jobs=new Set<string>()
 for(const s of samples){
  if(!s||!reply.samples.includes(s)||s.run!==v.run||s.fresh!==true||s.epoch!==epoch||jobs.has(s.job)||
     ![s.slot,s.appliedTick,s.requestTick,s.responseTick,s.wireLine,s.raw].every(uint)||
     s.appliedTick>=s.requestTick||s.requestTick>=s.responseTick||i.modelTick>=s.responseTick||
     s.wireLine<=i.wireLine||!['RAW8','RAW10'].includes(s.encoding)||
     s.raw>(s.encoding==='RAW8'?255:1023)||typeof s.job!=='string'||!/^STATUS_[A-Z0-9_]+$/.test(s.job)||
     typeof s.display!=='string'||!s.display.trim()||!Number.isFinite(Number(s.display))||typeof s.unit!=='string')return null
  jobs.add(s.job)
 }
 const f=checkedFaults(v,v.run,epoch),d=reply.dtc
 const complete=f.status==='READ'||f.status==='VERIFIED_EMPTY'
 const fault=complete&&d.responseTick>i.modelTick?
  {status:f.status,readId:d.readId,responseTick:d.responseTick,records:f.records}:
  {status:complete?'UNAVAILABLE':f.status,reason:complete?'Ответ памяти ошибок старше идентификации.':f.reason,readId:null,responseTick:null,records:null}
 return {schema:'studio-v2-dme31-short-test/v1',scope:'STOCK_B25_VIRTUAL_ONLY',source:v.source,kind:v.kind,capturedAt,run:v.run,epoch,
  identity:{value:i.value,modelTick:i.modelTick,wireLine:i.wireLine},
  samples:samples.map(s=>({job:s.job,slot:s.slot,appliedTick:s.appliedTick,requestTick:s.requestTick,responseTick:s.responseTick,
   wireLine:s.wireLine,raw:s.raw,encoding:s.encoding,display:s.display,unit:s.unit})),fault}
}
