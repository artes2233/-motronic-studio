'use strict';(()=>{
// The log page: live, saved with the project, or a CSV file; a second log over the first; zoom, a selection with figures, and the log laid out on a map.
// Rows: time, rpm, load, AFR, spark, throttle, coolant, torque, battery, mark, air kg/h, how far the ECU holds the worst cylinder back because of knock, VANOS on (1), off (0) or unknown, injection ms, code of the air meter, correction by the oxygen sensor %, flags of the ECU, volts of the oxygen sensor.
const full=f=>[...logRow(f),0,typeof f.airGs==='number'?f.airGs*3.6:null,Array.isArray(f.knock)?Math.max(...f.knock):null,f.vanos??null,f.cut?0:f.fuelWord>0?f.fuelWord/(mass()||old17()?1000:500):null,f.adc?.[0]>=0?f.adc[0]:null,typeof f.trim==='number'?f.trim:null,null,typeof f.lambdaVolt==='number'?f.lambdaVolt:null,typeof f.corr==='number'&&Number.isFinite(f.corr)?f.corr:null] // 18: the correction of 413, the M3 and the V8 as their output chip gets it
const LIVE='live',HEAD='Time_s,RPM,Load_(?:m[sg]|raw),AFR_model,Spark_deg,TPS_pct,Coolant_C,Torque_model_Nm,Battery_V(?:,|$)'
let A={id:LIVE,name:'Сейчас',d:[]},B=null,shift=0,win=null,sel=null,cur=null,lay='time',on=new Set([0,1,2,3,4,5,8]),files=[],names=[],busy='',drag=null
try{const l=JSON.parse(store.get('logCh','null'));if(Array.isArray(l)&&l.length)on=new Set(l.filter(i=>CH[i]))}catch{}
const label=n=>{const m=n.match(/^(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)(\d\d)/);return m?`${+m[3]}.${m[2]}, ${m[4]}:${m[5]}:${m[6]}`:n}
/** A log written by this program. Anything else is refused with a reason. */
function parse(text,name){
  const l=text.replace(/^\uFEFF/,'').trim().split(/\r?\n/),src=l[0]?.match(/^source=(.+)$/)?.[1];if(!src||!RegExp('^'+HEAD).test(l[1]))throw Error('Это не журнал Motronic Studio.')
  const cols=l[1].split(','),mark=cols.indexOf('Mark'),air=cols.indexOf('Air_kgh'),kn=cols.indexOf('Knock_deg'),va=cols.indexOf('VANOS'),fw=cols.indexOf('FuelWord'),fc=cols.indexOf('FuelCut'),ma=cols.indexOf('MAF_adc'),tr=cols.indexOf('Lambda_trim_pct'),fl=cols.indexOf('ECU_flags'),lv=cols.indexOf('Lambda_V'),co=cols.indexOf('Fuel_corr_pct'),nt=cols.indexOf('Fuel_net_us'),er=cols.indexOf('ECU_RPM'),us=/_(ms4[01]|m1[37]_)/.test(src)?1000:500,num=(c,i)=>i>0&&c[i]?+c[i]:null,d=l.slice(2).map(r=>{const c=r.split(','),x=c.slice(0,9).map(v=>v===''||!Number.isFinite(+v)?null:+v);if(x[3]!==null&&x[3]>=25)x[3]=null;x.push(mark>0&&c[mark]?+c[mark]:0,num(c,air),num(c,kn),num(c,va),c[fc]==='1'?0:num(c,fw)/us||null,num(c,ma),num(c,tr),num(c,fl),num(c,lv),num(c,co),nt>0&&c[nt]?+c[nt]/1000:null,num(c,er));return x}).filter(r=>r[0]!==null)
  if(d.length<2)throw Error('В журнале нет записей.');const t0=d[0][0];for(const r of d)r[0]-=t0;return{name,d,text,t0,unit:cols[2].slice(5),mixed:/(?:^| )cal=MIXED(?: |$)/.test(src),ride:/ ride=1/.test(src),run:src.match(/ run=([0-9a-f]+)/)?.[1]||'',car:src.startsWith('CAR'),block:src.match(/^(?:CAR_ZERO_CAL_KLINE|CAR_FACTORY_KLINE|VIRTUAL_12MHZ)_([^\s]+)(?:\s|$)/)?.[1]||''}}
// A recording's profile and load units describe the measurements; the currently open file only describes its maps.
const currentUnit=()=>mass()?'mg':old17()?'raw':'ms',unitOf=q=>q?.id===LIVE?currentUnit():q?.unit
const mapMismatch=q=>block.id==='ms45_4570lg23_ref'?'Справочный LG23: связь записи с картами не подтверждена.':block.calibrationOnly?'В этом файле только калибровки, нет подтверждённого источника рабочего положения карты.':block.id.startsWith('402_')?'Для 402 связь между записью и картами ещё не подтверждена. Сопоставление с картами недоступно.':!q||q.id===LIVE?'':q.mixed?'Калибровки менялись во время записи. Сопоставление с одной картой и автонастройка недоступны.':q.block!==block.id?`Журнал от другого блока: ${q.block||'неизвестного'} (открыт ${block.id}). Сопоставление с картами недоступно.`:q.unit!==currentUnit()?'В журнале другие единицы нагрузки. Сопоставление с картами недоступно.':''
const channels=()=>{const u=unitOf(A);return CH.map(c=>c[2]===2?[c[0],({ms:'мс',mg:'мг/ход',raw:'число ЭБУ'}[u]||'неизвестно'),2,u==='ms'?2:0]:c)}
const compareUnits=q=>!q||unitOf(q)===unitOf(A)
async function load(id){if(!id)return null;if(id===LIVE)return{id,name:'Сейчас',d:[]};const f=files.find(f=>f.id===id);if(f)return f;const r=await fetch('/api/logs/get?name='+encodeURIComponent(id),{headers:{'X-Key':KEY}});if(!r.ok)throw Error('Лог не читается.');return{id,...parse(await r.text(),label(id))}}
async function lists(){
  names=await api('logs');const opt=(v,t)=>el('option',{value:v,textContent:t}),all=[...files.map(f=>opt(f.id,f.name)),...names.map(n=>opt(n,'запись '+label(n)))]
  $('logA').replaceChildren(opt(LIVE,'сейчас, последние 70 секунд'),...all);$('logA').value=A.id;$('logB').replaceChildren(opt('','ничего'),...all.map(o=>o.cloneNode(true)));$('logB').value=B?.id||''
}
const reset=()=>{win=null;sel=null;cur=null;busy=tableKey=''}
$('logA').onchange=act(async()=>{logNew&&='keep';A=await load($('logA').value);logPick=wasRec&&A.id!==LIVE;reset();if(A.id===LIVE||!compareUnits(B)){if(A.id!==LIVE&&B)toast('Журналы имеют разные единицы нагрузки; наложение отключено.');B=null;$('logB').value=''}});$('logB').onchange=act(async()=>{const q=await load($('logB').value);if(!compareUnits(q)){$('logB').value=B?.id||'';throw Error('Журналы имеют разные единицы нагрузки. Откройте их по отдельности.')}B=q;shift=0;if(B)align(true);busy=''})
$('logOpen').onclick=()=>$('logFile').click();for(const id of['logTune','logEngine','logRide','csv'])$(id).addEventListener('click',()=>setTimeout(()=>$('logDo').open=false))
$('logTune').onclick=act(async()=>{if(A.id===LIVE)throw Error('Сначала выберите запись в списке «Показать» или откройте файл.');if(mapMismatch(A))throw Error(mapMismatch(A));if(A.id.startsWith('file:')){tuneFiles.set(A.name,A.text);tuneFrom='f:'+A.name}else tuneFrom=A.id;tuneRange=sel?[...sel]:[0,1e9];go('auto');await tuneLists();await tuneByLog()})
// ---- the engine of the car on the bench, and its trip once more
const past=()=>{if(A.id===LIVE)throw Error('Сначала выберите запись в списке «Показать» или откройте файл.');if(mapMismatch(A))throw Error(mapMismatch(A));return A}
const makeEngine=async()=>{const x=past();if(!x.car)throw Error('Мотор снимается только с записи, сделанной на машине.');apply(await api('bench/engine',{csv:x.text,name:x.name}))}
$('logEngine').onclick=act(async()=>{await makeEngine();toast('Мотор стенда теперь ведёт себя как в этой записи.')})
let trip=''
$('logRide').onclick=act(async()=>{const x=past();if(!state.bench.own)await makeEngine();trip=x.id;apply(await api('bench/ride',{csv:x.text,name:x.name,from:sel?sel[0]:0,to:sel?sel[1]:1e9}))})
let benchKey=''
async function benchBox(){
  const b=state.bench,r=b.ride,can=!!state.file?.block.full,box=$('logBench');$('logEngine').hidden=!can||!!mapMismatch(A)||A.id!==LIVE&&!A.car;$('logRide').hidden=!can||!!mapMismatch(A);$('logRide').disabled=!!r?.running
  if(r&&!r.running&&r.name&&trip){const id=trip;trip='';await lists();if(A.id===id){B=await load(r.name);shift=B.t0-A.t0;busy='';$('logB').value=r.name}}
  const key=JSON.stringify([can,b.own,r]);if(key===benchKey)return;benchKey=key;box.hidden=!can||!b.own&&!r;if(box.hidden)return
  const list=t=>el('ul',{},...t.map(x=>el('li',{textContent:x}))),kids=[]
  if(r?.running)kids.push(el('div',{className:'tools'},el('progress',{max:1,value:r.done}),el('span',{textContent:`Еду на стенде по записи «${r.from}»: ${Math.round(r.done*100)} %`}),el('button',{textContent:'Остановить',onclick:act(async()=>apply(await api('bench/ride/stop',{})))})))
  else if(r?.error)kids.push(el('p',{className:'warnText',textContent:'Поездка на стенде прервалась: '+r.error}))
  else if(r?.say.length)kids.push(el('b',{textContent:'Поездка на стенде с открытой прошивкой'}),list(r.say),el('p',{className:'muted',textContent:'Она сохранена в проекте как запись и показана поверх. Смесь на полном газу это расчёт: штатная лямбда там ничего не говорит.'}))
  if(b.own)kids.push(el('details',{open:!r},el('summary',{textContent:`Мотор стенда снят с записи «${b.own.from}»`}),list(b.own.say),el('button',{textContent:'Вернуть обычный мотор',onclick:act(async()=>apply(await api('bench/engine',{csv:'',name:''})))})))
  box.replaceChildren(...kids)
}
async function openLog(f,first){if(!f)return;if(f.size>40<<20)throw Error('Файл слишком большой.');const x={id:'file:'+f.name,...parse(await f.text(),f.name)};files=files.filter(y=>y.id!==x.id);files.push(x);logNew&&='keep';if(first||A.id===LIVE){A=x;logPick=wasRec;if(first){B=null;shift=0}reset()}else if(compareUnits(x)){B=x;shift=0;align(true)}else{await lists();throw Error('Журналы имеют разные единицы нагрузки. Файл доступен в списке «Показать».')}await lists();if(mapMismatch(x))toast(mapMismatch(x))}
$('logFile').onchange=act(async e=>{const f=e.target.files[0];e.target.value='';await openLog(f)})
/** Put two runs together by the moment the pedal goes down. */
function align(quiet){if(quiet&&(A.ride||B?.ride)){shift=B.t0-A.t0;busy='';return} // a trip repeated on the bench has the clock of its recording
  const t=d=>d.find((r,i)=>i>3&&r[5]>70&&d[i-1][5]<=70)?.[0],a=t(A.d),b=B&&t(B.d);if(a===undefined||b===undefined||b===null){if(!quiet)toast('В одном из журналов нет полного газа.');return}shift=a-b;busy=''}
const data=()=>A.id===LIVE?roll.map(f=>{const r=full(f);r[0]-=roll[0].t;return r}):A.d
/** Channels that were switched on and have anything to show: a car sends no torque, and without a wideband there is no mixture. */
const filled=q=>q.has??=new Set(CH.map((c,i)=>q.d.some(r=>typeof r[c[2]]==='number')?i:-1))
function shownCh(d){const h=A.id===LIVE?filled({d}):filled(A),b=B?filled(B):h,l=[...on].filter(i=>h.has(i)||b.has(i)).sort((x,y)=>x-y);[...$('logCh').children].forEach((x,i)=>{const no=d.length>1&&!h.has(i)&&!b.has(i);x.classList.toggle('none',no);x.title=no?'В этой записи таких данных нет':''});const ch=channels();return(l.length?l:[...on]).map(i=>ch[i])}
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
  const cv=$('chart'),w=cv.parentElement.clientWidth,h=cv.parentElement.clientHeight,d=data();if(w<100||h<60)return;const live=A.id===LIVE,key=[w,h,A.id,B?.id,shift,win,sel,cur,[...on],look,live?d.length+':'+(d.at(-1)?.[0]||0)+state.seq:''].join('|');if(key===busy)return;busy=key
  const g=fit(cv,w,h),css=getComputedStyle(document.documentElement),C=n=>css.getPropertyValue(n);g.font='13px '+face();side(d);if(d.length<2){g.fillStyle=C('--soft');{let y=24,line='';for(const x of 'Пока нет данных. Запустите двигатель на стенде, подключитесь к машине или откройте записанный журнал.'.split(' ')){if(g.measureText(line+x).width>w-20){g.fillText(line,8,y);y+=20;line=''}line+=x+' '}g.fillText(line,8,y)}X=null;return}
  const end=d[d.length-1][0],[a,b]=win||[0,end],L=150,all=shownCh(d),list=all.slice(0,Math.max(1,Math.floor((h-24)/26))),H=(h-24)/list.length,low=H<44;X=t=>L+(t-a)/(b-a||1)*(w-L-10);T=x=>a+(x-L)/(w-L-10)*(b-a)
  const cut=q=>q.filter((r,i)=>r[0]>=a-.5&&r[0]<=b+.5),da=cut(d),db=B?cut(B.d.map(r=>[r[0]+shift,...r.slice(1)])):[]
  if(sel){g.fillStyle=C('--veil');g.fillRect(X(sel[0]),0,X(sel[1])-X(sel[0]),h-22)}
  list.forEach(([n,u,k,dec],j)=>{const y=j*H,vs=[...da,...db].map(r=>r[k]).filter(v=>typeof v==='number');g.strokeStyle=C('--line');g.lineWidth=1;g.beginPath();g.moveTo(0,y+H);g.lineTo(w,y+H);g.stroke();g.textAlign='left';g.fillStyle=C('--soft');g.fillText(n,4,y+17);if(!low)g.fillText(u,4,y+33);if(!vs.length){g.fillText('нет данных',L+8,y+17);return}
    let lo=vs.reduce((m,v)=>Math.min(m,v)),hi=vs.reduce((m,v)=>Math.max(m,v));if(k===3){lo=Math.min(lo,12);hi=Math.max(hi,15)}if(hi-lo<1){lo-=.5;hi+=.5}
    g.textAlign='right';if(low){const v=(cur!==null&&at(d,cur)||d[d.length-1])[k];g.fillText(num1(v,dec),L-8,y+17)}else{g.fillText(hi.toFixed(dec),L-8,y+15);g.fillText(lo.toFixed(dec),L-8,y+H-5)}g.save();g.beginPath();g.rect(L,y,w-L,H);g.clip()
    const line=(q,c,wd)=>{g.strokeStyle=c;g.lineWidth=wd;g.beginPath();let pen=0;const st=Math.max(1,Math.floor(q.length/2500));for(let i=0;i<q.length;i+=st){const v=q[i][k];if(typeof v!=='number'||pen&&q[i][0]-pen>1.5){pen=0;if(typeof v!=='number')continue}g[pen?'lineTo':'moveTo'](X(q[i][0]),y+H-5-(v-lo)/(hi-lo)*(H-12));pen=q[i][0]||1e-9}g.stroke()}
    line(db,C('--warn'),1.6);line(da,hue(n),1.9);g.restore()})
  g.textAlign='center';for(const r of da)if(r[9]){g.strokeStyle=C('--ok');g.lineWidth=1.5;g.beginPath();g.moveTo(X(r[0]),0);g.lineTo(X(r[0]),h-22);g.stroke();g.fillStyle=C('--ok');g.fillText('метка '+r[9],Math.max(L+30,Math.min(w-30,X(r[0]))),12)}
  if(cur!==null&&cur>=a&&cur<=b){g.strokeStyle=C('--ink');g.lineWidth=1;g.beginPath();g.moveTo(X(cur),0);g.lineTo(X(cur),h-22);g.stroke()}
  g.fillStyle=C('--soft');const stp=[.5,1,2,5,10,20,30,60,120,300,600].find(s=>(b-a)/s<=9)||1200;for(let t=Math.ceil(a/stp)*stp;t<=b;t+=stp)g.fillText(t<60?t.toFixed(stp<1?1:0)+' с':`${Math.floor(t/60)}:${String(Math.round(t%60)).padStart(2,'0')}`,X(t),h-6)
}
/** Figures on the right: under the cursor, or min, mean and max of the selection. */
function side(d){
  const s=$('logSide'),two=!!B,list=shownCh(d),row=(...c)=>el('tr',{},...c.map((x,i)=>el(i?'td':'td',{textContent:x}))),kids=[]
  const range=(q,k,o=0)=>{const v=q.filter(r=>r[0]+o>=sel[0]&&r[0]+o<=sel[1]).map(r=>r[k]).filter(v=>typeof v==='number');return v.length?[v.reduce((a,b)=>Math.min(a,b)),v.reduce((a,b)=>a+b)/v.length,v.reduce((a,b)=>Math.max(a,b))]:[null,null,null]}
  if(mapMismatch(A))kids.push(el('p',{className:'warnText',textContent:mapMismatch(A)}))
  if(sel&&d.length){kids.push(el('h2',{textContent:`Выделено ${(sel[1]-sel[0]).toFixed(1)} с`}),el('table',{},el('tr',{},...['','мин','среднее','макс'].map(t=>el('th',{textContent:t}))),...list.flatMap(([n,,k,dec])=>{const a=range(d,k);return[row(n,...a.map(v=>num1(v,dec))),...two?[row('второй',...range(B.d,k,shift).map(v=>num1(v,dec)))]:[]]})),el('button',{textContent:'Приблизить',onclick:()=>{win=[...sel];sel=null}}))}
  const r=cur!==null&&d.length?at(d,cur):null,q=cur!==null&&two?at(B.d,cur-shift):null
  if(r)kids.push(el('h2',{textContent:`На ${cur.toFixed(1)} с`}),el('table',{},...two?[el('tr',{},...['',A.name,'второй','разница'].map(t=>el('th',{textContent:t})))]:[],...list.map(([n,,k,dec])=>row(n,num1(r[k],dec),...two?[num1(q?.[k],dec),typeof r[k]==='number'&&typeof q?.[k]==='number'?(r[k]-q[k]>0?'+':'')+num1(r[k]-q[k],dec):'—']:[]))),...mapMismatch(A)?[]:[el('button',{textContent:'Показать на карте',title:'Ячейка топлива, где мотор был в этот момент',onclick:()=>toMap(r)})])
  if(two)kids.push(el('div',{className:'tools'},el('button',{textContent:'Совместить по разгону',title:'По моменту, когда нажали полный газ',onclick:()=>align(false)}),el('button',{textContent:'◂',title:'Второй раньше, Ctrl+←',onclick:()=>{shift-=.1}}),el('button',{textContent:'▸',title:'Второй позже, Ctrl+→',onclick:()=>{shift+=.1}})),el('p',{className:'muted',textContent:`Оранжевая линия: ${B.name}, сдвиг ${shift.toFixed(1)} с.`}))
  kids.push(drawPulls())
  if(win)kids.push(el('button',{textContent:'Показать целиком',onclick:()=>{win=null}}))
  kids.push(el('p',{className:'muted',textContent:'Колесо приближает. Протяните мышью, чтобы сдвинуть, с Shift: чтобы выделить участок. Щелчок закрепляет точку.'}));s.replaceChildren(...kids)
}
/** For the replay and the study: what is shown now, the cursor, the chosen stretch. */
window.journal={full,sourceChanged:()=>{if(A.id===LIVE){reset();pinned=false}},open:f=>openLog(f,true),show:(a,b)=>{win=[a,b];sel=null;clamp();busy=''},get:()=>A,live:()=>A.id===LIVE,data,sel:()=>sel,mark:t=>{cur=t;pinned=t!==null},usable:()=>usable(),channels,mapMismatch:()=>mapMismatch(A),axisOf:m=>axisOf(m),cellOf:(...a)=>cellOf(...a),fits:(m,r)=>fits(m,r),showCell:(m,c)=>showCell(m,c),toLive:act(async()=>{$('logA').value=LIVE;await $('logA').onchange()})}
const cv=$('chart'),clamp=()=>{const e=data().at(-1)?.[0]||0;if(!win)return;const l=Math.min(e,Math.max(.5,win[1]-win[0]));win[0]=Math.max(0,Math.min(e-l,win[0]));win[1]=win[0]+l;if(l>=e)win=null}
cv.addEventListener('wheel',e=>{if(!T||A.id===LIVE)return;e.preventDefault();const t=T(e.offsetX),end=data().at(-1)[0],[a,b]=win||[0,end],k=e.deltaY>0?1.25:.8;win=[t-(t-a)*k,t+(b-t)*k];clamp()},{passive:false})
cv.onpointerdown=e=>{if(!T)return;cv.setPointerCapture(e.pointerId);drag={x:e.offsetX,t:T(e.offsetX),win:win?[...win]:null,sel:e.shiftKey,moved:false}}
cv.onpointermove=e=>{if(!T)return;if(!drag){if(!pinned)cur=Math.max(0,T(e.offsetX));return}
  if(Math.abs(e.offsetX-drag.x)>4)drag.moved=true;if(!drag.moved)return;if(drag.sel){const t=T(e.offsetX);sel=[Math.max(0,Math.min(drag.t,t)),Math.max(drag.t,t)]}else if(drag.win){const d=(e.offsetX-drag.x)*(drag.win[1]-drag.win[0])/(cv.clientWidth-160);win=[drag.win[0]-d,drag.win[1]-d];clamp()}}
let pinned=false
cv.onpointerup=e=>{if(drag&&!drag.moved){const t=Math.max(0,T(e.offsetX));pinned=!pinned||Math.abs(t-cur)>.05;cur=t;if(A.id!==LIVE)replay.seek(t);else stepsAt(pinned&&roll.length?{run:state.run,t:roll[0].t+t,say:`Выбранный момент, ${(roll.at(-1).t-roll[0].t-t).toFixed(0)} с назад`}:null);if(!e.shiftKey)sel=null}drag=null};cv.onpointerleave=()=>{if(!pinned&&!drag)cur=null}
addEventListener('keydown',e=>{if(seen('log')&&B&&e.ctrlKey&&(e.key==='ArrowLeft'||e.key==='ArrowRight')){e.preventDefault();shift+=e.key==='ArrowLeft'?-.1:.1}})

// ---- the log on a map
const kindOf=r=>r[5]>75?/полный газ/:r[5]<1.5?/холостой ход/:/обычная езда/,camOf=m=>/VANOS включён/.test(m.title)?1:/VANOS выключен/.test(m.title)?0:null,fits=(m,r)=>typeof r[12]==='number'&&camOf(m)!==null&&camOf(m)!==r[12]?false:/полный газ/.test(m.title)?r[5]>75:/холостой ход/.test(m.title)?r[5]<1.5:/обычная езда/.test(m.title)?r[5]>=1.5&&r[5]<=75:true
const axisOf=m=>m.axes.map(a=>{const t=ax(a).t;return{k:t.startsWith('Обороты')?1:t.startsWith('Нагрузка')?2:0,v:a.raw.map(x=>+ax(a).f(x))}})
function cellOf(m,axes,r){const i=axes.map(a=>{const v=r[a.k];if(typeof v!=='number')return-1;let b=0;for(let j=1;j<a.v.length;j++)if(Math.abs(a.v[j]-v)<Math.abs(a.v[b]-v))b=j;return b});return i.includes(-1)?-1:i.length>1?i[0]*m.cols+i[1]:i[0]}
const MODES=['холостой ход','обычная езда','полный газ'],modeOf=r=>r[5]>75?2:r[5]<1.5?0:1
const usable=()=>mapMismatch(A)?[]:maps.filter(m=>m.main&&m.scale&&/^(Топливо|Угол зажигания): (холостой|обычная|полный)|^Топливо: время|^Угол зажигания(, VANOS|$)/.test(m.title)&&axisOf(m).every(a=>a.k))
function toMap(r){if(mapMismatch(A))return toast(mapMismatch(A));const m=usable().find(m=>m.title.startsWith('Топливо')&&(kindOf(r).test(m.title)||/время/.test(m.title)));if(!m)return toast('Для этого блока карта не найдена.');const c=cellOf(m,axisOf(m),r);showCell(m,c)}
function showCell(m,c){if(mapMismatch(A))return toast(mapMismatch(A));if(!maps.includes(m)||!Number.isInteger(c)||c<0||c>=cells(m))return toast('Рабочая ячейка не определена.');pick(m);go('tune');for(let y=0;y<V.R;y++)for(let x=0;x<V.C;x++)if(V.idx(y,x)===c)setSel(y,x)}
let tableKey=''
function table2(){
  const l=usable(),s=$('logMap'),ids=l.map(m=>m.id).join(),mismatch=mapMismatch(A);s.disabled=$('logWhat').disabled=!!mismatch;if(s.dataset.k!==block.id+ids){s.dataset.k=block.id+ids;const w=s.value;s.replaceChildren(el('option',{value:'',textContent:'по режиму езды'}),...l.map(m=>el('option',{value:m.id,textContent:m.title})));s.value=w;if(s.selectedIndex<0)s.value=''}
  if(mismatch){const k='incompatible:'+A.id+'|'+mismatch;if(k===tableKey)return;tableKey=k;$('logTableInfo').textContent=mismatch;$('logGrid').replaceChildren();tuneBox(null);return}
  // While a recording is being made the table shows all of it, not only the last 70 seconds.
  const alive=A.id===LIVE,d=alive&&state.recording&&tape.length>1?tape.map(full):data(),what=$('logWhat').value,time=[0,0,0],inside=r=>!sel||r[0]>=sel[0]&&r[0]<=sel[1]
  for(let i=1;i<d.length;i++)if(d[i][1]>=400&&inside(d[i]))time[modeOf(d[i])]+=Math.min(1.5,d[i][0]-d[i-1][0])
  const cam=m=>camOf(m)===null||!d.length||(d.at(-1)[12]??camOf(m))===camOf(m),mode=s.value?-1:alive&&d.length?modeOf(d.at(-1)):time.indexOf(Math.max(...time)),m=s.value?l.find(m=>String(m.id)===s.value):(q=>q.find(m=>m.title.includes(MODES[mode])&&cam(m))||q.find(cam))(l.filter(m=>m.title.startsWith(what==='4'||what==='5'?'Угол':'Топливо')))||l[0],k=[block.id,A.id,B?.id,B?.block,B?.unit,m?.id,what,sel,alive?Math.floor(state.seq/(d.length>4000?20:5)):'',state.recording,document.documentElement.dataset.theme,swapped].join('|');if(k===tableKey)return;tableKey=k
  if(!m){$('logTableInfo').textContent='Для этого блока карты с оборотами и нагрузкой неизвестны.';$('logGrid').replaceChildren();tuneBox(null);return}
  const last=alive?d.at(-1):null,v=view(m),axes=axisOf(m),sum=q=>{const n=new Array(cells(m)).fill(0),t=n.slice();q.forEach((r,i)=>{if(sel&&(r[0]<sel[0]||r[0]>sel[1])||r[1]<400)return;let w=r;if(what==='3'){const lag=.07+480/Math.max(600,r[1]);let j=i;while(j>0&&r[0]-q[j][0]<lag)j--;w=q[j];if(typeof r[3]!=='number'||r[3]>18)return}else if(what==='4'&&typeof r[4]!=='number'||what==='5'&&typeof r[11]!=='number')return;if(!fits(m,w))return;const c=cellOf(m,axes,w);if(c<0)return;n[c]++;t[c]+=what==='n'?1:what==='5'?r[11]:r[+what]});return{n,t}}
  const a=sum(d),b=B&&!mapMismatch(B)?sum(B.d):null,val=c=>a.n[c]?what==='n'?a.n[c]:a.t[c]/a.n[c]:null,vb=c=>b&&b.n[c]>=3&&a.n[c]>=3?what==='n'?b.n[c]:b.t[c]/b.n[c]:null,all=a.n.map((_,c)=>val(c)).filter(x=>x!==null),lo=Math.min(...all),hi=Math.max(...all)
  const own=MODES.findIndex(x=>m.title.includes(x)),none=!d.length?'Пока нет данных. ':time[own]<1?`Здесь пусто: режима «${MODES[own]}» в записи нет. `:what==='3'&&!d.some(r=>typeof r[3]==='number')?'Здесь пусто: смеси в записи нет, для неё нужен широкополосный зонд. ':what==='5'&&!block.proto.knock?'У этого блока нет датчиков детонации: он её не слышит и угол по ней не убирает. ':'Здесь пусто: подходящих замеров пока нет, во время отсечки и торможения мотором смесь не считается. '
  $('logTableInfo').textContent=(s.value?'':`Карта «${m.title}». `)+(all.length?`Заполнено ячеек: ${all.length} из ${cells(m)}. `:none)+(d.length?`${alive?state.recording?'С начала записи':'За последние 70 секунд':'В записи'}: ${MODES.map((x,i)=>`${x} ${time[i].toFixed(0)} с`).join(', ')}. `:'')+(b?'Мелко: разница со вторым журналом. ':B?'Второй журнал от другого блока или с другими единицами; на карту не наложен. ':'')+(what==='3'?'Задержка лямбды учтена. Синее богаче, красное беднее 14,7. ':'')+(all.length?'Бледные ячейки: меньше трёх замеров. ':'')+'Щелчок открывает ячейку карты.'
  tuneBox(what==='5'?d:null)
  const here=last&&last[1]>=400&&fits(m,last)?cellOf(m,axes,last):-1,head=el('tr',{},el('th',{textContent:v.row?shortUnit(v.row):''})),body=el('tbody');for(let c=0;c<v.C;c++)head.append(el('th',{textContent:ax(v.col).f(v.col.raw[c])}))
  for(let r=0;r<v.R;r++){const tr=el('tr',{},el('th',{textContent:v.row?ax(v.row).f(v.rowRaw(r)):''}));for(let c=0;c<v.C;c++){const i=v.idx(r,c),x=val(i),y=vb(i),td=el('td',{onclick:()=>showCell(m,i)});if(i===here)td.classList.add('here');if(x!==null){td.append(x.toFixed(what==='n'?0:1));if(b&&y!==null)td.append(el('small',{textContent:(x-y>0?'+':'')+(x-y).toFixed(what==='n'?0:1)}));td.style.background=what==='3'?heat(Math.max(0,Math.min(1,.5+(x-14.7)/5))):what==='5'?x>0?heat(.5+.5*Math.min(1,x/Math.max(6,hi))):'':heat(hi>lo?(x-lo)/(hi-lo):.5);td.title=`Замеров: ${a.n[i]}`;td.classList.toggle('few',a.n[i]<3)}tr.append(td)}body.append(tr)}
  $('logGrid').replaceChildren(el('thead',{},head),body);$('logGrid').style.maxWidth=v.C<8?v.C*110+64+'px':''
}
// ---- the spark maps after the knock control: where the ECU held the spark back, the map gets the same, and the ECU has nothing left to do there. It never adds spark: silence is no proof of a reserve.
const KMAX=6,KMIN=.6,KALL=12 // degrees at a time, what counts, and how far from the opened file in all: the ECU remembers a knock for a while, and a chain of corrections would go too far
let kNew=null,kUsed=new Set
/** For every spark map of driving and full throttle: cell -> how much later. The worst cylinder decides. Cells of a higher load at the same speed that nobody drove through get as much: there it only knocks more. The other neighbours get half. */
function knockPlan(d){
  const out=[];let spans=0;for(let i=1;i<d.length;i++)if(d[i][1]>=1200&&d[i][11]>0)spans+=Math.min(1.5,d[i][0]-d[i-1][0])
  for(const m of maps.filter(m=>m.main&&m.scale&&/^Угол зажигания(: (обычная|полный)|, VANOS|$)/.test(m.title)&&axisOf(m).every(a=>a.k))){
    const axes=axisOf(m),n=new Array(cells(m)).fill(0),t=n.slice(),sec=n.slice()
    d.forEach((r,i)=>{if(!i||r[1]<1200||typeof r[11]!=='number'||!fits(m,r)||sel&&(r[0]<sel[0]||r[0]>sel[1]))return;const c=cellOf(m,axes,r);if(c<0)return;n[c]++;t[c]+=r[11];sec[c]+=Math.min(1.5,r[0]-d[i-1][0])})
    const cut=n.map((k,c)=>k>=4&&sec[c]>=.3&&t[c]/k>=KMIN?Math.min(KMAX,t[c]/k):0);if(!cut.some(x=>x))continue
    const wide=cut.map((x,c)=>{const r=Math.floor(c/m.cols),q=c%m.cols;let most=0;for(const[a,b]of[[r-1,q],[r+1,q],[r,q-1],[r,q+1]])if(a>=0&&a<m.rows&&b>=0&&b<m.cols)most=Math.max(most,cut[a*m.cols+b]);return Math.max(x,most/2)})
    const byLoad=axes.findIndex(a=>a.k===2);if(byLoad>=0&&axes.length>1){const L=byLoad?m.cols:m.rows,O=byLoad?m.rows:m.cols,at=(o,l)=>byLoad?o*m.cols+l:l*m.cols+o,up=axes[byLoad].v[0]<=axes[byLoad].v.at(-1);for(let o=0;o<O;o++)for(let q=1,most=0;q<L;q++){const l=up?q:L-1-q,b=at(o,up?l-1:l+1),c=at(o,l);most=cut[b]||(n[b]>=4?0:most);if(n[c]<4)wide[c]=Math.max(wide[c],most)}}
    const k=m.scale.k,steps=wide.map((x,c)=>Math.max(0,Math.min(Math.round(KMAX/Math.abs(k)),Math.ceil(x/Math.abs(k)-.25),Math.round(KALL/Math.abs(k)-(rd(orig,m,c)-rd(cal,m,c))*Math.sign(k)))));if(!steps.some(x=>x))continue;out.push({m,steps,worst:Math.max(...steps)*Math.abs(k),count:steps.filter(x=>x>0).length})}
  return{list:out,seconds:spans}}
const deg1=x=>x.toFixed(2).replace(/0$/,'').replace('.',',')+'°'
function tuneBox(d){
  const box=$('knockTune');box.hidden=!d||!block.proto.knock;if(box.hidden){kNew=null;return}
  const alive=A.id===LIVE,known=d.filter(r=>typeof r[11]==='number'),kids=[],used=!alive&&kUsed.has(A.id)
  if(!known.length)kids.push(el('p',{textContent:'В этой записи нет данных о детонации. Запишите новую: программа читает, на сколько ЭБУ отодвинул искру каждому цилиндру.'}))
  else if(alive&&!state.recording)kids.push(el('p',{className:'muted',textContent:'Чтобы поправить угол, запишите поездку или прогон на стенде: кнопка записи внизу.'}))
  else if(used)kids.push(el('p',{textContent:'По этой записи угол уже поправлен. ЭБУ помнит старый откат и отпускает его примерно на градус в секунду на том же режиме. Проедьте его ещё раз и только потом делайте новую запись.'}))
  else{const p=knockPlan(d),deep=Math.max(...known.map(r=>r[11]));kNew=p.list
    if(!p.list.length)kids.push(el('p',{textContent:deep>0?maps.some(m=>m.main&&/^Угол/.test(m.title)&&m.scale&&Array.from({length:cells(m)},(_,c)=>(rd(orig,m,c)-rd(cal,m,c))*m.scale.k).some(x=>x>KALL-.8))?`Против открытого файла убрано уже ${KALL}°, дальше программа не предлагает. Ищите причину: бензин, смесь, температура, датчик.`:'Откат был слишком короткий, чтобы по нему править карту.':'Отката в записи нет, угол менять не нужно. Запас это не доказывает: добавлять угол по этим данным нельзя.'}))
    else kids.push(el('p',{},`ЭБУ держал искру позже ${p.seconds.toFixed(0)} с, до ${deg1(deep)}. Предлагаю убрать столько же в картах: `,p.list.map(x=>`«${x.m.title.replace('Угол зажигания: ','')}» ячеек ${x.count}, до −${deg1(x.worst)}`).join('; ')+'.'),
      el('div',{className:'tools'},el('button',{className:'primary',id:'knockGo',textContent:'Убрать угол',onclick:act(applyKnock)}),el('span',{className:'muted',textContent:'По самому слабому цилиндру, не больше 6° за раз. Где нагрузка ещё выше, столько же, остальным соседям половина.'})),
      el('p',{className:'muted',textContent:'Сначала исключите другие причины: бедная смесь, горячий впуск, плохой бензин, шум клапанов или обвеса.'}))}
  box.replaceChildren(...kids)}
async function applyKnock(){
  if(mapMismatch(A))throw Error(mapMismatch(A));if(!kNew?.length||!kNew.every(x=>maps.includes(x.m)))return;const e=[],all=kNew
  for(const{m,steps}of all){const n=step(m),o=m.addr-calStart,old=cal.slice(o,o+cells(m)*n),next=old.slice(),down=m.scale.k>0?-1:1;steps.forEach((x,i)=>{if(!x)return;const v=Math.max(0,Math.min(limit(m),rd(cal,m,i)+down*x));next[i*n]=v&255;if(n===2)next[i*n+1]=v>>8})
    e.push({addr:m.addr,expected:hex(old),next:hex(next)})}
  takeCal(await api('patch',e));if(A.id===LIVE)tape=[];else kUsed.add(A.id);kNew=null;tableKey='';toast('Угол убран одним шагом. Отмена: Ctrl+Z.')}
$('logMap').onchange=$('logWhat').onchange=()=>{tableKey=''}
for(const b of document.querySelectorAll('[data-lv]'))b.onclick=()=>{show_(b.dataset.lv)}
function show_(v){lay=v;for(const b of document.querySelectorAll('[data-lv]'))b.setAttribute('aria-pressed',b.dataset.lv===v);$('logTime').hidden=v!=='time';$('logTable').hidden=v!=='map';$('logCh').hidden=v!=='time';$('logMapBox').hidden=v!=='map';busy=tableKey=''}
$('logCh').replaceChildren(...CH.map((c,i)=>{const b=el('button',{textContent:c[0],onclick:()=>{if(on.has(i)&&on.size>1)on.delete(i);else on.add(i);b.setAttribute('aria-pressed',on.has(i));store.set('logCh',JSON.stringify([...on]));chAll()}});b.setAttribute('aria-pressed',on.has(i));return b}))
const chAll=()=>{const all=$('logCh').classList.contains('all'),n=CH.length-on.size;$('logChAll').textContent=all?'Только выбранные':n?`Ещё ${n}`:''};$('logChAll').onclick=()=>{$('logCh').classList.toggle('all');chAll()};chAll()
show_('time')
let was='',wasBlock='',taping=false
logTick=async()=>{
  const k=(state.file?.project||'')+block.id;if(k!==was){const own=A.id.startsWith('file:')&&(!was||wasBlock===block.id);was=k;wasBlock=block.id;if(!own){A={id:LIVE,name:'Сейчас',d:[]};B=null;reset()}else if(B&&!B.id.startsWith('file:'))B=null;await lists()} // a file opened by hand stays when a project appears
  if(state.recording&&!taping&&A.id!==LIVE){A={id:LIVE,name:'Сейчас',d:[]};B=null;reset();$('logA').value=LIVE;$('logB').value='';tableKey=''} // a new recording is what the user wants to see
  taping=state.recording;const first=$('logA').options[0];if(first){const t=state.recording?'сейчас, идёт запись':'сейчас, последние 70 секунд';if(first.textContent!==t)first.textContent=t}
  if(logNew){ // shown at once, unless the user has chosen another recording since it was made
    let mine=logNew==='keep';const seen=A;logNew=false;await lists();if(names[0]){const x=await load(names[0]);mine||=A!==seen;if(!mine){A=x;reset();$('logA').value=A.id;if(!compareUnits(B)){B=null;$('logB').value='';shift=0}}toast('Запись сохранена в проекте.')}}
  $('logTune').disabled=!!mapMismatch(A);$('csv').hidden=A.id===LIVE||A.id.startsWith('file:');$('csv').href='/api/logs/get?k='+KEY+'&name='+encodeURIComponent(A.id)
  await benchBox();const saved=names.length+files.length;$('logBBox').hidden=!B&&saved<2;$('logDo').hidden=A.id===LIVE;$('logChAll').hidden=lay!=='time';noRec($('logNone'),!saved&&A.id===LIVE&&!state.recording&&state.source==='none'&&data().length<2);if($('log').classList.contains('empty')){busy='';return}
  if(lay==='time')draw();else table2()}
})()
