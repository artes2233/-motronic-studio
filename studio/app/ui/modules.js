'use strict'
// What stands on the desk besides the big table: up to three more tables, the dials and the running chart.
const SIDES=[['second','Карта 2'],['third','Карта 3'],['fourth','Карта 4']]
;(()=>{
const twoBlock={},mapIn=k=>pane===k?map:panes[k].map
SIDES.forEach(([id,t],n)=>{const k=n+1,sel=el('select',{id:id+'Map'}),swap=el('button',{id:id+'Open',title:'Поменять местами: эту открыть в большой таблице, а ту показать здесь',textContent:'⇄',ariaLabel:'Поменять местами с большой таблицей'}),use=el('span',{id:id+'Use'}),grid=el('table',{id:id+'Grid',className:'cells sideGrid'}),wrap=el('div',{id:id+'Wrap',className:'secondWrap',tabIndex:0},grid)
  sel.setAttribute('aria-label',t);wrap.setAttribute('aria-label',t+', таблица');const m=el('section',{className:'mod'},el('div',{className:'modBody pad'},el('div',{className:'tools'},sel,swap,use),wrap));m.dataset.mod=id;m.dataset.title=t;$('shelf').append(m)
  panes.push({grid,wrap,map:null,V:null,sel:{r0:0,c0:0,r1:0,c1:0}});wire(k)
  sel.onchange=()=>{store.set(id+'-'+block.id,sel.value);side(k);if(pane===k){paneShow();info();surface()}}
  swap.onclick=()=>{const t=mapIn(k),m=mainMap();if(!t||t===m)return;pick(t);if([...sel.options].some(o=>o.value===String(m.id))){sel.value=m.id;sel.onchange()}}})
/** Never the same map twice: a small table gives way to the map that was open before, or to the other main group. */
function apart(k){const now=mainMap();if(mapIn(k)!==now||!now)return;const s=$(SIDES[k-1][0]+'Map'),others=SIDES.map((_,n)=>n+1).filter(n=>n!==k&&seen(SIDES[n-1][0])).map(mapIn),ok=m=>m&&m!==now&&!others.includes(m)&&[...s.options].some(o=>o.value===String(m.id));const m=[maps.find(m=>m.id===past[past.length-1]),maps.find(m=>m.main&&m.group!==now.group&&m.cols>1),...maps.filter(m=>m!==now&&m.cols>1)].find(ok);if(m){s.value=m.id;s.onchange()}}
function side(k){
  const id=SIDES[k-1][0];if(!seen(id)||!maps.length)return;const s=$(id+'Map')
  if(twoBlock[k]!==block.id){twoBlock[k]=block.id;s.replaceChildren(...maps.filter(m=>m.rows*m.cols>1).sort((a,b)=>b.main-a.main).map(m=>el('option',{value:m.id,textContent:m.title})));s.value=store.get(id+'-'+block.id,'')
    if(!s.value){const main=maps.filter(m=>m.main&&m.cols>1),like=[/^Угол зажигания/,/полный газ/,/холостой/][k-1];s.value=(main.find(m=>like.test(m.title)&&m!==mainMap())||main[k]||maps[0]).id}}
  const m=maps.find(m=>String(m.id)===s.value);if(!m)return
  inPane(k,()=>{if(map!==m){map=m;V=view(m);sel={r0:0,c0:0,r1:0,c1:0}}fill($(id+'Grid'))});guardPaint()
}
const sides=f=>SIDES.forEach(([id],n)=>{if(seen(id))f(n+1,id)})
/** The button of the tabs: a second table with this map, or back to one. */
window.beside=m=>{const on=seen('second');if(on)dock.close('second');else{dock.put('second','bottom','editor');if(m)$('secondMap').value=m.id;if($('secondMap').value)$('secondMap').onchange();else side(1)}tabShow()}
function sideLive(k,id){
  const g=$(id+'Grid');g.querySelector('.now')?.classList.remove('now');const t=mapIn(k),on=t&&using(t),u=$(id+'Use');u.textContent=!live||!t?'':on?'ЭБУ читает':'сейчас не читает';u.className=on?'good':'muted';if(!on)return
  const v=view(t),a=pos(v.col),b=v.row?pos(v.row):0;if(a===null||b===null)return;const r=Math.round(v.up?v.R-1-b:b);g.tBodies[0]?.rows[r]?.cells[Math.round(a)+1]?.classList.add('now')}

// ---- module: dials
function dials(){
  const cv=$('dials'),b=cv.parentElement,w=b.clientWidth,h=b.clientHeight;if(w<60||h<60)return;const g=fit(cv,w,h),css=getComputedStyle(document.documentElement),C=n=>css.getPropertyValue(n),F=face()
  const l=G.map((x,i)=>[x,i]).filter(([,i])=>gaugeOn.has(i)&&!(state.source==='car'&&BENCH_ONLY.includes(i)));if(!l.length)return
  let n=1,best=0;for(let k=1;k<=l.length;k++){const s=Math.min(w/k,h/Math.ceil(l.length/k)/.92);if(s>best){best=s;n=k}}
  const R=Math.ceil(l.length/n),cw=w/n,ch=h/R,r=Math.min(cw,ch/.92)*.4,a0=.75*Math.PI,sweep=1.5*Math.PI
  l.forEach(([x,],k)=>{const cx=(k%n+.5)*cw,cy=(Math.floor(k/n)+.5)*ch+r*.08,[lo,hi]=x[4],v=state.frame?x[2](state.frame):null,ok=typeof v==='number'&&Number.isFinite(v),t=ok?Math.max(0,Math.min(1,(v-lo)/(hi-lo))):0,W=Math.max(4,r*.13)
    g.lineWidth=W;g.lineCap='butt';g.strokeStyle=C('--line');g.beginPath();g.arc(cx,cy,r,a0,a0+sweep);g.stroke()
    if(x[5]!==undefined){g.strokeStyle=C('--bad');g.beginPath();g.arc(cx,cy,r,a0+sweep*(x[5]-lo)/(hi-lo),a0+sweep);g.stroke()}
    if(ok){g.strokeStyle=hue(x[0]);g.beginPath();g.arc(cx,cy,r,a0,a0+sweep*t);g.stroke();const a=a0+sweep*t;g.strokeStyle=C('--ink');g.lineWidth=3;g.beginPath();g.moveTo(cx+Math.cos(a)*(r-W),cy+Math.sin(a)*(r-W));g.lineTo(cx+Math.cos(a)*(r+W*.6),cy+Math.sin(a)*(r+W*.6));g.stroke()}
    g.textAlign='center';g.fillStyle=C('--ink');g.font=`600 ${Math.max(13,r*.44)}px ${F}`;g.fillText(ok?v.toFixed(x[3]).replace(/^-(?=[0.]*$)/,''):'—',cx,cy+r*.08)
    g.fillStyle=C('--soft');g.font=`${Math.max(10.5,Math.min(13,r*.22))}px ${F}`;g.fillText(x[1],cx,cy+r*.46);g.fillText(x[0],cx,cy+r*.98)})
}
let n=0
deskCal=()=>sides(side);deskHas=id=>seen(id)
deskTick=()=>{n++;sides((k,id)=>{apart(k);sideLive(k,id)});if(n%2)return;if(seen('dials'))dials();if(seen('chart')){const b=$('miniChart').parentElement;if(b.clientHeight>60)chart($('miniChart'),b.clientWidth,b.clientHeight,CH.slice(0,Math.max(2,Math.min(5,Math.floor(b.clientHeight/62)))))}}
window.sidesShown=()=>sides(side)
})()
