import React,{useMemo,useState} from 'react'
import {coverage,download,groups,maps,scalars,sha} from './project'
import {describe,exportCoverage,filterEntries,fmt,makeExplorer,summary} from './ecuPassportModel'
import type {Entry,Explorer} from './ecuPassportModel'
import {sources} from './ecuExplorerEvidence'
import {bindCoverage,exportGap,isMap} from './calibrationGapModel'
import {exactB25Coverage} from './coverageGapEvidence'
import CoverageGapPanel from './CoverageGapPanel'
const catalog=makeExplorer(maps,scalars,coverage)
const totals=summary(catalog)
const gap=bindCoverage(exactB25Coverage,catalog,sha)
const group=(e:Entry)=>groups[e.category]??e.category
const kindNames={all:'Весь каталог',map:'Карты · 99',field:'Поля · 51',maf:'ДМРВ · отдельно'}
const filters={all:'Любые',read:'Есть наблюдение B25',causal:'Доказан эффект в VM',units:'Подтверждена входная шкала',missing:'Не наблюдалась в точном B25',unknown:'Нет штатного плана проверки'}
const descriptionText={evidence:'Назначение связано с источником',label:'Подпись каталога, не доказательство назначения',layout:'Подтверждено только статическое место'}
const Anchor=({url,children}:{url:string;children:React.ReactNode})=><a href={url} target="_blank" rel="noreferrer">{children} ↗</a>

