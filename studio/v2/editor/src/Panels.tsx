import React,{useState,useMemo} from 'react'
import {Table,hex,project,restore,download,check} from './project'
import {countChangedBytes,diffClusters} from './mac'
import {Book,Defs,initial,definition,scaled,locate,catalog,candidates,tableAt,demo,dyno} from './lab'

export function Xdf({m,raw,defs,set}:{m:Table,raw:number,defs:Defs,set:(d:Defs)=>void}){
 const [d,update]=useState(defs[m.index]||initial(m))
 const [k,factor]=useState(String(d.k)),[b,offset]=useState(String(d.b))
 let value:import('./lab').Def|undefined
 try{value=definition({...d,k:k.trim()?Number(k.replace(',','.')):NaN,b:b.trim()?Number(b.replace(',','.')):NaN})}catch{}
 return <div className="lab">
  <h3>{m.tag} · {m.rows} × {m.cols} · U8</h3>
  <p>Пользовательская шкала Z. Данные, адрес и оси B25 остаются исходными. В таблице редактируются байты RAW.</p>
  <div className="fields">
  <label>Название карты<input maxLength={120} value={d.title} onChange={e=>update({...d,title:e.target.value})}/></label>
  <label>Единица<input maxLength={24} value={d.unit} onChange={e=>update({...d,unit:e.target.value})}/></label>
  </div>
  <div className="fields triple">
   <label>Множитель K<input value={k} onChange={e=>factor(e.target.value)}/></label>
   <label>Смещение B<input value={b} onChange={e=>offset(e.target.value)}/></label>
   <label>Знаков после запятой<select value={d.decimals} onChange={e=>update({...d,decimals:+e.target.value})}>{[0,1,2,3,4,5,6].map(i=><option key={i}>{i}</option>)}</select></label>
  </div>
  <label>Описание<textarea rows={3} maxLength={800} value={d.description} onChange={e=>update({...d,description:e.target.value})}/></label>
  <div className="labrow preview"><strong>Z = RAW × K + B</strong><div className="space"/>{value?[0,raw,255].map((v,i)=><code key={i} className={i===1?'green':''}>{v} → {scaled(value!,v)}</code>):'Проверьте название, единицу и коэффициенты'}</div>
  <div className="labrow"><button className="apply" disabled={!value} onClick={()=>{if(value)set({...defs,[m.index]:value})}}>Применить шкалу</button>
   <button onClick={()=>{const q={...defs};delete q[m.index];set(q)}}>Вернуть каталог</button>
   <div className="space"/><small>Выгрузка всех карт через ↓ XDF</small></div>
 </div>
}
export function Versions({book,update,bytes,revert,save}:{book:Book,update:(b:Book)=>void,bytes:Uint8Array,revert:(b:Uint8Array)=>void,save:()=>void}){
 const [name,rename]=useState('')
 const vs=book.versions
 return <div className="lab"><h3>Рабочее пространство · B25</h3>
  <p>JSON хранит вкладки, курсор, вид, шкалы XDF, заметки и до 12 снимков правок RAW. Файл сравнения, сеанс VM и логи открываются отдельно.</p>
  <label>Заметки проекта<textarea rows={4} maxLength={4000} value={book.notes} onChange={e=>update({...book,notes:e.target.value})}/></label>
  <div className="labrow"><input className="space" aria-label="Имя снимка" placeholder="Название снимка правок…" maxLength={70} value={name} onChange={e=>rename(e.target.value)}/>
  <button disabled={!name.trim()||vs.length>=12} onClick={()=>{update({...book,versions:[{name:name.trim(),data:project(bytes)},...vs]});rename('')}}>Снимок RAW</button>
  <button className="apply" onClick={save}>Сохранить JSON</button></div>
  {vs.map((v,i)=>{
   const b=restore(v.data),n=countChangedBytes(bytes,b)
   return <div className="labrow preview" key={i}><strong>{v.name}</strong><div className="space"/><code>Δ {n} Б</code>
    <button disabled={!n} onClick={()=>revert(b)}>Восстановить RAW</button>
    <button onClick={()=>{if(confirm('Удалить снимок «'+v.name+'»?'))update({...book,versions:vs.filter((_,j)=>j!==i)})}}>Удалить</button></div>
  })}
 </div>
}

