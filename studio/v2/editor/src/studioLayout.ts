import type {StudioArea} from './StudioShell'

export type LayoutMode='balanced'|'focus'
export type LayoutDensity='compact'|'comfortable'
export type PanelSide='catalog'|'meters'
export type Layout={view:LayoutMode,density:LayoutDensity,catalog:number,meters:number,panes:[boolean,boolean,boolean]}
type Zone={current:Layout,saved:Layout|null}
export type LayoutBook=Record<StudioArea,Zone>

export const layoutKey='motronic.studio.workspaces.v1'
export const widths={catalog:{min:180,max:510},meters:{min:182,max:460}} as const
const areas:StudioArea[]=['maps','engine','diagnostics','logs']
export function layoutDefault():Layout{
 return {view:'balanced',density:'compact',catalog:272,meters:254,panes:[true,true,true]}
}
const record=(v:unknown):Record<string,unknown>=>v!==null&&typeof v==='object'&&!Array.isArray(v)?v as Record<string,unknown>:{}
export function clampLayoutWidth(side:PanelSide,n:number){
 const {min,max}=widths[side]
 return Math.min(max,Math.max(min,Math.round(Number.isFinite(n)?n:layoutDefault()[side])))
}
export function scrubLayout(raw:unknown):Layout{
 const x=record(raw),fallback=layoutDefault()
 const size=(side:PanelSide)=>typeof x[side]==='number'?clampLayoutWidth(side,x[side]):fallback[side]
 const config=x.panes
 const pane=(i:number)=>Array.isArray(config)&&typeof config[i]==='boolean'?config[i]:true
 return {view:x.view==='focus'?'focus':'balanced',density:x.density==='comfortable'?'comfortable':'compact',
  catalog:size('catalog'),meters:size('meters'),panes:[pane(0),pane(1),pane(2)]}
}
export function scrubLayoutBook(raw:unknown):LayoutBook{
 const root=record(raw),known=record(root.zones)
 const out={} as LayoutBook
 for(const area of areas){
  const x=record(known[area]),saved=x.saved
  out[area]={current:scrubLayout(root.version===1?x.current:null),
   saved:root.version===1&&saved!==null&&typeof saved==='object'&&!Array.isArray(saved)?scrubLayout(saved):null}
 }
 return out
}
export function readLayoutBook(storage:Pick<Storage,'getItem'>):LayoutBook{
 try{return scrubLayoutBook(JSON.parse(storage.getItem(layoutKey)||'null'))}
 catch{return scrubLayoutBook(null)}
}
export function writeLayoutBook(storage:Pick<Storage,'setItem'>,zones:LayoutBook):boolean{
 try{storage.setItem(layoutKey,JSON.stringify({version:1,zones}));return true}
 catch{return false}
}
export function applyLayout(book:LayoutBook,area:StudioArea,patch:Partial<Layout>|'save'|'restore'|'reset'):LayoutBook{
 const zone=book[area],current=zone.current
 if(patch==='restore'&&!zone.saved)return book
 const next:Zone=patch==='save'?{current,saved:scrubLayout(current)}:
  patch==='reset'?{...zone,current:layoutDefault()}:
  patch==='restore'?{...zone,current:scrubLayout(zone.saved)}:
  {...zone,current:scrubLayout({...current,...patch})}
 return {...book,[area]:next}
}

const portableLayoutSchema='motronic.studio.workspace-layout'
export function exportLayoutBook(book:LayoutBook){
 const zones=scrubLayoutBook({version:1,zones:book})
 return JSON.stringify({schema:portableLayoutSchema,version:1,zones},null,2)+'\n'
}
export function importLayoutBook(text:string):LayoutBook{
 if(text.length>32768)throw new Error('Слишком большой файл раскладки.')
 const raw=record(JSON.parse(text))
 if(raw.schema!==portableLayoutSchema||raw.version!==1||Object.keys(record(raw.zones)).length===0)
  throw new Error('Это не файл раскладки Motronic Studio.')
 return scrubLayoutBook(raw)
}
