import React from 'react'
import {stock,hex,download} from './project'
import {mafLut} from './mafLut'
import {Curve2D} from './components/Curve2D'
const points=mafLut(stock)
export default function MafLut(){
 const csv=()=>download('B25_MAF_EBFC.csv','index,cpu_address,adc0_first,adc0_last,dme31_voltage_first,dme31_voltage_last,rom_code_u16le\n'+points.map(p=>[p.index,hex(p.address),p.adc,p.adc+3,p.voltage.toFixed(4),p.lastVoltage.toFixed(4),p.code].join(',')).join('\r\n'))
 return <section aria-label="Таблица ДМРВ B25">
  <h3>ДМРВ · характеристика B25 · 256×1</h3>
  <p>CPU <code>EBFC–EDFB</code> · BIN <code>6BFC–6DFB</code>. Отдельная 16-битная таблица, не входит в 99 карт. Только просмотр.</p>
  <p>По горизонтали: вольты по шкале DME31, по вертикали: код ЭБУ. Перевод в кг/ч для B25 не подтверждён.</p>
  <button onClick={csv}>↓ CSV · 256 точек</button>
  <div style={{height:240}}><Curve2D labels={points.map(p=>+p.voltage.toFixed(3))} values={points.map(p=>p.code)} xLabel="ДМРВ по DME31, В" yUnit="код ЭБУ" highlightIndex={-1}/></div>
  <table><thead><tr><th>Индекс</th><th>CPU</th><th>ADC0</th><th>ДМРВ, В*</th><th>Код ЭБУ</th></tr></thead>
  <tbody>{points.map(p=><tr key={p.index}><td>{p.index}</td><td><code>{hex(p.address)}</code></td><td>{p.adc}–{p.adc+3}</td><td>{p.voltage.toFixed(3)}–{p.lastVoltage.toFixed(3)}</td><td>{p.code}</td></tr>)}</tbody></table>
 </section>
}
