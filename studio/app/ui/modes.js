'use strict';(()=>{
// Two levels of detail and a screen for the road. The level only hides things: the firmware, the checks and the files are the same.
const HELP=[ // title, what more does, what less does
  [/^Топливо: холостой ход/,'больше топлива на холостом ходу, смесь богаче','смесь беднее; слишком бедная даёт плавающие обороты'],
  [/^Топливо: обычная езда/,'богаче при обычной езде, выше расход. С исправной лямбдой ЭБУ сам вернёт смесь к 14,7','беднее, меньше расход; слишком бедно: рывки и перегрев'],
  [/^Топливо: полный газ/,'богаче с педалью в пол: холоднее поршни, выше расход','беднее с педалью в пол. Опасно для поршней, меняйте только с широкополосной лямбдой'],
  [/^Топливо: время впрыска/,'форсунки открыты дольше, смесь богаче','форсунки открыты меньше, смесь беднее'],
  [/^Угол зажигания: холостой ход/,'искра раньше: мотор на холостом тянет лучше, ЭБУ прикроет клапан ХХ','искра позже: холостой слабее, выпуск горячее'],
  [/^Угол зажигания/,'искра раньше: до предела больше тяги, дальше детонация, она ломает поршни','искра позже: безопаснее от детонации, но слабее тяга и горячее выпуск'],
  [/^Обороты ХХ/,'выше обороты холостого хода','ниже обороты; слишком низко: мотор глохнет'],
  [/^Прогрев/,'холодному мотору больше топлива: едет ровнее, но больше расход и нагар','меньше топлива на прогреве; слишком мало: провалы, пока мотор холодный'],
  [/^После пуска/,'больше топлива в первые секунды после пуска','меньше топлива сразу после пуска; слишком мало: заведётся и заглохнет'],
  [/^Пуск: (доза|время впрыска)/,'больше топлива, пока крутит стартер. Слишком много зальёт свечи','меньше топлива при пуске; слишком мало: долго крутит'],
  [/^Время открытия форсунок/,'к каждому впрыску добавляется время, заметнее всего на холостом','время убавляется, холостой станет беднее'],
  [/^Константа форсунок/,'впрыск длиннее во всех режимах, смесь богаче','впрыск короче, смесь беднее. Для более производительных форсунок',()=>siemens()],
  [/^Полный газ: с какого открытия дросселя/,'обогащение включится при большем газе, до него смесь останется бедной','обогащение включится раньше: безопаснее под нагрузкой, выше расход'],
  [/^Обогащение на полном газу/,'богаче с педалью в пол: холоднее поршни, выше расход','беднее с педалью в пол. Опасно для поршней, меняйте только с широкополосной лямбдой'],
  [/^Обороты холостого хода/,'выше обороты холостого хода','ниже обороты; слишком низко: мотор глохнет'],
  [/^Константа форсунок/,'ЭБУ считает форсунки меньшими: льёт дольше, нагрузка в картах выше','ЭБУ считает форсунки более производительными: льёт меньше, нагрузка в картах ниже'],
  [/^Холостой ход: обороты/,'выше обороты холостого хода','ниже обороты; слишком низко: мотор глохнет'],
  [/^Топливо: добавка на полном газу/,'богаче с педалью в пол: холоднее поршни, выше расход','беднее с педалью в пол. Опасно для поршней, меняйте только с широкополосной лямбдой'],
  [/^Задержка форсунки/,'к каждому впрыску добавляется время, заметнее всего на холостом','время убавляется, холостой станет беднее'],
  [/^Отсечка/,'мотор крутится выше до отключения топлива, больше износ','отсечка наступит раньше'],
  [/^Характеристика ДМРВ/,'ЭБУ считает, что воздуха больше: добавит топлива и возьмёт угол с большей нагрузки','ЭБУ считает, что воздуха меньше: убавит топливо'],
  [/^VANOS: включ/,'VANOS включится при большей нагрузке','VANOS включится при меньшей нагрузке'],[/^VANOS: выключить/,'VANOS выключится раньше, когда газ отпускают','VANOS останется включённым при меньшей нагрузке']]
helpOf=m=>{const h=HELP.find(x=>x[0].test(m.title)&&(!x[3]||x[3]()));return h?{more:h[1],less:h[2]}:null}
level=store.get('level','novice')
function setLevel(l){level=l;store.set('level',l);document.body.dataset.level=l;if(l==='novice'){for(const id of['raw'])if($(id).checked)$(id).click();if(map&&!mainMap().main)pick(maps.find(m=>m.main)||mainMap())}if(map){list();table();surface()}}
for(const b of $('levelBox').children)b.onclick=()=>levelSet(b.dataset.level)
const markLevel=()=>{for(const b of $('levelBox').children)b.setAttribute('aria-pressed',b.dataset.level===level);viewLabel()}
levelSet=l=>{setLevel(l);markLevel();gateKey=''};markLevel();document.body.dataset.level=level

// ---- the screen for the road: big readings, alarms, recording and marks
const ALARM=[ // gauge, when, text
  [5,f=>f.ect>108,'Перегрев двигателя'],[7,f=>f.rpm>1500&&f.vbat<12.4,'Нет зарядки'],[2,f=>f.tps>75&&f.rpm>1000&&!f.cut&&f.wide<25&&f.wide>13.8,'Бедная смесь на полном газу'],[0,f=>f.rpm>6400,'Обороты у отсечки']]
let beep=null,last=0,since={}
function tone(){if(Date.now()-last<1500)return;last=Date.now();try{beep??=new AudioContext();beep.resume();for(const k of[0,.18]){const o=beep.createOscillator(),g=beep.createGain();o.frequency.value=1250;g.gain.setValueAtTime(.25,beep.currentTime+k);g.gain.exponentialRampToValueAtTime(.001,beep.currentTime+k+.14);o.connect(g).connect(beep.destination);o.start(beep.currentTime+k);o.stop(beep.currentTime+k+.15)}}catch{}}
let tiles=''
roadTick=()=>{
  if(page!=='road')return;const f=state.frame,l=G.map((g,i)=>i).filter(i=>gaugeOn.has(i)&&!(state.source==='car'&&BENCH_ONLY.includes(i)))
  if(tiles!==l.join()){tiles=l.join();$('roadGrid').replaceChildren(...l.map(i=>{const d=el('div',{className:'tile'},el('span',{textContent:G[i][0]}),el('b',{textContent:'—'}),el('small',{textContent:G[i][1]}));d.dataset.i=i;d.style.setProperty('--hue',`var(${hueName(G[i][0])},var(--ink))`);return d}));$('roadGrid').style.setProperty('--n',l.length<=4?2:l.length<=9?3:4)}
  const on=f?ALARM.filter(a=>a[1](f)):[];for(const a of ALARM)since[a[2]]=on.includes(a)?since[a[2]]||Date.now():0
  const loud=on.filter(a=>Date.now()-since[a[2]]>350) // one odd frame is not an alarm
  for(const t of $('roadGrid').children){const i=+t.dataset.i,v=f?G[i][2](f):null;t.children[1].textContent=typeof v==='number'&&Number.isFinite(v)?v.toFixed(G[i][3]).replace(/^-(?=[0.]*$)/,''):'—';t.classList.toggle('alarm',loud.some(a=>a[0]===i))}
  $('roadAlarm').textContent=loud.map(a=>a[2]).join('. ');$('roadAlarm').hidden=!loud.length;if(loud.length&&$('roadSound').checked)tone()
  $('roadState').textContent=state.source==='none'?'Нет данных: включите стенд или подключитесь к машине.':$('ecuState').textContent+(state.recording?`. Идёт запись, меток: ${state.marks}`:'')
  $('roadRec').textContent=state.recording?'Остановить запись':'Начать запись';$('roadRec').disabled=state.source==='none';$('roadMark').disabled=!state.recording}
$('roadRec').onclick=()=>$('rec').click();$('roadMark').onclick=act(async()=>{apply(await api('mark',{}));toast('Метка поставлена.')});$('roadExit').onclick=()=>go(back)
let back='tune';road=()=>{back=page==='road'?back:page;go('road')};$('carRoad').onclick=road;$('roadSound').checked=store.get('roadSound','1')==='1';$('roadSound').onchange=()=>store.set('roadSound',$('roadSound').checked?'1':'')
addEventListener('keydown',e=>{if(page!=='road'||e.ctrlKey||e.altKey)return;if(e.key==='Escape')go(back);else if(e.code==='Space'){e.preventDefault();if(state.recording)$('roadMark').click();else if(!$('roadRec').disabled)$('roadRec').click()}})
})()
