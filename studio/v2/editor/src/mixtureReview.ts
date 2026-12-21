import {proposeOffline} from '../../offline/autotune/offline-autotune.mjs'
import type {MixtureReport} from '../../offline/autotune/offline-autotune.mjs'

export type Review={
 report:MixtureReport
 map:{id:string;label:string;unit:'lambda'|'AFR'}
 stoichAfr:number|null
 limits:{samples:number;coverageMs:number;maxCorrectionPct:number;delayMs:number;maxSpreadPct:number}
}
export const MAX_MIXTURE_FILE_BYTES=4*1024*1024

function record(value:unknown):Record<string,unknown> {
 if(value===null||typeof value!=='object'||Array.isArray(value))throw new Error('Ожидается объект JSON.')
 return value as Record<string,unknown>
}
function name(value:unknown,field:string,max=120){
 if(typeof value!=='string'||!value.trim()||value.trim().length>max||/[\u0000-\u001f\u007f]/u.test(value))throw new Error(field+' должен быть непустой короткой строкой.')
 return value.trim()
}
const messages:Record<string,string>={
 'explicit offline run and ms required':'Нужен архив одного виртуального прогона OFFLINE_VIRTUAL с runId и временем в миллисекундах.',
 'mixed runId':'Записи принадлежат разным прогонам. Откройте архив одного сеанса.',
 'invalid delay, coverage or conservative limits':'Проверьте задержку, длительность, минимум замеров и ограничение поправки (не больше ±10%).',
 'invalid explicit target unit or cells':'Контрольная карта должна содержать ячейки и единицу lambda или AFR.',
 'AFR targets require explicit stoichAfr':'Для цели в AFR укажите стехиометрическое AFR топлива (stoichAfr).',
 'empty target table':'Контрольная карта не содержит ячеек.',
}
export function reviewArchive(input:unknown):Review{
 const data=record(input)
 const targets=record(data.targets)
 const mapId=name(targets.mapId,'Идентификатор контрольной карты')
 const label=targets.label===undefined?mapId:name(targets.label,'Название контрольной карты')
 name(data.runId,'Идентификатор прогона')
 const cells=record(targets.cells)
 if(Object.keys(cells).length>4096)throw new Error('В контрольной карте больше 4096 ячеек.')
 for(const cell of Object.keys(cells))name(cell,'Имя ячейки')
 const afr=data.stoichAfr
 if(afr!==undefined&&(typeof afr!=='number'||!Number.isFinite(afr)||afr<=0))throw new Error('Стехиометрическое AFR должно быть положительным числом.')
 if([data.measurements,data.operatingWindows].some(rows=>Array.isArray(rows)&&rows.length>40_000))throw new Error('В архиве слишком много записей (максимум 40 000 на список).')
 let report:MixtureReport
 try{report=proposeOffline(data)}
 catch(error){
  const m=error instanceof Error?error.message:''
  throw new Error(messages[m]??(m.startsWith('operatingWindows')?'Некорректный порядок или перекрытие интервалов работы.':
   m.startsWith('measurements')?'Некорректный порядок или перекрытие интервалов замеров.':
   'Проверьте единицы и значения цели. Допустима λ от 0,6 до 1,6, либо эквивалентное AFR.'))
 }
 const opts=record(data.options)
 return {report,map:{id:mapId,label,unit:targets.unit as 'lambda'|'AFR'},stoichAfr:typeof afr==='number'?afr:null,
  limits:{samples:opts.minSamples as number,coverageMs:opts.minCoverageMs as number,maxCorrectionPct:opts.maxCorrectionPct as number,
   delayMs:opts.delayMs as number,maxSpreadPct:opts.maxSpreadPct as number}}
}
export function reviewExport(review:Review,selected:ReadonlySet<string>){
 const {report,map,stoichAfr,limits}=review
 return {schema:'motronic.mixture.review.v1',mode:'OFFLINE_REVIEW',applied:false,nativeWrite:false,
  runId:report.runId,controlMap:map,stoichAfr,limits,formula:report.formula,assumption:report.assumption,
  importSummary:{accepted:report.accepted,excluded:report.excluded,exclusions:report.exclusionCounts},
  cells:report.cells.filter(row=>selected.has(row.cell))}
}
export function reviewCsv(report:ReturnType<typeof reviewExport>){
 // Quoting alone does not prevent spreadsheet formula interpretation of arbitrary text.
 const csv=(value:unknown)=>{
  if(value===null||value===undefined)return ''
  if(typeof value==='number'||typeof value==='boolean')return String(value)
  let text=String(value)
  if(/^\s*[=+\-@]|^[\r\n\t]/u.test(text))text="'"+text
  return '"'+text.replace(/"/g,'""')+'"'
 }
 const header=['run_id','control_map_id','cell','source','observed_lambda','target_lambda','observed_afr','target_afr',
  'suggested_fuel_pct','status','confidence','accepted_samples','coverage_ms','limited','reason','filtered_samples_by_reason','applied']
 const afr=(v:number|null)=>report.stoichAfr!==null&&v!==null?report.stoichAfr*v:null
 return [header.join(','),...report.cells.map(row=>[
  report.runId,report.controlMap.id,row.cell,row.sources.join('|'),row.observedLambda,row.targetLambda,afr(row.observedLambda),afr(row.targetLambda),
  row.correctionPct,row.status,row.confidence,row.samples,row.coverageMs,row.limited??false,row.reason,JSON.stringify(row.cellExclusions),report.applied,
 ].map(csv).join(','))].join('\r\n')+'\r\n'
}
