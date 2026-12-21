// In-memory observations only. No transport, persistence, session creation or DTC writes.
import type {shortTestReport} from './dme31Fault'
type Report=NonNullable<ReturnType<typeof shortTestReport>>
export type ReadEntry={status:'READ'|'VERIFIED_EMPTY'|'UNAVAILABLE';epoch:number;tick:number|null;readId:string|null;codes:{code:string;raw:string}[];reason:string}
export type FaultRun={run:string;end:'OPEN'|'CLOSED'|'INTERRUPTED';maxEpoch:number;maxWindow:number;maxTick:number;lastReadId:string|null;entries:ReadEntry[]}
export type FaultHistory={current:FaultRun|null;previous:FaultRun|null;older:FaultRun|null}
export const emptyFaultHistory=():FaultHistory=>({current:null,previous:null,older:null})
const safeRun=(x:unknown):x is string=>typeof x==='string'&&/^[a-f0-9]{32}$/.test(x)
export function openFaultHistory(h:FaultHistory,run:unknown):FaultHistory{
 if(!safeRun(run)||h.current?.run===run||h.previous?.run===run||h.older?.run===run)return h
 return {older:null,previous:h.current?{...h.current,end:'INTERRUPTED'}:h.previous,current:{run,end:'OPEN',maxEpoch:-1,maxWindow:-1,maxTick:-1,lastReadId:null,entries:[]}}
}
export function closeFaultHistory(h:FaultHistory,run:unknown,confirmed:boolean):FaultHistory{
 if(!h.current||h.current.run!==run)return h
 return {older:h.previous,previous:{...h.current,end:confirmed?'CLOSED':'INTERRUPTED'},current:null}
}
// A report must have already passed the existing same-run, identity, epoch, and fresh-sample checks.
// No entry is accepted solely on the basis of a status string. A terminal run cannot be reopened here.
export function appendFaultHistory(h:FaultHistory,r:Report|null,d:unknown):FaultHistory{
 const a=h.current
 if(!a||!r||a.run!==r.run||r.scope!=='STOCK_B25_VIRTUAL_ONLY'||r.source!=='STOCK_B25_DME31_WINDOWS'||r.kind!=='DME31_VM'||!Number.isSafeInteger(r.epoch)||r.epoch<a.maxEpoch||!r.samples.length||!d||typeof d!=='object')return h
 const raw=d as {run?:unknown;epoch?:unknown;status?:unknown;reason?:unknown}
 if(raw.run!==undefined&&raw.run!==r.run||raw.epoch!==undefined&&raw.epoch!==r.epoch)return h

 const windowTick=Math.max(...r.samples.map(s=>s.responseTick))
 if(!Number.isSafeInteger(windowTick)||windowTick<a.maxWindow)return h
 const progressed=windowTick>a.maxWindow||r.epoch>a.maxEpoch?{...h,current:{...a,maxEpoch:r.epoch,maxWindow:windowTick}}:h
 const f=r.fault
 let entry:ReadEntry
 if(f.status==='READ'||f.status==='VERIFIED_EMPTY'){
  if(raw.run!==r.run||raw.epoch!==r.epoch||!Number.isSafeInteger(f.responseTick)||Number(f.responseTick)<=r.identity.modelTick||typeof f.readId!=='string'||f.readId!==r.run+':'+r.epoch||!Array.isArray(f.records))return h
  // A repeated native completion may accompany a newer authenticated sample window.
  if(f.readId===a.lastReadId&&f.responseTick===a.maxTick)return progressed
  if(Number(f.responseTick)<=a.maxTick||f.readId===a.lastReadId)return h
  entry={status:f.status,epoch:r.epoch,tick:f.responseTick,readId:f.readId,codes:f.records.map(k=>({code:k.code.toUpperCase(),raw:k.raw.map(b=>b.toString(16).toUpperCase().padStart(2,'0')).join(' ')})),reason:''}
 }else if(f.status==='UNAVAILABLE'&&raw.status==='UNAVAILABLE'){
  entry={status:'UNAVAILABLE',epoch:r.epoch,tick:null,readId:null,codes:[],reason:typeof raw.reason==='string'?raw.reason.slice(0,240):'Нет подтверждённого чтения.'}
  const last=a.entries.at(-1)
  if(last?.status===entry.status&&last.epoch===entry.epoch&&last.reason===entry.reason)return progressed
 }else return progressed
 return {...h,current:{...a,maxEpoch:r.epoch,maxWindow:windowTick,maxTick:entry.tick??a.maxTick,lastReadId:entry.readId??a.lastReadId,entries:[...a.entries.slice(-31),entry]}}
}

