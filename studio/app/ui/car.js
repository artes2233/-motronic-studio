'use strict';(()=>{
// Connection to a real ECU: K-Line adapter, Zero Cal, reading only. The program side refuses to send any write command.
function setSource(v){source=v;store.set('src',v);for(const b of document.querySelectorAll('[data-src]'))b.setAttribute('aria-pressed',b.dataset.src===v);if(v==='car'&&state.source!=='car')act(scan)()}
/** The user turns the switch: whatever was running is switched off first. */
async function choose(v){if(v===source)return;const on=state.source;if(on==='virtual')await api('ecu/stop',{});else if(on==='car')await api('car/stop',{});switched=Date.now();$('carErr').textContent='';setSource(v);apply(await api('state'))}
window.setSource=setSource;window.choose=choose
async function scan(){const l=await api('ports'),s=$('carPort'),was=s.value||store.get('carPort','');s.replaceChildren(...l.length?l.map(p=>el('option',{value:p.name,textContent:p.adapter?`${p.name}, ${p.adapter}`:p.name})):[el('option',{value:'',textContent:'Адаптер не найден'})]);if(l.some(p=>p.name===was))s.value=was;const w=$('carWide'),old=w.value||store.get('carWide','');w.replaceChildren(el('option',{value:'',textContent:'не читать'}),...l.map(p=>el('option',{value:p.name,textContent:p.name})));w.value=l.some(p=>p.name===old)?old:'';$('carGo').disabled=!l.length}
for(const b of document.querySelectorAll('[data-src]'))b.onclick=act(()=>choose(b.dataset.src))
$('carScan').onclick=act(scan);
let bauds='';const speeds=l=>{if(bauds===l.join())return;bauds=l.join();$('carBaud').replaceChildren(...l.map(b=>el('option',{value:b,textContent:b===187500?'заводская, 100 раз в секунду':b?`Zero Cal, ${b}`:'заводская'})));const w=store.get('carBaud','0');$('carBaud').value=l.includes(+w)?w:String(l[0]);need()}
const need=()=>$('carHint').textContent='Только чтение, в ЭБУ ничего не записывается. '+($('carBaud').value==='0'?'Перешивать ничего не надо. Нужен кабель VAG-COM KKL (FTDI или CH340) с линией L. Включите зажигание, мотор можно не глушить, но обороты ниже 2000. Одна-две точки в секунду.':$('carBaud').value==='187500'?'Перешивать не надо, линия L не нужна, обороты любые, переключатель кабеля на 7. Живые данные идут сами, карты и ошибки по кнопке. На настоящей машине режим ещё не проверен: если не свяжется, выберите обычное подключение.':'Нужно: Zero Cal в ЭБУ, адаптер на K-Line, зажигание включено, мотор не запущен.')
$('carBaud').onchange=need;$('carMaps').onclick=act(async()=>apply(await api('car/maps',{})))
$('carGo').onclick=act(async()=>{$('carErr').textContent='';$('carErr').className='warnText';$('carHelp').open=false;store.set('carPort',$('carPort').value);store.set('carBaud',$('carBaud').value);store.set('carWide',$('carWide').value);$('carGo').disabled=true;try{apply(await api(`car/start?port=${encodeURIComponent($('carPort').value)}&baud=${$('carBaud').value}${$('carWide').value?'&wide='+encodeURIComponent($('carWide').value):''}`,{}))}catch(e){$('carErr').textContent=e.message}finally{$('carGo').disabled=false}})
addEventListener('pointerdown',e=>{const h=$('carHelp');if(h.open&&!h.contains(e.target))h.open=false})
$('carTest').onclick=act(async()=>{const e=$('carErr');if(!$('carPort').value)throw Error('Выберите адаптер.');$('carTest').disabled=true;e.className='muted';e.textContent='Проверяю кабель, несколько секунд…';try{const r=await api('car/cable?port='+encodeURIComponent($('carPort').value),{});e.className=r.good?'good':'warnText';e.textContent=r.text}catch(x){e.className='warnText';e.textContent=x.message}finally{$('carTest').disabled=false}})
$('carStop').onclick=act(async()=>apply(await api('car/stop',{})))
$('carCmp').onclick=act(()=>compareCar());$('carReport').href='/api/car/report?k='+KEY
let closing=false
carTick=s=>{
  speeds(s.file.block.carBauds);const c=s.car;$('carOn').hidden=!c||source!=='car';if(!c)return
  if(c.stage==='error'){if(!closing){closing=true;$('carErr').textContent=c.text;api('car/stop',{}).then(apply).finally(()=>closing=false)}return}
  $('carText').textContent=c.text+(c.stage==='read'?`: ${Math.round(c.progress*100)}%`:'');$('carText').className=c.stage==='live'?'good':'';$('carBar').hidden=c.stage==='live';if(c.stage==='read')$('carBar').value=c.progress;else $('carBar').removeAttribute('value')
  const live=c.stage==='live',nothing=c.differs===null;$('carCmp').hidden=nothing||!live;$('carReport').hidden=!live||nothing&&!c.stock&&!c.fast;$('carMaps').hidden=!live||!nothing||!c.stock&&!c.fast
  $('carInfo').textContent=[c.port,...c.stage==='live'?[nothing?c.mark:c.differs?`карты отличаются от проекта: ${c.differs} байт`:'карты как в проекте',...c.lost?[`потеряно ответов: ${c.lost}`]:[],...state.frame?.rpm>0&&!c.fast?[c.trim===null?'штатную лямбду ЭБУ сейчас не слушает':`штатная лямбда: ${Math.abs(c.trim)<1?'поправка около нуля':c.trim>0?`ЭБУ доливает ${c.trim.toFixed(0)}%`:`ЭБУ убавляет ${(-c.trim).toFixed(0)}%`}`]:[]]:[],...s.wide?[s.wide.error?`зонд: ${s.wide.error}`:s.wide.value!==null?`зонд: ${s.wide.value.toFixed(1)}`:s.wide.heard?'зонд прогревается':'зонд молчит']:[]].join(' · ')
}
setSource(source)
})()
