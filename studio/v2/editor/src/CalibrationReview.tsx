import React,{useMemo,useRef,useState} from 'react'
import {maps,scalars,sha,stock} from './project'
import {rpmCd} from './mapUnits'
import {B25_SHA,B25_SIZE,MAX_LOCAL_BIN,addDraft,calibrationCatalog,canDraft,cellBytes,classifyImage,comparablePair,compareBuffers,hex,rawValue,span} from './calibrationCompare'
import type {Axis,CalibrationEntry,EntryKind,ImageProfile,Overlay} from './calibrationCompare'
import {MAX_CAL_XDF,exampleCalibrationXdf,parseCalibrationXdf} from './calibrationXdf'
import type {XdfResult} from './calibrationXdf'
import CalibrationRecommendation from './CalibrationRecommendation'
import {editorGeometryMatches,REVIEW_GEOMETRY} from '../../offline/autotune/recommendation-profile.mjs'
import type {ReviewBundle} from '../../offline/autotune/recommendation-review.mjs'

const scope=calibrationCatalog(maps,scalars)
const reference=sha===B25_SHA?stock:new Uint8Array()
const catalogCount=(k:EntryKind)=>scope.filter(e=>e.kind===k).length
type Side='A'|'B'
type Loaded={name:string;profile:ImageProfile}
const admission={STOCK_B25:'Эталон 7951 B25',CAL_B25:'7951 B25 · изменены калибровки',UNKNOWN:'Неизвестный BIN · RAW'}
const batch=100
const emptyDraft=()=>[new Map<number,number>()] as Overlay[]
const delta=(n:number)=>n>0?'+'+n:String(n)
const textRaw=(n:number|undefined)=>n===undefined?'—':hex(n,2)

function axisDisplay(axis:Axis){
 if(axis.varId===null||!axis.raw.length)return '—'
 if(axis.varId===0xcd&&axis.raw.every(n=>rpmCd(n)!==null))
  return 'CD × 40 · об/мин: '+axis.raw.map(v=>rpmCd(v)).join(' · ')
 return 'RAW '+hex(axis.varId,2)+': '+axis.raw.join(' · ')
}

