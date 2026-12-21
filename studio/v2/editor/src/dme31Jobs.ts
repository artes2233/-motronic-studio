import type {ReactNode} from 'react'
import {diagnosticLoadJob,namedJob} from './dme31Data'
import type {Dme31Catalog} from './dme31Data'
import {shortTestReport} from './dme31Fault'
import {executeLocalDis,isLocalExercise,localDisAvailability,openTeachingCo,validDisEngineModel} from './disLocalDiagnostics'
import type {DisEngineModel,TeachingCo,TeachingStorage} from './disLocalDiagnostics'

export type DisKind='NATIVE_VM'|'SIMULATED'|'METADATA'|'LIFECYCLE'|'MODEL'|'ARCHIVE'|'BLOCKED'
export type DisJobDiscovery={id:string,label:string,kind:DisKind,available:boolean,reason:string,source:string}
export type DisJobResult={jobId:string,kind:DisKind,status:'OK'|'READ'|'VERIFIED_EMPTY'|'UNAVAILABLE'|'BLOCKED',message:string,rows:readonly {label:string,value:string}[],run?:string,epoch?:string}
export type DisJobsViewProps={
 jobs:readonly DisJobDiscovery[],result:DisJobResult|null,busyJobId:string|null,onExecute:(jobId:string)=>void,
 tools?:{onShortTest?:()=>void,onFaults?:()=>void,onValues?:()=>void,onPlan?:()=>void,plan?:ReactNode,onExport?:()=>void,onEnd?:()=>void,connected?:boolean,modelLoad?:DisJobResult,
  training?:{active:boolean,canStart:boolean,onStart:()=>void,onReset:()=>void,coInput?:{value:string,onChange:(value:string)=>void}}}
}
export type DisContext={linked:boolean,selected:boolean,run:string|null,busy:boolean,training:boolean,
 local?:TeachingCo|null,coInput?:string,engineModel?:DisEngineModel|null,reply?:Reply|null}
export type Sample={job:string,run:string,slot:number,epoch:number,appliedTick:number,requestTick:number,responseTick:number,wireLine:number,raw:number,encoding:string,display:string,unit:string,fresh:boolean,complete?:boolean}
type Identity={value:string,modelTick:number,wireLine:number}
export type Reply={run:string|null,status:string,source:string,kind:string,reason?:string,identity?:Identity|null,samples?:Sample[],dtc?:unknown,capabilities?:{readDtc?:boolean,readDiagnosticLoad?:boolean},nativeCloseTick?:number|null}
const nativeSource='Штатный виртуальный B25 7951 · общий сеанс, только чтение'
const modelSource='Учебный стенд Studio · изолированная модель, не ответ ЭБУ'
const prgSource='DME31 / DIOLUM · описание профиля, не OEM DIS'
const actuatorIds=['STEUERN_EV_1','STEUERN_EV_2','STEUERN_EV_3','STEUERN_EV_4','STEUERN_EV_5','STEUERN_EV_6',
 'STEUERN_TEV','STEUERN_LL_STELLER','STEUERN_LSH'] as const
