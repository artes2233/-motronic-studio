import React,{useEffect,useRef,useState} from 'react'
import {applyLayout,clampLayoutWidth,exportLayoutBook,importLayoutBook,readLayoutBook,scrubLayoutBook,widths,writeLayoutBook} from './studioLayout'
import {download} from './project'
import type {Layout,PanelSide} from './studioLayout'
import type {StudioArea} from './StudioShell'

const name:Record<StudioArea,string>={maps:'Редактор',engine:'Стенд',diagnostics:'Диагностика',logs:'Логи'}
export function useWorkspaceLayouts(){
 const [book,setBook]=useState(()=>{try{return readLayoutBook(window.localStorage)}catch{return scrubLayoutBook(null)}})
 const [storageOk,persist]=useState(true)
 useEffect(()=>{try{persist(writeLayoutBook(window.localStorage,book))}catch{persist(false)}},[book])
 return {book,storageOk,importBook:(text:string)=>setBook(importLayoutBook(text)),
  change:(area:StudioArea,command:Partial<Layout>|'save'|'restore'|'reset')=>setBook(old=>applyLayout(old,area,command))}
}
type Controls=ReturnType<typeof useWorkspaceLayouts>
export function LayoutMenu({area,layouts}:{area:StudioArea,layouts:Controls}){
 const zone=layouts.book[area], [receipt,setReceipt]=useState(''),file=useRef<HTMLInputElement>(null)
 async function open(file:File){
  try{if(file.size>32768)throw new Error('Слишком большой файл раскладки.');layouts.importBook(await file.text());setReceipt('Раскладки из файла применены.')}
  catch(e){setReceipt(e instanceof SyntaxError?'Не удалось прочитать JSON раскладки.':(e as Error).message)}
 }
 const change=(x:Partial<Layout>|'save'|'restore'|'reset')=>{
  layouts.change(area,x)
  setReceipt(x==='save'?'Мой вид сохранён.':x==='restore'?'Мой вид восстановлен.':x==='reset'?'Применена стандартная раскладка.':'')
 }
 return <details className="studioExtra studioLayoutMenu" data-studio-chrome="layout" data-layout-menu={area}
  onKeyDown={e=>{if(e.key==='Escape'&&e.currentTarget.open){e.preventDefault();e.stopPropagation();e.currentTarget.open=false;e.currentTarget.querySelector('summary')?.focus()}}}>
  <summary aria-label={'Раскладка: '+name[area]}>Раскладка <span aria-hidden="true">▾</span></summary>
  <div>
   <strong>{name[area]} · раскладка</strong>
   <label>Вид<select aria-label="Вид пространства" value={zone.current.view} onChange={e=>change({view:e.target.value==='focus'?'focus':'balanced'})}>
    <option value="balanced">Обзор</option><option value="focus">Фокус</option>
   </select></label>
   <label>Плотность<select aria-label="Плотность пространства" value={zone.current.density} onChange={e=>change({density:e.target.value==='comfortable'?'comfortable':'compact'})}>
    <option value="compact">Компактная</option><option value="comfortable">Свободная</option>
   </select></label>
   {area==='maps'&&<small>{zone.current.view==='focus'?'Фокус скрывает боковые панели, не меняя сохранённые ширины.':'Потяните разделитель боковой панели или измените ширину стрелками.'}</small>}
   <button type="button" onClick={()=>change('save')}>Сохранить мой вид</button>
   <button type="button" disabled={!zone.saved} onClick={()=>change('restore')}>Восстановить мой вид</button>
   <button type="button" onClick={()=>change('reset')}>Стандартная раскладка</button>
   <input ref={file} hidden type="file" accept="application/json,.json" aria-label="Файл раскладки" onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f)void open(f)}}/>
   <button type="button" onClick={()=>download('Motronic_Studio_Layout.json',exportLayoutBook(layouts.book))}>Экспорт раскладки</button>
   <button type="button" onClick={()=>file.current?.click()}>Импорт раскладки</button>
   {!layouts.storageOk?<small role="status">Хранилище браузера недоступно, изменения только до закрытия.</small>:receipt&&<small role="status">{receipt}</small>}
  </div>
 </details>
}

type DividerProps={side:PanelSide,width:number,visible:boolean,change:(value:number)=>void}
export function PanelDivider({side,width,visible,change}:DividerProps){
 const dragging=useRef<{pointer:number,x:number,w:number}|null>(null)
 const move=(n:number)=>change(clampLayoutWidth(side,n))
 const scale=side==='catalog'?1:-1
 const label=side==='catalog'?'Ширина каталога карт':'Ширина приборов VM'
 function visibleWidth(e:HTMLElement){return (side==='catalog'?e.previousElementSibling:e.nextElementSibling)?.getBoundingClientRect().width||width}
 return <div role="separator" aria-label={label} aria-orientation="vertical" aria-valuemin={widths[side].min} aria-valuemax={widths[side].max}
  aria-valuenow={width} aria-valuetext={width+' пикселей'} title={label+' · перетащите или используйте стрелки, Shift — крупнее'}
  className={'workspaceDivider workspaceDivider-'+side} data-studio-chrome="divider" hidden={!visible} tabIndex={visible?0:-1}
  onPointerDown={e=>{if(e.button!==0||!visible)return;e.preventDefault();e.currentTarget.focus({preventScroll:true});
    dragging.current={pointer:e.pointerId,x:e.clientX,w:visibleWidth(e.currentTarget)};e.currentTarget.setPointerCapture(e.pointerId)}}
  onPointerMove={e=>{const d=dragging.current;if(d&&d.pointer===e.pointerId)move(d.w+scale*(e.clientX-d.x))}}
  onLostPointerCapture={()=>{dragging.current=null}}
  onPointerCancel={()=>{dragging.current=null}}
  onKeyDown={e=>{
   const step=e.shiftKey?32:8
   const before=visibleWidth(e.currentTarget)
   const next=e.key==='ArrowRight'?before+scale*step:e.key==='ArrowLeft'?before-scale*step:
    e.key==='Home'?widths[side].min:e.key==='End'?widths[side].max:null
   if(next===null)return
   e.preventDefault();e.stopPropagation();move(next)
  }}/>
}
