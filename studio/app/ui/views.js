'use strict'
// Views of the window: where its parts stand, how big and how dense they are. Colours and letters are the looks, chosen apart (looks.js).
// Every view shows the same desks, panels, menus and buttons. A view only moves and resizes them with CSS (views.css),
// so the open file, its edits, the undo history and the link to the ECU stay exactly as they were.
const VIEWS={
  classic:['Как сейчас','Окно, к которому вы привыкли: столы сверху, приборы внизу'],
  dense:['Плотный','Приборы сверху, строки ниже, числа ровными столбцами. Больше карты на экране'],
  guide:['Понятный','Разделы слева с подсказкой, что в каждом. Крупнее шрифт и кнопки'],
  big:['Крупный','Большие кнопки, вкладки и ячейки для планшета или ноутбука в машине'],
  path:['По шагам','Новый вид: путь от прошивки до файла для чипа по шагам, карты слева, как в TunerPro'],
  ws:['Светлая мастерская','Новый дизайн: дела по порядку работы слева, открытый блок всегда на виду. Дела и панели в них можно убирать, добавлять и переставлять']}
let winView=VIEWS[store.get('view','classic')]?store.get('view','classic'):'classic'
function viewSet(v){
  if(!VIEWS[v])return;const was=winView,on=typeof dock?.render==='function',into=v==='ws'&&was!=='ws',out=was==='ws'&&v!=='ws'
  // «Светлая мастерская» keeps its own desk and its own look; the other views get theirs back
  if(on&&into)store.set('deskClassic',dock.desk());if(on&&out)store.set('deskWs',dock.desk())
  if(typeof theme==='function'&&typeof look==='string'){if(into){store.set('lookClassic',look);theme(store.get('lookWs','ivory'))}else if(out){store.set('lookWs',look);theme(store.get('lookClassic','dark'))}}
  winView=v;store.set('view',v);const h=document.documentElement
  if(v==='classic')delete h.dataset.view;else h.dataset.view=v
  // the panels measure themselves: the 3D shape and the rows of a table follow the new size
  pathShow();wsShow()
  if(on){if(into)dock.use(store.get('deskWs','ws_maps'));if(out)dock.use(store.get('deskClassic','maps'));if(v==='path'&&!PATH.some(x=>x.desk===dock.desk()))dock.use('maps');dock.render();dispatchEvent(new Event('resize'))}}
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

// ---- «Светлая мастерская». The jobs of the work stand in a rail on the left, one desk for each (dock.js, ws_…), the open block above them.
// The jobs can be hidden and put in another order, the panels of every job moved, closed and added as on any desk; everything goes back with one button.
const WS=[
  {desk:'ws_block',t:'Блок и подключение',s:'файл, стенд или машина'},
  {desk:'ws_maps',t:'Карты',s:'правка, сравнение, 3D'},
  {desk:'ws_rec',t:'Запись и разбор',s:'журнал, пуск, расчёт ЭБУ'},
  {desk:'ws_tune',t:'Настройка',s:'по смеси и вживую',lack:b=>!b.tune?'для этого блока нет':b.family==='ms40'?'только топливо, без живой':''},
  {desk:'ws_diag',t:'Диагностика',s:'ошибки, узлы, CO',lack:b=>b.diag?'':'для этого блока нет'},
  {desk:'ws_file',t:'Файл для чипа',s:'сумма, история, сохранить'}]
const wsJobs=()=>{let j;try{j=JSON.parse(store.get('wsJobs','null'))}catch{}const ids=WS.map(x=>x.desk),order=(Array.isArray(j?.order)?j.order.filter(d=>ids.includes(d)):[]);for(const d of ids)if(!order.includes(d))order.push(d);return{order,off:Array.isArray(j?.off)?j.off.filter(d=>ids.includes(d)&&d!=='ws_maps'):[]}}
const wsKeep=j=>{store.set('wsJobs',JSON.stringify(j));wsKey='';wsDraw();if(typeof dock?.render==='function')dock.render()}
/** For dock.js: which desks the view shows, in what order, and where it starts. */
function deskList(l){
  if(winView!=='ws')return l.filter(d=>!d.id.startsWith('ws_'))
  const j=wsJobs(),pre=l.filter(d=>d.id.startsWith('ws_')&&!j.off.includes(d.id)).sort((a,b)=>j.order.indexOf(a.id)-j.order.indexOf(b.id));return[...pre,...l.filter(d=>d.own)]}
