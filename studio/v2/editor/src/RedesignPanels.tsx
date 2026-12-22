import React,{useEffect,useRef,useState} from 'react'
import {maps,sha,hex,type Table} from './project'
import {calcSum16} from '../shared/math'
import {summarize,type ChangedCell} from './editGuards'
import {useAutoTuneStore,dismissReport} from './autotuneStore'
import type {LinkView} from './KlineConnect'

function useModal(open:boolean){
 const ref=useRef<HTMLDialogElement>(null)
 useEffect(()=>{const d=ref.current;if(!d)return;if(open&&!d.open)d.showModal();if(!open&&d.open)d.close()},[open])
 return ref
}

/** «Записать в ПЗУ»: M3.1 keeps calibration in EPROM. Studio prepares the image file;
 * it never programs the ECU over K-line. Confirmation lists every changed cell. */
export function WriteRomDialog({open,close,changed,download}:{open:boolean;close:()=>void;changed:ChangedCell[];download:()=>void}){
 const ref=useModal(open),[ok,setOk]=useState(false)
 useEffect(()=>{if(open)setOk(false)},[open])
 const groups=summarize(changed)
 return <dialog ref={ref} className="rdModal" aria-label="Записать в ПЗУ" onCancel={e=>{e.preventDefault();close()}}>
  <h2>Записать в ПЗУ</h2>
  <p>Будет сформирован образ 32 КБ с пересчитанной контрольной суммой для прошивки ПЗУ (программатор или эмулятор). Studio не прошивает ЭБУ по K-line.</p>
  {changed.length?<>
   <p><b>{changed.length}</b> изменённых ячеек в <b>{groups.length}</b> картах относительно стока:</p>
   <div className="rdCellList" role="table" aria-label="Изменённые ячейки">
    <div role="row" className="h"><span role="columnheader">Карта</span><span role="columnheader">Ячейка</span><span role="columnheader">Было</span><span role="columnheader">Стало</span></div>
    {changed.slice(0,400).map(c=><div role="row" key={c.address}><span role="cell">{c.tag}</span><span role="cell">стр. {c.r+1} · ст. {c.c+1}</span><span role="cell" className="num">{c.from}</span><span role="cell" className="num">{c.to}</span></div>)}
    {changed.length>400&&<div role="row"><span role="cell">… ещё {changed.length-400}</span></div>}
   </div>
   <label className="rdCheck"><input type="checkbox" checked={ok} onChange={e=>setOk(e.target.checked)}/> Проверил список. Понимаю, что прошивка ПЗУ на автомобиле — отдельный шаг.</label>
  </>:<p className="muted">Изменений относительно стока нет.</p>}
  <div className="rdModalFoot"><button className="rdBtn ghost" onClick={close}>Отмена</button><button className="rdBtn pri" disabled={!ok||!changed.length} onClick={()=>{download();close()}}>Скачать образ для ПЗУ</button></div>
 </dialog>
}

/** Axis view: each breakpoint in RAW and in units, plus the bytes stored in ROM.
 * Breakpoints are stored as increments (decoded by the catalogue), so editing them
 * is not offered until re-encoding is verified against the firmware. */
export function AxisEditor({open,close,map,axisLabels}:{open:boolean;close:()=>void;map:Table;axisLabels:{x:string[];y:string[];xName:string;yName:string}}){
 const ref=useModal(open)
 const axes=[['x',map.xAxis,axisLabels.x,axisLabels.xName],['y',map.yAxis,axisLabels.y,axisLabels.yName]] as const
 return <dialog ref={ref} className="rdModal rdAxis" aria-label="Оси карты" onCancel={e=>{e.preventDefault();close()}}>
  <h2>Оси карты · {map.title}</h2>
  <p>Точки разбиения осей. В ПЗУ они хранятся приращениями; правка осей будет доступна после проверки кодирования на прошивке. Онлайн-правка в ОЗУ меняет только тела карт.</p>
  {axes.map(([key,axis,labels,name])=>axis.count>1&&<section key={key}><h3>{key==='x'?'По горизонтали':'По вертикали'} · {name}</h3>
   <div style={{overflowX:'auto'}}><table className="rdAxisTable"><thead><tr><th>Точка</th>{labels.map((_,i)=><th key={i}>{i+1}</th>)}</tr></thead><tbody>
    <tr><th>Единицы</th>{labels.map((l,i)=><td key={i} className="num">{l}</td>)}</tr>
    <tr><th>RAW</th>{axis.raw.map((r,i)=><td key={i} className="num">{r}</td>)}</tr>
    {axis.deltas&&<tr><th>Байты ПЗУ</th>{axis.deltas.map((r,i)=><td key={i} className="num">{r}</td>)}</tr>}
   </tbody></table></div></section>)}
  {map.cols===1&&<p>Карта одномерная: в разделе «Карты» выберите «2D», чтобы видеть её кривой.</p>}
  <div className="rdModalFoot"><button className="rdBtn" onClick={close}>Закрыть</button></div>
 </dialog>
}

