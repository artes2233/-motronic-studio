'use strict'
// Live corrections: the factory programs of Bosch add ten numbers, twelve on a V8, to what their tables say while the engine runs. On the bench, and on the car of a 405, 403 or 400 within limits and after the owner's permit. What turned out well is then written into the tables.
;(()=>{
let ZERO=[30,128,128,128,0,0,0,0,0,0] // what is nothing for this block, the program says it
const byte=x=>x&255,sg=x=>x>127?x-256:x
// id, name, unit, how many steps each way, one step, digits, to and from the number of the ECU
const BOSCH=[['spark','Зажигание, все цилиндры','°',20,.75,2,'раньше','позже'],['fuel','Топливо','%',32,.78125,1,'больше','меньше'],['end','Конец впрыска','',40,1,0,'',''],['idle','Обороты холостого хода','об/мин',30,10,0,'выше','ниже'],...[1,2,3,4,5,6,7,8].map(n=>['c'+n,String(n),'°',16,.75,2,'раньше','позже'])]
// MS40: the 17 adjustments of the file in RAM. Cylinders in the order of the file, which is the firing order; spark .375° a step, fuel 1/256 a step of a factor 128 = one.
const CYL=[1,5,3,6,2,4],SIE=[['spark','Зажигание, все цилиндры','°',16,.375,2,'раньше','позже'],['fuel','Топливо, все цилиндры','%',32,100/256,1,'больше','меньше'],['idle','Воздух холостого хода','кг/ч',16,.2754,1,'больше','меньше'],
  ...CYL.map(n=>['c'+n,'Угол, цилиндр '+n,'°',16,.375,2,'раньше','позже']),...CYL.map(n=>['f'+n,'Топливо, цилиндр '+n,'%',32,100/256,1,'больше','меньше']),['inj','Момент впрыска','° коленвала',10,6,0,'',''],['dwell','Накопление катушки','',20,1,0,'больше','меньше']]
let S40=false,ROWS=BOSCH
/** On the car the program allows less, see LiveTrim.CarLimits; the limits come in the numbers of the ECU. */
const lim=i=>{const l=state.source==='car'&&state.trimLimits?.[i];return l?i<4?[l[0]-ZERO[i],l[1]-ZERO[i]]:[-l[1],-l[0]]:[-ROWS[i][3],ROWS[i][3]]},car=()=>state.source==='car'
/** Bit 7 of 6AF8 lets the program of 405, 403 and 400 look at the corrections. In the bench the program opens it by itself, in a chip it must stand in the file. */
const LOCK=0x6AF8,locked=()=>!(cal[LOCK-calStart]&128),openLock=async()=>{const v=cal[LOCK-calStart];takeCal(await api('write',{addr:LOCK,expected:hex([v]),next:hex([v|128])}));toast('Замок открыт в проекте. Сохраните файл и прошейте чип.')}
const lockTick=()=>{const on=!!state.file?.block.full;$('lockBox').hidden=!on;if(on){const c=locked();$('lockSay').textContent=c?'Живые поправки в машине: замок закрыт, как на заводе.':'Живые поправки в машине: замок открыт. Без кабеля мотор работает как раньше.';$('lockGo').hidden=!c}}
$('lockGo').onclick=act(openLock)
let want=ROWS.map(()=>0),sent='',busy=false,quiet=false,wasOn=false
const cs=x=>byte(Math.max(-128,Math.min(127,x))),cu=x=>Math.max(0,Math.min(255,x))
const raw=()=>S40?ZERO.map((z,i)=>i===0?cs(sg(z)+want[15]):i===1?cs(sg(z)+want[16]):i===2?cs(sg(z)+want[2]):i>=5&&i<11?cu(z+want[1]+want[9+i-5]):i>=11?cs(sg(z)+want[0]+want[3+i-11]):z):ZERO.map((z,i)=>i<4?z+want[i]:byte(-want[i])),off=()=>want.every(x=>!x),txt=(r,k)=>{const v=k*r[4];return(v>0?'+':v<0?'−':'')+Math.abs(v).toFixed(v?r[5]:0).replace('.',',')+(r[2]?' '+r[2]:'').replace(' °','°')}
/** The last wish goes out, those in between are skipped. Nothing is sent before the first movement: the ECU stays as it is. */
const send=act(async()=>{if(busy)return;const v=quiet?ZERO:raw(),k=v.join();if(k===sent)return;busy=true;try{apply(await api('trim',v));sent=k}catch(e){want=ROWS.map(()=>0);sent=ZERO.join();paint();throw e}finally{busy=false}if((quiet?ZERO:raw()).join()!==k)send()})
const row=(r,i,R)=>{
  const s=el('input',{type:'range',min:-r[3],max:r[3],step:1,value:0,id:(R===BOSCH?'tr_':'ts_')+r[0]}),o=el('output',{textContent:'0'}),set=k=>{const[a,b]=lim(i);want[i]=Math.max(a,Math.min(b,k));paint();send()},b=(t,d,l)=>{const x=el('button',{textContent:t,onclick:()=>set(want[i]+d)});x.setAttribute('aria-label',`${r[1]}: ${l}`);return x}
  s.setAttribute('aria-label',R===BOSCH&&i>3?`Зажигание, ${r[1]}-й по счёту ЭБУ`:r[1]);s.oninput=()=>set(+s.value);s.ondblclick=()=>set(0)
  return el('div',{className:'trRow',title:'Двойной щелчок по ползунку: ноль'},el('span',{textContent:r[1]}),o,el('div',{},b('−',-1,'на шаг '+(r[7]||'меньше')),s,b('+',1,'на шаг '+(r[6]||'больше'))))}
const NB=BOSCH.map((r,i)=>row(r,i,BOSCH)),NS=SIE.map((r,i)=>row(r,i,SIE));let nodes=NB
$('trMain').append(...NB.slice(0,2),NB[3],...NS.slice(0,3));$('trCyl').append(...NB.slice(4),...NS.slice(3,15));$('trEnd').append(NB[2],...NS.slice(15))
const TXT={cyl:['Угол каждого цилиндра отдельно. Номера по счёту ЭБУ. Какой это цилиндр на моторе, ещё не проверено.','Угол и топливо каждого цилиндра отдельно, по номерам цилиндров мотора. Общие ползунки прибавляются к ним.'],end:['Момент, когда заканчивается впрыск, в числах ЭБУ. ЭБУ число принимает, но как оно влияет на мотор, стенд не показывает.','Момент впрыска и накопление катушки. ЭБУ их принимает, но как они влияют на мотор, стенд не показывает.']}
/** Bosch or MS40: other sliders, the same window. */
function mode(s){S40=s;ROWS=s?SIE:BOSCH;nodes=s?NS:NB;want=ROWS.map(()=>0);sent='';NB.forEach((n,i)=>n.hidden=s||i>=ZERO.length);NS.forEach(n=>n.hidden=!s);$('trCyl').previousElementSibling.textContent=TXT.cyl[+s];$('trEnd').previousElementSibling.textContent=TXT.end[+s];$('trWhere').parentElement.hidden=s;keeps.forEach(x=>x[2].hidden=true);k40.hidden=true;said=''}
function paint(){ROWS.forEach((r,i)=>{const n=nodes[i],s=n.querySelector('input'),k=want[i];if(+s.value!==k)s.value=k;s.style.setProperty('--a',50+50*Math.min(0,k)/r[3]+'%');s.style.setProperty('--b',50+50*Math.max(0,k)/r[3]+'%');n.querySelector('output').textContent=txt(r,k);n.classList.toggle('on',!!k)});$('trZero').disabled=$('trHold').disabled=off();$('trimBox').classList.toggle('live',!off());saveBox()}
$('trStop').onclick=act(async()=>apply(await api('car/arm',{on:false})));$('trZero').onclick=()=>{want=want.map(()=>0);paint();send()}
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
  takeCal(await api('patch',[{addr:m.addr,expected:hex(cal.slice(o,o+next.length)),next:hex(next)}]));want[i]=0;paint();await send();if(map!==m){reveal(m)}toast(`${txt(ROWS[i],Math.round(d/ROWS[i][4]))} вписано${car()?' в проект':''}: «${m.title}», ячеек ${list.length}.${car()?' В машине эта поправка снята, карта заработает после прошивки чипа.':''}`+(cut?` У ${cut} кончился запас числа.`:'')+' Отменить: Ctrl+Z.')})
