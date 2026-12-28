'use strict'
// Looks of the window. A look is a set of colours in looks.css under [data-theme=…]; here are their names, how tables are coloured, and the menu behind the ◐ button.
// light: dark letters on a light ground. dense: starts with low rows. own: the look's own colours of a table, from the smallest number to the largest.
const LOOKS={
  dark:{t:'Тёмная',own:'cold'},light:{t:'Светлая',light:1,own:'cold'},sun:{t:'Для солнца',light:1,own:'cold'},
  e34:{t:'Щиток E34',own:[[30,20,13],[100,48,11],[146,66,10]]},dyno:{t:'Диностенд',own:'rainbow'},blue:{t:'Синька',own:[[8,30,62],[26,82,138],[58,114,168]]},
  shop:{t:'Мастерская',light:1,dense:1,own:[[140,214,156],[255,247,168],[255,160,140]]},paper:{t:'Бумага',light:1,own:[[255,255,255],[226,226,226],[182,182,182]]},
  ivory:{t:'Слоновая кость',light:1,own:[[198,230,222],[246,244,238],[248,214,176]]}}
// Every colour of the first list carries white letters, of the second one black: the contrast is checked by tests/looks.cjs.
const HEAT={cold:['Синий и красный',[[27,82,128],[66,74,84],[150,56,34]],[[170,208,242],[240,240,234],[246,172,150]]],traffic:['Зелёный, жёлтый, красный',[[24,92,58],[108,88,18],[150,48,34]],[[160,220,174],[252,240,168],[246,172,152]]],
  rainbow:['Радуга',[[36,62,146],[12,98,108],[36,102,46],[120,88,14],[152,46,36]],[[170,196,244],[166,226,226],[186,230,162],[250,234,148],[246,174,148]]],safe:['Сине-жёлтый, если плохо различаете цвета',[[18,54,106],[78,82,94],[130,104,18]],[[164,198,242],[238,238,232],[244,212,104]]]}
let look='dark',paint='look',dense=''
const lightLook=()=>!!LOOKS[look].light
const stops=(l=look,p=paint)=>{const x=p==='look'?LOOKS[l].own:p;return Array.isArray(x)?x:HEAT[x][LOOKS[l].light?2:1]}
const blend=(s,t)=>{const x=Math.max(0,Math.min(1,t))*(s.length-1),i=Math.min(s.length-2,Math.floor(x)),k=x-i;return s[i].map((a,j)=>Math.round(a+(s[i+1][j]-a)*k))}
/** The colour of a cell: 0 the smallest number of the table, 1 the largest. */
const heat=t=>paint==='none'?'var(--cell)':`rgb(${blend(stops(),t)})`
/** The same for a canvas, which knows no variables; without colouring the shape is shaded a little, or it could not be seen. */
const shade=t=>`rgb(${blend(paint==='none'?stops(look,'look'):stops(),t)})`
/** The letters of the canvas are those of the page. */
const face=()=>getComputedStyle(document.body).fontFamily
/** In a look where every reading has a colour of its own, the line, the dial and the number share it. */
const HUES=['Обороты','Нагрузка','Смесь','Угол зажигания','Дроссель','Двигатель','Момент','Напряжение','Воздух на впуске','Воздух','Лямбда','Клапан ХХ','Впрыск'],ALSO={'Расход воздуха':'Воздух','Лямбда-зонд':'Лямбда','АЦП ДМРВ':'Воздух','Откат по детонации':'Угол зажигания'}
const hueName=n=>'--h'+HUES.indexOf(ALSO[n]||n),hue=n=>{const c=getComputedStyle(document.documentElement);return c.getPropertyValue(hueName(n)).trim()||c.getPropertyValue('--acc')}

function theme(t,p,d){
  look=LOOKS[t]?t:'dark';if(p!==undefined)paint=p==='look'||p==='none'||HEAT[p]?p:'look';if(d!==undefined)dense=d
  const h=document.documentElement;h.dataset.theme=look;h.classList.toggle('dense',dense===''?!!LOOKS[look].dense:dense==='1')
  store.set('theme',look);store.set('paint',paint);store.set('dense',dense);lookMenu();if(map){table();surface()}}
function lookMenu(){
  const chips=id=>[0,.25,.5,.75,1].map(t=>{const i=el('i');i.style.background=`rgb(${blend(stops(id,paint==='none'?'look':paint),t)})`;return i})
  const card=([id,l])=>{const b=el('button',{className:'look',onclick:()=>theme(id)},el('span',{textContent:l.t}),el('b',{textContent:'3674'}),el('em',{},...chips(id)));b.dataset.theme=id;b.setAttribute('aria-pressed',id===look);return b}
  const s=el('select',{id:'paint',onchange:e=>theme(look,e.target.value)},...[['look','Как в оформлении'],...Object.entries(HEAT).map(([k,h])=>[k,h[0]]),['none','Без заливки']].map(([value,textContent])=>el('option',{value,textContent})));s.value=paint
  const c=el('input',{type:'checkbox',id:'denseBox',onchange:e=>theme(look,undefined,e.target.checked?'1':'0')});c.checked=document.documentElement.classList.contains('dense')
  const at=document.activeElement?.closest?.('#lookMenu .look')?.dataset.theme;$('lookMenu').replaceChildren(el('div',{id:'looks'},...Object.entries(LOOKS).map(card)),el('label',{},'Цвета таблиц',s),el('label',{className:'check'},c,'Плотно: больше строк на экране'))
  if(at)$('lookMenu').querySelector(`[data-theme=${at}]`).focus()}
