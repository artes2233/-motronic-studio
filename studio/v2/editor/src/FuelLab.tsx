import React,{useEffect,useState} from 'react'
import {demo,Row,Study,validateReport,verdict} from './fuelStudy'
import {linked,useMonitor} from './runtime'
import {download,stock,hex} from './project'

const phase=(i:number)=>i<150?'A1':i<250?'B':'A2'
const unit=(v:number|null|undefined,n=2)=>v==null?'—':v.toFixed(n)
function Report({report:r}:{report:Study}){
 const [slot,seek]=useState(199)
 const p=r.rows[slot],native=r.source==='VM_PAIR'
 const x=(i:number)=>62+i*788/349
 const panels=[['AFR','afr','#006ec5'],['Тормоз, Н·м','brake','#007969'],['Впрыск модели, мс','injector','#a85208']] as const
 const selection=r.rows.slice(150,250)
 const matches=selection.filter(t=>t.next!==null)
 const effect=matches.filter(t=>t.next!==1)
 const mean=(rows:Row[],k:'afr'|'brake'|'injector')=>unit(rows.reduce((s,z)=>s+z[k],0)/rows.length)
 const windows=[[100,150],[200,250],[300,350]]
 return <>
 <div className="fuelTitle"><b>{verdict(r)}</b><span>{native?'Две VM · 12 МГц':'Программная модель · без ЭБУ'}　·　{r.run.slice(0,8)}</span>
 <button onClick={()=>download('F0FC_'+r.source+'_'+r.run+'.json',JSON.stringify(r,null,2))}>↓ JSON</button>
 <button onClick={()=>download('F0FC_'+r.source+'_'+r.run+'.csv',['source,run,slot,stage,pedal,rpm,control_raw,trial_raw,control_6040,trial_6040,ratio_next,ratio_applied,model_afr,model_torque_nm,brake_nm,model_ms,delta_afr,delta_nm',...r.rows.map(w=>[r.source,r.run,w.slot,phase(w.slot),w.pedal,w.rpm,w.control?.raw,w.trial?.raw,w.control?.word,w.trial?.word,w.next,w.scale,w.afr,w.torque,w.brake,w.injector,w.deltaAfr,w.deltaTorque].join(','))].join('\r\n'))}>↓ CSV</button></div>
 <div className="fuelPlot">
 <svg viewBox="0 0 870 237" role="img" aria-label="Переход A1 B A2" onPointerDown={e=>{const a=e.currentTarget.getBoundingClientRect();seek(Math.max(0,Math.min(349,Math.round(((e.clientX-a.left)*870/a.width-62)*349/788))))}}>
 <rect x={x(150)} width={x(250)-x(150)} y={0} height="237" fill="#fff2d0"/>
 {['A1 · исходная','B · +'+r.delta+' RAW','A2 · возврат'].map((s,i)=><text key={s} x={x([75,200,300][i])} y={17} textAnchor="middle" fill="#254562" fontWeight="bold">{s}</text>)}
 {panels.map(([label,key,color],j)=>{
 const values=r.rows.map(a=>a[key]),lo=Math.min(...values),hi=Math.max(...values),y=(v:number)=>83+j*69-45*(v-lo)/Math.max(hi-lo,.01)
 return <g key={key}><path d={'M62 '+(j*69+38)+'H850M62 '+(j*69+83)+'H850'} stroke="#ccd8e3"/>
 <text x="54" y={43+j*69} textAnchor="end">{unit(hi,1)}</text><text x="54" y={86+j*69} textAnchor="end">{unit(lo,1)}</text>
 <text x="65" y={32+j*69} fill={color}>{label}　{unit(p[key])}</text>
 <polyline points={values.map((v,i)=>x(i)+','+y(v)).join(' ')} fill="none" stroke={color} strokeWidth={1.9}/>
 <circle cx={x(slot)} cy={y(p[key])} r={4} fill={color}/></g>})}
 <path d={'M'+x(slot)+' 24V231'} stroke="#273b4c" strokeDasharray="4 4"/>
 </svg>
 <input type="range" aria-label="Окно опыта" min={0} max={349} value={slot} onChange={e=>seek(+e.target.value)}/>
 </div>
 <div className="fuelInspect"><b>{phase(slot)} · {slot} · {unit((slot+1)*.04)} с</b><span>Педаль {p.pedal}%</span><span>{unit(p.rpm,0)} об/мин</span>
 <span>Применено ×{unit(p.scale,4)}</span><span>Следующее ×{unit(p.next,4)}</span></div>
 {native&&<div className="fuelInspect"><b>VM · F0FC</b>{[p.control!,p.trial!].map((w,i)=><span key={i}>{i?'Опыт':'Контроль'}　{w.address>=0?hex(w.address)+' · '+w.raw+' RAW':'Нет чтения'}　6040 · {w.word??'—'}</span>)}</div>}
 <table><thead><tr><th>Среднее за 2 с</th><th>AFR модели</th><th>Тормоз, Н·м</th><th>Впрыск модели, мс</th></tr></thead>
 <tbody>{windows.map(([a,b],j)=>{const rows=r.rows.slice(a,b);return <tr key={j}><td>{['A1','B','A2'][j]}　·　{a}–{b-1}</td><td>{mean(rows,'afr')}</td><td>{mean(rows,'brake')}</td><td>{mean(rows,'injector')}</td></tr>})}</tbody></table>
 <p>{native?'Этап B · пригодных пар '+matches.length+' из 100, с разными словами '+effect.length+'. Без пары действует базовая модель. Δ сравнивает один шаг при одинаковом начальном состоянии.':'В этом примере отношение байтов напрямую задаёт коэффициент топлива. Δ сравнивает с независимым прогоном исходной модели. Чтения процессора и выходы 6040 отсутствуют.'}　Δ AFR {unit(p.deltaAfr,4)} · Δ момента {unit(p.deltaTorque,3)} Н·м.</p>
 </>
}
export default function FuelLab({vm}:{vm:ReturnType<typeof useMonitor>}){
 const {view:v,busy,call,running}=vm,trial=v.pair,run=v.run
 const [amount,setAmount]=useState(8),[report,setReport]=useState<Study|null>(null),[error,fail]=useState('')
 useEffect(()=>{
  if(!linked||!run||!v.done||!trial?.complete||trial.run!==run)return
  const abort=new AbortController()
  fetch('/api/report/'+run,{method:'POST',headers:{'X-Studio':window.STUDIO_KEY},signal:abort.signal})
   .then(resp=>{if(!resp.ok)throw Error('Отчёт недоступен');return resp.json()})
   .then(data=>{if(!abort.signal.aborted)setReport(validateReport(data,run,stock))})
   .catch(e=>{if(!abort.signal.aborted)fail(String(e))})
  return ()=>abort.abort()
 },[run,v.done,trial?.complete,trial?.run])
 const result=report&&(report.source==='MODEL'||report.run===run&&v.done)?report:null
 return <section className="fuelLab">
  <div className="fuelLead"><b>F0FC　/　Топливо</b><span>14 с　·　40% газа после разгона　·　предел 3000 об/мин</span></div>
  <div className="fuelTools">
   <button disabled={!linked||busy||running} className="nativePair" onClick={()=>{fail('');setReport(null);call('startpair')}}>Запустить две VM · +8 RAW</button>
   {running&&trial&&<button disabled={busy} onClick={()=>call('stop/'+run)}>Остановить опыт</button>}
   <span className="space"/><select aria-label="Шаг модели" value={amount} onChange={e=>setAmount(+e.target.value)}>{[0,4,8].map(d=><option key={d} value={d}>+{d} RAW</option>)}</select>
   <button disabled={running||busy} onClick={()=>{fail('');setReport(demo(stock[0x711c],amount))}}>Проверить модель</button>
  </div>
  {linked&&<div className="fuelState">{trial&&trial.run===run?'Пара VM · '+trial.slots+' / 350 · ':''}{running&&trial?'Выполняется опыт':running?'Сначала завершите сеанс карт':v.state}</div>}
  {error&&<p role="alert">{error}</p>}
  {!result&&<><div className="fuelStages">{['A1　0–6 с','B　6–10 с','A2　10–14 с'].map((s,i)=><div key={s}><b>{s}</b>{['Разгон и исходное чтение','Временная поправка F0FC','Чтение исходных значений'][i]}</div>)}</div>
   <p>В Windows две изолированные копии 7951 получают одинаковые входы. Опытная копия читает все ячейки F0FC с поправкой +8 на этапе B. Редактор, BIN и маска остаются без изменений.</p>
   <p>Модель использует отношение двух ненулевых слов 6040 в диапазоне 0,8–1,2 при совпадении ячейки и PC. Требуется подтверждение после последнего чтения карты в том же окне. Поправка действует только на следующие 40 мс.</p>
   <p>«Проверить модель» запускает самостоятельный расчёт с исходным байтом F11C. Выберите +0 для контрольного прогона.</p></>}
  {result&&<Report report={result}/>}
  <small>Экспериментальная модель. Слово 6040 остаётся в RAW. Оценки AFR, момента и впрыска не являются измерениями двигателя.</small>
 </section>
}