const deskStart=()=>winView==='ws'?'ws_block':'start',deskMain=()=>winView==='ws'?'ws_maps':'maps'
/** What the program can do for the open block. The same rules as on the server (Block, LiveTrim, Workshop, TuneSet); 1 yes, 2 in part, 0 no. */
function wsCan(){
  const b=state.file?.block;if(!b)return[];const f=b.family,id=b.id,m31=f==='m31',ms=f==='ms40'
  if(f==='ms41')return[['Правка карт, сумма, сравнение',1],['Файлы по 24 КБ',1,'только настройки, без программы блока; нужен один полный файл той же программы'],['Виртуальный стенд',1,'мотор M52 на 2,0, 2,5 или 2,8 л, по файлу'],['Какие карты в работе',1,'показывает сам процессор стенда'],['VANOS',1],['Детонация',1,'откат угла по цилиндрам, на стенде'],['Автонастройка по стенду и записи',1,'карты, кривая ДМРВ, форсунки одним числом во всех ячейках'],['Диагностика: ошибки, узлы',1,'по DS2, только стенд'],['Отключение EWS в файле',1,'один байт, раздел «Файл»'],['Живая подстройка на стенде',2,'ползунков нет, правка ячейки действует сразу'],['Full Online на стенде',1,'топливо, угол, ДМРВ и другие главные карты в памяти ЭБУ, правка на ходу по DS2, 187500 бод; в машину программа не пишет'],['Расчёт ЭБУ по шагам',1,'только стенд'],['Связь с машиной',0,'ещё не сделана']]
  if(f==='file')return[['Правка карт, сумма, сравнение',1],...block.windows?[['Файлы по 32 КБ',1,'только настройки: открываются сами, полный файл не нужен']]:[],...block.part?[[`Файлы по ${block.part.at.reduce((s,p)=>s+p[1],0)/1024} КБ`,1,'только настройки, без программы блока; нужен один полный файл той же программы']]:[],...old17()?[['Виртуальный стенд',1,`мотор ${b.engine}, программа из вашего файла`],['Какие карты в работе',1,'показывает сам процессор стенда'],['Прокатка: момент и мощность',1]]:[['Виртуальный стенд',0,'ещё не сделан: другой процессор']],['Автонастройка',0,old17()?'ещё не сделана':'нужен стенд'],old17()?['Диагностика: ошибки, узлы',1,'по KW71, только стенд']:['Диагностика: ошибки, узлы',0,'ещё не сделана'],['Связь с машиной',0,'ещё не сделана, файл пишите своим программатором'],['Full Online',0,'для этого блока его нет']]
  return[['Правка карт, сумма, сравнение',1],['Виртуальный стенд',b.bench?1:0],['Автонастройка по записи',b.tune?ms?2:1:0,ms?'только таблицы топлива':''],
    ['Автонастройка с машины',ms?2:1,m31?'по K-line':ms?'по заводской линии, только таблицы топлива':f==='404'&&id!=='404'?'через Full Online':'через Full Online и быстрый режим'],
    ['Живая подстройка на стенде',id==='413_0800'?2:b.bench?1:0,ms?'угол и топливо цилиндров, общий угол и топливо, воздух ХХ; карты не меняет, вписывается в поправки файла':id==='413_0800'?'только файл без Full Online':''],['Расчёт ЭБУ по шагам',1,ms?'только стенд: воздух для расчёта даёт сам стенд, второй процессор не моделируется':''],
    ['Диагностика: ошибки, узлы, CO',b.diag?1:0],['Разбор пуска, прогрева, ХХ',1,ms?'одна карта прогрева на ХХ и езду':''],['Разбор форсунок',1,''],['Детонация',m31?0:1,m31?'у 405, 403 и 400 нет датчика детонации':''],
    ['VANOS',id.startsWith('413')||id==='ms40_1'?1:0,id.startsWith('413')||id==='ms40_1'?'':'у этого мотора нет'],['Другой ДМРВ',1,ms?'поправка расхода, вставка в программу ЭБУ':'мастер и кривая в прошивке'],['Full Online на стенде',m31||ms||b.benchBauds?.length?1:0,m31?'':!ms&&b.benchBauds?.length?'Full Online владельца: таблицы переезжают в окно ОЗУ и правятся на ходу, около 15 сразу; в машину программа не пишет':ms?'Full Online владельца, 10400, 31250 и 37500: карты в ОЗУ правятся на ходу; в машину программа не пишет':'для этой программы его нет']]}