type Actuator=typeof actuatorIds[number]
export const isActuator=(id:string):id is Actuator=>actuatorIds.some(a=>a===id)
export function discoverDisJobs(catalog:Dme31Catalog,c:DisContext):DisJobDiscovery[]{
 return catalog.jobs.map(j=>{
  const id=j.name,label=namedJob(id)?.title||j.label
  const job=(kind:DisKind,available:boolean,reason:string,source:string)=>({id,label,kind,available:available&&!c.busy,reason:c.busy&&available?'Дождитесь завершения операции.':reason,source})
  if(id==='INITIALISIERUNG')return job('LIFECYCLE',c.linked&&c.selected&&!c.run&&!c.training,
   c.training?'Выйдите из учебного стенда.':c.run?'Сеанс уже открыт.':!c.linked?'Откройте локальное приложение.':!c.selected?'Сначала выберите Bosch 405.':'Открывает один штатный виртуальный сеанс, не выполняет PRG напрямую.',nativeSource)
  if(id==='DIAGNOSE_ENDE')return job('LIFECYCLE',c.linked&&!!c.run&&!c.training,c.run?'Закрывает текущий сеанс и ждёт подтверждения.':'Нет открытого сеанса.',nativeSource)
  if(id==='INFO')return job('METADATA',true,'Локальная справка, не запрос к ЭБУ.',prgSource)
  if(id==='STATUS_GESCHWINDIGKEIT')return job('ARCHIVE',true,'Подтверждён только архивный счётчик P22, не текущая скорость и не км/ч.','Архив B25 · пример P22 RAW8')
  if(id===diagnosticLoadJob)return !c.training&&c.linked&&c.run&&supportsDiagnosticLoad(c.reply,c.run)?
   job('NATIVE_VM',true,'Ждёт новый полный ответ в текущей эпохе. Диагностические мс не равны времени впрыска.',nativeSource):
   job('BLOCKED',false,c.training?'Учебный стенд не измеряет штатную нагрузку.':!c.run?'Откройте штатный сеанс: поддержка STATUS_LAST проверяется у его профиля.':'Этот профиль не подтвердил штатное чтение STATUS_LAST. Показания модели не подставляются.',nativeSource)
  if(id==='STATUS_DIGITAL')return job('MODEL',validDisEngineModel(c.engineModel),
   validDisEngineModel(c.engineModel)?'Снимок модели двигателя, отдельно от источника DME31.':'Нет свежего кадра модели двигателя; штатный канал не подтверждён.',
   'Текущая модель двигателя Studio · не ответ ЭБУ')
  if(isLocalExercise(id)){
   const local=localDisAvailability(id,c.training&&!c.run?c.local??null:null,c.coInput)
   return job('SIMULATED',local.available,local.reason,modelSource)
  }
  if(id==='FS_LOESCHEN'||isActuator(id))return job('SIMULATED',c.training&&!c.run,
   c.training?'Работает только с учебными данными; штатный ЭБУ не вызывается.':'Запустите учебный стенд после закрытия штатного сеанса.',modelSource)
  if(id==='IDENT'||id==='FS_LESEN'||namedJob(id))return job('NATIVE_VM',c.linked&&!!c.run&&!c.training,
    !c.run?'Сначала откройте штатный виртуальный сеанс.':id==='FS_LESEN'?'Получает результат автоматического чтения этой эпохи; не перезапускает его.':id==='IDENT'?'Получает идентификацию открытия этого сеанса.':'Ждёт следующего подтверждённого ответа этого параметра в том же сеансе.',nativeSource)
  return job('BLOCKED',false,'Нет подтверждённого маршрута для этой позиции.',prgSource)
 })
}

