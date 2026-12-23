import type {Dme31Catalog} from './dme31Data'
import type {DisJobResult} from './dme31Jobs'

export type TeachingCo={editing:boolean,saved:number,draft:number|null}
export type TeachingStorage={getItem:(key:string)=>string|null,setItem:(key:string,value:string)=>void}
export const DIS_TEACHING_CO_KEY='motronic-studio.dis.teaching-co.v1'
export const parseTeachingCo=(value:unknown):number|null=>typeof value==='string'&&/^-?(?:0|[1-9]\d?)$/.test(value)&&Number(value)>=-20&&Number(value)<=20?Number(value):null
export function openTeachingCo(storage?:TeachingStorage|null):TeachingCo{
 let saved=0
 try{saved=parseTeachingCo(storage?.getItem(DIS_TEACHING_CO_KEY))??0}catch{/* Presentation uses the known exercise baseline. */}
 return {editing:false,saved,draft:null}
}
const localNames=new Set(['RAM_LESEN','ROM_LESEN','ADC_LESEN','UPROG_EIN','UPROG_AUS','CO_ABGLEICH_LESEN',
 'CO_ABGLEICH_VERSTELLEN','CO_ABGLEICH_PROGRAMMIEREN'])
export const isLocalExercise=(id:string)=>localNames.has(id)
type TeachingState={rpm:number,cycles:number,faults:readonly string[],local:TeachingCo}
const seed=Object.freeze({schema:'DIS-TEACH-01',romMarker:Object.freeze([68,73,83,1]),adc:Object.freeze({
 airflow:142,throttle:38,oxygen:257})})
const rows=(values:Record<string,string|number>):DisJobResult['rows']=>Object.entries(values).map(([label,value])=>({label,value:String(value)}))
const receipt=(jobId:string,kind:DisJobResult['kind'],status:DisJobResult['status'],message:string,values:Record<string,string|number>={}):DisJobResult=>
 ({jobId,kind,status,message,rows:rows(values)})
export function localDisAvailability(id:string,state:TeachingCo|null,coInput:string|undefined){
 if(!state)return {available:false,reason:'Откройте отдельный учебный стенд после закрытия штатного сеанса.'}
 const decision=(available:boolean,reason:string)=>({available,reason})
 if(id==='UPROG_EIN')return decision(!state.editing,state.editing?'Учебный допуск уже открыт.':'Включает только редактирование локального учебного профиля.')
 if(id==='UPROG_AUS')return decision(state.editing,state.editing?'Закрывает учебный допуск; несохранённый черновик будет отброшен.':'Учебный допуск не открыт.')
 if(id==='CO_ABGLEICH_VERSTELLEN')return decision(state.editing&&parseTeachingCo(coInput)!==null,!state.editing?'Сначала откройте учебный допуск.':
  parseTeachingCo(coInput)===null?'Введите целое число от −20 до 20 в условной шкале упражнения.':'Создаёт учебный черновик, значение ещё не сохранено.')
 if(id==='CO_ABGLEICH_PROGRAMMIEREN')return decision(state.editing&&state.draft!==null,!state.editing?'Сначала откройте учебный допуск.':
  state.draft===null?'Сначала создайте учебный черновик CO.':'Сохраняет только учебное значение в локальном хранилище приложения.')
 return decision(isLocalExercise(id),'Учебное чтение из известного набора полей. Нет произвольных адресов и запросов к ЭБУ.')
}
export function executeLocalDis<T extends TeachingState>(id:string,state:T,coInput?:string,storage?:TeachingStorage|null){
 const guard=localDisAvailability(id,state.local,coInput)
 const blocked=(message:string)=>({state,result:receipt(id,'SIMULATED','BLOCKED',message)})
 if(!guard.available)return blocked(guard.reason)
 if(state.rpm!==0)return blocked('Упражнение доступно только на остановленном учебном стенде.')
 const result=(message:string,values:Record<string,string|number>,local=state.local)=>({state:local===state.local?state:{...state,local},
  result:receipt(id,'SIMULATED','OK',message,values)})
 const co=state.local
 const coRows=(s:TeachingCo)=>({'Учебный допуск':s.editing?'открыт':'закрыт','Сохранено (условная шкала)':s.saved,
  'Черновик (условная шкала)':s.draft??'нет'})
 switch(id){
  case 'RAM_LESEN':
   return result('Разрешённые поля учебной оперативной памяти. Это не чтение ОЗУ ЭБУ.',{
    'Полных проверок приводов':state.cycles,'Учебных записей неисправностей':state.faults.length,
    'Обороты учебной модели':state.rpm,'Учебный допуск':co.editing?'открыт':'закрыт'})
  case 'ROM_LESEN':
   return result('Неизменяемый учебный маркер программы Studio, не бинарник, маска или ПЗУ Bosch.',{
    'Учебный профиль':seed.schema,'Условный маркер':seed.romMarker.map(x=>x.toString(16).toUpperCase().padStart(2,'0')).join(' '),
    'Свойство': 'не меняется при редактировании учебного CO'})
  case 'ADC_LESEN':
   return result('Три заранее заданных канала учебного АЦП. Нет произвольного MUX и заводского пересчёта.',{
    'Учебный ДМРВ · RAW':seed.adc.airflow,'Учебный ДПДЗ · RAW':seed.adc.throttle,'Учебная лямбда · RAW':seed.adc.oxygen})
  case 'UPROG_EIN':{
   const next={...co,editing:true}
   return result('Учебное редактирование включено. Команды программирования блока не отправляются.',coRows(next),next)
  }
  case 'UPROG_AUS':{
   const next={...co,editing:false,draft:null}
   return result('Учебное редактирование закрыто, несохранённый черновик отброшен.',coRows(next),next)
  }
  case 'CO_ABGLEICH_LESEN':
   return result('Состояние локального учебного профиля, не регулировка Bosch и не процент CO.',coRows(co))
  case 'CO_ABGLEICH_VERSTELLEN':{
   const next={...co,draft:parseTeachingCo(coInput)}
   return result('Учебный черновик обновлён. Сохранённое значение не изменилось.',coRows(next),next)
  }
  case 'CO_ABGLEICH_PROGRAMMIEREN':{
   if(co.draft===null)return blocked('Нет учебного черновика.')
   const value=String(co.draft)
   try{
    if(!storage)throw Error('storage unavailable')
    storage.setItem(DIS_TEACHING_CO_KEY,value)
    if(storage.getItem(DIS_TEACHING_CO_KEY)!==value)throw Error('read-back failed')
   }catch{return {state,result:receipt(id,'SIMULATED','UNAVAILABLE','Локальное сохранение не подтверждено. Черновик оставлен, ЭБУ не затронут.')}}
   const next={...co,saved:co.draft,draft:null}
   return result('Учебное значение записано в локальный профиль и прочитано обратно. ПЗУ и прошивка не изменялись.',coRows(next),next)
  }
  default:return blocked('Операция не относится к учебному профилю.')
 }
}

