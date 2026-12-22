import React from 'react'
import type {engineFaultWindow} from './engineFaultWindow'

export default function EngineFaultCard({fault}:{fault:ReturnType<typeof engineFaultWindow>}){
 return <section data-id="engine-dtc-window" data-status={fault.status} data-origin={fault.source} aria-label="Ошибки текущего сеанса">
 <strong>Память ошибок DME</strong><div>{fault.reason||<>{fault.source==='FIXTURE'&&<b>Тестовые данные · </b>}{fault.status==='VERIFIED_EMPTY'?'Подтверждён пустой ответ':'Прочитано записей: '+fault.records.length}</>}</div>
 {fault.records.map((raw,i)=><div key={i}><code>0x{raw.slice(0,2)} · {raw}</code></div>)}
 {fault.context&&<small>Кадр через {fault.context.msAfterRead.toFixed(1)} мс после чтения, не момент появления ошибки: ЭБУ CD {fault.context.rpm??'—'} об/мин · ОЖ модели {fault.context.ectC.toFixed(1)} °C · впуск модели {fault.context.iatC.toFixed(1)} °C.</small>}
 </section>
}
