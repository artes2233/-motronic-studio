'use strict'
// The window is a desk. Every tool of the program is a panel: a table, a chart, the engine, the faults. Panels stand side by side, one over another or as tabs in one place;
// they are dragged by their tab, the borders between them are dragged too. A desk keeps its arrangement by itself, several desks stand ready for the usual work, the user adds his own.
// A desk is a tree. A leaf {p:[panels],a:which is in front,w}, a branch {d:'row'|'col',k:[children],w}. w up to 20 is a share of the free place, from 40 on a size in pixels.
const seenNow=new Set,seen=id=>seenNow.has(id)
const dock=(()=>{
const T=(w,...p)=>({w,p,a:0}),R=(w,...k)=>({d:'row',w,k}),C=(w,...k)=>({d:'col',w,k})
const PAGE=id=>$(id),MODS=Object.fromEntries([...document.querySelectorAll('.mod')].map(m=>[m.dataset.mod,m]))
// id: title, group in the menu, element
const P={home:['Начало','Работа',PAGE('home')],file:['Файл и проект','Работа',PAGE('file')],
  maps:['Список карт','Карты',MODS.maps],editor:['Карта','Карты',MODS.editor],second:['Карта 2','Карты',MODS.second],third:['Карта 3','Карты',MODS.third],fourth:['Карта 4','Карты',MODS.fourth],surface:['Форма карты','Карты',MODS.surface],cell:['Ячейка','Карты',MODS.cell],live:['Рабочая точка','Карты',MODS.live],ref:['Справочник','Карты',PAGE('ref')],
  dials:['Приборы','Наблюдение',MODS.dials],chart:['График сейчас','Наблюдение',MODS.chart],engine:['Двигатель','Наблюдение',PAGE('engine')],why:['Расчёт ЭБУ','Наблюдение',PAGE('why')],
  log:['Журнал','Запись',PAGE('log')],study:['Разбор записи','Запись',PAGE('study')],analyze:['Пуск, прогрев, холостой','Запись',PAGE('analyze')],
  trim:['Живая настройка','Настройка',PAGE('trim')],auto:['Настройка по смеси','Настройка',PAGE('auto')],pull:['Прокатка','Настройка',PAGE('pull')],diag:['Диагностика','Блок',PAGE('diag')]}
for(const id in P)if(!P[id][2])delete P[id]
const PRE={
  start:['Начало',()=>T(1,'home','file')],
  maps:['Карты',()=>R(1,T(240,'maps'),T(1,'editor'),C(290,T(210,'live'),T(156,'cell'),T(1,'surface')))],
  four:['Несколько карт',()=>R(1,T(230,'maps'),C(1.25,T(1.5,'editor'),T(1,'chart')),C(1,T(1,'second'),T(1,'third')))],
  record:['Запись',()=>R(1,T(1.6,'log'),C(1,T(1.25,'editor'),T(1,'dials')))],
  study:['Разбор',()=>R(1,T(1.35,'study','analyze'),C(1,T(1,'log'),T(1.1,'editor','ref')))],
  trim:['Живая настройка',()=>R(1,T(380,'trim'),C(1,T(1.5,'editor'),T(1,'chart')),C(300,T(1,'dials'),T(1,'surface')))],
  mix:['Смесь',()=>R(1,T(1,'auto','pull'),T(280,'dials','live'))],
  block:['Блок',()=>T(1,'diag','engine','ref')],
  why:['Расчёт',()=>R(1,C(1.15,T(1.35,'editor'),T(1,'log')),T(1,'why'))],
  // the desks of the view «Светлая мастерская» (views.js): one desk for every job, shown in its rail instead of the row of desks
  ws_block:['Блок и подключение',()=>R(1,T(1.5,'home'),T(1,'engine'))],
  ws_maps:['Карты',()=>R(1,T(250,'maps'),T(1,'editor'),C(280,T(1,'live','ref'),T(.9,'cell'),T(1.2,'surface','chart')))],
  ws_rec:['Запись и разбор',()=>R(1,C(1.3,T(1.2,'log'),T(1,'editor')),T(1,'study','analyze','why'))],
  ws_tune:['Настройка',()=>R(1,T(1.1,'auto','trim','pull'),C(1,T(1.5,'editor'),T(1,'dials')))],
  ws_diag:['Диагностика',()=>R(1,T(1.4,'diag'),T(1,'dials','engine'))],
  ws_file:['Файл для чипа',()=>R(1,T(1,'file'),T(1.3,'editor','ref'))]}
const HOME={home:'start',maps:'maps',editor:'maps',log:'record',study:'study',analyze:'study',trim:'trim',why:'why',auto:'mix',pull:'mix',engine:'block',diag:'block',file:'start',ref:'block'}
// The row on top names the parts of the work. A part with several desks shows them next to it, by a short name, and remembers which was open.
const PART=[['Файл',['start']],['Карты',['maps','four']],['Запись',['record','study','why']],['Настройка',['mix','trim']],['Блок',['block']]],SHORT={maps:'Одна',four:'Несколько',record:'Журнал',study:'Разбор',why:'Расчёт ЭБУ',mix:'По записи',trim:'Вживую'}
const copy=x=>JSON.parse(JSON.stringify(x)),each=(n,f,up=null)=>{f(n,up);n.k?.forEach(c=>each(c,f,n))},leaves=t=>{const l=[];each(t,n=>n.p&&l.push(n));return l}
/** Empty places go, a branch with one child becomes that child, a row in a row becomes one row. */
function tidy(n){
  if(n.p){n.p=n.p.filter(p=>P[p]);n.a=Math.max(0,Math.min(n.a|0,n.p.length-1));return n.p.length?n:null}
  let k=n.k.map(tidy).filter(Boolean);k=k.flatMap(c=>{if(c.d!==n.d)return[c];const s=c.k.reduce((a,x)=>a+(x.w<40?x.w:0),0)||1;return c.k.map(x=>x.w<40&&c.w<40?{...x,w:x.w/s*c.w}:x)})
  if(!k.length)return null;if(k.length===1)return{...k[0],w:n.w};n.k=k;return n}
const okTree=t=>{const ids=[];try{each(t,n=>{if(n.p){if(!Array.isArray(n.p))throw 0;ids.push(...n.p)}else if(!Array.isArray(n.k)||!['row','col'].includes(n.d))throw 0;if(!(n.w>0))throw 0})}catch{return false}return ids.some(i=>P[i])&&new Set(ids).size===ids.length}

let S={cur:'maps',trees:{},own:[]};try{const s=JSON.parse(store.get('dock','null'));if(s&&s.trees&&Array.isArray(s.own))S=s}catch{}
if(S.v!==2){ // «Файл и проект» moved from the desk of the block to the first one; desks arranged by hand stay as they are
  const set=t=>t?.p?[...t.p].sort().join():'';if(set(S.trees.start)==='home')delete S.trees.start;if(set(S.trees.block)==='diag,engine,file,ref')delete S.trees.block;S.v=2}
S.last??={}
if(store.get('first','home')!=='tune')S.cur=deskStart();else if(S.cur===deskStart())S.cur=deskMain()
// which desks the view shows and in what order: deskList, deskStart and deskMain are in views.js
const desks=()=>deskList([...Object.entries(PRE).map(([id,p])=>({id,name:p[0]})),...S.own.map(o=>({...o,own:true}))]),save=()=>store.set('dock',JSON.stringify(S))
if(!desks().some(d=>d.id===S.cur))S.cur=deskMain()
const plain=id=>PRE[id]?PRE[id][1]():copy(S.own.find(o=>o.id===id).tree)
const treeOf=id=>{let t=S.trees[id];if(!t||!okTree(t)||!(t=tidy(t)))t=tidy(plain(id));return S.trees[id]=t}
let full='',fresh=true // one panel over the whole desk

// ---- drawing
const root=$('dock'),shelf=$('shelf'),box={},gates={}
for(const[id,p]of Object.entries(P)){const g=el('div',{className:'gate',hidden:true},el('h1'),el('p'),el('button',{className:'primary'}),el('button'));gates[id]=g;box[id]=el('div',{className:'panel'},p[2],g);box[id].dataset.panel=id;shelf.append(box[id])}
const nodeOf=new WeakMap
function tab(id,n,g){
  const b=el('button',{className:'ptab',title:'Перетащите, чтобы переставить. Двойной щелчок: на весь стол'},P[id][0]);b.dataset.tab=id;b.setAttribute('role','tab');b.setAttribute('aria-selected',n.p[n.a]===id);b.tabIndex=n.p[n.a]===id?0:-1
  b.onclick=()=>{if(n.p[n.a]!==id){n.a=n.p.indexOf(id);render();root.querySelector(`[data-tab=${id}]`)?.focus()}};b.ondblclick=()=>wide(id);b.onauxclick=e=>{if(e.button===1)close(id)}
  b.onpointerdown=e=>{if(e.button===0)lift(e,id)}
  b.onkeydown=e=>{const i=n.p.indexOf(id),d={ArrowLeft:-1,ArrowRight:1}[e.key];if(e.shiftKey&&{ArrowLeft:1,ArrowRight:1,ArrowUp:1,ArrowDown:1}[e.key]){e.preventDefault();put(id,{ArrowLeft:'left',ArrowRight:'right',ArrowUp:'top',ArrowDown:'bottom'}[e.key]);root.querySelector(`[data-tab=${id}]`)?.focus()}
    else if(d&&n.p.length>1){e.preventDefault();n.a=(i+d+n.p.length)%n.p.length;render();root.querySelector(`[data-tab=${n.p[n.a]}]`).focus()}else if(e.key==='Delete')close(id)}
  return b}
function leaf(n){
  const id=n.p[n.a],one=(t,x,f)=>{const b=el('button',{textContent:t,title:x,onclick:f});b.setAttribute('aria-label',x);return b},bar=el('div',{className:'pbar'}),tabs=el('div',{className:'ptabs'});tabs.setAttribute('role','tablist')
  const g=el('section',{className:'grp'},bar,el('div',{className:'slot'},...n.p.map(p=>box[p])));tabs.append(...n.p.map(p=>tab(p,n,g)));bar.append(tabs,(()=>{const b=one(full?'❐':'□',full?'Вернуть на место':'На весь стол',()=>wide(id));if(full)b.className='back';return b})(),one('×','Убрать со стола',()=>close(id)));nodeOf.set(g,n);return g}
function branch(n){
  const grows=n.k.some(c=>c.w<40),big=n.k.reduce((a,c)=>c.w>a.w?c:a,n.k[0]),e=el('div',{className:'split '+(n.d==='row'?'across':'down')})
  n.k.forEach((c,i)=>{if(i){const s=el('div',{className:'sash',title:'Потяните, чтобы изменить размер'});s.onpointerdown=ev=>size(ev,n,i,e);e.append(s)}const x=c.p?leaf(c):branch(c);x.style.flex=flex(c,!grows&&c===big);e.append(x)});return e}
const flex=(c,last)=>last?'1 1 0':c.w<40?`${c.w} 1 0`:`0 1 ${c.w}px`
function render(){
  if(!desks().some(d=>d.id===S.cur))S.cur=deskMain() // another view shows other desks
  const part=PART.findIndex(p=>p[1].includes(S.cur));if(part>=0)S.last[part]=S.cur
  const t=treeOf(S.cur),keep=[...document.querySelectorAll('#dock .panel')].map(b=>[b,b.querySelector('#mapList,.gridWrap,#logTable,.page')]).filter(x=>x[1]).map(([b,s])=>[s,s.scrollTop,s.scrollLeft])
  if(full&&!leaves(t).some(n=>n.p.includes(full)))full=''
  for(const id in box)if(box[id].parentElement!==shelf)shelf.append(box[id])
  const was=new Set(seenNow);seenNow.clear();for(const n of leaves(t))if(!full||n.p[n.a]===full)seenNow.add(n.p[n.a])
  root.replaceChildren(full?leaf({p:[full],a:0,w:1}):t.p?leaf(t):branch(t));root.firstChild.style.flex='1 1 0'
  for(const id in box)box[id].hidden=P[id][2].hidden=!seen(id)
  $('srcSwitch').hidden=seen('home') // the first page has the same three choices in full
  for(const[s,y,x]of keep){s.scrollTop=y;s.scrollLeft=x}
  if(pane&&!seen(SIDES[pane-1][0]))toPane(0);gateKey='';barKey='';save();deskBar();panelMenu();viewMenu();if(state.source)pageGate();if(map){table();surface()}
  const now=[...seenNow].filter(id=>fresh||!was.has(id));fresh=false;for(const id of now)shownHook(id)
  if(typeof wsDraw==='function')wsDraw()} // the rail of «Светлая мастерская» marks the desk at once
/** What a panel needs when it comes into sight. */
function shownHook(id){if(!state.file||gateOf(id))return;({home:homeShown,ref:reference,engine:()=>engineView.update(),diag:diagShown,file:fileShown,auto:()=>{tuneLists();auto()},analyze:analyzeTick})[id]?.()}

// ---- moving
function size(e,n,i,box0){
  e.preventDefault();const s=e.target,a=n.k[i-1],b=n.k[i],row=n.d==='row',els=[...box0.children].filter(x=>!x.classList.contains('sash')),A=els[i-1],B=els[i],px=x=>row?x.offsetWidth:x.offsetHeight,p0=row?e.clientX:e.clientY,a0=px(A),b0=px(B),least=row?150:70
  // two shares divide what they had; a share next to a size in pixels gives or takes the pixels
  const sum=a.w+b.w,both=a.w<40&&b.w<40;s.setPointerCapture(e.pointerId);s.classList.add('on')
  s.onpointermove=ev=>{const d=Math.max(least-a0,Math.min(b0-least,(row?ev.clientX:ev.clientY)-p0));if(both){a.w=sum*(a0+d)/(a0+b0);b.w=sum-a.w}else{if(a.w>=40)a.w=Math.round(a0+d);if(b.w>=40)b.w=Math.round(b0-d)}A.style.flex=flex(a);B.style.flex=flex(b);if(n.k.every(c=>c.w>=40))B.style.flex='1 1 0'}
  s.onpointerup=s.onpointercancel=()=>{s.onpointermove=s.onpointerup=s.onpointercancel=null;s.classList.remove('on');save();if(map)surface()}}
function drop(t,id){each(t,n=>{if(n.p?.includes(id)){n.p=n.p.filter(p=>p!==id);n.a=Math.max(0,Math.min(n.a,n.p.length-1))}});return t}
/** where: left, right, top, bottom, tab; at: a leaf of the tree, or nothing for the edge of the whole desk. */
function insert(id,where,at){
  let t=treeOf(S.cur);const alone=leaves(t).length===1&&leaves(t)[0].p.length===1&&leaves(t)[0].p[0]===id;if(alone||at&&at.p.length===1&&at.p[0]===id)return
  drop(t,id);const d=where==='left'||where==='right'?'row':'col',first=where==='left'||where==='top'
  if(where==='tab'){at.p.push(id);at.a=at.p.length-1}
  else if(!at){const n=T(d==='row'?320:240,id);t=t.d===d?t:{d,w:1,k:[{...t,w:1}]};t.k.splice(first?0:t.k.length,0,n)}
  else{let up=null;each(t,(n,u)=>{if(n===at)up=u});const half=x=>x<40?x/2:Math.max(150,Math.round(x/2)),n=T(1,id)
    if(up?.d===d){n.w=at.w=half(at.w);up.k.splice(up.k.indexOf(at)+(first?0:1),0,n)}
    else{const old={p:at.p,a:at.a,w:1};delete at.p;delete at.a;at.d=d;at.k=first?[n,old]:[old,n]}}
  S.trees[S.cur]=tidy(t);full='';render()}
const put=(id,where,near)=>insert(id,where,near&&leaves(treeOf(S.cur)).find(n=>n.p.includes(near)))
function close(id){const t=treeOf(S.cur);if(leaves(t).flatMap(n=>n.p).length<2)return toast('На столе должна остаться хотя бы одна панель.');S.trees[S.cur]=tidy(drop(t,id));if(full===id)full='';render()}
function wide(id){full=full?'':id;render()}
/** Dragging a panel by its tab or out of the menu: the coloured place shows where it will stand. */
function lift(e,id){
  const x0=e.clientX,y0=e.clientY,mark=$('dropMark');let ghost=null,to=null
  const move=ev=>{
    if(!ghost){if(Math.hypot(ev.clientX-x0,ev.clientY-y0)<6)return;ghost=el('div',{className:'ghost',textContent:P[id][0]});document.body.append(ghost);document.body.classList.add('lifting');document.querySelectorAll('.pop[open]').forEach(d=>d.open=false)}
    ghost.style.transform=`translate(${ev.clientX+12}px,${ev.clientY+10}px)`;const D=root.getBoundingClientRect(),X=ev.clientX,Y=ev.clientY,put=(l,t,w,h,...v)=>{mark.hidden=false;mark.style.cssText=`left:${l}px;top:${t}px;width:${w}px;height:${h}px`;to=v}
    mark.hidden=true;to=null;if(X<D.left-4||X>D.right+4||Y<D.top-4||Y>D.bottom+4)return
    if(X<D.left+16)return put(D.left,D.top,D.width*.22,D.height,'left');if(X>D.right-16)return put(D.right-D.width*.22,D.top,D.width*.22,D.height,'right');if(Y>D.bottom-16)return put(D.left,D.bottom-D.height*.28,D.width,D.height*.28,'bottom')
    const g=document.elementsFromPoint(X,Y).map(n=>n.closest?.('#dock .grp')).find(Boolean);if(!g)return;const n=nodeOf.get(g),r=g.getBoundingClientRect(),fx=(X-r.left)/r.width,fy=(Y-r.top)/r.height
    if(Y<r.top+30||full)return put(r.left,r.top,r.width,r.height,'tab',n);const m=Math.min(fx,1-fx,fy,1-fy)
    if(m>.24)return put(r.left,r.top,r.width,r.height,'tab',n);if(m===fx)put(r.left,r.top,r.width/2,r.height,'left',n);else if(m===1-fx)put(r.left+r.width/2,r.top,r.width/2,r.height,'right',n);else if(m===fy)put(r.left,r.top,r.width,r.height/2,'top',n);else put(r.left,r.top+r.height/2,r.width,r.height/2,'bottom',n)}
  const end=ev=>{removeEventListener('pointermove',move);removeEventListener('pointerup',end);removeEventListener('pointercancel',end);removeEventListener('keydown',esc,true);mark.hidden=true;document.body.classList.remove('lifting');if(!ghost)return;ghost.remove();const eat=c=>{c.stopPropagation();c.preventDefault()};addEventListener('click',eat,true);setTimeout(()=>removeEventListener('click',eat,true),0);if(to&&ev.type==='pointerup')insert(id,...to)}
  const esc=k=>{if(k.key==='Escape'){to=null;k.stopPropagation();end({type:'esc'})}}
  addEventListener('pointermove',move);addEventListener('pointerup',end);addEventListener('pointercancel',end);addEventListener('keydown',esc,true)}

// ---- finding a panel: on this desk, on the desk it belongs to, on any other; else it comes onto this one
const holds=(d,id)=>leaves(treeOf(d)).find(n=>n.p.includes(id))
function reveal(id){
  if(!P[id])return;if(full&&full!==id)full=''
  const d=[S.cur,HOME[id],...desks().map(x=>x.id)].find(x=>x&&desks().some(y=>y.id===x)&&holds(x,id));if(!d)return put(id,'right')
  const n=holds(d,id);if(d===S.cur&&n.p[n.a]===id&&seen(id)){gateKey='';if(state.source)pageGate();return}S.cur=d;n.a=n.p.indexOf(id);render()}
function use(id){if(!desks().some(d=>d.id===id))return;S.cur=id;full='';page=PRE[id]&&Object.keys(HOME).find(p=>HOME[p]===id&&seenIn(id,p))||leaves(treeOf(id))[0].p[0];if(page==='editor'||page==='maps')page='tune';render()}
const seenIn=(d,p)=>leaves(treeOf(d)).some(n=>n.p[n.a]===p)

// ---- desks along the top
function deskBar(){
  const b=$('desks'),l=desks(),key=id=>{const i=l.findIndex(d=>d.id===id);return i>=0&&i<9?`Ctrl+${i+1}`:''},kids=[]
  const top=(t,on,id,o={})=>{const x=el('button',{textContent:t,title:key(id),onclick:()=>use(id),...o});x.setAttribute('role','tab');x.setAttribute('aria-selected',on);return x}
  for(const[i,[name,ids]]of PART.entries()){const have=ids.filter(id=>l.some(d=>d.id===id));if(!have.length)continue
    const on=have.includes(S.cur),x=top(name,on,have.includes(S.last[i])?S.last[i]:have[0]);x.dataset.part=ids[0];kids.push(x)
    if(on&&have.length>1){const g=el('span',{id:'deskSubs',className:'seg'},...have.map(id=>{const y=el('button',{textContent:SHORT[id],title:key(id),onclick:()=>use(id)});y.dataset.desk=id;y.setAttribute('aria-pressed',id===S.cur);return y}));g.setAttribute('role','group');g.setAttribute('aria-label',name);kids.push(g)}}
  for(const d of l.filter(d=>d.own||d.id.startsWith('ws_'))){const x=top(d.name,d.id===S.cur,d.id);x.dataset.desk=d.id;if(d.own){x.title+=(x.title?'. ':'')+'Двойной щелчок: переименовать';x.ondblclick=()=>rename(d.id)}kids.push(x)}
  b.replaceChildren(...kids);b.querySelector('[aria-selected=true]')?.scrollIntoView?.({block:'nearest',inline:'nearest'})}
function addDesk(){if(S.own.length>=8)return toast('Своих столов может быть восемь. Удалите лишний в меню «Вид».');let n=1;while(S.own.some(o=>o.name==='Мой стол'+(n>1?' '+n:'')))n++;const id='own'+Date.now(),t=copy(treeOf(S.cur));S.own.push({id,name:'Мой стол'+(n>1?' '+n:''),tree:t});S.trees[id]=copy(t);S.cur=id;render();rename(id)}
function rename(id){const o=S.own.find(o=>o.id===id),b=$('desks').querySelector(`[data-desk=${id}]`),i=el('input',{value:o.name,maxLength:24,className:'deskName'});i.setAttribute('aria-label','Название стола');let done=false;const end=ok=>{if(done)return;done=true;if(ok&&i.value.trim())o.name=i.value.trim();save();deskBar()};i.onblur=()=>end(true);i.onkeydown=e=>{e.stopPropagation();if(e.key==='Enter')end(true);else if(e.key==='Escape')end(false)};b.replaceWith(i);i.focus();i.select()}
function removeDesk(){const id=S.cur;S.own=S.own.filter(o=>o.id!==id);delete S.trees[id];S.cur=deskMain();render()}

// ---- menus
function panelMenu(){
  const groups={};for(const[id,p]of Object.entries(P))(groups[p[1]]??=[]).push(id);const on=new Set(leaves(treeOf(S.cur)).flatMap(n=>n.p))
  $('addMenu').replaceChildren(el('p',{className:'muted',textContent:'Нажмите, чтобы поставить или убрать. Или тащите сразу на место.'}),...Object.entries(groups).map(([g,ids])=>el('div',{className:'addGroup'},el('h3',{textContent:g}),el('div',{},...ids.map(id=>{const b=el('button',{textContent:P[id][0],onclick:()=>{if(on.has(id))close(id);else insert(id,'right',null)}});b.dataset.add=id;b.setAttribute('aria-pressed',on.has(id));b.onpointerdown=e=>{if(e.button===0)lift(e,id)};return b})))))}
function viewMenu(){
  const check=(t,on,f)=>{const i=el('input',{type:'checkbox',checked:on});i.onchange=f;return el('label',{className:'check'},i,t)},own=S.own.some(o=>o.id===S.cur)
  const lv=(id,t,note)=>{const b=el('button',{textContent:t,title:note,onclick:()=>{levelSet(id);viewMenu()}});b.dataset.level=id;b.setAttribute('aria-pressed',level===id);return b}
  $('viewMenu').replaceChildren(...viewChoices(),el('h3',{textContent:'Сколько показывать'}),el('div',{className:'seg'},lv('novice','Простой вид','Только главные карты и объяснение, что будет, если прибавить или убавить'),lv('master','Подробный вид','Все карты, адреса и сырые числа')),
    el('button',{id:'roadGo',textContent:'Экран для поездки: крупные приборы',onclick:()=>{$('viewBox').open=false;road()}}),
    el('h3',{textContent:'Этот стол'}),el('div',{className:'viewButtons'},el('button',{id:'viewReset',textContent:'Вернуть как был',title:'Панели встанут так, как стояли сначала',onclick:()=>{delete S.trees[S.cur];full='';render()}}),el('button',{id:'deskAdd',textContent:'Новый стол из этого',title:'Копия этого стола, дальше переставляйте как угодно',onclick:()=>{$('viewBox').open=false;addDesk()}}),...own?[el('button',{textContent:'Переименовать',onclick:()=>{$('viewBox').open=false;rename(S.cur)}}),el('button',{id:'viewDrop',textContent:'Удалить',onclick:removeDesk})]:[]),
    el('h3',{textContent:'Показания внизу и на приборах'}),el('div',{className:'checks'},...G.map((g,i)=>check(g[0],gaugeOn.has(i),()=>{gaugeOn.has(i)?gaugeOn.delete(i):gaugeOn.add(i);store.set('gauges',JSON.stringify([...gaugeOn]));gaugeShow();viewMenu()}))))}
viewLabel=viewMenu

// ---- find anything: Ctrl+K
let found=[],at=0
function commands(){
  const run=(t,g,f)=>({t,g,f}),on=state.source!=='none',btn=(id,t)=>$(id)&&!$(id).disabled?[run(t,'Команда',()=>$(id).click())]:[]
  return[...maps.filter(m=>level==='master'||m.main).map(m=>run(m.title,m.group,()=>{if(seen('editor'))pick(m);else{reveal('editor');pick(m)}})),...Object.entries(P).map(([id,p])=>run(p[0],'Панель',()=>go(id==='editor'?'tune':id))),...viewCommands(),...desks().map(d=>run(d.name,'Стол',()=>use(d.id))),
    ...btn('rec',state.recording?'Остановить запись':'Начать запись'),...btn('save','Сохранить файл для чипа'),...btn('open','Открыть файл прошивки'),...btn('undo','Отменить правку'),...on?[]:source==='bench'?[run('Запустить двигатель','Команда',()=>$('start').click())]:[],run('Экран для поездки','Команда',()=>road()),...block.size===32768?[run('Стоит другой ДМРВ или форсунки','Команда',()=>parts())]:[],...Object.entries(LOOKS).map(([id,l])=>run('Оформление: '+l.t,'Вид',()=>theme(id)))]}
function find(){
  const w=$('findText').value.toLowerCase().split(/\s+/).filter(Boolean),all=commands();found=(w.length?all.filter(c=>w.every(x=>(c.t+' '+c.g).toLowerCase().includes(x))).sort((a,b)=>b.t.toLowerCase().startsWith(w[0])-a.t.toLowerCase().startsWith(w[0])):all.filter(c=>['Стол','Команда'].includes(c.g))).slice(0,40);at=Math.min(at,Math.max(0,found.length-1))
  $('findList').replaceChildren(...found.length?found.map((c,i)=>{const b=el('button',{onclick:()=>pickFound(i)},el('span',{textContent:c.t}),el('small',{textContent:c.g}));b.setAttribute('role','option');b.setAttribute('aria-selected',i===at);return b}):[el('p',{className:'muted',textContent:'Ничего не нашлось.'})]);$('findList').children[at]?.scrollIntoView?.({block:'nearest'})}
function pickFound(i){const c=found[i];$('findBox').close();if(c)c.f()}
const openFind=()=>{at=0;$('findText').value='';$('findBox').showModal();find();$('findText').focus()}
$('findGo').onclick=openFind;$('findText').oninput=()=>{at=0;find()}
$('findText').onkeydown=e=>{const d={ArrowDown:1,ArrowUp:-1}[e.key];if(d&&found.length){e.preventDefault();at=(at+d+found.length)%found.length;find()}else if(e.key==='Enter'){e.preventDefault();pickFound(at)}}
$('findBox').onclick=e=>{if(e.target===$('findBox'))$('findBox').close()}
addEventListener('keydown',e=>{if(!e.ctrlKey||e.altKey||e.shiftKey)return;if(e.code==='KeyK'){e.preventDefault();$('findBox').open?$('findBox').close():openFind()}else if(/^Digit\d$/.test(e.code)){const d=desks()[(+e.code[5]||10)-1];if(d){e.preventDefault();use(d.id)}}})

for(const b of $('viewTabs').children)b.onclick=()=>viewTab(b.dataset.vt)
function viewTab(id){for(const b of $('viewTabs').children){const on=b.dataset.vt===id;b.setAttribute('aria-pressed',on);$(b.dataset.vt).hidden=!on}}
viewTab('viewMenu');$('fileGo').onclick=()=>go('file')
viewMenu()
/** A desk back as it was made: its panels where they stood at first. */
function reset(id){delete S.trees[id];if(S.cur===id)full='';render()}
return{render,wake:shownHook,reveal,use,put,close,wide,reset,panels:P,gates,desk:()=>S.cur,desks,tree:()=>treeOf(S.cur),shape:()=>{const f=n=>n.p?n.p.map((p,i)=>i===n.a&&n.p.length>1?p+'*':p).join('+'):(n.d==='row'?'(':'[')+n.k.map(f).join(n.d==='row'?' | ':' / ')+(n.d==='row'?')':']');return f(treeOf(S.cur))}}
})()
dock.render()
