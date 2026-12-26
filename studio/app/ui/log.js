'use strict';(()=>{
// The log page: live, saved with the project, or a CSV file; a second log over the first; zoom, a selection with figures, and the log laid out on a map.
// Rows: time, rpm, load, AFR, spark, throttle, coolant, torque, battery, mark, air kg/h.
const LIVE='live',HEAD='Time_s,RPM,Load_m[sg],AFR_model,Spark_deg,TPS_pct,Coolant_C,Torque_model_Nm,Battery_V'
let A={id:LIVE,name:'Сейчас',d:[]},B=null,shift=0,win=null,sel=null,cur=null,lay='time',on=new Set([0,1,2,3,4,5,8]),files=[],names=[],busy='',drag=null
try{const l=JSON.parse(store.get('logCh','null'));if(Array.isArray(l)&&l.length)on=new Set(l.filter(i=>CH[i]))}catch{}
const label=n=>{const m=n.match(/^(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)(\d\d)/);return m?`${+m[3]}.${m[2]}, ${m[4]}:${m[5]}:${m[6]}`:n}
/** A log written by this program. Anything else is refused with a reason. */
function parse(text,name){
  const l=text.replace(/^\uFEFF/,'').trim().split(/\r?\n/),src=l[0]?.match(/^source=(.+)$/)?.[1];if(!src||!RegExp('^'+HEAD).test(l[1]))throw Error('Это не журнал Motronic Studio.')
  const cols=l[1].split(','),mark=cols.indexOf('Mark'),air=cols.indexOf('Air_kgh'),d=l.slice(2).map(r=>{const c=r.split(','),x=c.slice(0,9).map(v=>v===''||!Number.isFinite(+v)?null:+v);if(x[3]!==null&&x[3]>=25)x[3]=null;x.push(mark>0&&c[mark]?+c[mark]:0,air>0&&c[air]?+c[air]:null);return x}).filter(r=>r[0]!==null)
  if(d.length<2)throw Error('В журнале нет записей.');const t0=d[0][0];for(const r of d)r[0]-=t0;return{name,d,text,car:src.startsWith('CAR'),block:src.replace(/^(CAR_ZERO_CAL_KLINE|CAR_FACTORY_KLINE|VIRTUAL_12MHZ)_/,'').replace(/ .*/,'')}}
async function load(id){if(!id)return null;if(id===LIVE)return{id,name:'Сейчас',d:[]};const f=files.find(f=>f.id===id);if(f)return f;const r=await fetch('/api/logs/get?name='+encodeURIComponent(id),{headers:{'X-Key':KEY}});if(!r.ok)throw Error('Лог не читается.');return{id,...parse(await r.text(),label(id))}}
async function lists(){
  names=await api('logs');const opt=(v,t)=>el('option',{value:v,textContent:t}),all=[...files.map(f=>opt(f.id,f.name)),...names.map(n=>opt(n,'запись '+label(n)))]
  $('logA').replaceChildren(opt(LIVE,'сейчас, последние 70 секунд'),...all);$('logA').value=A.id;$('logB').replaceChildren(opt('','ничего'),...all.map(o=>o.cloneNode(true)));$('logB').value=B?.id||''
}
const reset=()=>{win=null;sel=null;cur=null;busy=''}
$('logA').onchange=act(async()=>{logNew&&='keep';A=await load($('logA').value);reset();if(A.id===LIVE){B=null;$('logB').value=''}});$('logB').onchange=act(async()=>{B=await load($('logB').value);shift=0;if(B)align(true);busy=''})
$('logOpen').onclick=()=>$('logFile').click()
$('logTune').onclick=act(async()=>{if(A.id===LIVE)throw Error('Сначала выберите запись в списке «Показать» или откройте файл.');if(A.id.startsWith('file:')){tuneFiles.set(A.name,A.text);tuneFrom='f:'+A.name}else tuneFrom=A.id;tuneRange=sel?[...sel]:[0,1e9];go('auto');await tuneLists();await tuneByLog()})
$('logFile').onchange=act(async e=>{const f=e.target.files[0];e.target.value='';if(!f)return;if(f.size>40<<20)throw Error('Файл слишком большой.');const x={id:'file:'+f.name,...parse(await f.text(),f.name)};files=files.filter(y=>y.id!==x.id);files.push(x);logNew&&='keep';if(A.id===LIVE){A=x;reset()}else{B=x;shift=0;align(true)}await lists();if(x.block!==block.id)toast(`Журнал от другого блока: ${x.block}.`)})
/** Put two runs together by the moment the pedal goes down. */
function align(quiet){const t=d=>d.find((r,i)=>i>3&&r[5]>70&&d[i-1][5]<=70)?.[0],a=t(A.d),b=B&&t(B.d);if(a===undefined||b===undefined||b===null){if(!quiet)toast('В одном из журналов нет полного газа.');return}shift=a-b;busy=''}
const data=()=>A.id===LIVE?rollRows().map((r,i,l)=>[r[0]-l[0][0],...r.slice(1),0,typeof roll[i].airGs==='number'?roll[i].airGs*3.6:null]):A.d
/** Channels that were switched on and have anything to show: a car sends no torque, and without a wideband there is no mixture. */
const filled=q=>q.has??=new Set(CH.map((c,i)=>q.d.some(r=>typeof r[c[2]]==='number')?i:-1))
function shownCh(d){const h=A.id===LIVE?filled({d}):filled(A),b=B?filled(B):h,l=[...on].filter(i=>h.has(i)||b.has(i)).sort((x,y)=>x-y);[...$('logCh').children].forEach((x,i)=>{const no=d.length>1&&!h.has(i)&&!b.has(i);x.classList.toggle('none',no);x.title=no?'В этой записи таких данных нет':''});return(l.length?l:[...on]).map(i=>CH[i])}
// ---- acceleration: every stretch of full throttle with rising speed, and how long it took between two speeds
const PULL=[3000,6000].map((v,i)=>+store.get('pull'+i,v)||v)
function pulls(q){if(q.pulls)return q.pulls;const d=q.d,o=[]
  for(let i=0;i<d.length;i++){if(!(d[i][5]>75&&d[i][1]>800))continue;let j=i,top=i;while(j+1<d.length&&d[j+1][5]>75&&d[j+1][0]-d[j][0]<1.5){j++;if(d[j][1]>d[top][1]+30)top=j}if(d[top][1]-d[i][1]>=700)o.push({a:i,b:top});i=j}
  return q.pulls=o}
function took(d,p,lo,hi){const when=v=>{for(let i=p.a+1;i<=p.b;i++)if(d[i-1][1]<v&&d[i][1]>=v)return d[i-1][0]+(v-d[i-1][1])/(d[i][1]-d[i-1][1])*(d[i][0]-d[i-1][0]);return null},a=when(lo),b=when(hi);return a===null||b===null?null:b-a}
const pullBox=el('div',{id:'pulls'})
function drawPulls(){const list=[A,B].filter(q=>q&&q.d.length);if(A.id===LIVE||!list.some(q=>pulls(q).length)){pullBox.replaceChildren();return pullBox}
  const step=q=>(q.d.at(-1)[0]-q.d[0][0])/q.d.length,put=i=>el('input',{type:'number',min:1000,max:8000,step:100,value:PULL[i],ariaLabel:i?'до, об/мин':'от, об/мин',onchange:e=>{PULL[i]=+e.target.value||PULL[i];store.set('pull'+i,PULL[i]);busy=''}})
  pullBox.replaceChildren(el('h2',{textContent:'Разгон на полном газу'}),el('p',{className:'pullRange'},'от ',put(0),' до ',put(1),' об/мин'),el('table',{},...list.flatMap((q,k)=>pulls(q).slice(0,12).map((p,n)=>{const t=took(q.d,p,...PULL),o=k?shift:0,f=step(q)<.05?2:1
    return el('tr',{},el('td',{},el('button',{className:'link',textContent:(k?'второй, ':'')+`${n+1}-й, на ${(q.d[p.a][0]+o).toFixed(0)} с`,title:'Показать этот участок',onclick:()=>{const a=q.d[p.a][0]+o,b=q.d[p.b][0]+o;win=[Math.max(0,a-.5),b+.5];clamp();sel=null;busy=''}})),el('td',{textContent:t===null?`${Math.round(q.d[p.a][1]/100)*100}–${Math.round(q.d[p.b][1]/100)*100}`:t.toFixed(f)+' с',className:t===null?'muted':'',title:t===null?'Разгон не захватил весь этот промежуток, показаны его обороты':''}))}))),
    ...list.some(q=>step(q)>.2)?[el('p',{className:'muted',textContent:'Запись редкая, время примерное. Точнее всего быстрый режим, 100 раз в секунду.'})]:[]);return pullBox}
const at=(d,t)=>{let a=0,b=d.length-1;if(t<d[0][0]-.3||t>d[b][0]+.3)return null;while(a<b){const m=a+b>>1;if(d[m][0]<t)a=m+1;else b=m}return a&&Math.abs(d[a-1][0]-t)<Math.abs(d[a][0]-t)?d[a-1]:d[a]}
const num1=(v,d)=>typeof v==='number'?v.toFixed(d).replace(/^-(?=[0.]*$)/,''):'—'
let X=null,T=null
function draw(){$('chart').dataset.id=A.id;
  const cv=$('chart'),w=$('logTime').clientWidth-284,h=$('logTime').clientHeight,d=data();if(w<100||h<60)return;const live=A.id===LIVE,key=[w,h,A.id,B?.id,shift,win,sel,cur,[...on],document.documentElement.dataset.theme,live?d.length+':'+(d.at(-1)?.[0]||0)+state.seq:''].join('|');if(key===busy)return;busy=key
  const g=fit(cv,w,h),css=getComputedStyle(document.documentElement),C=n=>css.getPropertyValue(n);g.font='13px "Segoe UI",sans-serif';side(d);if(d.length<2){g.fillStyle=C('--soft');g.fillText('Пока нет данных. Запустите двигатель на стенде, подключитесь к машине или откройте записанный журнал.',8,24);X=null;return}
  const end=d[d.length-1][0],[a,b]=win||[0,end],L=150,list=shownCh(d),H=(h-24)/list.length;X=t=>L+(t-a)/(b-a||1)*(w-L-10);T=x=>a+(x-L)/(w-L-10)*(b-a)
  const cut=q=>q.filter((r,i)=>r[0]>=a-.5&&r[0]<=b+.5),da=cut(d),db=B?cut(B.d.map(r=>[r[0]+shift,...r.slice(1)])):[]
  if(sel){g.fillStyle=C('--veil');g.fillRect(X(sel[0]),0,X(sel[1])-X(sel[0]),h-22)}
  list.forEach(([n,u,k,dec],j)=>{const y=j*H,vs=[...da,...db].map(r=>r[k]).filter(v=>typeof v==='number');g.strokeStyle=C('--line');g.lineWidth=1;g.beginPath();g.moveTo(0,y+H);g.lineTo(w,y+H);g.stroke();g.textAlign='left';g.fillStyle=C('--soft');g.fillText(n,4,y+17);g.fillText(u,4,y+33);if(!vs.length){g.fillText('нет данных',L+8,y+17);return}
    let lo=vs.reduce((m,v)=>Math.min(m,v)),hi=vs.reduce((m,v)=>Math.max(m,v));if(k===3){lo=Math.min(lo,12);hi=Math.max(hi,15)}if(hi-lo<1){lo-=.5;hi+=.5}
    g.textAlign='right';g.fillText(hi.toFixed(dec),L-8,y+15);g.fillText(lo.toFixed(dec),L-8,y+H-5);g.save();g.beginPath();g.rect(L,y,w-L,H);g.clip()
    const line=(q,c,wd)=>{g.strokeStyle=c;g.lineWidth=wd;g.beginPath();let pen=0;const st=Math.max(1,Math.floor(q.length/2500));for(let i=0;i<q.length;i+=st){const v=q[i][k];if(typeof v!=='number'||pen&&q[i][0]-pen>1.5){pen=0;if(typeof v!=='number')continue}g[pen?'lineTo':'moveTo'](X(q[i][0]),y+H-5-(v-lo)/(hi-lo)*(H-12));pen=q[i][0]||1e-9}g.stroke()}
    line(db,C('--warn'),1.6);line(da,C('--acc'),1.9);g.restore()})
  g.textAlign='center';for(const r of da)if(r[9]){g.strokeStyle=C('--ok');g.lineWidth=1.5;g.beginPath();g.moveTo(X(r[0]),0);g.lineTo(X(r[0]),h-22);g.stroke();g.fillStyle=C('--ok');g.fillText('метка '+r[9],Math.max(L+30,Math.min(w-30,X(r[0]))),12)}
  if(cur!==null&&cur>=a&&cur<=b){g.strokeStyle=C('--ink');g.lineWidth=1;g.beginPath();g.moveTo(X(cur),0);g.lineTo(X(cur),h-22);g.stroke()}
  g.fillStyle=C('--soft');const stp=[.5,1,2,5,10,20,30,60,120,300,600].find(s=>(b-a)/s<=9)||1200;for(let t=Math.ceil(a/stp)*stp;t<=b;t+=stp)g.fillText(t<60?t.toFixed(stp<1?1:0)+' с':`${Math.floor(t/60)}:${String(Math.round(t%60)).padStart(2,'0')}`,X(t),h-6)
}
/** Figures on the right: under the cursor, or min, mean and max of the selection. */
function side(d){
  const s=$('logSide'),two=!!B,list=shownCh(d),row=(...c)=>el('tr',{},...c.map((x,i)=>el(i?'td':'td',{textContent:x}))),kids=[]
  const range=(q,k,o=0)=>{const v=q.filter(r=>r[0]+o>=sel[0]&&r[0]+o<=sel[1]).map(r=>r[k]).filter(v=>typeof v==='number');return v.length?[v.reduce((a,b)=>Math.min(a,b)),v.reduce((a,b)=>a+b)/v.length,v.reduce((a,b)=>Math.max(a,b))]:[null,null,null]}
  if(sel&&d.length){kids.push(el('h2',{textContent:`Выделено ${(sel[1]-sel[0]).toFixed(1)} с`}),el('table',{},el('tr',{},...['','мин','среднее','макс'].map(t=>el('th',{textContent:t}))),...list.flatMap(([n,,k,dec])=>{const a=range(d,k);return[row(n,...a.map(v=>num1(v,dec))),...two?[row('второй',...range(B.d,k,shift).map(v=>num1(v,dec)))]:[]]})),el('button',{textContent:'Приблизить',onclick:()=>{win=[...sel];sel=null}}))}
  const r=cur!==null&&d.length?at(d,cur):null,q=cur!==null&&two?at(B.d,cur-shift):null
  if(r)kids.push(el('h2',{textContent:`На ${cur.toFixed(1)} с`}),el('table',{},...two?[el('tr',{},...['',A.name,'второй','разница'].map(t=>el('th',{textContent:t})))]:[],...list.map(([n,,k,dec])=>row(n,num1(r[k],dec),...two?[num1(q?.[k],dec),typeof r[k]==='number'&&typeof q?.[k]==='number'?(r[k]-q[k]>0?'+':'')+num1(r[k]-q[k],dec):'—']:[]))),el('button',{textContent:'Показать на карте',title:'Ячейка топлива, где мотор был в этот момент',onclick:()=>toMap(r)}))
  if(two)kids.push(el('div',{className:'tools'},el('button',{textContent:'Совместить по разгону',title:'По моменту, когда нажали полный газ',onclick:()=>align(false)}),el('button',{textContent:'◂',title:'Второй раньше, Ctrl+←',onclick:()=>{shift-=.1}}),el('button',{textContent:'▸',title:'Второй позже, Ctrl+→',onclick:()=>{shift+=.1}})),el('p',{className:'muted',textContent:`Оранжевая линия: ${B.name}, сдвиг ${shift.toFixed(1)} с.`}))
  kids.push(drawPulls())
  if(win)kids.push(el('button',{textContent:'Показать целиком',onclick:()=>{win=null}}))
  kids.push(el('p',{className:'muted',textContent:'Колесо приближает. Протяните мышью, чтобы сдвинуть, с Shift: чтобы выделить участок. Щелчок закрепляет точку.'}));s.replaceChildren(...kids)
}
const cv=$('chart'),clamp=()=>{const e=data().at(-1)?.[0]||0;if(!win)return;const l=Math.min(e,Math.max(.5,win[1]-win[0]));win[0]=Math.max(0,Math.min(e-l,win[0]));win[1]=win[0]+l;if(l>=e)win=null}
cv.addEventListener('wheel',e=>{if(!T||A.id===LIVE)return;e.preventDefault();const t=T(e.offsetX),end=data().at(-1)[0],[a,b]=win||[0,end],k=e.deltaY>0?1.25:.8;win=[t-(t-a)*k,t+(b-t)*k];clamp()},{passive:false})
cv.onpointerdown=e=>{if(!T)return;cv.setPointerCapture(e.pointerId);drag={x:e.offsetX,t:T(e.offsetX),win:win?[...win]:null,sel:e.shiftKey,moved:false}}
cv.onpointermove=e=>{if(!T)return;if(!drag){if(!pinned)cur=Math.max(0,T(e.offsetX));return}
  if(Math.abs(e.offsetX-drag.x)>4)drag.moved=true;if(!drag.moved)return;if(drag.sel){const t=T(e.offsetX);sel=[Math.max(0,Math.min(drag.t,t)),Math.max(drag.t,t)]}else if(drag.win){const d=(e.offsetX-drag.x)*(drag.win[1]-drag.win[0])/(cv.clientWidth-160);win=[drag.win[0]-d,drag.win[1]-d];clamp()}}
let pinned=false
cv.onpointerup=e=>{if(drag&&!drag.moved){const t=Math.max(0,T(e.offsetX));pinned=!pinned||Math.abs(t-cur)>.05;cur=t;if(!e.shiftKey)sel=null}drag=null};cv.onpointerleave=()=>{if(!pinned&&!drag)cur=null}
addEventListener('keydown',e=>{if(page==='log'&&B&&e.ctrlKey&&(e.key==='ArrowLeft'||e.key==='ArrowRight')){e.preventDefault();shift+=e.key==='ArrowLeft'?-.1:.1}})

// ---- the log on a map
const kindOf=r=>r[5]>75?/полный газ/:r[5]<1.5?/холостой ход/:/обычная езда/,fits=(m,r)=>/полный газ/.test(m.title)?r[5]>75:/холостой ход/.test(m.title)?r[5]<1.5:/обычная езда/.test(m.title)?r[5]>=1.5&&r[5]<=75:true
const axisOf=m=>m.axes.map(a=>{const t=ax(a).t;return{k:t.startsWith('Обороты')?1:t.startsWith('Нагрузка')?2:0,v:a.raw.map(x=>+ax(a).f(x))}})
function cellOf(m,axes,r){const i=axes.map(a=>{const v=r[a.k];if(typeof v!=='number')return-1;let b=0;for(let j=1;j<a.v.length;j++)if(Math.abs(a.v[j]-v)<Math.abs(a.v[b]-v))b=j;return b});return i.includes(-1)?-1:i.length>1?i[0]*m.cols+i[1]:i[0]}
const MODES=['холостой ход','обычная езда','полный газ'],modeOf=r=>r[5]>75?2:r[5]<1.5?0:1
const usable=()=>maps.filter(m=>m.main&&m.scale&&/^(Топливо|Угол зажигания): (холостой|обычная|полный)/.test(m.title)&&axisOf(m).every(a=>a.k))
function toMap(r){const m=usable().find(m=>m.title.startsWith('Топливо')&&kindOf(r).test(m.title));if(!m)return toast('Для этого блока карта не найдена.');const c=cellOf(m,axisOf(m),r);showCell(m,c)}
function showCell(m,c){pick(m);go('tune');for(let y=0;y<V.R;y++)for(let x=0;x<V.C;x++)if(V.idx(y,x)===c)setSel(y,x)}
let tableKey=''
function table2(){
  const l=usable(),s=$('logMap'),ids=l.map(m=>m.id).join();if(s.dataset.k!==block.id+ids){s.dataset.k=block.id+ids;const w=s.value;s.replaceChildren(el('option',{value:'',textContent:'по режиму езды'}),...l.map(m=>el('option',{value:m.id,textContent:m.title})));s.value=w;if(s.selectedIndex<0)s.value=''}
  // While a recording is being made the table shows all of it, not only the last 70 seconds.
  const alive=A.id===LIVE,d=alive&&state.recording&&tape.length>1?tape.map(logRow):data(),what=$('logWhat').value,time=[0,0,0],inside=r=>!sel||r[0]>=sel[0]&&r[0]<=sel[1]
  for(let i=1;i<d.length;i++)if(d[i][1]>=400&&inside(d[i]))time[modeOf(d[i])]+=Math.min(1.5,d[i][0]-d[i-1][0])
  const mode=s.value?-1:alive&&d.length?modeOf(d.at(-1)):time.indexOf(Math.max(...time)),m=s.value?l.find(m=>String(m.id)===s.value):l.find(m=>m.title.startsWith(what==='4'?'Угол':'Топливо')&&m.title.includes(MODES[mode]))||l[0],k=[A.id,B?.id,m?.id,what,sel,alive?Math.floor(state.seq/(d.length>4000?20:5)):'',state.recording,document.documentElement.dataset.theme,swapped].join('|');if(k===tableKey)return;tableKey=k
  if(!m){$('logTableInfo').textContent='Для этого блока карты с оборотами и нагрузкой неизвестны.';$('logGrid').replaceChildren();return}
  const last=alive?d.at(-1):null,v=view(m),axes=axisOf(m),sum=q=>{const n=new Array(cells(m)).fill(0),t=n.slice();q.forEach((r,i)=>{if(sel&&(r[0]<sel[0]||r[0]>sel[1])||r[1]<400)return;let w=r;if(what==='3'){const lag=.07+480/Math.max(600,r[1]);let j=i;while(j>0&&r[0]-q[j][0]<lag)j--;w=q[j];if(typeof r[3]!=='number'||r[3]>18)return}else if(what==='4'&&typeof r[4]!=='number')return;if(!fits(m,w))return;const c=cellOf(m,axes,w);if(c<0)return;n[c]++;t[c]+=what==='n'?1:r[+what]});return{n,t}}
  const a=sum(d),b=B?sum(B.d):null,val=c=>a.n[c]?what==='n'?a.n[c]:a.t[c]/a.n[c]:null,vb=c=>b&&b.n[c]>=3&&a.n[c]>=3?what==='n'?b.n[c]:b.t[c]/b.n[c]:null,all=a.n.map((_,c)=>val(c)).filter(x=>x!==null),lo=Math.min(...all),hi=Math.max(...all)
  const own=MODES.findIndex(x=>m.title.includes(x)),none=!d.length?'Пока нет данных. ':time[own]<1?`Здесь пусто: режима «${MODES[own]}» в записи нет. `:what==='3'&&!d.some(r=>typeof r[3]==='number')?'Здесь пусто: смеси в записи нет, для неё нужен широкополосный зонд. ':'Здесь пусто: подходящих замеров пока нет, во время отсечки и торможения мотором смесь не считается. '
  $('logTableInfo').textContent=(s.value?'':`Карта «${m.title}». `)+(all.length?`Заполнено ячеек: ${all.length} из ${cells(m)}. `:none)+(d.length?`${alive?state.recording?'С начала записи':'За последние 70 секунд':'В записи'}: ${MODES.map((x,i)=>`${x} ${time[i].toFixed(0)} с`).join(', ')}. `:'')+(b?'Мелко: разница со вторым журналом. ':'')+(what==='3'?'Задержка лямбды учтена. Синее богаче, красное беднее 14,7. ':'')+(all.length?'Бледные ячейки: меньше трёх замеров. ':'')+'Щелчок открывает ячейку карты.'
  const here=last&&last[1]>=400&&fits(m,last)?cellOf(m,axes,last):-1,head=el('tr',{},el('th',{textContent:v.row?shortUnit(v.row):''})),body=el('tbody');for(let c=0;c<v.C;c++)head.append(el('th',{textContent:ax(v.col).f(v.col.raw[c])}))
  for(let r=0;r<v.R;r++){const tr=el('tr',{},el('th',{textContent:v.row?ax(v.row).f(v.rowRaw(r)):''}));for(let c=0;c<v.C;c++){const i=v.idx(r,c),x=val(i),y=vb(i),td=el('td',{onclick:()=>showCell(m,i)});if(i===here)td.classList.add('here');if(x!==null){td.append(x.toFixed(what==='n'?0:1));if(b&&y!==null)td.append(el('small',{textContent:(x-y>0?'+':'')+(x-y).toFixed(what==='n'?0:1)}));td.style.background=what==='3'?heat(Math.max(0,Math.min(1,.5+(x-14.7)/5))):heat(hi>lo?(x-lo)/(hi-lo):.5);td.title=`Замеров: ${a.n[i]}`;td.classList.toggle('few',a.n[i]<3)}tr.append(td)}body.append(tr)}
  $('logGrid').replaceChildren(el('thead',{},head),body);$('logGrid').style.maxWidth=v.C<8?v.C*110+64+'px':''
}
$('logMap').onchange=$('logWhat').onchange=()=>{tableKey=''}
for(const b of document.querySelectorAll('[data-lv]'))b.onclick=()=>{show_(b.dataset.lv)}
function show_(v){lay=v;for(const b of document.querySelectorAll('[data-lv]'))b.setAttribute('aria-pressed',b.dataset.lv===v);$('logTime').hidden=v!=='time';$('logTable').hidden=v!=='map';$('logCh').hidden=v!=='time';$('logMapBox').hidden=v!=='map';busy=tableKey=''}
$('logCh').replaceChildren(...CH.map((c,i)=>{const b=el('button',{textContent:c[0],onclick:()=>{if(on.has(i)&&on.size>1)on.delete(i);else on.add(i);b.setAttribute('aria-pressed',on.has(i));store.set('logCh',JSON.stringify([...on]))}});b.setAttribute('aria-pressed',on.has(i));return b}))
show_('time')
let was='',wasBlock='',taping=false
logTick=async()=>{
  const k=(state.file?.project||'')+block.id;if(k!==was){const own=A.id.startsWith('file:')&&(!was||wasBlock===block.id);was=k;wasBlock=block.id;if(!own){A={id:LIVE,name:'Сейчас',d:[]};B=null;reset()}else if(B&&!B.id.startsWith('file:'))B=null;await lists()} // a file opened by hand stays when a project appears
  if(state.recording&&!taping&&A.id!==LIVE){A={id:LIVE,name:'Сейчас',d:[]};B=null;reset();$('logA').value=LIVE;$('logB').value='';tableKey=''} // a new recording is what the user wants to see
  taping=state.recording;const first=$('logA').options[0];if(first){const t=state.recording?'сейчас, идёт запись':'сейчас, последние 70 секунд';if(first.textContent!==t)first.textContent=t}
  if(logNew){ // shown at once, unless the user has chosen another recording since it was made
    let mine=logNew==='keep';const seen=A;logNew=false;await lists();if(names[0]){const x=await load(names[0]);mine||=A!==seen;if(!mine){A=x;reset();$('logA').value=A.id}toast('Запись сохранена в проекте.')}}
  $('csv').hidden=A.id===LIVE||A.id.startsWith('file:');$('csv').href='/api/logs/get?k='+KEY+'&name='+encodeURIComponent(A.id)
  if(lay==='time')draw();else table2()}
})()
