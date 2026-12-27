'use strict'
// Views of the window: where its parts stand, how big and how dense they are. Colours and letters are the looks, chosen apart (looks.js).
// Every view shows the same desks, panels, menus and buttons. A view only moves and resizes them with CSS (views.css),
// so the open file, its edits, the undo history and the link to the ECU stay exactly as they were.
const VIEWS={
  classic:['Как сейчас','Окно, к которому вы привыкли: столы сверху, приборы внизу'],
  dense:['Плотный','Приборы сверху, строки ниже, числа ровными столбцами. Больше карты на экране'],
  guide:['Понятный','Разделы слева с подсказкой, что в каждом. Крупнее шрифт и кнопки'],
  big:['Крупный','Большие кнопки, вкладки и ячейки для планшета или ноутбука в машине']}
let winView=VIEWS[store.get('view','classic')]?store.get('view','classic'):'classic'
function viewSet(v){
  if(!VIEWS[v])return;winView=v;store.set('view',v);const h=document.documentElement
  if(v==='classic')delete h.dataset.view;else h.dataset.view=v
  // the panels measure themselves: the 3D shape and the rows of a table follow the new size
  if(typeof dock?.render==='function'){dock.render();dispatchEvent(new Event('resize'))}}
/** The buttons of the menu «Вид». */
function viewChoices(){
  const b=id=>{const x=el('button',{textContent:VIEWS[id][0],title:VIEWS[id][1],onclick:()=>{viewSet(id);if(typeof viewLabel==='function')viewLabel()}});x.dataset.viewKind=id;x.setAttribute('aria-pressed',winView===id);return x}
  return[el('h3',{textContent:'Вид окна'}),el('div',{className:'viewKinds'},...Object.keys(VIEWS).map(b)),el('p',{className:'muted viewNote',textContent:VIEWS[winView][1]+'. Файл, правки и связь с блоком при смене вида не теряются.'})]}
/** For Ctrl+K. */
const viewCommands=()=>Object.entries(VIEWS).map(([id,v])=>({t:'Вид окна: '+v[0],g:'Вид',f:()=>viewSet(id)}))
viewSet(winView)
