'use strict'
// What the tuning did and why: the card of a cell, the list of corrections with their control drives, and the history of any cell of any map. The numbers come from Core/TuneStat.cs and Core/TuneNotes.cs.
;(()=>{
const n1=(v,sign)=>(v<0?'−':sign&&v>0?'+':'')+Math.abs(v).toFixed(1).replace('.',','),words=(n,a,b,c)=>n+' '+(n%10===1&&n%100!==11?a:n%10>1&&n%10<5&&(n%100<12||n%100>14)?b:c)
const WHAT={tables:'Карты топлива',maf:'Кривая ДМРВ',injectors:'Множитель топлива'},FROM={virtual:'стенд',car:'машина'},SENSOR={wide:'широкополосный зонд',narrow:'штатная лямбда'}
const WEAK={few:'Мало данных. Подержите этот режим ещё.',noise:'Смесь здесь гуляет. Держите газ ровнее или проедьте ещё раз.',once:'Данных за один-два раза. Ещё один заезд подтвердит поправку.',apart:'Заезды дают разное. Проверьте зонд, подсос воздуха и прогрев мотора.'}
const VERDICT={few:['','Пока мало: проедьте по тем же режимам.'],good:['good','Поправка подтвердилась.'],planned:['good','Вышло, как рассчитано. Остаток можно применить ещё раз.'],better:['','Стало лучше, но не везде. Примените ещё раз.'],
  same:['warnText','Ошибка осталась. Или в блоке другая прошивка, или причина не в картах: подсос воздуха, давление топлива, зонд.'],worse:['warnText','Стало хуже. Верните как было и проверьте зонд и подсос воздуха.']}
const from=e=>e.source==='log'?'запись '+(e.log||'').replace(/^запись /,''):FROM[e.source]||e.source,lack=x=>Math.abs(x)<1.2?'смесь верная':x>0?'не хватало топлива':'топлива было лишнего'

// ---- one cell, any map
const KIND={edit:'Вручную',tune:'Автонастройка',restore:'Возврат к точке',chip:'Файл для чипа',note:'Вручную',open:'Открыт файл'}
async function story(addr,len,box,value){
  const l=await api(`cell?addr=${addr}&len=${len}`)
  box.replaceChildren(...l.length?l.map(h=>el('li',{},el('div',{className:'row'},el('b',{textContent:KIND[h.kind]||h.kind}),el('span',{className:'muted',textContent:when(h.time)})),
    ...h.from!==null||h.to!==null?[el('div',{textContent:h.from===null?'стало '+value(h.to):h.to===null?'было '+value(h.from):`${value(h.from)} → ${value(h.to)}`})]:[],
    ...h.n?[el('div',{className:'muted',textContent:[h.err!==undefined&&h.err!==null&&`${lack(h.err)}${Math.abs(h.err)<1.2?'':` ${n1(Math.abs(h.err))} %`}, ± ${n1(h.pm)}`,h.sure!==undefined&&h.sure!==null&&`достоверность ${h.sure} %`,SENSOR[h.sensor],from(h),h.part<1&&'применена половина',h.auto&&'программа сама'].filter(Boolean).join(', ').replace(/^./,c=>c.toUpperCase())+'.'})]:[],
    ...h.left!==undefined&&h.left!==null?[el('div',{textContent:Math.abs(h.left)<2?'Проверено: теперь верно.':`Проверено: осталось ${n1(h.left,true)} %.`})]:[],
    ...h.note?[el('div',{className:'muted',textContent:h.note})]:[])):[el('li',{className:'muted',textContent:'В этом проекте её не меняли.'})])
}
// The panel of the chosen cell in the map editor: the history is asked for, and then follows the cell.
let open=false,late=0
storyOf=(m,i)=>{
  const box=el('ul',{className:'story',hidden:!open}),b=el('button',{className:'link',textContent:open?'Скрыть историю':'История ячейки'}),load=()=>act(()=>story(m.addr+i*step(m),step(m),box,v=>show(m,v,i)))()
  b.onclick=()=>{open=!open;box.hidden=!open;b.textContent=open?'Скрыть историю':'История ячейки';if(open)load()}
  if(open){clearTimeout(late);late=setTimeout(load,250)}
  return[b,box]}

// ---- the page of the tuning
let list=[],listKey='',cellKey=''
const btn=(t,title,fn,props={})=>el('button',{textContent:t,title,onclick:act(fn),...props})
async function lock(i){const l=locks();l.has(i)?l.delete(i):l.add(i);store.set('lock-'+block.id,JSON.stringify([...l]));if(tuneState.on||tuneState.log)await api('tune/lock',[...l]);cellKey='';await auto()}
let press=[0,-1]
$('aGrid').onpointerdown=act(async e=>{const td=e.button===0&&e.target.closest('td');if(!td)return;const i=+td.dataset.i,twice=press[1]===i&&e.timeStamp-press[0]<450;press=twice?[0,-1]:[e.timeStamp,i];autoPick=i;if(twice)await lock(i);else await auto()})
function card(t){
  const box=$('aCell'),m=maps.find(x=>x.id===tab),v=view(m),off=m.addr-lockBase(),i=autoPick-off
  if(radio('goal')!=='tables'||autoPick<0||i<0||i>=cells(m)){const k='none'+tab+radio('goal');if(k!==cellKey){cellKey=k;box.replaceChildren(el('p',{className:'muted',textContent:radio('goal')==='tables'?'Щёлкните по ячейке: ошибка, достоверность и всё, что с ней делали. Двойной щелчок ставит замок.':'Полоски сверху показывают ошибку по расходу воздуха. Бледная полоска: достоверность ниже порога.'}))}return}
  let r=0,c=0;for(let y=0;y<v.R;y++)for(let x=0;x<v.C;x++)if(v.idx(y,x)===i)[r,c]=[y,x]
  const T=t.tables?.find(x=>x.id===tab),val=rd(cal,m,i),on=locks().has(autoPick),err=T?.error[i],sure=T?.sure[i]||0,weak=T?.weak[i]||'',need=t.options?.sure??50
  const k=[tab,i,val,on,err,sure,weak,T?.visits[i],T?.time[i],state.file?.revision,list[0]?.check?.done].join('|');if(k===cellKey)return;const same=cellKey.startsWith([tab,i,val].join('|')+'|')&&cellKey.split('|')[9]===String(state.file?.revision);cellKey=k
  const facts=el('div',{className:'aFacts'})
  if(T&&err!==null&&err!==undefined&&T.data[i]>0){
    facts.append(el('p',{className:'aErr',textContent:Math.abs(err)<1.2?'Смесь верная':(err>0?'Не хватает топлива ':'Топлива лишнего ')+n1(Math.abs(err))+' %'},el('small',{textContent:` ± ${n1(T.pm[i])}`})),
      el('label',{className:'aSure'},'Достоверность',el('span',{className:'whyBar'},el('i',{style:`left:0;width:${sure}%`}),el('b',{style:`left:${need}%`,title:'Порог: ниже него программа не правит'})),el('output',{textContent:sure+' %'})),
      el('p',{className:'muted',textContent:`Мотор был здесь ${words(T.visits[i],'раз','раза','раз')}, данных на ${n1(T.time[i])} с, разброс ${n1(T.noise[i])} %.`}),...weak?[el('p',{textContent:WEAK[weak]})]:[])
    if(T.data[i]>=1&&sure<need)facts.append(el('p',{className:'warnText',textContent:'Ниже порога: эту ячейку «Применить» не тронет.'}))
  }else facts.append(el('p',{className:'muted',textContent:t.on||t.log?'Мотор здесь ещё не был.':'Данных нет: настройка не запущена.'}))
  if(same&&box.querySelector('.aFacts')){box.querySelector('.aFacts').replaceWith(facts);box.querySelector('.aLock').textContent=on?'Снять замок':'Поставить замок';return}
  const his=el('ul',{className:'story'})
  box.replaceChildren(el('h2',{textContent:[v.row&&ax(v.row).f(v.rowRaw(r))+' об/мин',ax(v.col).f(v.col.raw[c])+(/мс/.test(ax(v.col).t)?' мс':/об/.test(ax(v.col).t)?' об/мин':'')].filter(Boolean).join(', ')}),el('p',{textContent:'Сейчас '+show(m,val,i)}),facts,
    el('div',{className:'tools'},btn(on?'Снять замок':'Поставить замок','С замком автонастройка не тронет эту ячейку',()=>lock(autoPick),{className:'aLock'}),btn('Открыть карту','',()=>{if(!seen('editor'))dock.reveal('editor');pick(m);setSel(r,c)})),el('h3',{textContent:'Что с ней делали'}),his)
  act(()=>story(m.addr+i*step(m),step(m),his,x=>show(m,x,i)))()
}

const verdict=c=>{const[k,t]=VERDICT[c.verdict]||VERDICT.few;return[k,t]},numbers=c=>`Ошибка была ${n1(c.was)} %, ожидалось ${n1(c.expected)} %, вышло ${n1(c.left)} %.`
function control(t){ // the drive that checks a correction
  const c=t.check,box=$('aCheck');box.hidden=!c;if(!c)return
  const[k,text]=verdict(c),key=[c.n,c.done,c.of,c.left,c.verdict,t.on].join();if(box.dataset.k===key)return;box.dataset.k=key
  const of=c.goal==='tables'?'ячеек':'участков'
  box.replaceChildren(el('div',{className:'row'},el('b',{textContent:`Проверка поправки: ${when(c.time)}`}),el('span',{textContent:`${c.done} из ${c.of} ${of}`})),el('span',{className:'whyBar'},el('i',{style:`left:0;width:${c.of?c.done/c.of*100:0}%`})),
    el('p',{},...c.done?[numbers(c)+' ']:[],el('b',{className:k,textContent:text})))
}
function notes(){
  const live=state.source==='virtual',key=JSON.stringify(list)+live;if(key===listKey)return;listKey=key
  $('aNotes').replaceChildren(...list.length?list.map(e=>el('li',{className:e.undone?'undone':''},el('div',{className:'row'},el('b',{textContent:WHAT[e.goal]}),el('span',{className:'muted',textContent:when(e.time)})),
    el('div',{textContent:`${e.goal==='tables'?words(e.places,'ячейка','ячейки','ячеек')+', о':'О'}шибка в среднем ${n1(e.error)} %, достоверность ${e.sure} %`}),
    el('div',{className:'muted',textContent:[from(e),SENSOR[e.sensor],e.part<1&&'половина',e.auto&&'программа сама',e.undone&&'отменена'].filter(Boolean).join(', ')}),
    ...e.check?[el('div',{className:verdict(e.check)[0],textContent:`Проверено ${e.check.done} из ${e.check.of}. ${numbers(e.check)} ${verdict(e.check)[1]}`})]:[],
    ...e.now?[live?btn(e.check?'Проверить ещё раз':'Проверить','Программа проедет те же режимы на стенде и ничего не запишет',()=>check(e)):el('div',{className:'muted',textContent:e.check?'':'Проверка: запишите поездку с этой прошивкой и откройте запись в «По чему».'})]:[])):[el('li',{className:'muted',textContent:'Пока ни одной.'})])
}
async function check(e){
  tuneFrom='';await tuneLists();const t=await api('tune/check?n='+e.n,{...tuneOptions(),sensor:e.sensor,auto:false});setRadio('sensor',t.options.sensor);setRadio('goal',t.options.goal);setRadio('mode','0')
  if(state.source==='virtual'&&!state.bench?.drive)apply(await api('control',{what:'drive',value:1}));toast('Контрольный прогон: программа только измеряет.');await auto()}
let asked=''
autoSide=async t=>{
  const k=[state.file?.revision,state.file?.project,t.check?.done,t.check?.verdict,t.log?.name].join();if(k!==asked){asked=k;list=await api('tune/notes')}
  card(t);control(t);notes()}
})()