/** Engineering ECU screen: firmware identity, checksum, Zero Cal patch, adaptations. */
export function EcuScreen({bytes,link}:{bytes:Uint8Array;link:LinkView|null}){
 const stored=bytes[0x799c]*256+bytes[0x799d],computed=calcSum16(bytes,0x6a00,0x799b)
 const active=link?.state==='ONLINE'||link?.state==='READ_ONLY'
 const rows:[string,string,string][]=[
  ['Прошивка','7951 · Bosch 0 261 200 405 · M50B25','профиль проекта'],
  ['SHA-256 стока',sha.slice(0,16)+'…','закреплена в проекте'],
  ['Контрольная сумма CAL',hex(stored)+(stored===computed?' · верна':' · будет пересчитана: '+hex(computed)),stored===computed?'совпадает':'пересчёт при «Записать в ПЗУ»'],
  ['Патч Zero Cal (карты в ОЗУ)',active?(link!.patch_read_verified?'найден: полный ПЗУ совпал с Zero Cal':link!.model_profile?'модель протокола':'не подтверждён'):'нет подключения','проверяется при подключении'],
  ['ОЗУ ≠ ПЗУ',active&&link!.differs!=null?link!.differs+' байт':'—','только тела 99 карт'],
  ['Адаптации','не читаются','команды C3–C5 заблокированы в ядре; чтение — отдельный шаг']
 ]
 return <section className="rdEcu" aria-label="Экран ЭБУ"><h2>ЭБУ</h2>
  <div className="rdKv">{rows.map(([k,v,n])=><div key={k}><span>{k}</span><b>{v}</b><small>{n}</small></div>)}</div></section>
}

/** MegaLogViewer-style AutoTune panel beside the Datalogger. Proposals only. */
export function LogAutoTune({goAutoTune}:{goAutoTune:()=>void}){
 const {report,dismissed}=useAutoTuneStore()
 const shown=report&&dismissed!==report.runId+':'+report.at?report:null
 const cells=new Map(shown?.cells.map(c=>[c.cell,c])??[])
 const proposals=shown?.cells.filter(c=>c.correctionPct!=null)??[]
 const max=proposals.reduce((a,c)=>Math.max(a,Math.abs(c.correctionPct!)),0)
 return <aside className="rdAt" aria-label="AutoTune по ШДК">
  <div className="sh"><span>AutoTune по ШДК</span><small>{shown?shown.source==='VIRTUAL_BENCH'?'модель':'ШДК AEM':'нет данных'}</small></div>
  {shown?<>
   <p className="atnote">Предложения по {shown.accepted} замерам. Исключено {shown.excluded}: прогрев, переходные режимы, отсечка, неизвестное состояние.</p>
   <table className="atg" aria-label="Предложения AutoTune"><thead><tr><th>нагр.\об</th>{shown.rpm.map(r=><th key={r}>{r}</th>)}</tr></thead>
    <tbody>{shown.load.map((l,ri)=><tr key={l}><th>{l}</th>{shown.rpm.map((_,ci)=>{const c=cells.get(ri+':'+ci),v=c?.correctionPct
     return <td key={ci} className={v==null?'e':v>0?'add':'cut'} title={c?(c.reason??c.status)+' · замеров '+c.samples:''}>{v==null?'·':(v>0?'+':'')+v.toFixed(1)}</td>})}</tr>)}</tbody></table>
   <div className="legend"><span><i className="add"/>добавить</span><span><i className="cut"/>убрать</span><span><i className="e"/>мало данных</span></div>
   <div className="rdKv"><div><span>Ячеек с предложением</span><b>{proposals.length} из {shown.cells.length}</b></div><div><span>Максимальная правка</span><b>{max?'±'+max.toFixed(1)+' %':'—'}</b></div></div>
  </>:<p className="atnote">Нет предложений. Нужен ШДК и телеметрия с подтверждёнными состояниями двигателя, либо виртуальный стенд в разделе AutoTune. Неизвестные состояния предложений не дают.</p>}
  <div className="atfoot">
   <button className="rdBtn pri" disabled title="Цель AutoTune — отдельная карта λ; соответствие ячейкам карты ЭБУ ещё не доказано. Применяйте вручную в «Картах».">Применить в ОЗУ</button>
   <button className="rdBtn" onClick={goAutoTune}>В AutoTune</button>
   <button className="rdBtn ghost" disabled={!shown} onClick={dismissReport}>Отклонить</button></div>
 </aside>
}

export type ExpertTool={name:string;note:string;run:()=>void}
export function ExpertPage({tools,bytes,link,children}:{tools:ExpertTool[];bytes:Uint8Array;link:LinkView|null;children?:React.ReactNode}){
 return <section className="rdExpert" aria-label="ECU Explorer">
  <div className="rdExpertHead"><h1>ECU Explorer</h1><p>Инженерные инструменты: адреса, сырые байты, исследование карт и протоколов. Всё, что было в прежнем интерфейсе, доступно здесь.</p></div>
  <div className="rdExpertGrid"><EcuScreen bytes={bytes} link={link}/>
   <section className="rdTools" aria-label="Инструменты"><h2>Инструменты</h2><div>{tools.map(t=><button key={t.name} className="rdTool" aria-label={t.name} title={t.note} onClick={t.run}><b>{t.name}</b><small>{t.note}</small></button>)}</div>{children}</section></div>
 </section>
}
