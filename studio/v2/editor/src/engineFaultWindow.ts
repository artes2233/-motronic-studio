// Passive view contract for a *completed memory read*, not an occurrence/freeze frame.
// The current production engine host does not implement this producer.
import {stockVmRpm} from './mapUnits'
type Source='B25_ENGINE_DME31'|'FIXTURE'|'NONE'
type Result={status:'READ'|'VERIFIED_EMPTY'|'UNAVAILABLE';source:Source;reason:string;records:string[];context:null|{rpm:number|null,ectC:number,iatC:number,msAfterRead:number}}
type Frame=NonNullable<Parameters<typeof stockVmRpm>[0]['frame']>&{ect:number,air:number,diagnosticEpoch?:unknown}
type View={source:string;run:string|null;done:boolean;frame:Frame|null;diagnostics?:unknown}
type Obj=Record<string,unknown>
const obj=(x:unknown):x is Obj=>!!x&&typeof x==='object'&&!Array.isArray(x)
const uint=(x:unknown):x is number=>typeof x==='number'&&Number.isSafeInteger(x)&&x>=0
const hz=12000000, windowTicks=480000
export function engineFaultWindow(v:View,linked:boolean,busy:boolean):Result{
 const no=(reason:string):Result=>({status:'UNAVAILABLE',source:'NONE',reason,records:[],context:null})
 const f=v.frame,d=v.diagnostics
 if(!linked||busy||v.done||!f||!v.run||!/^[0-9a-f]{32}$/.test(v.run)||v.source!=='B25_VM')
  return no('Нет текущего кадра работающего виртуального ЭБУ.')
 if(!obj(d)||d.status==='UNAVAILABLE'||d.sameEngineReadDtc!==true)
  return no('Память ошибок в этом сеансе двигателя не прочитана. Результат отдельного сеанса DIS сюда не переносится.')
 const r=d.dtc,fixture=d.kind==='FIXTURE'&&d.source==='SYNTHETIC_DTC_FIXTURE'
 if(d.schema!=='studio-v2-engine-dtc/v1'||d.run!==v.run||d.status!=='READY'||
   !(fixture||d.kind==='DME31_VM'&&d.source==='B25_ENGINE_DME31')||
   !uint(f.diagnosticEpoch)||!f.diagnosticEpoch||d.epoch!==f.diagnosticEpoch||!obj(r)||r.run!==v.run||
   r.epoch!==f.diagnosticEpoch||r.readId!==v.run+':'+f.diagnosticEpoch||r.complete!==true)
  return no('Нет полного чтения той же диагностической эпохи.')
 const now=f.nativeTick
 if(!uint(f.slot)||!uint(now)||now<(f.slot+1)*windowTicks||now>=(f.slot+1)*windowTicks+200||
    r.clockHz!==hz||r.slot!==f.slot||!uint(r.requestTick)||!uint(r.responseTick)||
    r.responseTick<=r.requestTick||r.responseTick>now||now-r.responseTick>=windowTicks||
    !Array.isArray(r.records)||r.records.length>24||
    !Number.isFinite(f.ect)||!Number.isFinite(f.air))
  return no('Квитанция чтения и текущий кадр не принадлежат одному временному окну.')
 const empty=r.status==='VERIFIED_EMPTY'&&r.records.length===0
 if(!empty&&(r.status!=='READ'||r.records.length===0))return no('Неполный ответ не означает пустую память.')
 const records:string[]=[]
 for(const line of r.records){
   if(!obj(line)||!uint(line.code)||line.code>255||typeof line.raw!=='string'||
     !/^[0-9a-f]{2}( [0-9a-f]{2}){4}$/i.test(line.raw)||parseInt(line.raw.slice(0,2),16)!==line.code)
     return no('Недействительная запись; чтение отклонено целиком.')
   records.push(line.raw.toUpperCase())
 }
 return {status:empty?'VERIFIED_EMPTY':'READ',source:fixture?'FIXTURE':'B25_ENGINE_DME31',reason:'',records,
    context:{rpm:stockVmRpm(v)?.rpm??null,ectC:f.ect,iatC:f.air,msAfterRead:(now-r.responseTick)*1000/hz}}
}