export const disResult=(jobId:string,kind:DisKind,status:DisJobResult['status'],message:string,rows:DisJobResult['rows']=[]):DisJobResult=>({jobId,kind,status,message,rows})
export function disInfo(catalog:Dme31Catalog):DisJobResult{
 return disResult('INFO','METADATA','OK','Сведения о каталоге. Запрос к ЭБУ не отправлен.',[
  {label:'Профиль',value:'DME31 / DIOLUM (не BMW OEM DIS)'},
  {label:'Содержимое',value:catalog.origin},
  {label:'Позиций',value:String(catalog.jobs.length)},
  {label:'SHA-256 профиля',value:catalog.sha256}
 ])
}
export const runPattern=/^[a-f0-9]{32}$/
const integer=(v:unknown)=>Number.isSafeInteger(v)&&Number(v)>=0
export const pinnedReply=(v:Reply)=>v.source==='STOCK_B25_DME31_WINDOWS'&&v.kind==='DME31_VM'
export function disIdentity(v:Reply|null){
 const i=v?.identity
 return v&&pinnedReply(v)&&i&&typeof i.value==='string'&&i.value.trim().length&&i.value.length<=240&&integer(i.modelTick)&&integer(i.wireLine)&&i.wireLine>0?i:null
}
export function supportsDiagnosticLoad(v:Reply|null|undefined,run:string|null){
 return !!v&&!!run&&runPattern.test(run)&&v.run===run&&['IDENTIFIED','LIVE'].includes(v.status)&&
  v.capabilities?.readDiagnosticLoad===true&&!!disIdentity(v)
}
export function validDisSample(s:Sample,v:Reply){
 const j=namedJob(s?.job)
 return !!j&&s.run===v.run&&s.fresh===true&&[s.slot,s.epoch,s.appliedTick,s.requestTick,s.responseTick,s.wireLine,s.raw].every(integer)&&
  s.epoch>0&&s.wireLine>0&&s.raw<=j.max&&s.encoding===(j.max===255?'RAW8':'RAW10')&&s.appliedTick<s.requestTick&&
  s.requestTick<s.responseTick&&s.unit===j.unit&&typeof s.display==='string'&&/^-?\d{1,6}(?:\.\d{1,9})?$/.test(s.display)&&
  (s.job!=='STATUS_MOTORDREHZAHL'||Number(s.display)===s.raw*40)&&
  (s.job!==diagnosticLoadJob||
   (supportsDiagnosticLoad(v,v.run)&&s.complete===true&&Number(s.display)===s.raw/20))
}
export function disLifecycle(jobId:string,v:Reply,run:string|null):DisJobResult|null{
 if(!v.run||!runPattern.test(v.run)||!pinnedReply(v)||v.run!==run)return null
 if(jobId==='INITIALISIERUNG'&&['IDENTIFIED','LIVE'].includes(v.status)){
  const i=disIdentity(v)
  if(i)return {...disResult(jobId,'LIFECYCLE','OK','Сеанс открыт. Получена идентификация виртуального блока.',[
   {label:'Блок',value:i.value},{label:'Такт идентификации',value:String(i.modelTick)}]),run}
 }
 if(jobId==='DIAGNOSE_ENDE'&&v.status==='CLOSED'&&integer(v.nativeCloseTick)&&Number(v.nativeCloseTick)>0)
  return {...disResult(jobId,'LIFECYCLE','OK','Сеанс закрыт; получен такт завершения.',[{label:'Такт завершения',value:String(v.nativeCloseTick)}]),run}
 return null
}
export type DisWatermark={epoch:number,tick:number,line?:number}|null
export function disWatermark(reply:Reply|null,id:string,run:string|null):DisWatermark{
 const sample=reply&&reply.run===run&&pinnedReply(reply)&&Array.isArray(reply.samples)&&reply.samples.find(s=>s?.job===id)
 return sample&&reply&&validDisSample(sample,reply)?{epoch:sample.epoch,tick:sample.responseTick,line:sample.wireLine}:null
}
export function disCurrentReport(v:Reply,run:string,minEpoch:number){
 if(v.status!=='LIVE'||!Array.isArray(v.samples)||!v.samples.length||v.samples.some(s=>!validDisSample(s,v)))return null
 const report=shortTestReport(v,run,true,false,v.samples,'')
 return report&&typeof report.epoch==='number'&&report.epoch>=minEpoch?report:null
}
export function disNativeRead(id:string,v:Reply,run:string,after:DisWatermark,minEpoch=0):DisJobResult|null{
 if(v.run!==run||!runPattern.test(run)||!pinnedReply(v)||!['IDENTIFIED','LIVE'].includes(v.status))return null
 const i=disIdentity(v)
 if(!i)return null
 if(id==='IDENT')return {...disResult(id,'NATIVE_VM','READ','Идентификация при открытии этого сеанса.',[
  {label:'Блок',value:i.value},{label:'Такт ответа',value:String(i.modelTick)},{label:'Строка подтверждения',value:String(i.wireLine)}]),run}
 const report=disCurrentReport(v,run,minEpoch)
 if(!report)return null
 const epoch=String(report.epoch)
 if(id==='FS_LESEN'){
  if(report.fault.status==='PENDING')return null
  if(report.fault.status==='UNAVAILABLE')return {...disResult(id,'NATIVE_VM','UNAVAILABLE',report.fault.reason||'Нет полного чтения памяти ошибок.'),run,epoch}
  const records=report.fault.records
  if(!records||report.fault.status!=='READ'&&report.fault.status!=='VERIFIED_EMPTY')return null
  if(report.fault.readId!==run+':'+epoch)
   return {...disResult(id,'NATIVE_VM','UNAVAILABLE','Подтверждение чтения не относится к этой эпохе.'),run,epoch}
  return {...disResult(id,'NATIVE_VM',report.fault.status,records.length?
   'Записи автоматического чтения этого сеанса и эпохи.':'Ошибка не зарегистрирована по полному чтению этой эпохи.',[
   {label:'Такт чтения',value:String(report.fault.responseTick)},{label:'Подтверждение чтения',value:String(report.fault.readId)},
   ...records.map(r=>({label:'Код '+r.code,value:r.raw.map(b=>b.toString(16).toUpperCase().padStart(2,'0')).join(' ')}))
  ]),run,epoch}
 }
 const j=namedJob(id),s=report.samples.find(x=>x.job===id)
 const sample=v.samples?.find(x=>x.job===id)
 if(!j||!s||!sample||after&&(sample.epoch<after.epoch||s.responseTick<=after.tick))return null
 if(id===diagnosticLoadJob&&(!after||after.epoch!==sample.epoch||!integer(after.line)||s.wireLine<=Number(after.line)||s.requestTick<=after.tick))return null
 return {...disResult(id,'NATIVE_VM','READ',id===diagnosticLoadJob?
  'Полный ответ после выбора параметра. Диагностические мс, не длительность импульса форсунки.':'Подтверждённый ответ после выбора параметра.',[
  {label:j.title,value:s.display+' '+j.displayUnit},{label:'RAW',value:String(s.raw)},
  {label:'Вход → запрос → ответ, такты',value:[s.appliedTick,s.requestTick,s.responseTick].join(' → ')},
  {label:'Строка подтверждения',value:String(s.wireLine)}
 ]),run,epoch}
}