const FAMILY={m31:'Bosch Motronic 3.1','413':'Bosch M3.3.1','404':'Bosch M3.3 V8',ms40:'Siemens MS40',ms41:'Siemens MS41'}
const wsRail=el('nav',{id:'wsRail',hidden:true});wsRail.setAttribute('aria-label','Дела');document.body.prepend(wsRail)
let wsKey='',wsEdit=false
function wsDraw(){
  if(winView!=='ws'||typeof dock?.desk!=='function')return
  const b=state.file?.block,cur=dock.desk(),j=wsJobs(),can=wsCan(),src={file:'Только файл',bench:'Стенд',car:'Машина',virtual:'Стенд работает'}[state.source]||'Не подключено'
  // drawn again only when something in it changes: a rail drawn anew under the pointer would lose clicks
  const k=JSON.stringify([b?.id,cur,j,wsEdit,src,dock.desks().map(d=>d.id+d.name),$('wsCan')?.open]);if(k===wsKey)return;wsKey=k
  const card=b?el('section',{className:'wsBlock'},el('small',{textContent:'Открытый блок'}),el('b',{textContent:b.title}),el('span',{className:'muted',textContent:[FAMILY[b.family]||block.proto.name||'',b.engine,block.size?block.size/1024+' КБ':''].filter(Boolean).join(' · ')}),
      el('div',{className:'wsChips'},el('span',{className:'wsOn',textContent:src}),el('span',{textContent:can.filter(c=>c[1]).length+' из '+can.length+' работ'})),
      el('details',{id:'wsCan'},el('summary',{textContent:'Что доступно этому блоку'}),el('ul',{},...can.map(([t,x,n])=>el('li',{className:x?'':'off'},el('i',{textContent:x===1?'✓':x===2?'◐':'—'}),el('span',{},t,n?el('small',{textContent:n}):'')))))):
    el('section',{className:'wsBlock wsNone'},el('small',{textContent:'Блок'}),el('b',{textContent:'Пока не выбран'}),el('span',{className:'muted',textContent:'Откройте файл или подключитесь: блок определится сам'}))
  if(b&&$('wsCan')?.open)card.querySelector('details').open=true
  const job=(x,n)=>{const lack=b&&x.lack?x.lack(b):'',btn=el('button',{className:'wsJob',onclick:()=>{dock.use(x.desk);wsKey='';wsDraw()}},el('em',{textContent:n}),el('span',{},el('strong',{textContent:x.t}),el('small',{className:lack?'warnText':'',textContent:lack||x.s})));btn.dataset.job=x.desk;if(x.desk===cur)btn.setAttribute('aria-current','page');return btn}
  const shown=dock.desks(),own=shown.filter(d=>d.own)
  const list=wsEdit?el('ol',{className:'wsJobs wsEditing'},...j.order.map((d,i)=>{const x=WS.find(w=>w.desk===d),c=el('input',{type:'checkbox',checked:!j.off.includes(d),disabled:d==='ws_maps'});c.setAttribute('aria-label','Показывать «'+x.t+'»')
      c.onchange=()=>{const n=wsJobs();n.off=c.checked?n.off.filter(o=>o!==d):[...n.off,d];wsKeep(n)}
      const mv=(dir,t)=>{const m=el('button',{textContent:dir<0?'↑':'↓',title:t,disabled:dir<0?i===0:i===j.order.length-1,onclick:()=>{const n=wsJobs(),a=n.order.indexOf(d),z=a+dir;[n.order[a],n.order[z]]=[n.order[z],n.order[a]];wsKeep(n);wsRail.querySelector(`[data-move="${d}${dir}"]`)?.focus()}});m.dataset.move=d+dir;m.setAttribute('aria-label',t+': '+x.t);return m}
      return el('li',{},el('label',{className:'check'},c,x.t),mv(-1,'Выше'),mv(1,'Ниже'))})):
    el('ol',{className:'wsJobs'},...shown.filter(d=>!d.own).map((d,i)=>el('li',{},job(WS.find(w=>w.desk===d.id),i+1))))
  const mine=own.length&&!wsEdit?el('div',{className:'wsOwn'},el('small',{textContent:'Мои столы'}),...own.map(d=>{const x=el('button',{className:'wsJob',textContent:d.name,onclick:()=>{dock.use(d.id);wsKey='';wsDraw()}});x.dataset.job=d.id;if(d.id===cur)x.setAttribute('aria-current','page');return x})):''
  const edit=el('div',{className:'wsTools'},el('button',{id:'wsEditGo',textContent:wsEdit?'Готово':'Настроить дела',onclick:()=>{wsEdit=!wsEdit;wsKey='';wsDraw();$('wsEditGo')?.focus()}}),
    ...wsEdit?[el('p',{className:'muted',textContent:'Галочка прячет дело, стрелки меняют порядок. Панели внутри дела тащите за вкладку, × убирает, «Панели» сверху добавляет.'}),
      el('button',{id:'wsJobsBack',textContent:'Вернуть дела как были',onclick:()=>{store.set('wsJobs','null');wsKeep(wsJobs())}}),
      el('button',{id:'wsDeskBack',textContent:'Вернуть панели этого дела',onclick:()=>{dock.reset(dock.desk());toast('Панели стоят как сначала.')}})]:[])
  wsRail.replaceChildren(el('div',{className:'wsBrand'},el('i',{ariaHidden:'true'}),'Motronic Studio'),card,list,mine,el('div',{className:'wsGap'}),edit,el('p',{className:'muted wsHint',textContent:'Ctrl+K: найти карту или действие'}))}
function wsShow(){wsRail.hidden=winView!=='ws';wsKey='';wsDraw()}
setInterval(wsDraw,700)
viewSet(winView)
