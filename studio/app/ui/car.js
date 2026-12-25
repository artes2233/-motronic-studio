'use strict';(()=>{
// Connection to a real ECU: K-Line adapter, Zero Cal, reading only. The program side refuses to send any write command.
function setSource(v){source=v;store.set('src',v);for(const b of document.querySelectorAll('[data-src]'))b.setAttribute('aria-pressed',b.dataset.src===v);if(v==='car'&&state.source!=='car')act(scan)()}
/** The user turns the switch: whatever was running is switched off first. */
async function choose(v){if(v===source)return;const on=state.source;if(on==='virtual')await api('ecu/stop',{});else if(on==='car')await api('car/stop',{});switched=Date.now();$('carErr').textContent='';setSource(v);apply(await api('state'))}
window.setSource=setSource;window.choose=choose
async function scan(){const l=await api('ports'),s=$('carPort'),was=s.value||store.get('carPort','');s.replaceChildren(...l.length?l.map(p=>el('option',{value:p.name,textContent:p.adapter?`${p.name}, ${p.adapter}`:p.name})):[el('option',{value:'',textContent:'Адаптер не найден'})]);if(l.some(p=>p.name===was))s.value=was;$('carGo').disabled=!l.length}
for(const b of document.querySelectorAll('[data-src]'))b.onclick=act(()=>choose(b.dataset.src))
$('carScan').onclick=act(scan);
let bauds='';const speeds=l=>{if(bauds===l.join())return;bauds=l.join();$('carBaud').replaceChildren(...l.map(b=>el('option',{value:b,textContent:b})));const w=store.get('carBaud','2400');$('carBaud').value=l.includes(+w)?w:String(l[0])}
$('carGo').onclick=act(async()=>{$('carErr').textContent='';store.set('carPort',$('carPort').value);store.set('carBaud',$('carBaud').value);$('carGo').disabled=true;try{apply(await api(`car/start?port=${encodeURIComponent($('carPort').value)}&baud=${$('carBaud').value}`,{}))}catch(e){$('carErr').textContent=e.message}finally{$('carGo').disabled=false}})
$('carStop').onclick=act(async()=>apply(await api('car/stop',{})))
$('carCmp').onclick=act(()=>compareCar());$('carReport').href='/api/car/report?k='+KEY
let closing=false
carTick=s=>{
  speeds(s.file.block.carBauds);const c=s.car;$('carOn').hidden=!c||source!=='car';if(!c)return
  if(c.stage==='error'){if(!closing){closing=true;$('carErr').textContent=c.text;api('car/stop',{}).then(apply).finally(()=>closing=false)}return}
  $('carText').textContent=c.text+(c.stage==='read'?`: ${Math.round(c.progress*100)}%`:'');$('carText').className=c.stage==='live'?'good':'';$('carBar').hidden=c.stage==='live';if(c.stage==='read')$('carBar').value=c.progress;else $('carBar').removeAttribute('value')
  $('carCmp').hidden=$('carReport').hidden=c.differs===null||c.stage!=='live'
  $('carInfo').textContent=[c.port,...c.stage==='live'?[c.differs?`карты отличаются от проекта: ${c.differs} байт`:'карты как в проекте',`потеряно ответов: ${c.lost}`]:[]].join(' · ')
}
setSource(source)
})()
