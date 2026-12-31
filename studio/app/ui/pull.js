'use strict'
// The dyno: torque and power at full throttle of the maps that are open now, over the file as it was opened or over an earlier pull, with BMW's own two figures beside them.
// The pulls themselves run in the program (Core/Pull.cs), each in a virtual ECU of its own: neither the running bench nor the car is touched.
;(()=>{
let V=null,rev=null,of='',hover=null,drawn='',told='',S={road:false,with:'open'};try{const s=JSON.parse(store.get('pull','null'));if(s)S={road:!!s.road,with:s.with==='none'?'none':'open'}}catch{}
const HP=1.35962,hp=r=>r.nm*r.rpm/9549*HP,f=(v,d=0)=>v.toFixed(d).replace('.',',').replace(/^-/,'−'),diff=(v,d=0)=>+v.toFixed(d)===0?'0':(v>0?'+':'')+f(v,d),clock=t=>new Date(t).toTimeString().slice(0,5)
const mode=()=>+S.road,runs=()=>V?V.runs.filter(r=>r.road===S.road):[]
/** What is shown: the pull with the maps of this moment, or else the last one, and what it is laid over. */
function shown(){
  const l=runs(),a=l.find(r=>r.key===V.key[mode()])||[...l].sort((x,y)=>x.time<y.time?-1:1).at(-1)||null,b=S.with==='none'||!a?null:S.with==='open'?l.find(r=>r.kind==='open'&&r!==a):l.find(r=>r.id===S.with&&r!==a)
  return{a,b:b||null,old:!!a&&a.key!==V.key[mode()]}}
const at=(run,rpm)=>{const l=run.rows,i=l.findIndex(r=>r.rpm>=rpm);if(i<0||l[0].rpm>rpm)return null;if(l[i].rpm===rpm)return l[i];const a=l[i-1],b=l[i],k=(rpm-a.rpm)/(b.rpm-a.rpm);return Object.fromEntries(Object.keys(a).map(n=>[n,typeof a[n]==='number'&&typeof b[n]==='number'?a[n]+(b[n]-a[n])*k:null]))}
const best=(run,v)=>run.rows.reduce((m,r)=>v(r)>v(m)?r:m)
const nameOf=r=>r.kind==='open'?'файлом, каким его открыли':'прокаткой в '+clock(r.time)

function say(){
  const{a,b,old}=shown(),p=(t,c)=>el('p',{className:c||'',textContent:t}),o=[]
  if(!a)o.push(p('Кнопка «Прокатить» даёт полный газ на виртуальном моторе и рисует момент и мощность по оборотам. Правили карты: рядом появится линия файла, каким его открыли.','muted'))
  else{
    const m=best(a,r=>r.nm),q=best(a,hp);o.push(p(`Максимум: ${f(m.nm)} Н·м при ${m.rpm} и ${f(hp(q))} л. с. (${f(hp(q)/HP)} кВт) при ${q.rpm} об/мин. ${a.limit?`Отсечка ${a.limit}.`:'Отсечки до 7000 нет.'}`))
    if(b){const d=a.rows.map(r=>[r,at(b,r.rpm)]).filter(x=>x[1]).map(([r,x])=>[r.rpm,r.nm-x.nm]),up=d.reduce((s,x)=>x[1]>s[1]?x:s,[0,0]),dn=d.reduce((s,x)=>x[1]<s[1]?x:s,[0,0]),y=best(b,hp),z=best(b,r=>r.nm),t=[]
      if(up[1]>=.5)t.push(`больше всего прибавилось при ${up[0]}: ${diff(up[1])} Н·м`);if(dn[1]<=-.5)t.push(`больше всего пропало при ${dn[0]}: ${diff(dn[1])} Н·м`)
      o.push(p(`По сравнению с ${nameOf(b)}: ${t.length?`на максимуме ${diff(m.nm-z.nm)} Н·м и ${diff(hp(q)-hp(y))} л. с., ${t.join(', ')}.`:'тяга та же.'}`+(a.limit!==b.limit?` Отсечка там ${b.limit??'не найдена'}.`:'')))}
    if(old)o.push(p('Карты или детали стенда с тех пор менялись. Прокатите ещё раз.','warnText'))}
  if(old17()&&a?.rows.some(r=>r.afr>16.2))o.push(p('Местами смесь выходит бедной. Похоже, завод правил этими ячейками показания настоящего расходомера с заслонкой, а у стенда он ровный. По таким местам карту топлива не меняйте, для неё нужен замер на машине.','warnText'))
  if(V.factory){const x=V.factory;o.push(p(`Завод, ${x.name}: ${x.nm} Н·м при ${x.nmAt} и ${f(x.kw*HP)} л. с. (${x.kw} кВт) при ${x.kwAt} об/мин.${V.own?' Сейчас на стенде мотор, снятый с вашей записи.':''}`,'muted'))}
  $('plSay').replaceChildren(...o)}

const COL=[['Момент, Н·м',r=>r.nm,0],['Мощность, л. с.',hp,0],['Смесь',r=>r.afr,1],['Угол, °',r=>r.ign,1],['Впрыск, мс',r=>r.ms,1],['Форсунки заняты, %',r=>r.duty,0],['Воздух, кг/ч',r=>r.air,0],['Откат по детонации, °',r=>r.knock,1]]
/** The numbers lead back to the maps: a click on the spark or on the mixture opens the cell the ECU took it from. */
function open(r,spark){
  const l=journal.usable().filter(m=>m.title.startsWith(spark?'Угол':'Топливо')),m=l.find(m=>/полный газ/.test(m.title))||l.find(m=>/обычная езда|время/.test(m.title)&&!/VANOS/.test(m.title))||l[0];if(!m)return toast('Для этого блока карта не найдена.')
  journal.showCell(m,journal.cellOf(m,journal.axisOf(m),[0,r.rpm,r.load,r.afr,r.ign,100]))}
function table(){
  const{a,b}=shown(),t=$('plTable');if(!a){t.replaceChildren();return}const c=COL.filter(([n,v])=>a.rows.some(r=>v(r)!==null)&&(!n.startsWith('Откат')||a.rows.some(r=>r.knock>0)||b?.rows.some(r=>r.knock>0)))
  t.replaceChildren(el('thead',{},el('tr',{},el('th',{textContent:'об/мин'}),...c.map(x=>el('th',{textContent:x[0]})))),el('tbody',{},...a.rows.map(r=>{const o=b&&at(b,r.rpm),tr=el('tr',{},el('th',{textContent:r.rpm}),...c.map(([n,v,d])=>{const td=el('td'),x=v(r),s=el('span',{textContent:f(x??0,d)});td.append(s)
      if(o&&v(o)!==null&&Math.abs(x-v(o))>=.5*10**-d)td.append(el('small',{textContent:diff(x-v(o),d)}))
      if(n==='Смесь'||n.startsWith('Угол')){const spark=n!=='Смесь';td.replaceChild(el('button',{className:'link',textContent:s.textContent,title:spark?'Открыть ячейку угла, из которой ЭБУ это взял':'Открыть ячейку топлива, из которой ЭБУ это взял',onclick:act(async()=>open(r,spark))}),s)}
      if(n.startsWith('Форсунки')&&x>=90){td.classList.add('warnText');td.title='Форсунки открыты почти всё время, запаса нет'}return td}));tr.dataset.rpm=r.rpm;tr.onpointerenter=()=>{hover=r.rpm};return tr})))}

function chart(){
  const cv=$('plChart'),w=cv.parentElement.clientWidth,h=cv.parentElement.clientHeight;if(w<120||h<80)return;const g=fit(cv,w,h),css=getComputedStyle(document.documentElement),C=n=>css.getPropertyValue(n),{a,b}=shown(),F=V.factory
  const all=[a,b].filter(Boolean).flatMap(r=>r.rows.flatMap(x=>[x.nm,hp(x)])).concat(F?[F.nm,F.kw*HP]:[]),step=Math.max(...all,100)>320?100:50,top=Math.ceil((Math.max(...all,100)*1.06)/step)*step,L=46,R=14,T=12,B=30,X=v=>L+(v-1500)/5500*(w-L-R),Y=v=>h-B-v/top*(h-B-T)
  g.font='13px '+face();g.lineWidth=1;for(let v=0;v<=top;v+=step){g.strokeStyle=C('--line');g.beginPath();g.moveTo(L,Y(v));g.lineTo(w-R,Y(v));g.stroke();g.fillStyle=C('--soft');g.textAlign='right';g.fillText(v,L-7,Y(v)+4)}
  for(let v=1500;v<=7000;v+=w<520?1000:500){g.strokeStyle=C('--line');g.beginPath();g.moveTo(X(v),T);g.lineTo(X(v),h-B);g.stroke();g.fillStyle=C('--soft');g.textAlign=v===7000?'right':'center';g.fillText(v,v===7000?w-R+4:X(v),h-B+17)}
  const cT=hue('Момент'),cP=hue('Нагрузка')===cT?C('--warn'):hue('Нагрузка'),line=(run,v,c,dash)=>{g.strokeStyle=c;g.lineWidth=dash?1.8:2.8;g.globalAlpha=dash?.8:1;g.setLineDash(dash?[7,5]:[]);g.lineJoin='round';g.beginPath();run.rows.forEach((r,i)=>g[i?'lineTo':'moveTo'](X(r.rpm),Y(v(r))));g.stroke();g.setLineDash([]);g.globalAlpha=1}
  if(b){line(b,r=>r.nm,cT,true);line(b,hp,cP,true)}
  if(a){line(a,r=>r.nm,cT);line(a,hp,cP);const p=at(a,2500)||a.rows[0],q=at(a,3000)||a.rows[0];g.textAlign='left';g.fillStyle=cT;g.fillText('момент, Н·м',X(p.rpm)-30,Y(Math.max(p.nm,b&&at(b,p.rpm)?.nm||0))-16);g.fillStyle=cP;g.fillText('мощность, л. с.',X(q.rpm)+6,Y(Math.min(hp(q),b&&at(b,q.rpm)?hp(at(b,q.rpm)):1e9))+22)
    if(a.limit){g.strokeStyle=C('--soft');g.lineWidth=1;g.setLineDash([3,4]);g.beginPath();g.moveTo(X(a.limit),T);g.lineTo(X(a.limit),h-B);g.stroke();g.setLineDash([]);g.fillStyle=C('--soft');g.textAlign='right';g.fillText('отсечка',X(a.limit)-5,h-B-8)}}
  else{g.fillStyle=C('--soft');g.textAlign='center';g.fillText('Здесь будут момент и мощность',L+(w-L-R)/2,h/2)}
  if(F)for(const[x,y,c]of[[F.nmAt,F.nm,cT],[F.kwAt,F.kw*HP,cP]]){const u=X(x),v=Y(y);g.beginPath();g.moveTo(u,v-7);g.lineTo(u+7,v);g.lineTo(u,v+7);g.lineTo(u-7,v);g.closePath();g.fillStyle=C('--bg')||C('--panel');g.fill();g.strokeStyle=c;g.lineWidth=2.2;g.stroke()}
  const q=hover&&a&&at(a,hover);if(q){const o=b&&at(b,hover);g.strokeStyle=C('--ink');g.lineWidth=1;g.beginPath();g.moveTo(X(hover),T);g.lineTo(X(hover),h-B);g.stroke();for(const[v,c]of[[q.nm,cT],[hp(q),cP]]){g.fillStyle=c;g.beginPath();g.arc(X(hover),Y(v),4.5,0,7);g.fill()}
    const d=(x,y,k)=>o&&Math.abs(x-y)>=.5*10**-k?` (${diff(x-y,k)})`:'';$('plAt').textContent=`${hover} об/мин: ${f(q.nm)} Н·м${d(q.nm,o?.nm,0)}, ${f(hp(q))} л. с.${o?d(hp(q),hp(o),0):''}, смесь ${f(q.afr,1)}${d(q.afr,o?.afr,1)}, угол ${f(q.ign,1)}°${d(q.ign,o?.ign,1)}`}
  else $('plAt').textContent=F?'Ромбы: заводские цифры BMW. Наведите на график.':'Наведите на график.'
  for(const r of $('plTable').querySelectorAll('tr[data-rpm]'))r.classList.toggle('now',+r.dataset.rpm===hover)}

function picks(){
  $('plRoad').value=S.road?'1':'0';const s=$('plWith'),{a}=shown(),l=runs().filter(r=>r!==a&&r.kind!=='open');if(!['open','none'].includes(S.with)&&!l.some(r=>r.id===S.with))S.with='open'
  s.replaceChildren(el('option',{value:'open',textContent:'с файлом, каким его открыли'}),...l.map(r=>el('option',{value:r.id,textContent:'с прокаткой в '+clock(r.time)})),el('option',{value:'none',textContent:'ни с чем'}));s.value=S.with}
const show=()=>{picks();say();table();drawn='';chart()},keep=()=>{store.set('pull',JSON.stringify({road:S.road,with:S.with==='none'?'none':'open'}));show()}
$('plRoad').onchange=e=>{S.road=e.target.value==='1';keep()};$('plWith').onchange=e=>{S.with=e.target.value;keep()}
$('plGo').onclick=act(async()=>{apply(await api('pull?road='+S.road,{}))});$('plStop').onclick=act(async()=>{apply(await api('pull/stop',{}))})
$('plChart').onpointermove=e=>{const{a}=shown();if(!a)return;const w=$('plChart').clientWidth,v=1500+(e.offsetX-46)/(w-60)*5500;hover=a.rows.reduce((m,r)=>Math.abs(r.rpm-v)<Math.abs(m-v)?r.rpm:m,a.rows[0].rpm)};$('plChart').onpointerleave=()=>hover=null;$('plTable').onpointerleave=()=>hover=null

let busy=false
/** Every turn of the loop while the panel is in sight. */
pullTick=async()=>{
  if(!seen('pull')||!state.file)return;const j=state.bench?.pull,on=!!j?.running;$('plGo').hidden=on;$('plRun').hidden=!on;$('plGo').disabled=!state.file.block.bench;if(on)$('plBar').value=j.done
  if(j&&!on&&j.error&&told!==j.rev+j.error){told=j.rev+j.error;toast('Прокатка не удалась: '+j.error)}
  const k=[state.file.project,block.id,state.file.revision,JSON.stringify([state.bench.injectors,state.bench.maf,state.bench.shape,state.bench.opening,state.bench.volt,state.bench.litres,state.bench.sensor,state.bench.fuel,state.bench.broken,state.bench.own?.from]),on?'':j?.rev].join('|')
  if(k!==of&&!busy){busy=true;try{V=await api('pull');of=k;show()}finally{busy=false}}
  if(!V)return;const b=$('plChart').parentElement,d=[b.clientWidth,b.clientHeight,look,hover,of].join('|');if(d!==drawn){chart();drawn=d}}
})()