const reveal=m=>{if(seen('editor'))pick(m)}
const keeps=[['spark',0],['fuel',1],['idle',3]].map(([k,i])=>{const b=el('button',{onclick:()=>keep(k,i)()});b.dataset.keep=k;return[k,i,b]});$('trKeep').append(...keeps.map(x=>x[2]))
/** MS40: the 17 bytes go into the file where the program takes them from at every start; then the sliders stand at nothing again and the engine runs on as it did. */
const k40=el('button',{onclick:()=>act(async()=>{const at=(state.file.block.id==='ms40_0'?0xDDEC:0xCDC2)-calStart,next=raw();takeCal(await api('patch',[{addr:at+calStart,expected:hex(cal.slice(at,at+17)),next:hex(next)}]));want=ROWS.map(()=>0);paint();await send();toast('Поправки вписаны в «Подстройки» и поправки цилиндров. Отменить: Ctrl+Z.')})()},el('b',{textContent:'Вписать в файл'}),el('span',{textContent:'в поправки цилиндров и подстройки, их ЭБУ берёт при каждом запуске'}));k40.hidden=true;$('trKeep').append(k40)
let said='';function saveBox(){
  if(S40){$('trSave').hidden=off();k40.hidden=off();return}
  const l=keeps.map(([k,i])=>{const m=state.file&&want[i]?now(k):null;return want[i]?[txt(ROWS[i],want[i]),m?.title||'']:null}),key=JSON.stringify(l);if(key===said)return;said=key;$('trSave').hidden=!l.some(Boolean)
  keeps.forEach(([,,b],j)=>{b.hidden=!l[j];if(l[j]){b.disabled=!l[j][1];b.replaceChildren(el('b',{textContent:l[j][0]}),el('span',{textContent:l[j][1]?'в «'+l[j][1]+'»':'сейчас такая карта не работает'}))}})}

