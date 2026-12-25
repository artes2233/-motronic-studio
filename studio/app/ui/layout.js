'use strict';(()=>{
// The "maps" page is a desk of modules: columns, modules in a column, ready-made layouts and the user's own.
// Taken from the reference programs: page tabs (Haltech), numbered desktops saved by themselves (ECUMaster), tuning views with dials (TunerStudio),
// one big table over a row of readings (Motronic Online). The plain layout stays the default.
const MOD=Object.fromEntries([...document.querySelectorAll('.mod')].map(m=>[m.dataset.mod,m])),NAT=new Set(['live','cell'])
const c=(w,...m)=>({w,m:m.map(x=>Array.isArray(x)?x:[x,0])})
const PRE={
  simple:['Обычная','Список, карта, ячейка и форма',()=>[c(248,'maps'),c(0,['editor',1]),c(286,'live','cell',['surface',1])]],
  big:['Большая карта','Только список и таблица',()=>[c(230,'maps'),c(0,['editor',1])]],
  tuner:['Настройщик','Таблица, график и стрелочные приборы',()=>[c(230,'maps'),c(0,['editor',3],['chart',1]),c(300,'live',['dials',5],['surface',4])]],
  two:['Две карты','Топливо и угол одновременно',()=>[c(236,'maps'),c(0,['editor',1]),c(480,['second',1],'live')]]}
let S={cur:'simple',cols:{},own:[]};try{const s=JSON.parse(store.get('desk','null'));if(s&&s.cols&&Array.isArray(s.own))S=s}catch{}
let edit=false
const all=()=>[...Object.entries(PRE).map(([id,p])=>({id,name:p[0],note:p[1]})),...S.own.map(o=>({id:o.id,name:o.name,note:'Свой вид',own:true}))]
const valid=l=>Array.isArray(l)&&l.every(k=>typeof k.w==='number'&&Array.isArray(k.m)&&k.m.every(m=>MOD[m[0]]))&&l.flatMap(k=>k.m).filter(m=>m[0]==='editor').length===1&&new Set(l.flatMap(k=>k.m.map(m=>m[0]))).size===l.flatMap(k=>k.m).length
const start=id=>PRE[id]?PRE[id][2]():JSON.parse(JSON.stringify(S.own.find(o=>o.id===id)?.start||PRE.simple[2]()))
if(!all().some(l=>l.id===S.cur))S.cur='simple'
const cols=()=>valid(S.cols[S.cur])?S.cols[S.cur]:S.cols[S.cur]=start(S.cur),save=()=>store.set('desk',JSON.stringify(S))
const shown=id=>cols().some(k=>k.m.some(m=>m[0]===id))

// ---- drawing the desk
const desk=$('desk'),shelf=$('shelf'),flexible=k=>k.m.some(m=>m[0]==='editor')
function render(){
  const list=S.cols[S.cur]=cols().filter(k=>k.m.length),out=[]
  for(const m of Object.values(MOD))if(!shown(m.dataset.mod))shelf.append(m)
  list.forEach((k,i)=>{
    if(i){const s=el('div',{className:'split v',title:'Потяните, чтобы изменить ширину'});s.onpointerdown=e=>width(e,i);out.push(s)}
    const d=el('div',{className:'col'});d.dataset.col=i;d.style.flex=flexible(k)?'1 1 0':`0 1 ${k.w}px`
    k.m.forEach((m,j)=>{
      if(j){const s=el('div',{className:'split h',title:'Потяните, чтобы изменить высоту'});s.onpointerdown=e=>height(e,i,j);d.append(s)}
      const x=MOD[m[0]];x.style.flex=m[1]>0?`${m[1]} 1 0`:NAT.has(m[0])?'0 0 auto':'1 1 0';d.append(x)})
    out.push(d)})
  desk.replaceChildren(...out);document.body.classList.toggle('editing',edit);menu();save();if(!shown('second'))toPane(0);if(map){surface();second()}
}
function drag(e,move){e.preventDefault();const t=e.target;t.setPointerCapture(e.pointerId);t.classList.add('on');t.onpointermove=move;t.onpointerup=t.onpointercancel=()=>{t.onpointermove=t.onpointerup=t.onpointercancel=null;t.classList.remove('on');save();if(map)surface()}}
function width(e,i){const l=cols(),left=!flexible(l[i-1]),k=l[left?i-1:i],d=desk.querySelector(`[data-col="${left?i-1:i}"]`),x0=e.clientX,w0=d.offsetWidth;drag(e,ev=>{k.w=Math.round(Math.max(170,Math.min(innerWidth*.34,w0+(ev.clientX-x0)*(left?1:-1))));d.style.flexBasis=k.w+'px';if(map)surface()})}
function height(e,i,j){
  const k=cols()[i],h=k.m.map(m=>MOD[m[0]].offsetHeight),a=j-1,y0=e.clientY;k.m.forEach((m,n)=>{if(n===a||n===j||!NAT.has(m[0])||m[1]>0)m[1]=Math.max(1,h[n])})
  const put=()=>k.m.forEach(m=>{if(m[1]>0)MOD[m[0]].style.flex=m[1]+' 1 0'});put()
  drag(e,ev=>{const dy=Math.max(70-h[a],Math.min(h[j]-70,ev.clientY-y0));k.m[a][1]=h[a]+dy;k.m[j][1]=h[j]-dy;put();if(map)surface()})}

// ---- moving modules: by the header with the mouse, or with the arrow keys
const find=id=>{const l=cols();for(let i=0;i<l.length;i++){const j=l[i].m.findIndex(m=>m[0]===id);if(j>=0)return[i,j]}return null}
function toggle(id){const at=find(id),l=cols();if(at){if(id==='editor')return;l[at[0]].m.splice(at[1],1)}else{const e=l.findIndex(flexible),wide=id==='chart'||id==='second';if(wide){const w=l[e].m.find(m=>m[0]==='editor');w[1]=Math.max(w[1],1.7);l[e].m.push([id,1])}else if(id==='maps')l.unshift(c(240,'maps'));else if(e<l.length-1)l[l.length-1].m.push([id,NAT.has(id)?0:1]);else l.push(c(286,[id,NAT.has(id)?0:1]))}render()}
function place(id,to,where){ // where: before, after (same column), left, right (a new column)
  if(id===to)return;const l=cols(),[i,j]=find(id),m=l[i].m.splice(j,1)[0];m[1]=NAT.has(id)?0:1;const[a,b]=find(to)
  if(where==='before'||where==='after')l[a].m.splice(b+(where==='after'),0,m);else l.splice(a+(where==='right'),0,{w:280,m:[m]})
  render()}
for(const[id,m]of Object.entries(MOD)){
  const x=el('button',{textContent:'×',title:'Убрать модуль',onclick:()=>toggle(id)});x.setAttribute('aria-label','Убрать: '+m.dataset.title);x.onpointerdown=e=>e.stopPropagation();x.hidden=id==='editor'
  const h=el('div',{className:'modHead',tabIndex:0},el('span',{textContent:m.dataset.title}),x);h.title='Перетащите мышью или двигайте стрелками';m.prepend(h)
  h.onpointerdown=e=>{e.preventDefault();h.focus();h.setPointerCapture(e.pointerId);let to=null;const mark=$('dropMark')
    h.onpointermove=ev=>{const t=document.elementsFromPoint(ev.clientX,ev.clientY).map(n=>n.closest?.('#desk .mod')).find(Boolean);if(!t||t===m){mark.hidden=true;to=null;return}
      const r=t.getBoundingClientRect(),fx=(ev.clientX-r.left)/r.width,fy=(ev.clientY-r.top)/r.height,w=fx<.18?'left':fx>.82?'right':fy<.5?'before':'after';to=[t.dataset.mod,w];mark.hidden=false
      const b={left:[r.left,r.top,r.width*.3,r.height],right:[r.left+r.width*.7,r.top,r.width*.3,r.height],before:[r.left,r.top,r.width,r.height/2],after:[r.left,r.top+r.height/2,r.width,r.height/2]}[w];mark.style.cssText=`left:${b[0]}px;top:${b[1]}px;width:${b[2]}px;height:${b[3]}px`}
    h.onpointerup=h.onpointercancel=ev=>{h.onpointermove=h.onpointerup=h.onpointercancel=null;mark.hidden=true;if(to&&ev.type==='pointerup')place(id,...to)}}
  h.onkeydown=e=>{const at=find(id),l=cols(),[i,j]=at;let to=null
    if(e.key==='ArrowUp'&&j)to=[l[i].m[j-1][0],'before'];else if(e.key==='ArrowDown'&&j<l[i].m.length-1)to=[l[i].m[j+1][0],'after'];else if(e.key==='ArrowLeft')to=i?[l[i-1].m[l[i-1].m.length-1][0],'after']:l[i].m.length>1?[l[i].m.find(m=>m[0]!==id)[0],'left']:null
    else if(e.key==='ArrowRight')to=i<l.length-1?[l[i+1].m[l[i+1].m.length-1][0],'after']:l[i].m.length>1?[l[i].m.find(m=>m[0]!==id)[0],'right']:null;else return
    e.preventDefault();if(to){place(id,...to);h.focus()}}
}

// ---- the "View" menu
function use(id){if(!all().some(l=>l.id===id))return;S.cur=id;if(page!=='tune')go('tune');render()}
viewLabel=()=>{const c=all().find(x=>x.id===S.cur);$('viewName').textContent=': '+(level==='novice'?'простой':'подробный')+(c&&c.id!=='simple'?', '+c.name:'')}
function menu(){
  const l=all(),cur=l.find(x=>x.id===S.cur),box=$('viewMenu');viewLabel()
  const check=(t,on,f,dis)=>{const i=el('input',{type:'checkbox',checked:on,disabled:!!dis});i.onchange=f;return el('label',{className:'check'},i,t)}
  const name=el('input',{id:'viewNew',placeholder:'Название своего вида',maxLength:24});name.setAttribute('aria-label','Название своего вида')
  const add=()=>{const n=name.value.trim();if(!n)return toast('Введите название.');if(S.own.length>=5)return toast('Своих видов может быть пять. Удалите лишний.');const id='own'+Date.now(),k=JSON.parse(JSON.stringify(cols()));S.own.push({id,name:n,start:k});S.cols[id]=JSON.parse(JSON.stringify(k));S.cur=id;render();toast('Вид «'+n+'» сохранён.')}
  name.onkeydown=e=>{if(e.key==='Enter')add()}
  const lv=(id,t,note)=>{const b=el('button',{textContent:t,title:note,onclick:()=>{levelSet(id);menu()}});b.dataset.level=id;b.setAttribute('aria-pressed',level===id);return b}
  box.replaceChildren(el('h3',{textContent:'Сколько показывать'}),el('div',{className:'seg'},lv('novice','Простой вид','Только главные карты и объяснение, что будет, если прибавить или убавить'),lv('master','Подробный вид','Все карты, адреса и сырые числа')),el('button',{id:'roadGo',textContent:'Экран для поездки: крупные приборы',onclick:()=>{$('viewBox').open=false;road()}}),el('h3',{textContent:'Раскладка'}),el('div',{className:'views'},...l.map((v,i)=>{const b=el('button',{title:v.note,onclick:()=>use(v.id)},el('span',{textContent:v.name}),el('small',{textContent:'Ctrl+'+(i+1)}));b.dataset.view=v.id;b.setAttribute('aria-pressed',v.id===S.cur);return b})),
    el('h3',{textContent:'Модули'}),el('div',{className:'checks'},...Object.entries(MOD).map(([id,m])=>{const x=check(m.dataset.title,shown(id),()=>toggle(id),id==='editor');x.dataset.toggle=id;return x})),
    el('h3',{textContent:'Приборы внизу и на стрелках'}),el('div',{className:'checks'},...G.map((g,i)=>check(g[0],gaugeOn.has(i),()=>{gaugeOn.has(i)?gaugeOn.delete(i):gaugeOn.add(i);store.set('gauges',JSON.stringify([...gaugeOn]));gaugeShow();menu()}))),
    el('div',{className:'viewButtons'},el('button',{id:'viewEdit',className:edit?'primary':'',textContent:edit?'Готово':'Двигать модули',onclick:()=>{edit=!edit;if(page!=='tune')go('tune');render();if(edit)$('viewBox').open=false}}),
      el('button',{id:'viewReset',textContent:'Вернуть как было',title:'Этот вид станет таким, каким был сначала',onclick:()=>{delete S.cols[S.cur];render()}}),...cur.own?[el('button',{textContent:'Удалить вид',onclick:()=>{S.own=S.own.filter(o=>o.id!==S.cur);delete S.cols[S.cur];S.cur='simple';render()}})]:[]),
    el('div',{className:'viewNew'},name,el('button',{id:'viewAdd',textContent:'Сохранить',onclick:add})))
}
$('editDone').onclick=()=>{edit=false;render()}
addEventListener('keydown',e=>{if(e.ctrlKey&&!e.altKey&&!e.shiftKey&&/^Digit[1-9]$/.test(e.code)){const v=all()[+e.code[5]-1];if(v){e.preventDefault();use(v.id)}}})

// ---- module: a second map next to the main one
let twoBlock=''
const two=()=>pane===1?map:panes[1].map
panes.push({grid:$('secondGrid'),wrap:$('secondWrap'),map:null,V:null,sel:{r0:0,c0:0,r1:0,c1:0}});wire(1)
/** Never the same map twice: the second one gives way to the map that was open before, or to the other main group. */
function apart(){const now=mainMap();if(two()!==now||!now)return;const s=$('secondMap'),ok=m=>m&&m!==now&&[...s.options].some(o=>o.value===String(m.id));s.value=[maps.find(m=>m.id===past[past.length-1]),maps.find(m=>m.main&&m.group!==now.group&&m.cols>1),maps.find(m=>m!==now&&m.cols>1)].find(ok).id;s.onchange()}
function second(){
  if(!shown('second')||!maps.length)return;const s=$('secondMap')
  if(twoBlock!==block.id){twoBlock=block.id;s.replaceChildren(...maps.filter(m=>m.rows*m.cols>1).sort((a,b)=>b.main-a.main).map(m=>el('option',{value:m.id,textContent:m.title})));const w=store.get('second-'+block.id,'');s.value=w;if(!s.value)s.value=(maps.find(m=>m.main&&m.group==='Зажигание'&&m.cols>1)||maps[0]).id}
  const m=maps.find(m=>String(m.id)===s.value);if(!m)return
  inPane(1,()=>{if(map!==m){map=m;V=view(m);sel={r0:0,c0:0,r1:0,c1:0}}fill($('secondGrid'))});guardPaint()
}
$('secondMap').onchange=()=>{store.set('second-'+block.id,$('secondMap').value);second();if(pane===1){paneShow();info();surface()}}
$('secondOpen').onclick=()=>{const t=two(),m=mainMap();if(!t||t===m)return;pick(t);if([...$('secondMap').options].some(o=>o.value===String(m.id))){$('secondMap').value=m.id;$('secondMap').onchange()}}
/** The button of the tabs: a second table with this map, or back to one. */
window.beside=m=>{const on=shown('second');toggle('second');if(!on&&m){$('secondMap').value=m.id;if($('secondMap').value)$('secondMap').onchange();else second()}tabShow()}
function secondLive(){
  const g=$('secondGrid');g.querySelector('.now')?.classList.remove('now');const t=two(),on=t&&using(t);$('secondUse').textContent=!live||!t?'':on?'ЭБУ читает':'сейчас не читает';$('secondUse').className=on?'good':'muted';if(!on)return
  const v=view(t),a=pos(v.col),b=v.row?pos(v.row):0;if(a===null||b===null)return;const r=Math.round(v.up?v.R-1-b:b);g.tBodies[0]?.rows[r]?.cells[Math.round(a)+1]?.classList.add('now')}

// ---- module: dials
function dials(){
  const cv=$('dials'),b=cv.parentElement,w=b.clientWidth,h=b.clientHeight;if(w<60||h<60)return;const g=fit(cv,w,h),css=getComputedStyle(document.documentElement),C=n=>css.getPropertyValue(n)
  const l=G.map((x,i)=>[x,i]).filter(([,i])=>gaugeOn.has(i)&&!(state.source==='car'&&BENCH_ONLY.includes(i)));if(!l.length)return
  let n=1,best=0;for(let k=1;k<=l.length;k++){const s=Math.min(w/k,h/Math.ceil(l.length/k)/.92);if(s>best){best=s;n=k}}
  const R=Math.ceil(l.length/n),cw=w/n,ch=h/R,r=Math.min(cw,ch/.92)*.4,a0=.75*Math.PI,sweep=1.5*Math.PI
  l.forEach(([x,],k)=>{const cx=(k%n+.5)*cw,cy=(Math.floor(k/n)+.5)*ch+r*.08,[lo,hi]=x[4],v=state.frame?x[2](state.frame):null,ok=typeof v==='number'&&Number.isFinite(v),t=ok?Math.max(0,Math.min(1,(v-lo)/(hi-lo))):0,W=Math.max(4,r*.13)
    g.lineWidth=W;g.lineCap='butt';g.strokeStyle=C('--line');g.beginPath();g.arc(cx,cy,r,a0,a0+sweep);g.stroke()
    if(x[5]!==undefined){g.strokeStyle=C('--bad');g.beginPath();g.arc(cx,cy,r,a0+sweep*(x[5]-lo)/(hi-lo),a0+sweep);g.stroke()}
    if(ok){g.strokeStyle=C('--acc');g.beginPath();g.arc(cx,cy,r,a0,a0+sweep*t);g.stroke();const a=a0+sweep*t;g.strokeStyle=C('--ink');g.lineWidth=3;g.beginPath();g.moveTo(cx+Math.cos(a)*(r-W),cy+Math.sin(a)*(r-W));g.lineTo(cx+Math.cos(a)*(r+W*.6),cy+Math.sin(a)*(r+W*.6));g.stroke()}
    g.textAlign='center';g.fillStyle=C('--ink');g.font=`600 ${Math.max(13,r*.44)}px "Segoe UI",sans-serif`;g.fillText(ok?v.toFixed(x[3]).replace(/^-(?=[0.]*$)/,''):'—',cx,cy+r*.08)
    g.fillStyle=C('--soft');g.font=`${Math.max(10.5,Math.min(13,r*.22))}px "Segoe UI",sans-serif`;g.fillText(x[1],cx,cy+r*.46);g.fillText(x[0],cx,cy+r*.98)})
}
deskCal=second;deskHas=shown
let n=0;deskTick=()=>{n++;if(shown('second')){apart();secondLive()}if(n%2)return;if(shown('dials'))dials();if(shown('chart')){const b=$('miniChart').parentElement;if(b.clientHeight>60)chart($('miniChart'),b.clientWidth,b.clientHeight,CH.slice(0,Math.max(2,Math.min(5,Math.floor(b.clientHeight/62)))))}}
gaugeShow();render()
new ResizeObserver(()=>{if(map)surface()}).observe($('surface').parentElement)
window.deskState=()=>({cur:S.cur,cols:cols()})
})()
