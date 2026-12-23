import React,{useState,useRef} from 'react'
import {stock,hex,download} from './project'
import {mafLut,mafAdcFromModelVolts,mafRowFromAdc} from './mafLut'
import {Curve2D} from './components/Curve2D'
import type {Frame} from './runtime'
const points=mafLut(stock), labels=points.map(p=>+p.voltage.toFixed(3)), codes=points.map(p=>p.code)
export default function MafPanel({frame,close}:{frame:Frame|null,close:()=>void}){
 const [probe,select]=useState(0),table=useRef<HTMLDivElement>(null)
 const activeAdc=frame?mafAdcFromModelVolts(frame.model.mafV):null
 const adc=activeAdc??probe,idx=mafRowFromAdc(adc)??0,p=points[idx]
 const showRow=()=>table.current?.querySelector('[data-maf-row="'+idx+'"]')?.scrollIntoView({block:'nearest'})
 const csv=()=>download('B25_MAF_EBFC.csv','index,cpu_address,adc0_first,adc0_last,dme31_voltage_first,dme31_voltage_last,rom_code_u16le\n'+points.map(z=>[z.index,hex(z.address),z.adc,z.adc+3,z.voltage.toFixed(4),z.lastVoltage.toFixed(4),z.code].join(',')).join('\r\n'))
 return <section className="mafPanel" aria-label="Таблица ДМРВ B25">
  <header className="bar"><button onClick={close}>← Карты</button><strong>ДМРВ B25 · 256×1</strong><span className="space"/><button onClick={csv}>↓ CSV · 256 точек</button></header>
  <p>CPU <code>EBFC–EDFB</code> · BIN <code>6BFC–6DFB</code> · 16 бит. Ось X: напряжение по DME31, выход: код ЭБУ, не кг/ч. Стоковая таблица, только просмотр.</p>
  <div className="mafPreview">
   {activeAdc===null?<label>Ручная проверка ADC0 <input aria-label="Проверочный код ADC0" type="range" min={0} max={1023} value={probe} onChange={e=>select(+e.target.value)}/></label>:<strong>Вход модели VM · индекс по ADC0, не трасса чтения</strong>}
   <output data-testid="maf-preview" data-index={idx}>ADC0 {adc} · {(1.899+.003175*adc).toFixed(3)} В · индекс {idx} · {hex(p.address)} · код {p.code}</output>
   <button onClick={showRow}>К строке</button>
  </div>
  <div className="mafGraph"><Curve2D labels={labels} values={codes} xLabel="ДМРВ по DME31, В" yUnit="код ЭБУ" highlightIndex={idx}/></div>
  <div className="mafRows" ref={table}>
   <table><thead><tr><th>Индекс</th><th>CPU</th><th>ADC0</th><th>ДМРВ, В</th><th>Код ЭБУ</th></tr></thead>
   <tbody>{points.map(z=><tr data-maf-row={z.index} key={z.index} className={z.index===idx?'mafRowHot':''}><td>{z.index}</td><td><code>{hex(z.address)}</code></td><td>{z.adc}–{z.adc+3}</td><td>{z.voltage.toFixed(3)}–{z.lastVoltage.toFixed(3)}</td><td>{z.code}</td></tr>)}</tbody></table>
  </div>
 </section>
}
