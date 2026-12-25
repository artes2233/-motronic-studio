'use strict'
// Several maps stay open as tabs over the big table. A map opened anywhere gets its own tab and keeps the chosen cells; the set is remembered per block.
let tabShow=()=>{},tabSame=false
;(()=>{
const box=$('tabs'),MAX=8
let open=[],used=[],forBlock='',spot=new Map
function load(){if(forBlock===block.id)return;forBlock=block.id;spot.clear();used=[];let l;try{l=JSON.parse(store.get('tabs-'+block.id,'[]'))}catch{}open=Array.isArray(l)?l.filter(id=>maps.some(m=>m.id===id)).slice(0,MAX):[]}
const keep=()=>store.set('tabs-'+block.id,JSON.stringify(open)),byId=id=>maps.find(m=>m.id===id)
/** Over the limit the tab that was not looked at for the longest time goes; one with edits stays as long as there is another. */
function spare(m){const l=[...open.filter(id=>!used.includes(id)),...used].filter(id=>open.includes(id)&&id!==m.id);return l.find(id=>!changed(byId(id)))??l[0]}
tabPick=(m,old,s)=>{load();if(old)spot.set(old.id,{...s})
  if(!open.includes(m.id)){const at=tabSame&&old?open.indexOf(old.id):-1;if(at>=0&&!changed(old))open[at]=m.id;else{open.push(m.id);while(open.length>MAX)open.splice(open.indexOf(spare(m)),1)}}
  used=[...used.filter(id=>id!==m.id),m.id];keep();const q=spot.get(m.id);return q?{...q}:null}
function close(id){const i=open.indexOf(id);if(i<0||open.length<2)return;open.splice(i,1);used=used.filter(x=>x!==id);keep();if(mainMap().id===id)pick(byId(used.filter(x=>open.includes(x)).pop()??open[Math.min(i,open.length-1)]));else tabShow()}
function step(d){if(open.length>1)pick(byId(open[(open.indexOf(mainMap().id)+d+open.length)%open.length]))}
tabShow=()=>{load();const now=mainMap();box.hidden=open.length<2;if(box.hidden){box.replaceChildren();return}
  box.replaceChildren(...open.map(id=>{const m=byId(id),n=changed(m),on=m===now
    const t=el('button',{className:'tabName',title:m.title+(n?`. Изменено ячеек: ${n}`:'')+(using(m)?'. ЭБУ сейчас читает эту карту':''),onclick:()=>pick(m)},el('span',{textContent:m.title}));t.setAttribute('role','tab');t.setAttribute('aria-selected',on);if(n)t.append(el('i',{textContent:n}))
    const x=el('button',{className:'tabX',textContent:'×',title:'Закрыть вкладку (или средняя кнопка мыши)',onclick:()=>close(id)});x.setAttribute('aria-label','Закрыть: '+m.title)
    // The middle button also starts scrolling on Windows and pastes on Linux: not here.
    const quiet=e=>{if(e.button===1)e.preventDefault()},d=el('div',{className:'tab'+(on?' on':'')+(using(m)?' live':''),onmousedown:quiet,onmouseup:quiet,onauxclick:e=>{if(e.button===1){e.preventDefault();close(id)}}},t,x);d.dataset.id=id;return d}),
    el('button',{id:'tabBeside',className:'link',textContent:deskHas('second')?'Одна карта':'Две рядом',title:'Показать вторую таблицу. Правятся обе: щёлкните ячейку в нужной',onclick:()=>beside(byId(used.filter(id=>id!==now.id&&open.includes(id)).pop()??open.find(id=>id!==now.id)))}),
    ...open.length>2?[el('button',{id:'tabRest',className:'link',textContent:'Закрыть остальные',onclick:()=>{open=[now.id];keep();tabShow()}})]:[])
  seen()}
const seen=()=>box.querySelector('.on')?.scrollIntoView({block:'nearest',inline:'nearest'})
new ResizeObserver(seen).observe(box)
// Cells are numbered as they lie on the screen: turned tables have other places.
$('swap').addEventListener('click',()=>spot.clear())
addEventListener('keydown',e=>{if(!e.ctrlKey||e.altKey||page!=='tune')return;const d=e.code==='Tab'?e.shiftKey?-1:1:e.code==='PageDown'?1:e.code==='PageUp'?-1:0;if(d){e.preventDefault();step(d)}})
})()