function Details({item:e,data:x,onLocate,onMode}:{item:Entry;data:Explorer;onLocate:(e:Entry)=>void;onMode:(id:string)=>void}){
 const d=describe(e,x),p=e.proof,proofGap=gap?.byId.get(e.id)
 const unitLabel=d.units==='rpm_axis_only'?'Ось CD: об/мин; тело карты — RAW':d.units==='input_voltage_only'?'Вольты на входной шкале DME31, не единицы выхода':'Единицы не подтверждены'
 const stockRead=proofGap&&isMap(proofGap)&&proofGap.readPhase?'Есть прямое архивное чтение B25':d.hits.length?'Есть в матрице B25':p?'Отдельный архивный свидетель B25':e.kind==='map'&&x.archiveStatus==='valid'?'В этой матрице B25 не наблюдалось':'Архивного наблюдения не привязано'
 return <section className="epDetail" aria-label="Карточка ЭБУ" data-passport-entry={e.id}>
  <div className="epDetailTop"><div><small>{group(e)}{e.mapId?' · #'+e.mapId:''}</small><h2><code>{e.tag}</code> {e.title}</h2></div>
   <button onClick={()=>onLocate(e)}>{e.kind==='field'?'Показать поле в HEX':e.kind==='maf'?'Открыть таблицу ДМРВ':'Открыть карту в редакторе'}</button></div>
  <div className="epAddress"><span>{e.kind==='map'?'Заголовок':'Адрес'} <code>{e.tag}</code></span><span>CPU <code>{fmt(e.start)}–{fmt(e.end)}</code></span>
   <span>BIN <code>{fmt(e.start-0x8000)}–{fmt(e.end-0x8000)}</code></span><span>{e.rows&&e.cols?e.rows+' × '+e.cols+' · ':''}{e.bits} бит</span></div>
  <dl className="epStatus">
   <div><dt>Описание</dt><dd data-evidence="description">{descriptionText[e.description]}</dd></div>
   <div><dt>Чтение</dt><dd data-evidence="reads">{stockRead}</dd></div>
   <div><dt>Причинное влияние</dt><dd data-evidence="effect">{d.causal?'Доказано в указанном виртуальном A/B/A':proofGap?.impact?'Отдельное доказательство в указанном объёме':'Причинное влияние не подтверждено'}</dd></div>
   <div><dt>Единицы</dt><dd data-evidence="units">{unitLabel}</dd></div>
  </dl>
  {gap&&<CoverageGapPanel bound={gap} item={e} onMode={onMode}/>}
  {p?<section className="epProof" aria-label="Архивная цепочка">
   <h3>От адреса к наблюдаемой величине</h3><p>{p.path}</p>
   <h3>Сценарий <code>{p.reference}</code></h3><p>{p.condition}</p><p className="epMuted">{p.scope}</p>
   <h3>Что считано и что изменилось</h3><p>{p.reads}</p><p>{p.impact}</p>
   <h3>Как читать значения</h3><p>{p.units}</p>
   <ul>{p.links.map(([l,url])=><li key={url}><Anchor url={url}>{l}</Anchor></li>)}</ul>
  </section>:<section className="epProof">
   <h3>Граница знания</h3>
   <p>{e.kind==='field'?'Поле включено по статическим ссылкам B25. Наличие адреса и разрядности не подтверждает активное чтение, причинное действие, физическую шкалу или возможность редактирования.':
    'Для этой записи сохранена геометрия. Если ниже есть строки наблюдения, они показывают входы проверенного режима и количество чтений, но не точный предикат прошивки и не физическое назначение карты.'}</p>
  </section>}
  <section className="epProof" aria-label="Штатное архивное покрытие">
   <h3>Штатный B25 · матрица архива</h3>
   {e.kind==='map'&&x.archiveStatus==='valid'?<>
    <p className="epMuted">Один архивный прогон A01, {x.modes.length} групп входов. «Нет чтения» относится только к этим наблюдениям.</p>
    <table><thead><tr><th>Режим</th><th>Педаль / нагрузка / IAT модели</th><th>Окна с чтением</th><th>Чтения байтов</th></tr></thead>
     <tbody>{x.modes.map(m=>{
      const h=d.hits.find(h=>h.mode.id===m.id)
      return <tr key={m.id} data-archive-mode={m.id} data-observed={h?'yes':'no'}><td><button aria-label={'Найти читаемые карты '+m.id} onClick={()=>onMode(m.id)}>{m.id}</button></td>
       <td>{m.pedal}% / {m.load}% / {m.iat} °C</td><td>{h?.windows??0} / {m.eligible}</td><td>{h?.reads??0}</td></tr>
     })}</tbody></table>
    <p><Anchor url={sources.corpus}>Источник матрицы из Alpha 6</Anchor></p>
   </>:<p>{e.kind==='map'?'Архив отсутствует или не прошёл сверку схемы и каталога. Это не «нет чтения».':'Матрица покрывает только 99 карт. Здесь нет данных чтения этого поля или отдельной таблицы.'}</p>}
  </section>
  {d.z&&<section className="epProof" aria-label="Отдельное исследование Zero Cal">
   <h3>Zero Cal · другой образ, отдельно от стока</h3>
   <p>Естественное чтение: {d.z.naturalRead?'есть':'не наблюдалось в выборке'} · Чтение изменённого и восстановленного байта: {d.z.changedAndRestoredRead?'есть':'не установлено'} · Цифровое отличие: {d.z.sampledDigitalDifference?'наблюдалось':'не установлено'}</p>
   <p className="epMuted">Цифровое отличие в сводке само по себе не доказывает причинное действие карты на штатном B25.</p>
   <Anchor url={sources.zero}>Сверка Alpha 5, строки по ID карты</Anchor>
  </section>}
  <div className="epSources"><Anchor url={e.kind==='field'?sources.fields:sources.catalog}>{e.kind==='field'?'Статический каталог полей':'Каталог и границы KB44'}</Anchor>
    {e.cdAxis&&<Anchor url={sources.rpm}>Источник шкалы CD × 40</Anchor>}</div>
 </section>
}

