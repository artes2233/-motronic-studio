'use strict';(()=>{
// Projects and history. Everything is saved by the program itself; here it is shown, named and taken back.
const KIND={open:'Открыт файл',edit:'Правки',tune:'Автонастройка',chip:'Файл для чипа',note:'Точка',restore:'Возврат'}
const when=t=>{const d=new Date(t),n=new Date(),day=new Date(n.getFullYear(),n.getMonth(),n.getDate()),h=d.toLocaleTimeString('ru',{hour:'2-digit',minute:'2-digit'});return d>=day?'сегодня, '+h:d>=day-864e5?'вчера, '+h:d.toLocaleDateString('ru',{day:'numeric',month:'short',...d.getFullYear()!==n.getFullYear()?{year:'numeric'}:{}})+', '+h}
/** Names of the maps that the changed bytes belong to. */
function names(runs){
  const o=[];let rest=0;for(const[a,n]of runs)for(let i=a;i<a+n;){const m=maps.find(m=>{const l=cells(m)*step(m);return i>=m.addr&&i<m.addr+l});if(m){if(!o.includes(m))o.push(m);i=m.addr+cells(m)*step(m);continue}
    const x=maps.find(m=>axisBytes(m).some(([b,l])=>i>=b&&i<b+l));if(x){if(!o.includes(x))o.push(x)}else rest++;i++}
  return{maps:o,rest}}
let hist={points:[]},shown=''
async function show(){
  hist=await api('history');const here=hist.points[0];if(document.activeElement!==$('prName'))$('prName').value=$('fileName').textContent
  $('prPath').textContent=hist.dir?'Папка: '+hist.dir:'Проект появится сам после первой правки.';$('prPath').title=hist.dir||''
  $('history').replaceChildren(...hist.points.map((p,k)=>{
    const{maps:l,rest}=names(p.changed),li=el('li',{className:p===here?'here':''}),t=p.kind==='open'?'':l.length||rest?[l.slice(0,4).map(m=>m.title).join(', '),l.length>4?`и ещё ${l.length-4}`:'',rest&&!l.length?'байты с неизвестным назначением':''].filter(Boolean).join(' '):p.kind==='chip'?'':'без изменений'
    const note=el('button',{className:'link noteText',textContent:p.note||'Добавить заметку',title:'Изменить заметку'});if(!p.note)note.classList.add('empty')
    note.onclick=()=>{const i=el('input',{value:p.note,maxLength:200});i.setAttribute('aria-label','Заметка');let done=false;const save=act(async()=>{if(done)return;done=true;if(i.value.trim()!==p.note)await api(`history/note?n=${p.n}&text=${encodeURIComponent(i.value)}`,{});await show()});i.onkeydown=e=>{if(e.key==='Enter')save();else if(e.key==='Escape'){done=true;show()}};i.onblur=save;note.replaceWith(i);i.focus()}
    li.append(el('div',{className:'row'},el('b',{textContent:KIND[p.kind]||p.kind}),el('span',{className:'muted',textContent:when(p.time)})),...t?[el('div',{textContent:t})]:[],note)
    if(p.bad)li.append(el('p',{className:'warnText',textContent:'Файл этой точки повреждён, вернуться к ней нельзя.'}))
    else li.append(el('div',{className:'tools'},...p===here?[el('span',{className:'good',textContent:'сейчас'})]:[btnOf('Вернуть это','Карты станут такими, как в этой точке. Отмена: Ctrl+Z',async()=>{takeCal(await api('history/restore?n='+p.n,{}));toast('Карты возвращены. Отменить: Ctrl+Z.');await show()}),btnOf('Сравнить','Что отличается от того, что сейчас',async()=>{const c=await api('history/cal?n='+p.n);compareWith({data:c.data,passport:{}},`точки «${p.note||when(p.time)}»`,'точкой истории: '+(p.note||when(p.time)))})]))
    return li}))
  await list()
}
const btnOf=(t,title,fn)=>el('button',{textContent:t,title,onclick:act(fn)})
async function list(){
  const v=await api('projects');$('projects').replaceChildren(...v.list.filter(p=>p.id!==v.current).map(p=>{
    const rm=el('button',{textContent:'Удалить'});let t=0;rm.onclick=act(async()=>{if(Date.now()-t>4000){t=Date.now();rm.textContent='Точно?';setTimeout(()=>rm.textContent='Удалить',4000);return}await api('projects/remove?id='+p.id,{});toast('Проект убран в папку deleted.');await list()})
    const open=el('button',{className:'link',textContent:p.name,onclick:act(async()=>{await opened(await api('projects/open?id='+p.id,{}));toast('Открыт проект «'+p.name+'».')})})
    return el('li',{},el('div',{},open,el('div',{className:'muted',textContent:`${p.block}, ${when(p.changed)}, точек: ${p.points}`})),rm)}))
  if(!$('projects').childElementCount)$('projects').append(el('li',{className:'muted',textContent:'Других проектов пока нет.'}))
}
async function opened(c){await openCal(c);list2();if(page==='file')fileShown()}
const list2=()=>{if(map){table();surface()}}
$('prName').onkeydown=e=>{if(e.key==='Enter')e.target.blur();else if(e.key==='Escape'){e.target.value=$('fileName').textContent;e.target.blur()}}
$('prName').onchange=act(async()=>{takeCal(await api('projects/rename?name='+encodeURIComponent($('prName').value),{}));toast('Название сохранено.')})
const add=act(async()=>{await api('history/add?text='+encodeURIComponent($('pointText').value),{});$('pointText').value='';await show();toast('Точка сохранена.')})
$('pointAdd').onclick=add;$('pointText').onkeydown=e=>{if(e.key==='Enter')add()}
$('prNew').onclick=act(async()=>{await opened(await api('projects/new',{}));toast('Новый проект с заводской 7951. Прежний остался в списке.')})
$('prExport').onclick=()=>{el('a',{href:'/api/projects/export?k='+KEY,download:''}).click();toast('Проект со всей историей сохранён одним файлом в «Загрузки».')}
$('prImport').onclick=()=>$('prFile').click()
$('prFile').onchange=act(async e=>{const f=e.target.files[0];e.target.value='';if(!f)return;if(f.size>8<<20)throw Error('Файл слишком большой, это не проект Motronic Studio.');await opened(await api('projects/import',await f.arrayBuffer(),true));toast('Проект открыт.')})
homeShown=()=>act(async()=>{const v=await api('projects'),l=v.list.slice(0,6);$('recent').replaceChildren(...l.length?l.map(p=>el('li',{},p.id===v.current?el('b',{textContent:p.name}):el('button',{className:'link',textContent:p.name,onclick:act(async()=>{await opened(await api('projects/open?id='+p.id,{}));homeShown();toast('Открыт проект «'+p.name+'».')})}),el('div',{className:'muted',textContent:`${p.block}, ${p.id===v.current?'открыт сейчас':when(p.changed)}`}))):[el('li',{className:'muted',textContent:'Проект появится сам после первой правки.'})])})()
$('firstMaps').checked=store.get('first','home')==='tune';$('firstMaps').onchange=()=>store.set('first',$('firstMaps').checked?'tune':'home')
const old=fileShown;fileShown=()=>{old();act(show)()}
// the state of saving, next to the name of the project
saveTick=f=>{const k=[f.saveError,f.saved,f.project].join('|');if(k===shown)return;shown=k;$('saveState').textContent=f.saveError?'не сохраняется':'';$('saveState').title=f.saveError||'';$('fileName').parentElement.title=f.saveError||(f.saved?'Сохранено само, '+when(f.saved):'Правки сохраняются сами');$('prState').textContent=f.saveError||(f.saved?'Сохранено '+when(f.saved):'Правки сохраняются сами.');$('prState').className=f.saveError?'warnText':'muted'
  if(page==='file'&&!$('history').contains(document.activeElement))act(show)()}
})()