export default function CalibrationReview(){
 const [pair,setPair]=useState<Partial<Record<Side,Loaded>>>({})
 const [errors,setErrors]=useState<Partial<Record<Side,string>>>({})
 const [pending,setPending]=useState<Partial<Record<Side,boolean>>>({})
 const [xdf,setXdf]=useState<{name:string;result:XdfResult}|null>(null),[xdfError,setXdfError]=useState(''),[xdfPending,setXdfPending]=useState(false)
 const [tab,setTab]=useState<EntryKind|'raw'>('map'),[query,setQuery]=useState('')
 const [active,choose]=useState('map:F7FC'),[index,setIndex]=useState(0),[value,setValue]=useState(''),[draftError,setDraftError]=useState('')
 const [only,setOnly]=useState(false),[page,setPage]=useState(0),[states,setStates]=useState<Overlay[]>(emptyDraft)
 const [rawPage,setRawPage]=useState(0)
 const [review,setReview]=useState<ReviewBundle|null>(null),[reviewEpoch,setReviewEpoch]=useState(0)
 const reviewRevision=useRef(0)
 const inputs={A:useRef<HTMLInputElement>(null),B:useRef<HTMLInputElement>(null)}
 const xdfInput=useRef<HTMLInputElement>(null),sequence=useRef({A:0,B:0,xdf:0})
 const a=pair.A?.profile,b=pair.B?.profile
 const profile=!!(a&&b&&comparablePair(a,b)),overlay=states.at(-1)!
 const diff=useMemo(()=>a&&b?compareBuffers(profile?a.bytes:a.original,profile?b.bytes:b.original):null,[a,b,profile])
 const entry=scope.find(e=>e.id===active)!
 const reviewEntry=scope.find(e=>e.id===REVIEW_GEOMETRY.mapId)
 const reviewAdmission=!a||!b?'Сначала откройте оба BIN или тестовые образцы.':
  a.kind!=='STOCK_B25'||!profile?'Не совпал профиль A/B: A должен совпадать с эталоном B25 7951, B — с его структурой.':
  !editorGeometryMatches(reviewEntry)?'Не совпали геометрия, оси или единицы F0FC редактора.':null
 const annotations=!reviewAdmission&&review?.mapId===entry.id?review:null
 function clearReview(){const next=++reviewRevision.current;setReview(null);setReviewEpoch(next)}

 const matched=xdf?.result.rows.get(entry.id)
 const scale=profile?matched?.scale:undefined
 const editable=profile&&canDraft(entry,scope)&&!matched?.blockDraft
 const effective=(n:number|null)=>n===null?'—':scale?(n*scale.factor)+' '+scale.unit:String(n)
 const rowDelta=(raw:number)=>scale?delta(raw*scale.factor)+' '+scale.unit:delta(raw)
 function resetDraft(){setStates(emptyDraft());setDraftError('');setValue('')}
 function resetSelection(e:CalibrationEntry){choose(e.id);setIndex(0);setPage(0);setValue('');setDraftError('')}
 function display(kind:typeof tab){
  setTab(kind);setOnly(false);setQuery('')
  const next=scope.find(e=>e.kind===kind)
  if(next)resetSelection(next)
 }
 function enroll(name:string,buffer:Uint8Array):Loaded{return {name,profile:classifyImage(buffer,reference,scope)}}
 async function load(side:Side,file:File){
  const id=++sequence.current[side]
  setPair(old=>({...old,[side]:undefined}));setErrors(old=>({...old,[side]:undefined}));setPending(old=>({...old,[side]:true}))
  resetDraft();clearReview();setIndex(0);setPage(0);setRawPage(0)
  if(inputs[side].current)inputs[side].current!.value=''
  try{
   if(!file.size||file.size>MAX_LOCAL_BIN)throw Error('Выберите непустой BIN размером до 1 МиБ.')
   const bytes=new Uint8Array(await file.arrayBuffer())
   if(id!==sequence.current[side])return
   const loaded=enroll(file.name,bytes)
   setPair(old=>({...old,[side]:loaded}))
  }catch(error){if(id===sequence.current[side])setErrors(old=>({...old,[side]:(error as Error).message}))}
  finally{if(id===sequence.current[side])setPending(old=>({...old,[side]:false}))}
 }
 async function importFile(file:File){
  const id=++sequence.current.xdf
  if(xdfInput.current)xdfInput.current.value=''
  setXdf(null);setXdfError('');setXdfPending(true)
  try{
   if(file.size>MAX_CAL_XDF)throw Error('XDF больше 3 МБ.')
   const text=await file.text()
   if(id===sequence.current.xdf)setXdf({name:file.name,result:parseCalibrationXdf(text,scope)})
  }catch(error){if(id===sequence.current.xdf)setXdfError((error as Error).message)}
  finally{if(id===sequence.current.xdf)setXdfPending(false)}
 }
 function demo(){
  ++sequence.current.A;++sequence.current.B;++sequence.current.xdf
  clearReview()
  setPending({});setErrors({});setXdfPending(false);setXdfError('');setTab('map');setQuery('');setOnly(false);setRawPage(0);resetDraft()
  if(reference.length!==B25_SIZE){setXdfError('Встроенный профиль проверки не загружен.');return}
  const sample=reference.slice()
  sample[0x7805]=70;sample[0x6f2a]=25
  sample[0x6dfa]=(sample[0x6dfa]+1)%256
  setPair({A:enroll('Пример A · эталон',reference),B:enroll('Пример B · синтетический',sample)})
  setXdf({name:'Проверочный XDF · пример',result:parseCalibrationXdf(exampleCalibrationXdf,scope)})
  resetSelection(scope.find(e=>e.tag==='F7FC')!)
 }
 function edit(){
  if(!editable||!a||!b)return
  try{
   const raw=value.trim()
   if(!/^\d{1,5}$/.test(raw))throw Error('Введите целое десятичное значение RAW.')
   const next=addDraft(overlay,b,a,scope,entry.id,index,Number(raw))
   if(next.size!==overlay.size||[...next].some(([key,n])=>overlay.get(key)!==n))setStates(prev=>[...prev,next])
   setDraftError('')
  }catch(error){setDraftError((error as Error).message)}
 }
 const list=scope.filter(e=>e.kind===tab&&(e.tag+' '+e.title).toLowerCase().includes(query.trim().toLowerCase()))
 const cells=profile&&a&&b?Array.from({length:entry.rows*entry.cols},(_,i)=>{
  const from=rawValue(a.bytes,entry,i),to=rawValue(b.bytes,entry,i),draft=cellBytes(b.bytes,entry,i,overlay)
  return {i,from,to,draft}
 }).filter(x=>!only||x.from!==x.to||x.to!==x.draft||annotations?.report.cells[x.i]?.correctionPct!=null):[]
 const rawA=a?(profile?a.bytes:a.original):undefined,rawB=b?(profile?b.bytes:b.original):undefined
 return <div className="calReview">
  <div className="calIntro"><div className="calLabel">ОФЛАЙН · ФАЙЛЫ ТОЛЬКО ДЛЯ ЧТЕНИЯ</div>
   <h2>Калибровки A/B</h2><p>Сравните оригиналы и проверьте шкалы XDF. Черновик B живёт только в этом окне и не сохраняет BIN.</p>
  </div>
  <div className="calFiles">
   {(['A','B'] as const).map(side=><div key={side} className="calFile">
    <input hidden type="file" accept=".bin,.rom,.dat,application/octet-stream" ref={inputs[side]} onChange={e=>{const file=e.currentTarget.files?.[0];if(file)void load(side,file)}}/>
    <button type="button" onClick={()=>inputs[side].current?.click()}>Открыть BIN {side}</button>
    <strong>{pending[side]?'Читаю файл…':pair[side]?.name??'Не выбран'}</strong>
    {pair[side]&&<p>{admission[pair[side]!.profile.kind]}{pair[side]!.profile.mirror?' · одинаковые банки 64 КиБ':''} · {pair[side]!.profile.reason}</p>}
    {errors[side]&&<p className="calWarn" role="alert">{errors[side]}</p>}
   </div>)}
   <div className="calFile">
    <input hidden type="file" accept=".xdf,.xml,text/xml" ref={xdfInput} onChange={e=>{const file=e.currentTarget.files?.[0];if(file)void importFile(file)}}/>
    <button type="button" onClick={()=>xdfInput.current?.click()}>Открыть XDF</button>
    <strong>{xdfPending?'Читаю XDF…':xdf?.name??'Не выбран'}</strong>
    {xdf&&<p>{xdf.result.coordinate} · {xdf.result.definitions} определений · {xdf.result.unmapped} вне каталога.</p>}
    {xdfError&&<p className="calWarn" role="alert">{xdfError}</p>}
    {xdf?.result.issues.length? <p className="calWarn">Пропущены неподдерживаемые описания ({xdf.result.issues.length}{xdf.result.issues.length===8?'+':''}).</p>:null}
   </div>
  </div>
  <div className="calActions">
   <button type="button" className="calPrimary" onClick={demo}>Тестовые образцы</button>
   <span role="status">{diff?diff.changed.length+' отличающихся байт · '+diff.ranges.length+' диапазонов':'Выберите оба BIN для сравнения'}{diff&&profile?' · нормализованный образ 32 КиБ':''}</span>
   <span className="calSpace"/>
   <span>Черновик: {overlay.size} яч.</span>
   <button type="button" disabled={states.length===1} onClick={()=>{setStates(prev=>prev.slice(0,-1));setDraftError('')}}>Отменить правку</button>
   <button type="button" disabled={states.length===1} onClick={resetDraft}>Сбросить черновик</button>
  </div>
  <CalibrationRecommendation key={reviewEpoch} admission={reviewAdmission}
   onClear={()=>setReview(null)} onOpen={bundle=>{if(reviewAdmission||!reviewEntry||reviewEpoch!==reviewRevision.current)return;setReview(bundle);setTab('map');setOnly(false);setQuery('');resetSelection(reviewEntry)}}/>
  {a&&b&&!profile&&<p className="calWarn" role="status">Профили не совпали. Сравниваются только реальные файлы по смещениям, без подмены B25 и без черновика.</p>}
  <div className="calActions calTabs" aria-label="Разделы сравнения">
   <button type="button" aria-pressed={tab==='map'} onClick={()=>display('map')}>Карты · {catalogCount('map')}</button>
   <button type="button" aria-pressed={tab==='field'} onClick={()=>display('field')}>Поля · {catalogCount('field')}</button>
   <button type="button" aria-pressed={tab==='maf'} onClick={()=>display('maf')}>ДМРВ · 256×1</button>
   <button type="button" aria-pressed={tab==='raw'} onClick={()=>display('raw')}>RAW-различия</button>
  </div>
  {tab==='raw'?<section className="calRaw" aria-label="RAW-различия">
   <p>Смежные отличающиеся байты объединены; конец диапазона не включается. «—» означает, что байта в файле нет.</p>
   {diff&&rawA&&rawB?diff.changed.length?<>
    <p>Первые {Math.min(12,diff.ranges.length)} диапазонов: {diff.ranges.slice(0,12).map(x=>hex(x.start)+'–'+hex(x.end)).join(' · ')}</p>
    <div className="calScroll">
     <table aria-label="Байты A и B"><thead><tr><th>BIN</th><th>A · HEX</th><th>B · HEX</th><th>B − A · RAW</th></tr></thead>
      <tbody>{diff.changed.slice(rawPage*batch,(rawPage+1)*batch).map(i=><tr key={i}><th scope="row">{hex(i)}</th><td>{textRaw(rawA[i])}</td><td>{textRaw(rawB[i])}</td><td>{rawA[i]===undefined||rawB[i]===undefined?'—':delta(rawB[i]-rawA[i])}</td></tr>)}</tbody>
     </table>
    </div>
    <div className="calActions">
     <button type="button" disabled={!rawPage} onClick={()=>setRawPage(rawPage-1)}>Назад по RAW</button>
     <span>{rawPage+1} / {Math.ceil(diff.changed.length/batch)}</span>
     <button type="button" disabled={(rawPage+1)*batch>=diff.changed.length} onClick={()=>setRawPage(rawPage+1)}>Дальше по RAW</button>
    </div>
   </>:<p>Байты A и B совпадают.</p>:<p>Нет пары файлов.</p>}
  </section>:<div className="calWorkspace">
   <div className="calCatalog">
    {tab!=='maf'&&<input type="search" value={query} onChange={e=>setQuery(e.currentTarget.value)} placeholder="Адрес или название…" aria-label="Поиск в каталоге"/>}
    <ul aria-label="Структурный каталог B25">
     {list.map(e=><li key={e.id}><button type="button" aria-pressed={active===e.id} onClick={()=>resetSelection(e)}>
      <b>{e.tag}</b> {e.title} <small>{e.rows}×{e.cols} · {e.width*8} бит</small>
     </button></li>)}
    </ul>
   </div>
   <div className="calDetails">
    <h3>{entry.tag} · {entry.title}</h3>
    <p>BIN {hex(entry.start)}–{hex(span(entry).end)} · {entry.rows}×{entry.cols} · {entry.width*8} бит{entry.width===2?(entry.little?' LE':' BE'):''}{entry.historical?' · историческая подпись':''}.</p>
    {profile?<>
     <p role="status" className={scale?'calGood':''}>{matched?.status??'RAW · XDF не выбран.'}{scale?' '+scale.source:''}</p>
     {entry.kind==='maf'&&<p>ADC0: 4 кода на строку; значения — коды ЭБУ, не кг/ч. Физическая кривая расходомера не подтверждена.</p>}
     {entry.axes&&<p>Ось Y: {axisDisplay(entry.axes.y)} · Ось X: {axisDisplay(entry.axes.x)}</p>}
     {annotations&&<div className="calProposalNote">
      <strong>{annotations.report.evidence.origin==='SYNTHETIC_FIXTURE'?'Синтетика · не замер':'Заявленный измеренный ШДК · независимо не подтверждён'}</strong>
      <p>Подсветка показывает предложение по топливу относительно A, не значение B и не изменение BIN. Совпали точные узлы RPM × D2 RAW; промежуточные точки не переносились.</p>
     </div>}
     <label><input type="checkbox" checked={only} onChange={e=>{setOnly(e.currentTarget.checked);setPage(0)}}/>Только различия</label>
     <div className="calScroll">
      <table aria-label="Ячейки A/B"><thead><tr><th>Ячейка · BIN</th><th>A · {scale?.unit??'RAW'}</th><th>B · {scale?.unit??'RAW'}</th><th>B − A</th><th>Черновик B</th>{annotations&&<th>Предложение от A · % топлива</th>}</tr></thead>
       <tbody>{cells.slice(page*batch,(page+1)*batch).map(x=><tr key={x.i} data-different={x.from!==x.to} data-draft={x.to!==x.draft} data-proposal={annotations?.report.cells[x.i]?.correctionPct!=null}>
        <th scope="row"><button type="button" aria-pressed={index===x.i} onClick={()=>{setIndex(x.i);setValue(String(x.draft??''));setDraftError('')}}>Ячейка {x.i+1}</button>
         <small>{hex(entry.start+x.i*entry.width)}{entry.kind==='maf'?' · ADC '+x.i*4+'…'+(x.i*4+3):''}</small></th>
        <td>{effective(x.from)}</td><td>{effective(x.to)}</td>
        <td>{x.from===null||x.to===null?'—':rowDelta(x.to-x.from)}</td><td>{x.draft===x.to?'—':effective(x.draft)}</td>
        {annotations&&<td>{(()=>{
         const c=annotations.report.cells[x.i],pct=c.correctionPct
         if(pct===null)return <span title={c.reason??''}>—</span>
         const sign=pct>0?'+':''
         return <strong>{sign}{pct.toLocaleString('ru-RU',{maximumFractionDigits:2})}%<small>{annotations.report.mapMatch.rpmKnots[c.r]} об/мин · D2 {annotations.report.mapMatch.d2Knots[c.c]} · {c.metrics.samples} зам.</small></strong>
        })()}</td>}
       </tr>)}</tbody>
      </table>
     </div>
     {!cells.length&&<p>Различий для этой записи нет.</p>}
     {cells.length>batch&&<div className="calActions">
      <button type="button" disabled={!page} onClick={()=>setPage(page-1)}>Предыдущие ячейки</button>
      <span>{page+1} / {Math.ceil(cells.length/batch)}</span>
      <button type="button" disabled={(page+1)*batch>=cells.length} onClick={()=>setPage(page+1)}>Следующие ячейки</button>
     </div>}
     {annotations?<p>Правка черновика недоступна в режиме предложений. Закройте подсветку, чтобы вернуться к отдельному ручному черновику.</p>:editable?<form className="calActions" onSubmit={e=>{e.preventDefault();edit()}}>
      <label>Ячейка {index+1} <input aria-label="RAW черновика" inputMode="numeric" value={value} onChange={e=>setValue(e.currentTarget.value)} placeholder="RAW"/></label>
      <button>Изменить черновик</button>
     </form>:<p>Только просмотр: поле каталога или конфликт геометрии и адресов.</p>}
     {draftError&&<p className="calWarn" role="alert">{draftError}</p>}
    </>:<p>Это справочник B25, а не данные загруженных файлов. Для значений нужна пара подтверждённых образов. Для других BIN откройте RAW-различия.</p>}
   </div>
  </div>}
  <p className="calFoot">99 карт и 51 поле описывают расположение данных. Это не 150 доказанных формул; ДМРВ показан отдельно.</p>
 </div>
}
