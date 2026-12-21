import React from 'react'
import {download} from './project'
import type {Entry} from './ecuPassportModel'
import {checklist,describeGap,isMap} from './calibrationGapModel'
import type {Bound} from './calibrationGapModel'
import {source,sources} from './ecuExplorerEvidence'

export default function CoverageGapPanel({bound,item,onMode}:{bound:Bound;item:Entry;onMode:(id:string)=>void}){
 const row=bound.byId.get(item.id)
 if(!row)return null
 const labels=describeGap(row), plan=checklist(bound,item),c=bound.evidence.source
 const effectPath:Record<string,string>={F20A:'research/F20A_Independent_AB_Restore_Audit_v1/f20a_audit.py',
  F425:'research/F425_F482_Private_View_Qualification_v1/test_f482.py',
  EA16:'research/Stock_B25_E271_F0FC_Operand_Witness_v1/src/verify_operand.py'}
 const evidenceUrl=item.tag==='F0FC'?source(c.effects.F0FC.commit,'research/Alpha5_Native_F0FC_ABA/native_f0fc_fixed_plateau.json'):
  Object.hasOwn(effectPath,item.tag)?source(c.candidate,effectPath[item.tag]):null
 return <section className="epProof epGap" aria-label="Пробел и следующий тест" data-coverage-status={plan?'read-only-plan':'unknown'}>
  <h3>Полнота доказательств B25</h3>
  <dl className="epGapGrid">
   <div><dt>Статика</dt><dd>{labels.static}</dd></div>
   <div><dt>Чтение</dt><dd>{labels.read}</dd></div>
   <div><dt>Эффект</dt><dd>{labels.effect}</dd></div>
   <div><dt>Возврат</dt><dd>{labels.restoration}</dd></div>
  </dl>
  {evidenceUrl&&<p><a href={evidenceUrl} target="_blank" rel="noreferrer">Источник отдельного свидетельства {item.tag} ↗</a></p>}
  <h3>Следующий тест · {plan?'повтор чтения':'UNKNOWN'}</h3>
  <p>{labels.next}</p>
  {plan?<div className="epPlan" aria-label="План штатного чтения">
   <p><strong>Педаль {plan.ordinaryControls.pedalPercent}% · нагрузка {plan.ordinaryControls.modelLoadPercent}% · воздух {plan.ordinaryControls.modelIatC} °C.</strong> Фактические TPS, ОЖ и фазу записать отдельно; эти уставки неизвестны.</p>
   <p>Режим {plan.sourceMode}: архивное чтение в {plan.historicalWindows.observed} из {plan.historicalWindows.eligible} окон. Из того же сеанса нужен свежий адрес в теле {plan.map.cpuBody.join('–')} после применения входов.</p>
   <div className="epPlanActions">
    <button onClick={()=>onMode(plan.sourceMode)}>Показать карты режима</button>
    <button onClick={()=>download('B25_'+row.tag+'_plan.json',JSON.stringify(plan,null,2))}>↓ План чтения JSON</button>
   </div>
   <p className="epMuted">План не запускает стенд и не применяет входы. Повтор не проводился и не доказывает эффект.</p>
  </div>:<p className="epMuted">{isMap(row)?'Не назначаем неподтверждённые температуры, обороты или положение педали.':
   'Вычисление или статическая ссылка не заменяют байтовое наблюдение.'}</p>}
  <p><a href={isMap(row)?sources.corpus:sources.fields} target="_blank" rel="noreferrer">{isMap(row)?'Публичная матрица обычных входов':'Статический каталог полей'} ↗</a></p>
 </section>
}
