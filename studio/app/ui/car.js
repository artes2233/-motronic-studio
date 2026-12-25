'use strict';(()=>{
// Connection to a real ECU: K-Line adapter, Zero Cal R3, reading only. The program side refuses to send any write command.
let src=store.get('src','bench')
function choose(v,forced){src=v;if(!forced)store.set('src',v);$('carOff').hidden=v!=='car';$('benchOff').hidden=v==='car';for(const b of document.querySelectorAll('[data-src]'))b.setAttribute('aria-pressed',b.dataset.src===v);if(v==='car')act(scan)()}
async function scan(){const l=await api('ports'),s=$('carPort'),was=s.value||store.get('carPort','');s.replaceChildren(...l.length?l.map(p=>el('option',{value:p.name,textContent:p.adapter?`${p.name}, ${p.adapter}`:p.name})):[el('option',{value:'',textContent:'Адаптер не найден'})]);if(l.some(p=>p.name===was))s.value=was;$('carGo').disabled=!l.length}
for(const b of document.querySelectorAll('[data-src]'))b.onclick=()=>choose(b.dataset.src)
$('carScan').onclick=act(scan);
let bauds='';const speeds=l=>{if(bauds===l.join())return;bauds=l.join();$('carBaud').replaceChildren(...l.map(b=>el('option',{value:b,textContent:b})));const w=store.get('carBaud','2400');$('carBaud').value=l.includes(+w)?w:String(l[0])}
$('carGo').onclick=act(async()=>{$('carErr').textContent='';store.set('carPort',$('carPort').value);store.set('carBaud',$('carBaud').value);$('carGo').disabled=true;try{apply(await api(`car/start?port=${encodeURIComponent($('carPort').value)}&baud=${$('carBaud').value}`,{}))}catch(e){$('carErr').textContent=e.message}finally{$('carGo').disabled=false}})
$('carStop').onclick=act(async()=>apply(await api('car/stop',{})))
$('carCmp').onclick=act(()=>compareCar());$('carReport').href='/api/car/report?k='+KEY
let closing=false
carTick=s=>{
  speeds(s.file.block.carBauds);if(!s.file.block.bench&&src!=='car')choose('car',true);const c=s.car;$('carOn').hidden=!c;if(!c)return
  if(c.stage==='error'){if(!closing){closing=true;$('carErr').textContent=c.text;api('car/stop',{}).then(apply).finally(()=>closing=false)}return}
  $('carText').textContent=c.text+(c.stage==='read'?`: ${Math.round(c.progress*100)}%`:'');$('carText').className=c.stage==='live'?'good':'';$('carBar').hidden=c.stage==='live';if(c.stage==='read')$('carBar').value=c.progress;else $('carBar').removeAttribute('value')
  $('carCmp').hidden=$('carReport').hidden=c.differs===null||c.stage!=='live'
  $('carInfo').replaceChildren(...[['Адаптер',`${c.port}, ${c.baud}`],...c.stage==='live'?[['Карты в ЭБУ',c.differs?`отличаются: ${c.differs} байт`:'как в проекте'],['Обновление',s.link?s.link.rate.toFixed(1).replace('.',',')+' раз/с':'—'],['Принято кадров',c.frames],['Потеряно ответов',c.lost]]:[]].map(([a,b])=>el('tr',{},el('td',{textContent:a}),el('td',{textContent:b}))))
}
choose(src)
})()
