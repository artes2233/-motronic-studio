'use strict'
// Views of the window: where its parts stand, how big and how dense they are. Colours and letters are the looks, chosen apart (looks.js).
// Every view shows the same desks, panels, menus and buttons. A view only moves and resizes them with CSS (views.css),
// so the open file, its edits, the undo history and the link to the ECU stay exactly as they were.
const VIEWS={
  classic:['Как сейчас','Окно, к которому вы привыкли: столы сверху, приборы внизу'],
  dense:['Плотный','Приборы сверху, строки ниже, числа ровными столбцами. Больше карты на экране'],
  guide:['Понятный','Разделы слева с подсказкой, что в каждом. Крупнее шрифт и кнопки'],
  big:['Крупный','Большие кнопки, вкладки и ячейки для планшета или ноутбука в машине'],
  path:['По шагам','Новый вид: путь от прошивки до файла для чипа по шагам, карты слева, как в TunerPro']}
let winView=VIEWS[store.get('view','classic')]?store.get('view','classic'):'classic'
function viewSet(v){
  if(!VIEWS[v])return;winView=v;store.set('view',v);const h=document.documentElement
  if(v==='classic')delete h.dataset.view;else h.dataset.view=v
  // the panels measure themselves: the 3D shape and the rows of a table follow the new size
  pathShow()
  if(typeof dock?.render==='function'){if(v==='path'&&!PATH.some(x=>x.desk===dock.desk()))dock.use('maps');dock.render();dispatchEvent(new Event('resize'))}}
/** The buttons of the menu «Вид». */
function viewChoices(){
  const b=id=>{const x=el('button',{textContent:VIEWS[id][0],title:VIEWS[id][1],onclick:()=>{viewSet(id);if(typeof viewLabel==='function')viewLabel()}});x.dataset.viewKind=id;x.setAttribute('aria-pressed',winView===id);return x}
  return[el('h3',{textContent:'Вид окна'}),el('div',{className:'viewKinds'},...Object.keys(VIEWS).map(b)),el('p',{className:'muted viewNote',textContent:VIEWS[winView][1]+'. Файл, правки и связь с блоком при смене вида не теряются.'})]}
/** For Ctrl+K. */
const viewCommands=()=>Object.entries(VIEWS).map(([id,v])=>({t:'Вид окна: '+v[0],g:'Вид',f:()=>viewSet(id)}))

// ---- «По шагам». The usual way of work as a row of steps on top; every step opens the desk made for it, the last one saves the file for the chip.
// The row of desks gives way to the steps: every desk, own ones too, is in «Все столы» at the end of the row, and Ctrl+K finds everything.
const PATH=[
  {desk:'start',t:'Прошивка',hint:()=>state.file?(state.file.name||'файл открыт'):'откройте файл или подключитесь'},
  {desk:'maps',t:'Карты',hint:()=>typeof map!=='undefined'&&map?map.title:'выберите карту слева'},
  {desk:'record',t:'Запись',hint:()=>state.recording?'идёт запись':state.source&&state.source!=='none'?'можно писать':'стенд или машина'},
  {desk:'study',t:'Разбор',hint:()=>'что показала запись'},
  {desk:'mix',t:'Смесь',hint:()=>'автонастройка'},
  {save:true,t:'Файл для чипа',hint:()=>{const n=($('fileEdits')?.textContent||'').trim();return n?'правок: '+n.replace(/\D+/g,' ').trim():'правок пока нет'}}]
const pathBar=el('nav',{id:'pathBar',hidden:true});pathBar.setAttribute('aria-label','Шаги работы')
document.querySelector('header').after(pathBar)
let pathKey=''
function pathDraw(){
  if(winView!=='path')return;if($('pathMore')?.open)return;const cur=typeof dock?.desk==='function'?dock.desk():'',k=PATH.map(x=>x.hint()).join('|')+cur+dock.desks().length;if(k===pathKey)return;pathKey=k
  // every desk, the own ones too, stays one click away in «Все столы»
  const more=el('details',{id:'pathMore',className:'pop'},el('summary',{textContent:'Все столы'}),el('div',{},...dock.desks().map(d=>{const b=el('button',{textContent:d.name,onclick:()=>{more.open=false;dock.use(d.id);pathKey='';pathDraw()}});b.dataset.desk=d.id;if(d.id===cur)b.setAttribute('aria-current','page');return b})))
  pathBar.replaceChildren(...PATH.map((x,i)=>{const b=el('button',{className:'pstep',onclick:()=>{if(x.save)$('save').click();else{dock.use(x.desk);pathKey='';pathDraw();pathBar.querySelector(`[data-step=${x.desk}]`)?.focus()}}},el('b',{textContent:i+1}),el('span',{},el('strong',{textContent:x.t}),el('small',{textContent:x.hint()})))
    if(x.desk){b.dataset.step=x.desk;if(x.desk===cur)b.setAttribute('aria-current','step')}else b.dataset.step='save';return b}),more)}
function pathShow(){pathBar.hidden=winView!=='path';pathKey='';pathDraw()}
setInterval(pathDraw,700)
viewSet(winView)