export type DisEngineModel={source:'ENGINE_MODEL',run:string,tick:number,loadPct:number,brakeNm:number,
 flags:{starter:boolean,running:boolean,fan:boolean,fuelCut:boolean}}
const runPattern=/^[a-f0-9]{32}$/
export function validDisEngineModel(m:DisEngineModel|null|undefined):m is DisEngineModel{
 return !!m&&m.source==='ENGINE_MODEL'&&runPattern.test(m.run)&&Number.isSafeInteger(m.tick)&&m.tick>0&&
  Number.isFinite(m.loadPct)&&m.loadPct>=0&&m.loadPct<=100&&Number.isFinite(m.brakeNm)&&m.brakeNm>=0&&
  !!m.flags&&[m.flags.starter,m.flags.running,m.flags.fan,m.flags.fuelCut].every(x=>typeof x==='boolean')
}
export function disEngineModelRead(id:string,m:DisEngineModel|null|undefined):DisJobResult{
 if(!validDisEngineModel(m))return receipt(id,'MODEL','UNAVAILABLE','Нет пригодного кадра модели двигателя. Ответ ЭБУ не подставляется.')
 const flag=(x:boolean)=>x?'да':'нет'
 const values:Record<string,string>|null=id==='STATUS_DIGITAL'?{'Стартер модели':flag(m.flags.starter),'Двигатель модели работает':flag(m.flags.running),
  'Вентилятор модели':flag(m.flags.fan),'Отсечка топлива в модели':flag(m.flags.fuelCut)}:
  id==='STATUS_LAST'?{'Заданная нагрузка модели':m.loadPct.toFixed(1)+' %','Момент тормоза модели':m.brakeNm.toFixed(2)+' Н·м'}:null
 if(!values)return receipt(id,'MODEL','BLOCKED','Этот канал не принадлежит разрешённой сводке модели.')
 return {...receipt(id,'MODEL','OK','Снимок модели двигателя. Не штатная диагностика, не время впрыска.',{
  'Сеанс модели':m.run,'Такт модели':m.tick,...values}),run:m.run}
}
export function disArchiveSpeed(catalog:Dme31Catalog):DisJobResult{
 const entry=catalog.jobs.find(j=>j.name==='STATUS_GESCHWINDIGKEIT')
 const p=entry?.archiveUnit==='RAW8'&&entry.archiveEvidence.find(x=>x.code==='ARCHIVED_B25_VM_P22_COUNTER_RAW8_ONLY')
 const byte=(x:unknown):x is number=>typeof x==='number'&&Number.isInteger(x)&&x>=0&&x<=255
 if(!p||!byte(p.raw)||!byte(p.control_raw)||!Number.isSafeInteger(p.reply_tick)||!p.capture)
  return receipt('STATUS_GESCHWINDIGKEIT','ARCHIVE','UNAVAILABLE','Нет проверенного архивного ряда счётчика P22.')
 return receipt('STATUS_GESCHWINDIGKEIT','ARCHIVE','OK','Архивный счётчик P22, не текущий ответ. Масштаб в км/ч не подтверждён.',{
  'Счётчик · RAW8':p.raw,'Контроль · RAW8':p.control_raw,'Такт архивной записи':String(p.reply_tick),'Источник архива':p.capture})
}
