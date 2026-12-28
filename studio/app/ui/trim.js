'use strict'
// Live corrections: the factory programs of Bosch add ten numbers, twelve on a V8, to what their tables say while the engine runs. Only on the bench. What turned out well is then written into the tables.
;(()=>{
let ZERO=[30,128,128,128,0,0,0,0,0,0] // what is nothing for this block, the program says it
const byte=x=>x&255,sg=x=>x>127?x-256:x
// id, name, unit, how many steps each way, one step, digits, to and from the number of the ECU
const ROWS=[['spark','Зажигание, все цилиндры','°',20,.75,2,'раньше','позже'],['fuel','Топливо','%',32,.78125,1,'больше','меньше'],['end','Конец впрыска','',40,1,0,'',''],['idle','Обороты холостого хода','об/мин',30,10,0,'выше','ниже'],...[1,2,3,4,5,6,7,8].map(n=>['c'+n,String(n),'°',16,.75,2,'раньше','позже'])]
let want=ROWS.map(()=>0),sent='',busy=false,quiet=false,wasOn=false
const raw=()=>ZERO.map((z,i)=>i<4?z+want[i]:byte(-want[i])),off=()=>want.every(x=>!x),txt=(r,k)=>{const v=k*r[4];return(v>0?'+':v<0?'−':'')+Math.abs(v).toFixed(v?r[5]:0).replace('.',',')+(r[2]?' '+r[2]:'').replace(' °','°')}
/** The last wish goes out, those in between are skipped. Nothing is sent before the first movement: the ECU stays as it is. */
const send=act(async()=>{if(busy)return;const v=quiet?ZERO:raw(),k=v.join();if(k===sent)return;busy=true;try{apply(await api('trim',v));sent=k}catch(e){want=ROWS.map(()=>0);sent=ZERO.join();paint();throw e}finally{busy=false}if((quiet?ZERO:raw()).join()!==k)send()})
const row=(r,i)=>{
  const s=el('input',{type:'range',min:-r[3],max:r[3],step:1,value:0,id:'tr_'+r[0]}),o=el('output',{textContent:'0'}),set=k=>{want[i]=Math.max(-r[3],Math.min(r[3],k));paint();send()},b=(t,d,l)=>{const x=el('button',{textContent:t,onclick:()=>set(want[i]+d)});x.setAttribute('aria-label',`${r[1]}: ${l}`);return x}
  s.setAttribute('aria-label',i>3?`Зажигание, ${r[1]}-й по счёту ЭБУ`:r[1]);s.oninput=()=>set(+s.value);s.ondblclick=()=>set(0)
  return el('div',{className:'trRow',title:'Двойной щелчок по ползунку: ноль'},el('span',{textContent:r[1]}),o,el('div',{},b('−',-1,'на шаг '+(r[7]||'меньше')),s,b('+',1,'на шаг '+(r[6]||'больше'))))}
const nodes=ROWS.map(row);$('trMain').append(...nodes.slice(0,2),nodes[3]);$('trCyl').append(...nodes.slice(4));$('trEnd').append(nodes[2])
function paint(){ROWS.forEach((r,i)=>{const n=nodes[i],s=n.querySelector('input'),k=want[i];if(+s.value!==k)s.value=k;s.style.setProperty('--a',50+50*Math.min(0,k)/r[3]+'%');s.style.setProperty('--b',50+50*Math.max(0,k)/r[3]+'%');n.querySelector('output').textContent=txt(r,k);n.classList.toggle('on',!!k)});$('trZero').disabled=$('trHold').disabled=off();$('trimBox').classList.toggle('live',!off());saveBox()}
$('trZero').onclick=()=>{want=want.map(()=>0);paint();send()}
const hold=on=>{if(quiet!==on){quiet=on;$('trHold').classList.toggle('down',on);send()}};$('trHold').onpointerdown=e=>{e.target.setPointerCapture(e.pointerId);hold(true)};$('trHold').onpointerup=$('trHold').onpointercancel=$('trHold').onblur=()=>hold(false)
$('trHold').onkeydown=e=>{if(e.key===' '||e.key==='Enter'){e.preventDefault();hold(true)}};$('trHold').onkeyup=()=>hold(false)

// ---- into the tables
/** The table of this kind the ECU reads now: by its group and the mode of the engine. */
const KIND={spark:/^Угол зажигания: /,fuel:/^Топливо: (обычная|полный|холостой)/,idle:/^Обороты ХХ/}
// A frame program has no sign for its idle table; the engine of the bench has no gearbox in D, and its own table is the one without a second name.
const now=k=>maps.find(m=>KIND[k].test(m.title)&&using(m))||(k==='idle'&&block.proto?.kind==='frame'&&state.frame?.rpm>0&&!state.frame.start?maps.find(m=>m.title==='Обороты ХХ'):undefined)
/** The cells the number is mixed from at this moment, by the same arithmetic as the ring on the table. */
function under(m){const was={map,V,live};try{map=m;if(!using(m))live=new Set([...live||[],m.id]);V=view(m);const p=livePoint();if(!p)return[];const r0=Math.floor(p.r),c0=Math.floor(p.c),o=[];for(const r of[r0,r0+1])for(const c of[c0,c0+1])if((1-Math.abs(p.r-r))*(1-Math.abs(p.c-c))>.08&&r<V.R&&c<V.C)o.push(V.idx(r,c));return o}finally{({map,V,live}=was)}}
function chosen(m){if(map!==m)throw Error(`Сначала откройте «${m.title}» и выделите ячейки.`);const q=range(),o=[];for(let r=q.a;r<=q.b;r++)for(let c=q.c;c<=q.d;c++)o.push(V.idx(r,c));return o}
/** One edit of the table; the ECU gets the table and loses the correction, so the engine hardly notices. */
const keep=(k,i)=>act(async()=>{
  const m=now(k);if(!m)throw Error('ЭБУ сейчас не читает такую карту.');const how=$('trWhere').value,list=how==='all'?[...Array(cells(m)).keys()]:how==='sel'?chosen(m):under(m),n=step(m),o=m.addr-calStart,next=cal.slice(o,o+cells(m)*n),d=want[i]*ROWS[i][4],half=scaleOf(m).sgn?(limit(m)+1)/2:0;if(!list.length)throw Error('Рабочей точки на этой карте сейчас нет.')
  let cut=0;for(const c of list){const old=inUnits(m,signed(m,rd(cal,m,c)),c);let v=Math.round(k==='fuel'?signed(m,rd(cal,m,c))*(1+d/100):toStored(m,old+d,c));const lim=Math.max(-half,Math.min(limit(m)-half,v));if(lim!==v)cut++;v=lim<0?lim+2*half:lim;next[c*n]=v&255;if(n===2)next[c*n+1]=v>>8}
  takeCal(await api('patch',[{addr:m.addr,expected:hex(cal.slice(o,o+next.length)),next:hex(next)}]));want[i]=0;paint();await send();if(map!==m){reveal(m)}toast(`${txt(ROWS[i],Math.round(d/ROWS[i][4]))} вписано: «${m.title}», ячеек ${list.length}.`+(cut?` У ${cut} кончился запас числа.`:'')+' Отменить: Ctrl+Z.')})
const reveal=m=>{if(seen('editor'))pick(m)}
const keeps=[['spark',0],['fuel',1],['idle',3]].map(([k,i])=>{const b=el('button',{onclick:()=>keep(k,i)()});b.dataset.keep=k;return[k,i,b]});$('trKeep').append(...keeps.map(x=>x[2]))
let said='';function saveBox(){
  const l=keeps.map(([k,i])=>{const m=state.file&&want[i]?now(k):null;return want[i]?[txt(ROWS[i],want[i]),m?.title||'']:null}),key=JSON.stringify(l);if(key===said)return;said=key;$('trSave').hidden=!l.some(Boolean)
  keeps.forEach(([,,b],j)=>{b.hidden=!l[j];if(l[j]){b.disabled=!l[j][1];b.replaceChildren(el('b',{textContent:l[j][0]}),el('span',{textContent:l[j][1]?'в «'+l[j][1]+'»':'сейчас такая карта не работает'}))}})}

trimGateFor.f=()=>{
  const b=state.file.block;if(!state.trimZero?.length)return !siemens()?['Нужна заводская прошивка','В этом файле линия связи переделана под Zero Cal на 2400 бод, а живая настройка держится на заводской скорости. Карты можно править и на работающем стенде.']:[`Для ${b.title} такого нет`,'Живая настройка держится на скрытом режиме программ Bosch: он меняет угол, топливо и холостой ход по картам. У Siemens скрытый режим тоже есть, но карты он не трогает: только 17 подстроек (поправки топлива и угла цилиндров, момент впрыска, накопление катушки, воздух ХХ, подогрев зонда, вентиляция бака) и выученные числа. В программу он пока не встроен. На работающем стенде правка ячейки карты действует сразу, так и пробуйте.']
  const start=stock=>async()=>{await choose('bench');if(stock)$('fwMode').value='0';if(state.source!=='none'){await api('ecu/stop',{});for(let i=0;i<40&&state.source!=='none';i++)await new Promise(r=>setTimeout(r,100))}$('start').click()}
  if(source==='car'||state.source==='car')return['Пока только на стенде','В заводской программе есть скрытый режим: угол, топливо и холостой ход меняются на ходу, без записи в чип. С машиной программа сейчас только читает, поэтому пробуйте на виртуальном моторе.','На стенд',()=>choose('bench')]
  if(state.source==='replay')return['Сейчас идёт повтор записи','Вернитесь к живым данным, чтобы крутить поправки.','К живым данным',()=>$('rpLive').click()]
  if(state.source!=='virtual')return['Крутите поправки прямо на ходу','Угол, топливо, обороты холостого хода и каждый цилиндр отдельно, на работающем моторе стенда. Удачное вписывается в карты одной кнопкой.','Запустить на стенде',start(true)]
  if(state.link)return['Нужна заводская прошивка','Этот режим спрятан в программе Bosch, а стенд сейчас работает с Zero Cal. Двигатель перезапустится, правки карт останутся.','Перезапустить с заводской',start(true)]
  if(state.diag)return['Сейчас открыта диагностика','Она занимает ту же линию.','Закрыть диагностику',async()=>{await api('job/33',{})}]
  return null}
trimTick=()=>{
  if(state.trimZero?.length&&state.trimZero.join()!==ZERO.join()){ZERO=state.trimZero;want=ROWS.map(()=>0);sent='';nodes.forEach((n,i)=>n.hidden=i>=ZERO.length);paint()}
  const t=state.source==='virtual'?state.trim:null
  if(!t&&wasOn&&!busy){want=ROWS.map(()=>0);sent='';paint()}wasOn=!!t // the engine was switched off, or the diagnosis took the line
  if(seen('trim')){saveBox();const c=state.frame,lam=c&&c.rpm>0&&want[1]&&c.tps<70;$('trNote').textContent=quiet?'Сейчас всё как в картах.':lam?'На обычной езде лямбда сама возвращает смесь к 14,7. Поправку топлива видно первые секунды и на полном газу.':off()?'Двигайте ползунок: мотор ответит сразу. Файл при этом не меняется.':'Действует только сейчас. Выключите двигатель, и поправки пропадут.'}}
nodes.forEach((n,i)=>n.hidden=i>=ZERO.length);paint()
})()