trimGateFor.f=()=>{
  const b=state.file.block,s4=siemens();if(!state.trimZero?.length)return !mass()&&!old17()?['Нужна заводская прошивка','В этом файле линия связи переделана под Full Online на 2400 бод, а живая настройка держится на заводской скорости. Карты можно править и на работающем стенде.']:[`Для ${b.title} такого нет`,'Живая настройка держится на скрытом режиме заводских программ Motronic 3.1, 3.3 и MS40, у этого блока его пока не искали. На работающем стенде правка ячейки карты действует сразу, так и пробуйте.']
  const start=stock=>async()=>{await choose('bench');if(stock)$('fwMode').value='0';if(state.source!=='none'){await api('ecu/stop',{});for(let i=0;i<40&&state.source!=='none';i++)await new Promise(r=>setTimeout(r,100))}$('start').click()}
  if(s4&&(source==='car'||state.source==='car'))return['Пока только на стенде','В заводской программе Siemens есть скрытый режим: угол и топливо цилиндров и воздух холостого хода меняются на ходу, без записи в чип. С машиной программа сейчас только читает, поэтому пробуйте на виртуальном моторе.','На стенд',()=>choose('bench')]
  if(source==='car'||state.source==='car'){
    const c=state.car;if(state.source!=='car'||c?.stage!=='live')return['Поправки на ходу в машине','Угол, топливо и обороты холостого хода меняются на работающем моторе, без записи в чип. Подключитесь в режиме «заводская, 100 раз в секунду».','К подключению',()=>go('home')]
    if(!c.writes)return['С этим подключением поправок нет','В машине они есть у 405, 403 и 400 в режиме «заводская, 100 раз в секунду».']
    if(!c.fast)return['С Full Online правятся сами карты',c.armed?'Меняйте ячейки в таблице: ЭБУ получает их сразу.':'Сначала разрешите правку карт в разделе «Подключение».',c.armed?'К карте':'К подключению',()=>go(c.armed?'tune':'home')]
    if(!c.unlocked)return locked()?['Замок в чипе закрыт','Завод закрыл живые поправки одним битом в картах. Откройте замок в проекте, сохраните файл и прошейте чип. Без кабеля мотор от этого работает как раньше.','Открыть замок в проекте',openLock]:['Замок в чипе закрыт','В проекте он уже открыт. Сохраните файл и прошейте чип, тогда поправки заработают и в машине.','Сохранить файл для чипа',()=>$('save').click()]
    if(!c.trusted)return['Сначала минута чтения',`Программа проверяет, что связь не рвётся. Осталось ${c.clean} с.`]
    if(!c.armed)return['Поправки в машине','Они сразу действуют на работающий мотор. За рулём не крутите, пусть это делает пассажир. Пределы: угол от 15° позже до 3° раньше, топливо от −5 до +25 %, холостой ход ±200 об/мин. Если ноутбук зависнет или кабель выпадет, поправка останется, пока не выключите зажигание.','Разрешить поправки',async()=>apply(await api('car/arm',{on:true}))]
    return null}
  if(state.source==='replay')return['Сейчас идёт повтор записи','Вернитесь к живым данным, чтобы крутить поправки.','К живым данным',()=>$('rpLive').click()]
  if(state.source!=='virtual')return['Крутите поправки прямо на ходу',s4?'Угол и топливо всех цилиндров и каждого отдельно, воздух холостого хода, на работающем моторе стенда. Удачное вписывается в файл одной кнопкой.':'Угол, топливо, обороты холостого хода и каждый цилиндр отдельно, на работающем моторе стенда. Удачное вписывается в карты одной кнопкой.','Запустить на стенде',start(true)]
  if(state.link)return['Нужна заводская прошивка',s4?'Этот режим спрятан в заводской программе Siemens, а стенд сейчас работает с Full Online: с ним карты правятся на ходу и так. Двигатель перезапустится, правки карт останутся.':'Этот режим спрятан в программе Bosch, а стенд сейчас работает с Full Online. Двигатель перезапустится, правки карт останутся.','Перезапустить с заводской',start(true)]
  if(state.diag)return['Сейчас открыта диагностика','Она занимает ту же линию.','Закрыть диагностику',async()=>{await api('job/33',{})}]
  return null}