export default function EcuExplorer({onLocate}:{onLocate:(e:Entry)=>void}){
 const [query,search]=useState(''),[kind,setKind]=useState('all'),[only,setOnly]=useState('all'),[selected,select]=useState('map:F0FC')
 const results=useMemo(()=>{
  if(gap&&['read','causal','missing','unknown'].includes(only))return filterEntries(catalog,query,kind,'all').filter(e=>{
   const r=gap.byId.get(e.id)
   if(only==='read')return r&&isMap(r)?!!r.readPhase:describe(e,catalog).observed
   if(only==='causal')return !!r?.impact
   if(only==='missing')return !!r&&isMap(r)&&!r.readPhase
   return !!r&&(!isMap(r)||!r.matrix)
  })
  return filterEntries(catalog,query,kind,only)
 },[query,kind,only])
 const item=results.find(e=>e.id===selected)??results[0]
 const byMode=(id:string)=>{setKind('map');setOnly('all');search(id)}
 return <section className="ecuPassport" aria-label="Паспорт карт ЭБУ">
  <div className="epHeader"><div><small className="epArchive">АРХИВ · ТОЛЬКО ЧТЕНИЕ</small><h2>Паспорт карт ЭБУ</h2><p>Bosch 405 · B25 7951. Объясняет, что известно по каждой записи, а не показывает LIVE.</p></div>
   <div className="epPlanActions">{gap&&<button onClick={()=>download('B25_exact_calibration_coverage.json',exportGap(gap))}>↓ Полнота B25 JSON</button>}
   <button onClick={()=>download('B25_coverage_report.json',exportCoverage(catalog))}>↓ Покрытие JSON</button></div></div>
  <div className="epTotals" aria-label="Сводка паспорта">
   <span><b>{totals.maps}</b> карт + <b>{totals.fields}</b> статических полей</span><span><b>{totals.stockMatrixMaps??'—'} / 99</b> читались в штатной матрице</span>
   <span><b>{totals.zeroCalObservedMaps} / 99</b> читались в Zero Cal · другой образ</span>
   {gap?<><span><b>{gap.count.archivedReads} / 99</b> exact B25, архив Linux 8 МГц · {gap.count.labOnly} только стенд · {gap.count.notObserved} не наблюдались</span>
    <span><b>{gap.count.scopedEffects}</b> локальных эффекта и возврата · <b>{gap.count.staticFieldRefs}</b> статических ссылок на поля</span></>:
    <span>Сводка точного архива недоступна для этого профиля</span>}
  </div>
  <div className="epWorkspace">
   <section className="epNavigation" aria-label="Навигация паспорта">
    <label>Карта, адрес или прогон<input type="search" aria-label="Поиск по паспорту" placeholder="Например: ДМРВ, F0FC, CPU F482, A01.S01" value={query} onChange={e=>search(e.target.value)}/></label>
    <div className="epFilters">
     <label>Тип <select aria-label="Тип записей паспорта" value={kind} onChange={e=>setKind(e.target.value)}>{Object.entries(kindNames).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
     <label>Доказательства <select aria-label="Фильтр доказательств" value={only} onChange={e=>setOnly(e.target.value)}>{Object.entries(filters).filter(([k])=>gap||!['missing','unknown'].includes(k)).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
    </div>
    <p data-passport-count role="status">{results.length} записей{kind==='all'&&!query&&only==='all'?' · ДМРВ вынесен отдельно':''}</p>
    <div className="epItems">{results.map(e=>{
     const d=describe(e,catalog),r=gap?.byId.get(e.id)
     return <button key={e.id} data-entry-id={e.id} aria-pressed={item?.id===e.id} onClick={()=>select(e.id)}>
      <code>{e.tag}</code><span>{e.title}</span><small>{d.causal?'A/B/A':r?.impact?'Есть эффект':r&&isMap(r)?r.readPhase?'Есть чтение':'Нет в архиве':d.observed?'Есть наблюдение':e.kind==='field'?'Поле':'Каталог'}</small>
     </button>
    })}</div>
   </section>
   {item?<Details item={item} data={catalog} onLocate={onLocate} onMode={byMode}/>:<section className="epDetail" aria-label="Карточка ЭБУ"><h3>Совпадений нет</h3><p>Проверьте адрес, имя или смените фильтр. Архивные режимы показаны обезличенно (например, A01.S01).</p></section>}
  </div>
 </section>
}