type Source={bytes:Uint8Array,cmp:Uint8Array,compare:string,base:boolean,toggle:(v:boolean)=>void}
function Switch({base,toggle,compare}:Source){
 return <div className="seg"><button className={!base?'on':''} onClick={()=>toggle(false)}>Проект</button><button className={base?'on':''} onClick={()=>toggle(true)} title={compare}>База · {compare.slice(0,32)}</button></div>
}
export function Finder(p:Source&{defs:Defs,jump:(i:number)=>void,pick:(i:number)=>void}){
 const [fmt,format]=useState('U8'),[q,filter]=useState(''),[extra,tab]=useState(false)
 const bin=p.base?p.cmp:p.bytes
 const known=useMemo(()=>catalog(bin),[bin]),list=useMemo(()=>candidates(bin,fmt),[bin,fmt])
 const match=(x:string)=>x.toLowerCase().includes(q.trim().toLowerCase())
 return <div className="lab"><div className="labrow"><Switch {...p}/><div className="space"/>
 <input type="search" placeholder="Адрес или название…" value={q} onChange={e=>filter(e.target.value)}/>
 <select aria-label="Тип сканирования" value={fmt} onChange={e=>format(e.target.value)}><option>U8</option><option>LE16</option><option>BE16</option></select></div>
 <div className="labrow"><button className={!extra?'on':''} onClick={()=>tab(false)}>Геометрия B25 · {known.length} / 99</button>
 <button className={extra?'on':''} onClick={()=>tab(true)}>Гипотезы MacTuner · {list.length}</button>
 <small>{extra?'По признакам осей и данных. Возможны ложные совпадения.':'Совпадают указатель, заголовок и оси. Функция карты проверяется отдельно.'}</small></div>
 <table><thead><tr><th>BIN</th><th>CPU</th><th>Размер</th><th>{extra?'Признак':'Карта проекта'}</th><th>{extra?'Балл':'Δ байтов'}</th><th>Переход</th></tr></thead><tbody>
 {extra?list.filter(c=>match(hex(c.address)+' '+hex(c.address+32768)+' '+c.reason)).map(c=>
 <tr key={c.id} onClick={()=>p.jump(c.address)}><td>{hex(c.address)}</td><td>{hex(c.address+32768)}</td><td>{c.rows} × {c.cols} · {c.bits} бит</td><td title={c.reason}>{c.evidence==='Header Proof'?'Заголовок':c.evidence==='Axis Proof'?'Оси':'Структура данных'} · {c.shortBadge}</td><td>{c.confidence.toFixed(2)}</td><td><button>HEX ↗</button></td></tr>):
 known.filter(m=>match(m.tag+' '+hex(m.dataAddr)+' '+hex(m.dataAddr+32768)+' '+(p.defs[m.index]?.title||m.title))).map(m=>
 <tr key={m.tag} onClick={()=>p.jump(m.dataAddr)}><td>{hex(m.dataAddr)}</td><td>{hex(m.dataAddr+32768)}</td><td>{m.rows} × {m.cols}</td>
 <td>{m.tag} · {p.defs[m.index]?.title||m.title}</td><td>{p.bytes.slice(m.dataAddr,m.dataAddr+m.rows*m.cols).filter((x,i)=>x!==p.cmp[m.dataAddr+i]).length}</td>
 <td><button>HEX ↗</button> <button onClick={e=>{e.stopPropagation();p.pick(m.dataAddr)}}>Проект</button></td></tr>)}
 </tbody></table>{extra&&!list.length&&<p>Дополнительных совпадений нет.</p>}</div>
}
export function Hex(p:Source&{at:number,go:(i:number)=>void,pick:(i:number)=>void,reset:()=>void,choose:()=>void}){
 const {at,go,bytes,cmp,base}=p,buf=base?cmp:bytes
 const [cpu,unit]=useState(false),[q,query]=useState(''),[err,error]=useState('')
 const ranges=useMemo(()=>diffClusters(bytes,cmp,0),[bytes,cmp])
 const results=useMemo(()=>{try{return {hits:locate(buf,q),msg:''}}catch(e){return {hits:[],msg:q?(e as Error).message:''}}},[q,buf])
 const {hits,msg}=results
 const start=Math.min(32768-192,Math.floor(at/192)*192)
 const known=tableAt(at),found=hits.includes(at)
 const jump=(s:string)=>{try{
  check(/^(0x)?[0-9a-f]{1,4}$/i.test(s.trim()),'Введите HEX-адрес')
  const z=parseInt(s,16)-(cpu?32768:0)
  check(z>=0&&z<32768,cpu?'CPU 8000…FFFF':'BIN 0000…7FFF')
  error('');go(z)
 }catch(e){error((e as Error).message)}}
 const next=(back=false)=>{if(hits.length)go(back?(hits.slice().reverse().find(x=>x<at)??hits.at(-1)!):(hits.find(x=>x>at)??hits[0]))}
 return <div className="lab">
 <div className="labrow"><Switch {...p}/><button onClick={p.choose}>Сравнить…</button><button onClick={p.reset}>База B25</button><div className="space"/>
 <select value={cpu?'CPU':'BIN'} onChange={e=>{unit(e.target.value==='CPU');error('')}}><option>BIN</option><option>CPU</option></select>
 <form key={at+Number(cpu)*32768} onSubmit={e=>{e.preventDefault();jump((e.currentTarget.elements[0] as HTMLInputElement).value)}}><input aria-label="Адрес HEX" style={{width:80}} defaultValue={hex(at+(cpu?32768:0))}/><button>Перейти</button></form></div>
 <div className="labrow"><input aria-label="Поиск HEX" value={q} onChange={e=>{query(e.target.value);error('')}} placeholder="Например, 80 ?? 7F" onKeyDown={e=>{if(e.key==='Enter')next(e.shiftKey)}}/>
 <button disabled={!hits.length} onClick={()=>next(true)}>←</button><button disabled={!hits.length} onClick={()=>next()}>Найти →</button>
 <small>{err||msg||(q?'Найдено · '+hits.length:'Поиск в выбранном источнике')}</small><div className="space"/><code>Δ {countChangedBytes(bytes,cmp)} Б</code></div>
 <div className="preview labrow"><strong>BIN {hex(at)}　 CPU {hex(at+32768)}</strong><code>U8 {buf[at]}</code><code>LE16 {at===32767?'—':buf[at]+256*buf[at+1]}</code><code>BE16 {at===32767?'—':256*buf[at]+buf[at+1]}</code><div className="space"/><code>Проект {hex(bytes[at],2)} / База {hex(cmp[at],2)}</code></div>
 <div className="dump">
 {Array.from({length:12},(_,r)=>{const i=start+16*r,a=buf.slice(i,i+16)
 return <div key={i}><code>{hex(i+(cpu?32768:0))}</code>{Array.from(a,(x,k)=><button key={k} title={'BIN '+hex(i+k)+' · '+bytes[i+k]+' / '+cmp[i+k]} className={(bytes[i+k]!==cmp[i+k]?'changed ':'')+(i+k===at?'cursor':found&&i+k>at&&i+k<at+q.replace(/\s/g,'').length/2?'match':'')} onClick={()=>go(i+k)}>{hex(x,2)}</button>)}<code>{Array.from(a,x=>x>=32&&x<127?String.fromCharCode(x):'·').join('')}</code></div>})}
 </div>
 <div className="labrow"><button disabled={!start} onClick={()=>go(Math.max(0,start-192))}>↑ Назад</button><button disabled={start===32576} onClick={()=>go(Math.min(32767,start+192))}>↓ Далее</button>
 {known&&<button className="apply" onClick={()=>p.pick(at)}>В проект · {known.tag}</button>}<div className="space"/><small>Различия по диапазонам · {ranges.length}</small></div>
 <div className="diffs">{ranges.map(r=><button className="diff" key={r.start} onClick={()=>go(r.start)}>BIN {hex(r.start)}–{hex(r.end-1)}　{r.changedBytes} Б　 CPU {hex(r.start+32768)}</button>)}</div>
 </div>
}

