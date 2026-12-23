import type {Entry,Explorer} from './ecuPassportModel'
import {fmt} from './ecuPassportModel'

export type Phase='CRANK'|'AFTER_START'|'STEADY'|'THROTTLE_TRANSITION'|'ARCHIVED_STIMULUS'
export type Impact='FRAME_WORD_CONTROL_RETURN'|'LOOKUP_AND_4663_RETURN'|'LOCAL_READ_AND_LOOKUP_RETURN'
type Next='REPEAT_STOCK_READ'|'LAB_REPLAY_NOT_EXPOSED'|'BRANCH_UNKNOWN'|'STATE_GATE_UNKNOWN'|'START_HINT_ONLY'|'RECEIVER_UNATTESTED'|'NO_ORDINARY_SCALAR_RECEIPT'
type Role='NATIVE_STOCK_ARCHIVE'|'ORIGINAL_CODE_ISOLATED_ARCHIVE'|'STATIC_DIRECT_AND_ARCHIVE_CONTEXT'
export type Matrix={mode:string;pedal:number;load:number;iat:number;windows:number;eligible:number}
export type MapGap={tag:string;index:number;first:string;last:string;readPhase:Phase|null;matrix:Matrix|null;impact:Impact|null;next:Exclude<Next,'NO_ORDINARY_SCALAR_RECEIPT'>}
export type FieldGap={tag:string;width:number;xrefs:number;role:Role|null;observation:'ADDRESS_AND_ARITHMETIC_ONLY'|null;impact:null;next:'NO_ORDINARY_SCALAR_RECEIPT'}
export type CoverageEvidence={schema:'studio-b25-calibration-gap/v1';romSha:string;maskSha:string;
 source:{candidate:string;worker:string;clockHz:8000000;clean:87;excluded:4;adaptiveSha:string;scalarCatalogSha:string;shippedMatrixSha:string;
  effects:{F0FC:{commit:string;sha:string};F20A:{archiveSha:string};F425:{archiveSha:string};EA16:{archiveSha:string}}};
 maps:MapGap[];fields:FieldGap[]}
export type Gap=MapGap|FieldGap
const ROM='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
const MASK='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
const miss={EF58:'BRANCH_UNKNOWN',EFAA:'STATE_GATE_UNKNOWN',F0A7:'START_HINT_ONLY',F0B1:'START_HINT_ONLY',F1F6:'START_HINT_ONLY',F200:'START_HINT_ONLY',
 F3A1:'RECEIVER_UNATTESTED',F742:'BRANCH_UNKNOWN',F806:'BRANCH_UNKNOWN',F824:'BRANCH_UNKNOWN'}
const impactFor:Record<string,Impact>={F0FC:'FRAME_WORD_CONTROL_RETURN',F20A:'LOOKUP_AND_4663_RETURN',F425:'LOCAL_READ_AND_LOOKUP_RETURN'}
export const isMap=(row:Gap):row is MapGap=>'index' in row
const names={CRANK:'прокрутка',AFTER_START:'после пуска',STEADY:'устоявшийся участок',THROTTLE_TRANSITION:'переход педали',
 ARCHIVED_STIMULUS:'лабораторное воздействие'}
const roleNames={NATIVE_STOCK_ARCHIVE:'роль из штатного архива',ORIGINAL_CODE_ISOLATED_ARCHIVE:'роль из изолированного анализа оригинального кода',
 STATIC_DIRECT_AND_ARCHIVE_CONTEXT:'роль из статики и контекста архива'}
