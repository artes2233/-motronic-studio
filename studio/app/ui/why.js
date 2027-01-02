'use strict'
// Where the spark and the injection come from: the steps of the factory calculation, as Core/Why.cs put them together from the notes of the bench. A step opens its table on the cells the ECU has just read.

;(()=>{
const NAME={retard:'Прогрев катализатора: искра позже',smooth:'Плавный переход к новому углу',hot:'Защита от детонации по температуре',ask:'Запрос коробки или ASC',live:'Живая настройка',limit:'Предел угла',knock:'Детонация: искра позже',knockAll:'Детонация: искра позже, среднее по цилиндрам',fresh:'Пуск: поправки цилиндров ещё пустые',startTemp:'Пуск: поправка угла от температуры',shift:'Плавная поправка на ходу',knockFuel:'Детонация: больше топлива',fade:'Прогрев: плавный переход между картами',again:'Топливо после сброса газа',ref:'Точка отсчёта углов',gap:'Не разобрано',
  base:'Воздух на один оборот',crank:'Пуск: основа дозы',filter:'Сглаживание нагрузки',accel:'Разгон: добавка',lambda:'Лямбда',cool:'Обогащение при поздней искре',learntAdd:'Выученная добавка',base17:'Исходное число угла',learnt17:'Выученная поправка смеси',lambdaAdd:'Лямбда: прибавка времени',co:'Регулировка CO',double:'Удвоение дозы',unlisted:'Таблица не из списка карт',variant17:'Множитель варианта',const17:'Множитель без таблицы',tip:'Резкое нажатие газа',min:'Не короче самого короткого',cut:'Топливо отключено',
  learnt40:'Выученный множитель смеси',decel:'Сброс газа: убавление топлива',tipAngle:'Переходы газа: убавление угла',held:'Угол на переходе газа, по своим таблицам',cyl:'Поправка топлива этого цилиндра',lambdaStart:'После пуска: часть лямбды отдельно'}
const PART={fast:'быстрая',slow:'медленная',learnt:'выученная',bank1:'1-й ряд',bank2:'2-й ряд'},HINT={const17:'ЭБУ берёт это число не из таблицы: из калибровки или из своей памяти',variant17:'В калибровке несколько таких множителей, ЭБУ берёт один по своей кодировке',base17:'Постоянное число калибровки, от него ЭБУ отсчитывает таблицы угла',learnt17:'ЭБУ сам подбирает её по лямбде, отдельно для двух областей работы',lambdaAdd:'Часть регулирования лямбды ЭБУ прибавляет ко времени, а не множит',double:'ЭБУ удваивает время, когда впрыскивает реже обычного',unlisted:'Таблица есть в программе, но в списке карт этого блока её нет',knockAll:'ЭБУ убирает угол каждому цилиндру отдельно, по цилиндрам видно под приборами',fresh:'В первые обороты ячейки детонации не заполнены, ЭБУ читает пустую как один шаг, 0,375° позже',startTemp:'Таблица есть в программе, но в списке карт этого блока её нет',smooth:'ЭБУ меняет угол шагами, а не сразу',gap:'Этот шаг по коду ещё не разобран. Число верное, причина неизвестна',filter:'Нагрузка меняется не мгновенно',base:'Воздух, делённый на обороты, и константа форсунок',learntAdd:'ЭБУ сам подобрал её на холостом ходу',cool:'При поздней искре выхлоп горячее, ЭБУ добавляет топливо',learnt40:'ЭБУ сам подобрал его по лямбде',cyl:'Её ЭБУ отдаёт процессору форсунок отдельно, к этому впрыску она прибавляется. Правка таблицы действует после нового включения ЭБУ',lambdaStart:'Первое время после пуска ЭБУ держит 0,2 поправки лямбды отдельно, потом переносит её в саму лямбду. Вместе две строки дают тот же множитель'}
const n1=(v,d,sign)=>(v<0?'−':sign&&v>0?'+':'')+Math.abs(v).toFixed(d).replace('.',','),short=t=>t.replace(/^(Угол зажигания|Топливо): /,'').replace(/^./,c=>c.toUpperCase())
const of=id=>maps.find(m=>m.id===id),nameOf=r=>r.k==='map'||r.k==='idle'?of(r.id)?(of(r.id).main?'Карта: '+short(of(r.id).title).replace(/^./,c=>c.toLowerCase()):short(of(r.id).title)):NAME.gap:NAME[r.k]||r.k
/** The table on the cells that were read. */
const show=r=>()=>{const m=of(r.id);if(!m)return;if(!seen('editor'))dock.reveal('editor');pick(m);const p=[];for(let y=0;y<V.R;y++)for(let x=0;x<V.C;x++)if((r.c||[]).includes(V.idx(y,x)))p.push([y,x]);if(p.length){sel={r0:Math.min(...p.map(q=>q[0])),c0:Math.min(...p.map(q=>q[1])),r1:Math.max(...p.map(q=>q[0])),c1:Math.max(...p.map(q=>q[1]))};paintSel()}}
const link=(r,t)=>{const b=el('button',{className:'link',textContent:t});if(of(r.id)){b.title=`Открыть №${r.id} «${of(r.id).title}»`;b.onclick=()=>show(b.row||r)()}else b.disabled=true;b.row=r;return b}

/** One half of the panel. Rows stay where they are while the engine runs: a step that has been doing something keeps its place for two seconds after it stopped. */
function half(id,title,unit,dec){
  const big=el('strong'),sub=el('small',{className:'muted'}),list=el('div',{className:'whyRows'}),idle=el('p',{className:'muted whyIdle'}),box=$(id),rows=new Map;box.append(el('h2',{textContent:title}),el('p',{className:'whyTop'},big,sub),list,idle);let order='',still=''
  return(s,fuel,live)=>{
    if(!s){big.textContent='—';sub.textContent='';list.replaceChildren();idle.textContent='';rows.clear();order=still='';return}
    big.textContent=s.cut?'0 мс':n1(s.value,dec)+unit;sub.textContent=s.cut?'топливо отключено: сброс газа или ограничитель':s.start?'идёт пуск':''
    const now=performance.now(),used=new Map;let sum=0
    const main=r=>r.k==='map'&&of(r.id)?.main?0:1,all=[...s.rows];if(!fuel)all.sort((a,b)=>main(a)-main(b))
    for(const r of all){let k=r.k+(r.k==='map'||r.k==='idle'?r.id:''),before=sum;while(used.has(k))k+='_'
      if(fuel)sum=typeof r.x==='number'?sum*r.x:sum+(r.ms||0);else sum+=r.d||0
      const step=sum-before,does=fuel?r.ms!==undefined&&r.ms!==null||Math.abs((r.x??1)-1)>=.0025||r.k==='cut':Math.abs(r.d||0)>.01;used.set(k,{r,before,after:sum,step,does})}
    if(!live)rows.clear()
    for(const[k,u]of used)if(u.does||rows.has(k)&&now-rows.get(k).at<2000){const o=rows.get(k)||{};o.u=u;if(u.does)o.at=now;rows.set(k,o)}
    for(const[k,o]of rows)if(!used.has(k)||now-o.at>=2000&&!used.get(k).does)rows.delete(k)
    const keys=[...used.keys()].filter(k=>rows.has(k)),ends=keys.flatMap(k=>[used.get(k).before,used.get(k).after]),lo=Math.min(0,...ends),hi=Math.max(5,...ends),at=v=>(v-lo)/(hi-lo||1)*100,far=Math.max(.1,...keys.map(k=>used.get(k)).filter(u=>u.before>0).map(u=>Math.min(1,Math.abs(u.step/u.before))))
    for(const k of keys){const o=rows.get(k),{r,before,after,step}=used.get(k)
      if(!o.node||o.with!==(r.with||[]).length){o.with=(r.with||[]).length;o.name=link(r,'');o.more=el('small');o.bar=el('i');o.val=el('output');o.node=el('div',{className:'whyRow'},el('div',{},o.name,o.more),el('span',{className:'whyBar'},o.bar),o.val);o.sub=(r.with||[]).map(w=>{const x=PART[w.k]?el('span'):link(w,'');o.more.append(x);return x})}
      o.name.row=r;o.name.textContent=nameOf(r);o.node.title=HINT[r.k]||'';o.node.classList.toggle('gap',r.k==='gap')
      ;(r.with||[]).forEach((w,i)=>{const x=o.sub[i];x.row=w;x.textContent=PART[w.k]?`${PART[w.k]} ${n1(w.x*100,1,true)} %`:r.k==='retard'?`${short(of(w.id)?.title||'')}: ${Math.round((r.x||0)*100)} %`:short(of(w.id)?.title||'')})
      const part=before>0?Math.max(-1,Math.min(1,step/before)):0,w=Math.abs(part)/far*50 // injection: how much this step adds or takes, from the middle; spark: every bar begins where the one above ends
      o.bar.parentElement.classList.toggle('mid',fuel);o.bar.hidden=fuel&&!(before>0);o.bar.style.left=(fuel?part<0?50-w:50:at(Math.min(before,after)))+'%';o.bar.style.width=Math.max(.6,fuel?w:Math.abs(at(after)-at(before)))+'%';o.bar.className=step<0?'down':'';o.val.textContent=r.k==='cut'?'':!fuel?n1(r.d||0,2,true)+'°':typeof r.x==='number'?Math.abs(r.x-1)<1?n1((r.x-1)*100,1,true)+' %':'×'+n1(r.x,2):n1(r.ms||0,2,r.k!=='base'&&r.k!=='crank')+' мс'}
    const o=keys.join();if(o!==order||list.childElementCount!==keys.length){order=o;list.replaceChildren(...keys.map(k=>rows.get(k).node))}
    const quiet=[...used].filter(([k])=>!rows.has(k)).map(([,u])=>u.r).filter(r=>r.k==='map'||r.k==='idle'),q=quiet.map(r=>r.id).join();if(q!==still||live&&!idle.textContent&&q){still=q;idle.replaceChildren(...quiet.length?['Прочитаны, но сейчас ничего не меняют: ',...quiet.flatMap((r,i)=>[i?', ':'',link(r,nameOf(r))]),'.']:[])}}}
const spark=half('whySpark','Угол зажигания','°',2),fuel=half('whyFuel','Впрыск',' мс',2)

const NONE={off:'Запустите мотор на стенде, и здесь появится, из каких карт складываются угол и впрыск.',still:'Мотор стоит: ЭБУ ничего не считает.',code:'В этой прошивке код изменён, и нужных мест в нём нет.',old:'Для этого момента разбора нет. Он ведётся на стенде и хранится до закрытия программы, последние двадцать минут.'}
let pin=null,busy=false,last='',when=0
/** A moment chosen in the journal: {run, t, say}, or null to go back to now. */
stepsAt=m=>{pin=m;last=''}
$('whyLive').onclick=()=>{stepsAt(null);if(replay.on())$('rpLive').click();else journal.mark(null)}
function say(d,m){const none=d?.none;$('whyBox').hidden=!!none;$('whyNote').hidden=!none;if(none){$('whyNote').textContent=NONE[none]||none;$('whyNote').className='whyNone muted'}$('whyWhen').textContent=m?m.say:'Сейчас, на стенде';$('whyLive').hidden=!m;if(!none){spark(d.spark,false,!m);fuel(d.fuel,true,!m)}}
whyTick=async()=>{
  if(!seen('why')||busy)return;const A=journal.get();let m=pin;if(replay.on())m={run:A.run,t:A.t0+replay.time(),say:`На ${n1(replay.time(),1)} с записи`,none:A.car?'car':!A.run}
  if(!m&&state.source==='car')return say({none:'С машины видно итог, но не шаги расчёта: ЭБУ их не отдаёт. Повторите тот же режим на стенде.'},null)
  if(m?.none)return say({none:m.none==='car'?'Эта запись с машины: в ней есть итог, но нет шагов расчёта. Повторите тот же режим на стенде.':'old'},m)
  const key=m?m.run+m.t.toFixed(2):state.seq+state.source;if(key===last||!m&&performance.now()-when<150)return
  busy=true;try{const r=await fetch('/api/why'+(m?`?run=${m.run}&t=${m.t.toFixed(3)}`:''),{headers:{'X-Key':KEY}});say(await r.json(),m);last=key;when=performance.now()}finally{busy=false}}
})()
