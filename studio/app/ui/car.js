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
const need=()=>$('carHint').textContent=$('carBaud').value==='0'?'Включите зажигание. Мотор можно не глушить, но обороты ниже 2000. Нужна линия L. Одна-две точки в секунду, работают ошибки и проверка узлов.':$('carBaud').value==='187500'?'Включите зажигание. Линия L не нужна, обороты любые. Карты и ошибки читаются, узлы не проверяются. На настоящей машине ещё не проверено: если не свяжется, выберите «заводская».':'В ЭБУ должна стоять Zero Cal. Включите зажигание, мотор не заводите: сначала прочитаются карты.'
const HOLD={cam:'по очереди, при разгоне распредвал (VANOS)',ti:'по очереди, при разгоне время впрыска',maf:'по очереди, при разгоне АЦП ДМРВ',off:'не читать, только главное'}
let holds='';const watch=()=>{const h=block.proto.tele==='413'?['cam','ti','maf','off']:['ti','maf','off'];if(holds!==h.join()){holds=h.join();$('carHold').replaceChildren(...h.map(v=>el('option',{value:v,textContent:HOLD[v]})));const w=store.get('carHold','');$('carHold').value=h.includes(w)?w:h[0]}
  $('carKnockBox').hidden=!(block.proto.knock&&$('carBaud').value==='187500');$('carHoldBox').hidden=$('carBaud').value!=='187500'||!$('carKnockBox').hidden&&$('carKnock').checked};$('carKnock').checked=store.get('carKnock','0')==='1';$('carKnock').onchange=()=>{store.set('carKnock',$('carKnock').checked?'1':'0');watch()};$('carHold').onchange=()=>store.set('carHold',$('carHold').value);$('carBaud').onchange=()=>{need();watch()};$('carMaps').onclick=act(async()=>apply(await api('car/maps',{})))
$('carGo').onclick=act(async()=>{$('carErr').textContent='';store.set('carPort',$('carPort').value);store.set('carBaud',$('carBaud').value);store.set('carWide',$('carWide').value);$('carGo').disabled=true;try{apply(await api(`car/start?port=${encodeURIComponent($('carPort').value)}&baud=${$('carBaud').value}${$('carWide').value?'&wide='+encodeURIComponent($('carWide').value):''}${!$('carKnockBox').hidden&&$('carKnock').checked?'&knock=true':''}${$('carHoldBox').hidden?'':'&hold='+$('carHold').value}`,{}))}catch(e){$('carErr').textContent=e.message}finally{$('carGo').disabled=false}})
let cableOk=false,faultsRead=false
$('carTest').onclick=act(async()=>{const e=$('cableSay');if(!$('carPort').value)throw Error('Выберите адаптер.');$('carTest').disabled=true;e.className='muted';e.textContent='Проверяю кабель, несколько секунд…';try{const r=await api('car/cable?port='+encodeURIComponent($('carPort').value),{});cableOk=r.good;e.className=r.good?'good':'warnText';e.textContent=r.text}catch(x){cableOk=false;e.className='warnText';e.textContent=x.message}finally{$('carTest').disabled=false}})
$('carPort').onchange=()=>{cableOk=false;$('cableSay').textContent=''}
$('carFaults').onclick=()=>{faultsRead=true;diagFaults()};$('homeRoad').onclick=()=>road()
$('carStop').onclick=act(async()=>apply(await api('car/stop',{})))
$('carCmp').onclick=act(()=>compareCar());$('carReport').href='/api/car/report?k='+KEY
let closing=false
carTick=s=>{
  speeds(s.file.block.carBauds);watch();const c=s.car,on=c?.stage==='live',way=$('carBaud').value;if(!c)faultsRead=false;$('carOn').hidden=!c
  $('stFaults').hidden=!(s.file.block.full&&(c?c.stock||c.fast:way==='0'||way==='187500'));for(const b of['carPort','carScan','carTest'])$(b).disabled=!!c;$('carFaults').disabled=!on;$('homeRoad').disabled=!on
  const maps=c&&c.differs!==null,f=$('stFaults').hidden||faultsRead;mark('stCable',on||cableOk,!c);mark('stLink',on,cableOk||c);$('stCable').classList.toggle('short',on);mark('stFaults',faultsRead,on);mark('stMaps',maps,on&&f);mark('stRide',on&&s.frame?.rpm>300&&maps,on&&f&&maps)
  $('mapsSay').textContent=maps?c.differs?`Отличаются от проекта: ${c.differs} байт.`:'Карты в ЭБУ такие же, как в проекте.':c?.stage==='read'?c.text+'.':way!=='0'&&way!=='187500'?'С Zero Cal карты читаются сами при подключении.':'Одна-две минуты, живых данных в это время нет.'
  if(!c)$('carReport').hidden=$('carCmp').hidden=true;$('carMaps').hidden=c?false:way!=='0'&&way!=='187500';$('carMaps').disabled=!on;if(!c)return
  if(c.stage==='error'){if(!closing){closing=true;$('carErr').textContent=c.text;api('car/stop',{}).then(apply).finally(()=>closing=false)}return}
  $('carText').textContent=c.text+(c.stage==='read'?`: ${Math.round(c.progress*100)}%`:'');$('carText').className=c.stage==='live'?'good':'';$('carBar').hidden=c.stage==='live';if(c.stage==='read')$('carBar').value=c.progress;else $('carBar').removeAttribute('value')
  const live=c.stage==='live',nothing=c.differs===null;$('carCmp').hidden=nothing||!live;$('carReport').hidden=!live||nothing&&!c.stock&&!c.fast;$('carMaps').hidden=!live||!nothing||!c.stock&&!c.fast
  $('carInfo').textContent=[c.port,...c.stage==='live'?[nothing?c.mark:c.differs?`карты отличаются от проекта: ${c.differs} байт`:'карты как в проекте',...c.lost?[`потеряно ответов: ${c.lost}`]:[],...state.frame?.rpm>0&&typeof c.listens==='boolean'?[c.trim===null?'штатную лямбду ЭБУ сейчас не слушает':`штатная лямбда: ${Math.abs(c.trim)<1?'поправка около нуля':c.trim>0?`ЭБУ доливает ${c.trim.toFixed(0)}%`:`ЭБУ убавляет ${(-c.trim).toFixed(0)}%`}`]:[]]:[],...s.wide?[s.wide.error?`зонд: ${s.wide.error}`:s.wide.value!==null?`зонд: ${s.wide.value.toFixed(1)}`:s.wide.heard?'зонд прогревается':'зонд молчит']:[]].join(' · ')
}
setSource(source)
})()