export const nextReasons:Record<Next,string>={
 REPEAT_STOCK_READ:'Известен допустимый набор штатных входов. Это повтор наблюдения, а не гарантия срабатывания ветки.',
 LAB_REPLAY_NOT_EXPOSED:'Есть чтение в лабораторной ленте, но нет сопоставления её условий со штатными регуляторами Studio. Без него обычный сценарий неизвестен.',
 BRANCH_UNKNOWN:'Адрес и границы известны, но ветку не удалось привязать к набору штатных виртуальных входов.',
 STATE_GATE_UNKNOWN:'Есть гипотеза о внутреннем условии; соответствие педали, температуре, нагрузке или фазе не подтверждено.',
 START_HINT_ONLY:'Подпись указывает на пуск или послепусковой режим, но точное окно, температуры и остальные входы не подтверждены.',
 RECEIVER_UNATTESTED:'Штатное условие на входах не определено; точный ответ виртуального приёмника в этом режиме не подтверждён.',
 NO_ORDINARY_SCALAR_RECEIPT:'Штатный экран фиксирует обращения к телам карт, но не даёт отдельной квитанции чтения этого поля; обычный сценарий не подтверждён.',
}
export const impactScopes:Record<Impact,{effect:string;restoration:string}>={
 FRAME_WORD_CONTROL_RETURN:{effect:'Нативный F0FC, 12 МГц: на фиксированном плато 3000 об/мин 77 из 77 сопоставленных логических топливных слов отличились. Это RAW, не время форсунки.',
  restoration:'77 из 77 слов и соответствующие чтения совпали с контролем. Возврат всего состояния VM не проверялся.'},
 LOOKUP_AND_4663_RETURN:{effect:'Нативный виртуальный F20A: подтверждено цифровое отличие в цепочке коэффициента нагрузки; физический расход или нагрузка не доказаны.',
  restoration:'В том же контексте на вызове 35 вернулись результат lookup и 4663; 16 выбранных файлов совпали. Это не полный откат состояния.'},
 LOCAL_READ_AND_LOOKUP_RETURN:{effect:'Локальная модель F425/F482: контролируемый операнд изменил AD и вход E597. Смена ветки E597 и изменение фактической искры не подтверждены.',
  restoration:'В следующем одинаковом контексте восстановились читаемое значение и lookup; совпали 648 строк шагов и 1876 строк обращений. Возврат всего состояния не доказан.'},
}
export function bindCoverage(e:CoverageEvidence,cat:Explorer,profileSha:string){
 if(profileSha!==ROM||e.romSha!==ROM||e.maskSha!==MASK||e.schema!=='studio-b25-calibration-gap/v1'||
   e.source.clockHz!==8000000||e.source.clean!==87||e.source.excluded!==4||cat.archiveStatus!=='valid'||
   e.maps.length!==99||e.fields.length!==51||cat.entries.length!==151)return null
 const byId=new Map<string,Gap>(), byCat=new Map(cat.entries.map(x=>[x.id,x]))
 const count={maps:99,fields:51,archivedReads:0,ordinaryInputs:0,labOnly:0,notObserved:0,
  scopedEffects:0,scopedReturns:0,staticFieldRefs:0,fieldRoles:0,fieldDirectReadReceipts:0,fieldArithmeticOnly:0}
 for(const r of e.maps){
  const id='map:'+r.tag,x=byCat.get(id),m=r.matrix
  if(byId.has(id)||!x||x.mapId!==r.index||fmt(x.start)!==r.first||fmt(x.end)!==r.last||
    (r.impact??null)!==(impactFor[r.tag]??null))return null
  const hits=cat.hits.get(r.index)??[], h=m&&hits.find(hit=>hit.mode.id===m.mode)
  if(m?(!h||h.windows!==m.windows||h.mode.eligible!==m.eligible||h.mode.iat!==m.iat||
    h.mode.pedal!==m.pedal||h.mode.load!==m.load||r.next!=='REPEAT_STOCK_READ'||!r.readPhase):hits.length>0||
    (r.readPhase?r.next!=='LAB_REPLAY_NOT_EXPOSED':(miss as Record<string,unknown>)[r.tag]!==r.next))return null
  if(r.readPhase){count.archivedReads++;if(m)count.ordinaryInputs++;else count.labOnly++}
  else count.notObserved++
  if(r.impact){count.scopedEffects++;count.scopedReturns++}
  byId.set(id,r)
 }
 for(const r of e.fields){
  const id='field:'+r.tag, x=byCat.get(id)
  if(byId.has(id)||!x||x.bits!==8*r.width||!Number.isSafeInteger(r.xrefs)||r.xrefs<1||
      (r.role!==null&&!Object.hasOwn(roleNames,r.role))||r.impact!==null||r.next!=='NO_ORDINARY_SCALAR_RECEIPT'||
      r.observation!==(r.tag==='EA16'?'ADDRESS_AND_ARITHMETIC_ONLY':null))return null
  count.staticFieldRefs+=r.xrefs;if(r.role)count.fieldRoles++;if(r.observation)count.fieldArithmeticOnly++
  byId.set(id,r)
 }
 if(count.archivedReads!==89||count.ordinaryInputs!==61||count.labOnly!==28||count.notObserved!==10||
    count.scopedEffects!==3||count.staticFieldRefs!==65||count.fieldRoles!==20||count.fieldArithmeticOnly!==1)return null
 return {byId,count,evidence:e}
}
export type Bound=NonNullable<ReturnType<typeof bindCoverage>>
export function describeGap(r:Gap){
 const map=isMap(r)
 return {
  static:map?'Геометрия тела сверена с оригинальным B25 7951.':
   r.xrefs+' статических ссылок; '+(r.role?roleNames[r.role]+'.':'назначение не подтверждено.'),
  read:map?(r.readPhase?'Подтверждено архивное чтение тела (исторический Linux VM, 8 МГц). Фаза: '+names[r.readPhase]+'.':
   'Не наблюдалось в 87 допущенных прогонах. Недоступность не доказана.'):
   r.observation?'Есть эффективный адрес и подтверждённая арифметика EA16. Отдельного события чтения байта нет.':
    'Отдельной допустимой квитанции чтения поля нет в этих источниках.',
  effect:r.impact?impactScopes[r.impact].effect:'Причинный результат не подтверждён в сведённых материалах.',
  restoration:r.impact?impactScopes[r.impact].restoration:'Возврат не подтверждён; штатное чтение само по себе его не проверяет.',
  next:nextReasons[r.next],
 }
}
export function checklist(b:Bound,e:Entry){
 const r=b.byId.get(e.id)
 if(!r||!isMap(r)||!r.matrix)return null
 const m=r.matrix
 return {schema:'studio-b25-read-checklist/v1',profile:'stock B25 7951',romSha:b.evidence.romSha,maskSha:b.evidence.maskSha,
  map:{tag:r.tag,cpuBody:[r.first,r.last]},sourceMode:m.mode,historicalWindows:{observed:m.windows,eligible:m.eligible},
  ordinaryControls:{pedalPercent:m.pedal,modelLoadPercent:m.load,modelIatC:m.iat},
  observeOnly:{tps:'Фактический TPS, если доступен; в матрице только педаль.',ect:'Фактическая ОЖ, числовая уставка неизвестна.',
   phase:'Фазу записать отдельно. Условия пуска и состояние синхронизации в этой строке матрицы не заданы.',
   modelAndEcuRpm:'Раздельно, с пометкой недоступного сигнала.'},
  criterion:'На штатном виртуальном профиле, в том же сеансе после применения входов, увидеть свежее чтение по адресу тела этой карты. Завершить сеанс штатно; без подтверждения связи и свежего адреса считать UNKNOWN.',
  limitation:'Это инструкция для штатного окна «Карты VM», не команда, не повтор 8-МГц ленты и не проверка причинного действия или возврата. Без подключения к физическому ЭБУ. Этот тест ещё не запущен.',
 } as const
}
export function exportGap(b:Bound){
 const {evidence:e,count}=b
 return JSON.stringify({schema:e.schema,scope:'EXACT_STOCK_B25_VIRTUAL_ARCHIVES_ONLY',romSha:e.romSha,maskSha:e.maskSha,
  source:e.source,counts:count,limitations:['Не LIVE, не Windows/native для текущей версии.','ДМРВ EBFC отдельный, в 150 записей не входит.',
  'Наблюдение не гарантирует повтор. Нет чтения в выборке не значит «карта недоступна».','Нет доказательства физического эффекта или полного отката.',
  'Сводка содержит только геометрию, тип доказательства, обезличенный режим и архивные количества.'],
  maps:e.maps.map(r=>({...r,returnScope:r.impact?impactScopes[r.impact].restoration:null,nextStatus:r.matrix?'READ_ONLY_PLAN':'UNKNOWN',details:describeGap(r)})),
  fields:e.fields.map(r=>({...r,returnScope:null,nextStatus:'UNKNOWN',details:describeGap(r)}))},null,2)
}