type Log={name:string,csv:string,mass:string,cda:string,crr:string}
export const blank:Log={name:'',csv:'',mass:'1500',cda:'0.65',crr:'0.015'}
export function Dyno({log,set}:{log:Log,set:(x:Log)=>void}){
 const [error,warn]=useState(''),[pos,seek]=useState(0)
 const n=(x:string)=>x.trim()?Number(x.replace(',','.')):NaN
 const {csv,mass,cda,crr,name}=log
 const data=useMemo(()=>{try{return {pts:csv?dyno(csv,n(mass),n(cda),n(crr)):[],msg:''}}catch(e){return {pts:[],msg:(e as Error).message}}},[csv,mass,cda,crr])
 const pts=data.pts,p=pts[Math.min(pos,pts.length-1)]
 const load=(name:string,csv:string)=>{set({...log,name,csv});seek(0);warn('')}
 const peak=(k:'ps'|'nm')=>pts.reduce((a,x)=>a[k]>x[k]?a:x)
 const save=()=>download('B25-estimate.csv','time_s,rpm,speed_kmh,wheel_kW,wheel_PS,equivalent_Nm,mass_kg,CdA_m2,Crr\n'+pts.map(x=>[x.t,x.r,x.v.toFixed(4),x.kw.toFixed(4),x.ps.toFixed(4),x.nm.toFixed(4),n(mass),n(cda),n(crr)].join(',')).join('\n'))
 const x=(i:number)=>52+758*(pts[i].t-pts[0].t)/(pts.at(-1)!.t-pts[0].t)
 const min=Math.min(0,...pts.flatMap(q=>[q.ps,q.nm])),max=Math.max(1,...pts.flatMap(q=>[q.ps,q.nm]))
 const y=(v:number)=>211-184*(v-min)/(max-min)
 const line=(k:'ps'|'nm')=>pts.map((a,i)=>x(i).toFixed(1)+','+y(a[k]).toFixed(1)).join(' ')
 return <div className="lab">
 <div className="labrow"><strong>Оценка по разгону</strong><div className="space"/><button onClick={()=>load('Пример · синтетические данные',demo)}>Пример</button>
 <button onClick={()=>download('example.csv',demo)}>Шаблон CSV</button><label className="filebtn">Открыть CSV<input hidden type="file" accept=".csv,.txt,.tsv" aria-label="Лог разгона" onChange={async e=>{
  const f=e.target.files?.[0];e.target.value='';if(!f)return
  try{check(f.size<=2000000,'Лимит 2 МБ');load(f.name,await f.text())}catch(e){load('','');warn((e as Error).message)}
 }}/></label></div>
 <p>Три столбца <code>time_s, rpm, speed_kmh</code>. Нужен один разгон на одной передаче. Уточните параметры автомобиля, включая массу водителя. Начальные значения даны для примера.</p>
 <div className="fields triple">{(['mass','cda','crr'] as const).map((k,i)=><label key={k}>{['Масса, кг','CdA, м²','Качение Crr'][i]}<input value={log[k]} onChange={e=>set({...log,[k]:e.target.value})}/></label>)}</div>
 <div className="labrow"><strong>{name||'Лог не загружен'}</strong><div className="space"/>{p&&<button onClick={save}>Экспорт расчёта</button>}</div>
 {(error||data.msg)&&<p className="gold">{error||data.msg}</p>}
 {p&&<><div className="labrow preview"><strong className="green">На колёсах · {peak('ps').ps.toFixed(1)} л.с. при {peak('ps').r} об/мин</strong><div className="space"/><strong className="gold">Эквивалент · {peak('nm').nm.toFixed(1)} Н·м при {peak('nm').r} об/мин</strong></div>
 <svg className="power" viewBox="0 0 860 250" onMouseMove={e=>{
  const rect=e.currentTarget.getBoundingClientRect(),a=((e.clientX-rect.left)/rect.width*860-52)/758
  let l=0,h=pts.length-1;while(l<h){const m=(l+h)>>1;if(x(m)<52+a*758)l=m+1;else h=m}seek(l)
 }}>
 {[0,1,2,3,4].map(i=>{const v=min+(max-min)*i/4;return <g key={i}><path d={'M52 '+y(v)+'h758'} stroke="#2c3948"/><text x={44} y={y(v)+4} textAnchor="end">{v.toFixed(0)}</text>
 <text x={52+758*i/4} y={235} textAnchor="middle">{(pts[0].t+(pts.at(-1)!.t-pts[0].t)*i/4).toFixed(2)} с</text></g>})}
 <polyline points={line('ps')} stroke="#52dfc9"/><polyline points={line('nm')} stroke="#f6bc66"/>
 <line x1={x(Math.min(pos,pts.length-1))} y1={22} x2={x(Math.min(pos,pts.length-1))} y2={211} stroke="#9bb4cf" strokeDasharray="4 3"/>
 </svg>
 <div className="labrow"><code>{p.t} с　{p.r} об/мин　{p.v.toFixed(1)} км/ч</code><div className="space"/><code className="green">{p.kw.toFixed(1)} кВт · {p.ps.toFixed(1)} л.с.</code><code className="gold">{p.nm.toFixed(1)} Н·м</code></div></>}
 <p>Оценка для ровной дороги без ветра. Ускорение по пяти точкам. Момент рассчитан по мощности на колёсах и оборотам двигателя. Потери трансмиссии и инерция вращения не учтены. Шум скорости и уклон искажают пики.</p>
 </div>
}