trimTick=()=>{
  if(state.trimZero?.length&&state.trimZero.join()!==ZERO.join()){ZERO=state.trimZero;mode(ZERO.length===17);paint()}
  const t=state.source==='virtual'||car()&&state.car?.armed?state.trim:null;$('trStop').hidden=!car();$('trEnd').parentElement.hidden=car();lockTick()
  if(!t&&wasOn&&!busy){want=ROWS.map(()=>0);sent='';paint()}wasOn=!!t // the engine was switched off, or the diagnosis took the line
  if(seen('trim')){saveBox();const c=state.frame,lam=c&&c.rpm>0&&want[1]&&c.tps<70;$('trNote').textContent=quiet?'Сейчас всё как в картах.':lam?'На обычной езде лямбда сама возвращает смесь к 14,7. Поправку топлива видно первые секунды и на полном газу.':off()?'Двигайте ползунок: мотор ответит сразу. Файл при этом не меняется.':car()?(state.trim?.join()===(quiet?ZERO:raw()).join()?'ЭБУ подтвердил. ':'Передаю… ')+'Действует, пока вы не отключитесь или не выключите зажигание.':S40?'Действует только сейчас. При новом запуске ЭБУ снова возьмёт числа из файла.':'Действует только сейчас. Выключите двигатель, и поправки пропадут.'}}
mode(false);paint()
})()