// Изолированное учебное устройство; здесь нет API, транспорта, ссылок на VM/ROM,
// калибровок ЭБУ, служебных кадров или выдачи модельных данных за native.
export type DisTraining={
 rpm:number,cycles:number,activationCounts:Readonly<Partial<Record<Actuator,number>>>,faults:readonly string[],
 outputs:Readonly<Partial<Record<Actuator,0|1>>>,idleOpen:0|1,idleClose:0|1,idlePosition:0|1,local:TeachingCo
}
export const newDisTraining=(storage?:TeachingStorage|null):DisTraining=>({rpm:0,cycles:0,activationCounts:{},faults:['Учебная неисправность: обрыв цепи датчика'],
 outputs:{},idleOpen:0,idleClose:0,idlePosition:0,local:openTeachingCo(storage)})
type Stimulus='NEUTRAL'|'ENABLE'|'REVERSE'
function transition(s:DisTraining,target:Actuator,control:Stimulus):DisTraining{
 if(target==='STEUERN_LL_STELLER'){
  const idleOpen=control==='ENABLE'?1:0,idleClose=control==='REVERSE'?1:0
  return {...s,idleOpen,idleClose,idlePosition:idleOpen?1:idleClose?0:s.idlePosition}
 }
 return {...s,outputs:{...s.outputs,[target]:control==='ENABLE'?1:0}}
}
export function simulateDisJob(id:string,old:DisTraining|null,coInput?:string,storage?:TeachingStorage|null){
 const refused=(message:string)=>({state:old,result:disResult(id,'SIMULATED','BLOCKED',message)})
 if(!old)return refused('Учебный стенд закрыт.')
 if(old.rpm!==0)return refused('Учебная проверка допускается только при нулевых оборотах модели.')
 if(isLocalExercise(id))return executeLocalDis(id,old,coInput,storage)
 if(id==='FS_LOESCHEN'){
  const state={...old,faults:[]}
  return {state,result:disResult(id,'SIMULATED','OK','Очищен только учебный журнал. Штатная память ошибок не изменялась.',[
   {label:'Учебных записей до',value:String(old.faults.length)},{label:'Учебных записей после',value:String(state.faults.length)}])}
 }
 if(!isActuator(id))return refused('Для этой позиции нет подтверждённой семантики учебной проверки.')
 // Логические состояния (без OEM напряжений, тайминга или расхода).
 const controls:Stimulus[]=id==='STEUERN_LL_STELLER'?['NEUTRAL','ENABLE','REVERSE','NEUTRAL']:['NEUTRAL','ENABLE','NEUTRAL']
 let device=old
 const trace=controls.map(control=>{
  device=transition(device,id,control)
  return id==='STEUERN_LL_STELLER'?[device.idleOpen,device.idleClose,device.idlePosition]:[device.outputs[id]??0]
 })
 const n=(old.activationCounts[id]??0)+1
 const state={...device,cycles:old.cycles+1,activationCounts:{...old.activationCounts,[id]:n}}
 const rows=trace[0].map((_,i)=>({label:(id==='STEUERN_LL_STELLER'?['Обмотка открытия','Обмотка закрытия','Положение заслонки РХХ (доля)']:
  [id==='STEUERN_LSH'?'Учебный выход нагревателя':id==='STEUERN_TEV'?'Открытие учебного клапана':'Учебный выход форсунки '+id.at(-1)])[i],
  value:trace.map(s=>s[i]).join(' → ')}))
 return {state,result:disResult(id,'SIMULATED','OK','Выполнен учебный цикл: активировать, наблюдать переход, вернуть исходное состояние. Без команды ЭБУ.',[
  {label:'Обороты модели',value:'0 об/мин'},{label:'Номер проверки этого привода',value:String(n)},...rows])}
}
