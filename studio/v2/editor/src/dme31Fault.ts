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
export function currentDiagnosticReply<T extends {run:string|null,status:string}>(v:T|null,run:string|null,linked:boolean,busy:boolean):T|null{
 return linked&&!busy&&run&&v?.run===run&&['IDENTIFIED','LIVE'].includes(v.status)?v:null
}
