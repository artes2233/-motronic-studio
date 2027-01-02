'use strict'
const $=id=>document.getElementById(id),KEY=document.querySelector('meta[name=studio-key]').content
const el=(tag,props={},...kids)=>{const e=Object.assign(document.createElement(tag),props);e.append(...kids);return e}
const store={get(k,d){try{return localStorage.getItem(k)??d}catch{return d}},set(k,v){try{localStorage.setItem(k,v)}catch{}}}
async function api(path,body,raw){
  const post=body!==undefined
  // All ordinary virtual controls are bound to the attached source. The
  // speed setting intentionally remains available before the engine starts.
  if(path==='control'&&post&&body.what!=='speed'&&body.owner===undefined)
    body={...body,owner:state.source==='virtual'?state.diagOwner||'':''}
  const r=await fetch('/api/'+path,{method:post?'POST':'GET',headers:{'X-Key':KEY,...(post&&!raw?{'Content-Type':'application/json'}:{})},body:post?(raw?body:JSON.stringify(body)):undefined})
  const j=await r.json().catch(()=>({error:'Программа не отвечает.'}))
  if(!r.ok)throw Error(j.error||'Ошибка '+r.status)
  return j
}
let toastTimer
function toast(t){$('toast').textContent=t;$('toast').classList.add('show');clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').classList.remove('show'),4200)}
const act=fn=>async(...a)=>{try{await fn(...a)}catch(e){toast(e.message)}}
const when=t=>{const d=new Date(t),n=new Date(),day=new Date(n.getFullYear(),n.getMonth(),n.getDate()),h=d.toLocaleTimeString('ru',{hour:'2-digit',minute:'2-digit'});return d>=day?'сегодня, '+h:d>=day-864e5?'вчера, '+h:d.toLocaleDateString('ru',{day:'numeric',month:'short',...d.getFullYear()!==n.getFullYear()?{year:'numeric'}:{}})+', '+h}

// ---- firmware model
let wasRec=false,logNew=false,logPick=false,tape=[] // tape: the frames of the recording that is being made
let deskTick=()=>{},deskCal=()=>{},deskHas=()=>false,saveTick=()=>{},guard=f=>f(),guardCal=()=>{},guardPaint=()=>{},guardCell=()=>'',helpOf=()=>null,level='master',levelSet=()=>{},viewLabel=()=>{},road=()=>{},roadTick=()=>{},studyTick=()=>{},pullTick=async()=>{},trimTick=()=>{},whyTick=()=>{},stepsAt=()=>{},autoSide=()=>{},analyzeTick=()=>{},storyOf=()=>[],parts=()=>{},logTick=async()=>{},base=()=>['открытым файлом',orig] // filled in by the files after this one
let maps=[],block={id:'',base:0,cells:{}},map,cal,orig,stockCal,calStart,state={},rawMode=false,air40=null // MS40: the addition for another air meter in the program of the ECU, see Core/Ms40Air.cs
const bytes=h=>Uint8Array.from(h.match(/../g),x=>parseInt(x,16)),hex=a=>[...a].map(x=>x.toString(16).padStart(2,'0')).join('')
const cells=m=>m.rows*m.cols,step=m=>m.bits/8,limit=m=>m.bits===16?65535:255
const rd=(src,m,i)=>{const o=m.addr-calStart+i*step(m);return m.bits===16?m.be?src[o]<<8|src[o+1]:src[o]|src[o+1]<<8:src[o]} // be: the high byte comes first
// scale.per: the unit depends on the row axis (coil charge time is stored as a crank angle)
const scaleOf=(m,i=0)=>rawMode||!m.scale?{k:1,b:0,unit:m.scale?'сырое число':'число ЭБУ',dec:0}:m.scale.per?{...m.scale,k:m.scale.k/m.axes[0].raw[Math.floor(i/m.cols)]}:m50MafCurve(m)?{...m.scale,dec:2}:m.scale
// scale.sgn: the program reads the number as a signed one. scale.ntc: the code of a Siemens temperature input, no straight line. scale.inv: the number is a time, the speed is this constant divided by it.
const signed=(m,v)=>scaleOf(m).sgn&&v>limit(m)/2?v-limit(m)-1:v
const inUnits=(m,v,i)=>{const s=scaleOf(m,i);return s.ntc?ntcAt(v):s.inv?s.inv/Math.max(v,1):signed(m,v)*s.k+s.b}
const toStored=(m,x,i)=>{const s=scaleOf(m,i);if(s.inv)return s.inv/x;if(!s.ntc)return(x-s.b)/s.k;let b=0;for(let v=1;v<256;v++)if(Math.abs(ntcAt(v)-x)<Math.abs(ntcAt(b)-x))b=v;return b}
const show=(m,v,i)=>inUnits(m,v,i).toFixed(scaleOf(m,i).dec)
const num=t=>Number(String(t).trim().replace(',','.').replace('−','-'))
// How the sensor signal gets to the ADC, remembered per project: the factory input takes 1.9 V off, a reworked board passes it straight through.
const mafDirect=()=>store.get('mafin-'+(state.file?.project||''),'')==='direct',mafVolt=x=>mafDirect()?(4*x+2)/1023*5:1.899+x*4*.003175
const AX={ // axis variable -> label, conversion, live value from the ECU's own register file
  CD:{t:'Обороты, об/мин',f:x=>x*40},D2:{t:'Нагрузка, мс',f:x=>(x*.05).toFixed(1)},D0:{t:'Температура воздуха, °C',f:x=>Math.round(x*.75-48)},
  D4:{t:'Температура двигателя, °C',f:x=>Math.round(x*.75-48)},CB:{t:'Дроссель, %',f:x=>Math.round((x+3)/2)},D5:{t:'Напряжение, В',f:x=>(x*.0681).toFixed(1)},
  D3:{t:'Нагрузка без сглаживания, мс',f:x=>(x*.05).toFixed(1)},C9:{t:'Расход воздуха, кг/ч',f:x=>x*4},CF:{t:'Как быстро падают обороты, об/мин за секунду',f:x=>x*10},
  // M3.3.1 and MS40
  MAF5:{t:'Сигнал ДМРВ, В примерно',f:x=>(x*5/256).toFixed(2)},'+5':{t:'прибавить, В',f:x=>'+'+(x*5/256).toFixed(2)},M32:{t:'Обороты, об/мин',f:x=>x*32},M8:{t:'Обороты, об/мин',f:x=>x*8},
  L54:{t:'Нагрузка, мг воздуха на ход',f:x=>Math.round(x*5.4257)},L27:{t:'Нагрузка, мг воздуха на ход',f:x=>Math.round(x*2.71285)},ECT:{t:'Температура двигателя, °C',f:x=>ntc(x)},IAT:{t:'Температура воздуха, °C',f:x=>ntc(x)},VB:{t:'Напряжение, В',f:x=>(x*.1).toFixed(1)},
  TP:{t:'Дроссель сверх закрытого, В',f:x=>(x*5/256).toFixed(2)},TI:{t:'Время впрыска, мс',f:x=>(x*.004).toFixed(1)},AIR:{t:'Расход воздуха, кг/ч',f:x=>Math.round(x*.25)},AIRV:{t:'Нужно воздуха через клапан, кг/ч',f:x=>Math.round(x*.2754)},
  D6:{t:'Циклов после первой вспышки',f:x=>x},D1:{t:'Время после горячего пуска, шагов',f:x=>x},CA:{t:'Потенциометр CO, шаг от середины',f:x=>x-128},'1C':{t:'Разница с целью, об/мин',f:x=>x*10},R10:{t:'Обороты, об/мин',f:x=>x*10},KMH:{t:'Скорость, км/ч',f:x=>Math.round(x*1.156)},27:{t:'Напряжение датчика, В',f:x=>(x*5/255).toFixed(2)},
  // BMW's own DME31 scale for this input: the ECU board subtracts 1.9 V from the sensor before the ADC.
  MAF:{t:'Напряжение на датчике ДМРВ, В',f:x=>mafVolt(x).toFixed(2)},'+':{t:'прибавить, В',f:x=>'+'+(x*4*(mafDirect()?5/1023:.003175)).toFixed(2)},'-':{t:'',f:()=>''},'=':{t:'',f:()=>scaleOf(map).unit}}
// Siemens: the usual 2.5 kOhm sensor on a 1 kOhm pull-up, 0-255. The program's own density table has exactly these temperatures at its codes.
const NTC=[[26114,-30],[15462,-20],[9397,-10],[5896,0],[3792,10],[2500,20],[1707,30],[1175,40],[834,50],[596,60],[436,70],[323,80],[243,90],[187,100],[144,110],[113,120],[89,130]]
function ntcAt(x){const r=1000*x/(256-Math.min(255,x));if(!(r>0))return 130;let i=1;while(i<NTC.length-1&&r<NTC[i][0])i++;const[a,t]=NTC[i-1],[b,u]=NTC[i];return Math.max(-40,Math.min(130,t+(u-t)*Math.log(r/a)/Math.log(b/a)))}
const ntc=x=>Math.round(ntcAt(x))
const siemens=()=>block.proto.tele==='ms40',ms41=()=>block.proto.tele==='ms41',fileOnly=()=>block.proto.kind==='file',m31=()=>block.proto.kind==='r',old17=()=>!!block.bench17/* Motronic 1.3 and 1.7 with a bench */,mass=()=>siemens()||ms41()||!!block.proto.mass // mass: the load is milligrams of air a stroke, the injection comes in microseconds
// The 402 uses different descriptor meanings than 403/405. Its validated
// catalogue carries the axis metadata; unknown descriptors stay RAW even
// when the same register number has a physical meaning on another ECU.
const reference0659=()=>block?.id==='ms41_1429373_0659'||block?.id==='ms41_1429373_0659_cal24'
const is402=()=>block.id.startsWith('402_')
const protected402=m=>!!m&&is402()&&!block.editRanges?.some(([a,n])=>m.addr>=a&&m.addr+cells(m)*step(m)<=a+n)
// Exact layout only: 7951's own XDF supplies the unsigned RAW knot labels,
// not proof that the catalogue's physical conversions have been measured.
const m50XdfMap=m=>block.id==='7951'&&!!m&&m.id>=1&&m.id<=99&&m.axes.every(a=>Number.isInteger(a.at))
const m50MafCurve=m=>block.id==='7951'&&!!m&&m.id===100&&m.addr===0x6BFC&&m.rows===32&&m.cols===8&&m.bits===16&&!m.be&&m.scale?.k===.25&&m.scale.b===0&&m.axes?.[0]?.var==='MAF'&&m.axes?.[1]?.var==='+'
const m50RawAxis=a=>block.id==='7951'&&(Number.isInteger(a.at)&&!a.enc||a.var==='MAF'||a.var==='+')
const ax=a=>rawMode&&m50RawAxis(a)?{t:a.var==='MAF'?'Индекс АЦП0, RAW':a.var==='+'?'Смещение индекса, RAW':'Ось '+a.var+', RAW',f:x=>a.var==='+'?'+'+x:x}:((reference0659()||(block?.id==='ms45_4570lg23_ref'&&Number.isInteger(a.at)))&&rawMode)?{t:(a.t||'Ось')+' (RAW)',f:x=>x}:is402()?(rawMode?{t:'Ось '+a.var+', RAW',f:x=>x}:{t:a.t||('Дескриптор '+a.var+', RAW'),f:x=>+(x*(a.k??1)+(a.b??0)).toFixed(a.dec??0)}):block.id==='7951'&&a.var==='MAF'?{...AX.MAF,t:'Расчётное напряжение ДМРВ, В ≈'}:AX[a.var]||(a.var==='N'?{t:a.t,f:x=>+(x*(a.k||1)+(a.b||0)).toFixed(a.dec||0)}:0)||{t:a.var==='M'?(a.t||'Ось '+a.no)+', числа ЭБУ':'Ячейка ЭБУ '+a.var.replace('?','')+', числа ЭБУ',f:x=>x}
// M43 uses the ordinary shared session only. File/reference mode and a CPU-only probe can never qualify as a live engine frame.
const m43Block=(b=state.file?.block)=>/^M43(?:\s|B|$)/i.test(b?.engine||'')
function m43Frame(s=state){
  const b=s.file?.block,f=s.frame
  return m43Block(b)&&b.id===block.id&&b.bench&&s.source==='virtual'&&typeof s.run==='string'&&s.run&&f&&Number.isFinite(f.t)?f:null
}
// Rows and columns as in the firmware and in TunerPro: speed downwards, load to the right. One button swaps them.
let swapped=store.get('swap','')==='1'
const shortUnit=a=>{const t=ax(a).t;return rawMode&&m50RawAxis(a)?'RAW':a.var==='CD'?'об/мин':t.includes(', ')?t.split(', ').pop():t}
/** The air meter curve is one row of 256 points. It is shown folded, 32 lines of 8 as in the file descriptions, or as one column of 256. */
const folded=m=>/^MAF5?$/.test(m.axes[0].var)
// Only the independently verified 6901 calibration layout (including its exact-size
// derived window). The 512 XDF voltage labels are index*5/512. Other SW remain unchanged.
const me72MafCurve=m=>!!m&&((block.id==='me72_6901'&&m.addr===0x132B2)||(block.id==='me72_6901_10000'&&m.addr===0x32B2))&&m.std==='MLHFM'&&m.rows===32&&m.cols===16&&m.bits===16&&!m.be&&m.scale?.k===.1&&m.scale?.b===0
// M44 source XDF splits the same 256 ADC indices into 16 rows and columns.
// Limit the new view to its qualified layouts (M62 sister shapes are not qualified by this).
const m44MafOffsets={m52_23:[0,0x89EE],m52_34:[0,0x8AD8],m52_40:[0,0x8ADA],m52_34_cal16:[0x8000,0xAD8],m52_40_cal16:[0x8000,0xADA]}
const m44MafCurve=m=>!!m&&m44MafOffsets[block.id]?.[0]===block.base&&m44MafOffsets[block.id]?.[1]===m.addr&&m.std==='MAF Scaling'&&m.rows===16&&m.cols===16&&m.bits===16&&!m.be&&m.scale?.k===.212&&m.scale?.b===0&&m.axes[0]?.k===80/256&&m.axes[1]?.k===5/256
const foldable=m=>folded(m)||me72MafCurve(m)||m44MafCurve(m)
let long=store.get('maf256','')==='1',me72Long=store.get('me72maf512','1')==='1',m44Long=store.get('m44maf256','1')==='1'
const curveLong=m=>me72MafCurve(m)?me72Long:m44MafCurve(m)?m44Long:long
function view(m){
  if((me72MafCurve(m)||m44MafCurve(m))&&curveLong(m)){const n=me72MafCurve(m)?512:256,raw=[...Array(n).keys()];return{R:n,C:1,col:{var:'=',raw:[0]},row:{var:'N',t:'Сигнал ДМРВ, В',k:5/n,b:0,dec:4,raw},up:false,long:true,idx:r=>r,rowRaw:r=>r}}
  if(long&&folded(m)){const raw=[...Array(256).keys()];return{R:256,C:1,col:{var:'=',raw:[0]},row:{...m.axes[0],raw},up:false,long:true,idx:r=>r,rowRaw:r=>r}}
  const two=m.cols>1,flip=two&&swapped,col=two?m.axes[flip?0:1]:m.axes[0],row=two?m.axes[flip?1:0]:null
  const R=row?row.raw.length:1,C=col.raw.length,up=row&&!is402()&&row.var==='D2'
  const idx=(r,c)=>{const rr=up?R-1-r:r;return !two?c:flip?c*m.cols+rr:rr*m.cols+c}
  return{R,C,col,row,up,flip,idx,rowRaw:r=>row.raw[up?R-1-r:r]}
}
let V,sel={r0:0,c0:0,r1:0,c1:0}
// Several maps are on the desk at once and any of them can be edited. map, V and sel always belong to the active pane:
// 0 is the big table, the others are the side tables of layout.js. inPane borrows another pane for a moment, to draw it.
const panes=[{grid:$('grid'),wrap:$('gridWrap')}];let pane=0
function swapPane(k){Object.assign(panes[pane],{map,V,sel});pane=k;({map,V,sel}=panes[k])}
const inPane=(k,fn)=>{const was=pane;if(k===was)return fn();swapPane(k);try{return fn()}finally{swapPane(was)}}
/** The user goes to another table: buttons, keys, the cell and the shape follow. */
function toPane(k){if(k===pane)return;swapPane(k);paneShow();barKey='';if(map){info();surface()}}
function paneShow(){panes.forEach((p,i)=>p.wrap.classList.toggle('idle',i!==pane));$('editing').textContent=pane?`Кнопки правят ${['','вторую','третью','четвёртую'][pane]}: ${map.title}`:''} // its place is always there: nothing may move under a pressed mouse
let tabPick=()=>null
const mainMap=()=>pane?panes[0].map:map
const range=()=>({a:Math.min(sel.r0,sel.r1),b:Math.max(sel.r0,sel.r1),c:Math.min(sel.c0,sel.c1),d:Math.max(sel.c0,sel.c1)})
const changed=m=>{let n=0;for(let i=0;i<cells(m);i++)if(rd(cal,m,i)!==rd(orig,m,i))n++;return n}
// Bosch: breakpoints live in the file in front of each table as steps, a point is 256 minus the steps from it to the end of the axis.
// Siemens: the axis is a separate list of plain numbers, often shared by several tables.
const addrOf=m=>(m.addr+block.base).toString(16).toUpperCase(),noOf=m=>m.no??String(m.id)
const axisBytes=m=>m.axes.filter(a=>a.at!==undefined).map(a=>a.enc?[a.at,a.raw.length*(a.enc==='word'?2:1)]:[a.at-2,a.raw.length+2])
function readAxes(){for(const m of maps)for(const a of m.axes){if(a.at===undefined)continue;const o=a.at-calStart,n=a.raw.length
  if(a.enc==='word')for(let i=0;i<n;i++){const v=a.be?cal[o+2*i]<<8|cal[o+2*i+1]:cal[o+2*i]|cal[o+2*i+1]<<8;a.raw[i]=a.sgn&&v>32767?v-65536:v}
  else if(a.enc)for(let i=0;i<n;i++)a.raw[i]=a.sgn&&cal[o+i]>127?cal[o+i]-256:cal[o+i]
  else{let sum=0;for(let i=n-1;i>=0;i--){sum+=cal[o+i];a.raw[i]=256-sum&255}const c=cal[o-2].toString(16).toUpperCase().padStart(2,'0');if(a.var!=='N'&&(!['1C','1D'].includes(c)||!['R10','KMH'].includes(a.var)))a.var=Object.keys(block.cells).length?block.cells[c]||'?'+c:c}}}
/** Another ECU program: its own list of maps. */
async function useBlock(id,layout,variant){if(block.id===id&&(layout===undefined||block.dir===layout)&&(block.catalogVariant??null)===(variant??null))return;const b=await api('catalog');block=b;maps=b.maps;toPane(0);map=null;for(const p of panes.slice(1))p.map=null;past.length=next.length=0;openGroups.clear();try{fav=new Set(JSON.parse(store.get('fav-'+id,'[]')))}catch{fav=new Set};store.set('block',id);document.body.dataset.block=id
  const m4=ms41(),f=b.proto.kind==='frame'&&!mass(),sh=frameShift(b.id);trackOwn=m4?trackMaker(b.proto.watch):null;rules=f?frameRules(b.proto.tele,sh):siemens()?siemensRules(id==='ms40_1'):null
  const mg=mass(),L=old17()?['число ЭБУ',0,[0,200]]:mg?['мг/ход',0,[0,600]]:['мс',2,[0,10]];[G[1][1],G[1][3],G[1][4]]=L;[CH[1][1],CH[1][3]]=L;document.querySelectorAll('#gauges small')[1].textContent=L[0];CH[11][1]=old17()?'из 255':'из 1023'
  if(old17()){const of=r=>maps.filter(m=>r.test(m.title)).map(m=>m.id);TURNS=MAINS=[of(/^Топливо: (обычная езда|холостой ход)/),of(/^Угол зажигания: (обычная езда|полный газ|холостой ход)/)]}
  else if(fileOnly())TURNS=MAINS=[];else{TURNS=!f?m4?[[23622,27984,27082]]:b.proto.kind==='r'?TURNS7:id==='ms40_1'?[[204,205,521],[500,501,502,505]]:[[205,522]]:b.proto.tele==='404'?[[58,62,60],[112,126,116],[166,168],[24,26],[130,134]]:[[92,98,100,94,96],[150,168,170,154,156],[222,224],[42,44],[176,178],[8,10,12,14]].map(r=>r.map(sh))
  MAINS=!f?m4?[[22552],[23622,27984,27082]]:b.proto.kind==='r'?[[28,31,25,27,26],[47,55,58,57],[90,91,88,89]]:id==='ms40_1'?[[202],[204,205,521]]:[[203],[205,522]]:TURNS.slice(0,2)}const bare=m4||fileOnly();$('cmpStock').textContent='образцом: '+b.ref;$('cmpStock').hidden=bare;if(bare&&$('cmpWith').value==='stock')$('cmpWith').value='orig'
  $('refProof').replaceChildren($('refProof').options[0],...Object.keys(PROOF).filter(p=>maps.some(m=>m.proof===p)).map(p=>el('option',{value:p,textContent:PROOF[p][0][0].toUpperCase()+PROOF[p][0].slice(1)})));$('refProof').value=''}
/** A table by its Russian name: some blocks keep the maker's own label after it in brackets. */
const named=(m,t)=>m.title===t||m.title===t+` (${m.std})`,titled=m=>m.std&&m.title.endsWith(`(${m.std})`)?[m.title.slice(0,-m.std.length-2),el('small',{className:'std',textContent:`(${m.std})`})]:[m.title]
/** The curve of an air meter only rises. Where it falls again the file was damaged, as by a division byte by byte: the engine is measured wrong there and stalls. */
function meterFalls(d){const m=maps.find(m=>named(m,'Характеристика ДМРВ'));if(!m||cells(m)<64)return 0;let n=0;for(let i=1;i<cells(m);i++){const a=rd(d,m,i-1),b=rd(d,m,i);if(b<a*.98-1)n++}return n}
// A new opened project has its own comparison/history context, even for identical layouts.
let fileOpenEpoch=0,compareFileReset=()=>{},fileSource=''
async function openCal(c){fileOpenEpoch++;compareFileReset();await useBlock(c.block,c.layout,c.catalogVariant);takeCal(c);if(block.moved?.length&&!openCal.told){openCal.told=true;toast(`В чипе есть заводское обновление BMW: ${block.moved.length} таблиц перенесены. Показаны те, с которыми ЭБУ работает.`)}if(!map)pick(maps.find(m=>String(m.id)===store.get('map-'+block.id,''))||maps[0])}
let guardFor=''
function takeCal(c){fileSource=c.source??c.name;calStart=c.start;air40=c.air40??null;cal=bytes(c.data);orig=bytes(c.original);stockCal=bytes(c.stock);readAxes();m173AddrTool.reset(c);$('fileName').textContent=c.name;let n=0;for(let i=0;i<cal.length;i++)n+=cal[i]!==orig[i];$('fileEdits').textContent=n?`изменено: ${n}`:'';$('save').classList.toggle('primary',n>0);$('fileName').title=c.name;guardCal(c.block+c.original.length+c.original!==guardFor);guardFor=c.block+c.original.length+c.original;if(map){list();table();surface()}if(!$('file').hidden)fileShown()}

// ---- list
const openGroups=new Set
let listMode=store.get('list','all'),fav=new Set
for(const b of document.querySelectorAll('[data-list]'))b.onclick=()=>{listMode=b.dataset.list;store.set('list',listMode);$('search').value='';$('mapList').scrollTop=0;list()}
$('star').onclick=()=>{toPane(0);fav.has(map.id)?fav.delete(map.id):fav.add(map.id);store.set('fav-'+block.id,JSON.stringify([...fav]));star();list()}
function star(){const on=fav.has(map.id);$('star').textContent=on?'★':'☆';$('star').title=on?'Убрать из избранных':'В избранные';$('star').setAttribute('aria-pressed',on)}
function list(){
  const q=$('search').value.trim().toLowerCase(),box=$('mapList'),top=box.scrollTop,kids=[]
  const focused=q&&box.contains(document.activeElement)?document.activeElement.dataset.mapId:null
  // A qualified read-only catalogue can have no physically named main tables yet.
  const onlyMain=level==='novice'&&(!block.referenceOnly||maps.some(m=>m.main));
  const item=m=>{const n=changed(m),b=el('button',{className:'map'+(using(m)?' live':''),title:using(m)?'ЭБУ сейчас читает эту карту':'',onclick:()=>pick(m)},...m.std?[el('span',{},...titled(m))]:[m.title]);b.dataset.mapId=String(m.id);if(n)b.append(el('i',{textContent:n,title:'Изменено ячеек'}));if(m===mainMap())b.setAttribute('aria-current','true');return b}
  for(const b of document.querySelectorAll('[data-list]'))b.setAttribute('aria-pressed',b.dataset.list===listMode)
  const only=(id,on)=>{const b=document.querySelector(`[data-list=${id}]`);b.hidden=!on&&listMode!==id;return!b.hidden};$('listMode').hidden=![only('live',!!live),only('fav',fav.size>0)].some(Boolean) // a filter with nothing to show stays away
  document.querySelector('[data-list=live]').textContent=live?`В работе ${maps.filter(using).length}`:'В работе'
  if(!q&&listMode==='live'&&!live)kids.push(el('p',{className:'muted',textContent:'Здесь будут карты, которые ЭБУ читает в эту секунду. Запустите двигатель на стенде или подключитесь к машине.'}))
  else if(!q&&listMode==='fav'){kids.push(...maps.filter(m=>fav.has(m.id)).map(item));if(!kids.length)kids.push(el('p',{className:'muted',textContent:'Пока пусто. Откройте карту и нажмите звёздочку рядом с её названием.'}))}
  else if(!q&&listMode==='live'){const f=maps.filter(using);let g='';for(const m of[...f].sort((a,b)=>b.main-a.main||a.group.localeCompare(b.group))){const h=m.main?'Главные':m.group;if(h!==g)kids.push(el('h3',{textContent:g=h}));kids.push(item(m))}}
  else if(q){const f=maps.filter(m=>(!onlyMain||m.main)&&(m.title+' '+m.group+' №'+noOf(m)+' '+addrOf(m).toLowerCase()+' '+m.note+' '+(m.std||'')).toLowerCase().includes(q));kids.push(...f.map(item));if(!f.length)kids.push(el('p',{className:'muted',textContent:'Ничего не нашлось.'}))}
  else{
    let g='';for(const m of maps.filter(m=>m.main)){if(m.group!==g)kids.push(el('h3',{textContent:g=m.group}));kids.push(item(m))}
    for(const[head,isConst]of onlyMain?[]:[['Остальные таблицы',false],['Константы',true]]){kids.push(el('h3',{textContent:head}))
    for(const g of[...new Set(maps.map(m=>m.group))]){const f=maps.filter(m=>!m.main&&!!m.const===isConst&&m.group===g),key=head+g;if(!f.length)continue
      const late=maps.length>800&&!openGroups.has(key),d=el('details',{open:openGroups.has(key)},el('summary',{textContent:`${g} (${f.length})`}),...late?[]:f.map(item));d.ontoggle=()=>{if(d.open&&d.children.length<2)d.append(...f.map(item));d.open?openGroups.add(key):openGroups.delete(key)};kids.push(d)}} // thousands of tables: a closed group is filled when it is opened
  }
  if(onlyMain&&!q&&listMode==='all')kids.push(el('p',{className:'muted',textContent:`Ещё ${maps.filter(m=>!m.main).length} карт и констант есть в подробном виде: меню «Вид».`}))
  box.replaceChildren(...kids);box.scrollTop=top;tabShow()
  // Filtered result buttons are rebuilt with map status. Keep keyboard focus on
  // the same result (never on a new result at the same index) after a refresh.
  if(focused!==null&&focused!==undefined){
    const b=mapResults().find(x=>x.dataset.mapId===focused)
    ;(b||$('search')).focus({preventScroll:true})
  }
  const count=q?mapResults().length:0,help=$('searchHelp'),msg=!q?'':count===1?'1 карта · Enter — открыть':count?count+' · ↑/↓ — выбрать, Enter — открыть':'Нет совпадений'
  if(help.textContent!==msg)help.textContent=msg
  help.hidden=!q
}
const past=[],next=[]
function walk(from,to){const id=from.pop(),m=maps.find(x=>x.id===id);if(!m)return;to.push(map.id);const keep=[past.slice(),next.slice()];pick(m);past.splice(0,99,...keep[0]);next.splice(0,99,...keep[1]);histShow()}
const histShow=()=>{$('back').disabled=!past.length;$('forth').disabled=!next.length}
$('back').onclick=()=>walk(past,next);$('forth').onclick=()=>walk(next,past)
function pick(m){toPane(0);const kept=tabPick(m,map,sel);if(map&&map!==m){past.push(map.id);if(past.length>50)past.shift();next.length=0}histShow();map=m;V=view(m);sel=kept||{r0:0,c0:0,r1:0,c1:0};picked=kept?m:null;trail=[];if(!m.main)openGroups.add((m.const?'Константы':'Остальные таблицы')+m.group);store.set('map-'+block.id,m.id);list();table();surface();$('gridWrap').focus({preventScroll:true})}

// Offline ROM address navigator for the late four-cylinder Bosch layout. A typed
// address is not evidence of MOVC and must never create a live/tracking event.
const m173AddrTool=(()=>{
  const applies=()=>block.id==='m17_660', hex4=v=>'0x'+v.toString(16).toUpperCase().padStart(4,'0')
  let epoch=0,expectedSha=null,revision=null
  const clearCoverage=()=>{const c=$('m173Coverage');c.replaceChildren();delete c.dataset.run;delete c.dataset.sha;$('m173Probe').disabled=false}
  const reset=c=>{epoch++;expectedSha=c.m173Sha256??null;revision=c.revision;const box=$('m173Addr');box.hidden=!applies();box.open=false;$('m173Hex').value='';$('m173Result').replaceChildren();clearCoverage();m173Archive.reset(c,applies()&&extra())}
  const byte=a=>a>=calStart&&a<calStart+orig.length?orig[a-calStart]:null
  // Two submitted XDFs agree on this byte span. Prove it again in the open
  // image: directory slots 95/96, 38/05 axis header, and end before next header.
  const word=a=>(byte(a)===null||byte(a+1)===null)?null:byte(a)*256+byte(a+1)
  const extra=()=>word(0x4510+95*2)===0x531D&&word(0x4510+96*2)===0x5329&&word(0x531D)===0x3805
  function choose(m,i){pick(m);for(let r=0;r<V.R;r++)for(let c=0;c<V.C;c++)if(V.idx(r,c)===i){setSel(r,c);const td=$('grid').querySelector('td[data-r="'+r+'"][data-c="'+c+'"]');td?.scrollIntoView({block:'nearest',inline:'nearest'});return}}
  function find(){
    const out=$('m173Result');out.replaceChildren()
    if(!applies()||!orig)return
    const s=$('m173Hex').value.trim();if(!/^(?:0x)?[0-9a-f]{1,4}$/i.test(s)){out.textContent='Введите адрес ROM от 0000 до FFFF (HEX).';return}
    const a=parseInt(s,16),items=[],tag=hex4(a)
    for(const m of maps){const stride=m.bits/8,delta=a-m.addr
      if(delta>=0&&delta<m.rows*m.cols*stride){
        const i=Math.floor(delta/stride),viewNow=view(m);let pos=''
        for(let r=0;r<viewNow.R;r++)for(let c=0;c<viewNow.C;c++)if(viewNow.idx(r,c)===i)pos='строка '+(r+1)+', столбец '+(c+1)
        items.push(el('div',{},el('b',{textContent:m.title+': '}),pos+' · RAW '+rd(orig,m,i),
          el('button',{textContent:'Выбрать в таблице',onclick:()=>choose(m,i)})))
      }
      for(const ax of m.axes){if(!Number.isInteger(ax.at))continue
        if(a>=ax.at&&a<ax.at+ax.raw.length)items.push(el('div',{textContent:'Ось «'+ax.t+'» карты «'+m.title+'», байт '+(a-ax.at+1)+'. Это не ячейка значений.'}))
      }
    }
    if(extra()&&a>=0x531D&&a<0x5329){
      if(a<0x5324)items.push(el('div',{textContent:a<0x531F?'Заголовок оси 0x38, пять точек; не тело карты.':'Ось 0x38, точка '+(a-0x531F+1)+'. Это не ячейка значений.'}))
      else {
        const row=el('tr'),head=el('tr')
        for(let j=0;j<5;j++){const addr=0x5324+j;head.append(el('th',{scope:'col',textContent:hex4(addr)}));row.append(el('td',{textContent:String(byte(addr)),className:addr===a?'sel':''}))}
        items.push(el('div',{},el('b',{textContent:'Справочная таблица 1×5, ячейка '+(a-0x5324+1)+' из 5'}),el('table',{className:'cells'},el('thead',{},head),el('tbody',{},row)),el('small',{textContent:'Ось 0x38 (температура ОЖ по XDF). Значения из BIN, RAW. Назначение и физическая шкала результата не подтверждены.'})))
      }
    }
    out.replaceChildren(el('b',{textContent:tag+' · '+$('fileName').textContent}),...(items.length?items:[el('div',{textContent:'Адрес не входит в тело или ось известной карты этого файла.'})]))
  }
  $('m173Probe').onclick=async()=>{
    const e=epoch,out=$('m173Coverage'),btn=$('m173Probe');clearCoverage();btn.disabled=true;out.textContent='Ожидание ответа CPU…'
    try{
      const report=await api('m173/cpu',{});if(e!==epoch||!applies())return
      // The reset-prefix status is one observation; MOVC and pin-latch
      // records are independent children of that same exact run.
      const n=v=>Number.isSafeInteger(v)&&v>=0
      const stops={READY:'Достигнут лимит наблюдения',EXTERNAL_OUTPUT_UNMODELED:'Неподтверждённый внешний выход',EXTERNAL_INPUT_UNAVAILABLE:'Нет наблюдения внешнего входа',RAM_UNAVAILABLE:'Нет подтверждённого доступа к RAM',ADC_UNAVAILABLE:'Нет подтверждённого отсчёта ADC',SERIAL_UNAVAILABLE:'Нет подтверждённого последовательного обмена',SFR_UNAVAILABLE:'Неподдерживаемый регистр',WATCHDOG_RESET:'Сброс watchdog',CPU_UNAVAILABLE:'Исполнение CPU недоступно'}
      if(report.status!=='OBSERVED'||report.source!=='CPU_ONLY'||report.engine!=='NOT_RUN'||!expectedSha||report.sha256!==expectedSha||report.revision!==revision||
        !/^[0-9a-f]{32}$/.test(report.runId||'')||!n(report.instructions)||report.instructions>64||!n(report.cycles)||!Object.prototype.hasOwnProperty.call(stops,report.stop)){
        out.textContent='Нет измерения CPU'+(report.reason?' ('+report.reason+')':'')+'. Ни чтения ячеек, ни логические выходы не подтверждены.';return
      }
      out.dataset.sha=report.sha256;out.dataset.run=report.runId
      out.replaceChildren(el('div',{textContent:'От сброса до остановки CPU: '+report.instructions+' инструкций, '+report.cycles+' циклов. Двигатель не запускался. Это не текущая рабочая точка.'}),
        el('div',{textContent:'Причина остановки: '+stops[report.stop]+' ('+report.stop+').'}))
      const same=(record,source)=>record?.runId===report.runId&&record.source===source&&record.scope==='RESET_TO_STATUS'
      const cov=report.mapReads,seen=new Set
      const cellValid=c=>{
        if(!c||!n(c.body)||!n(c.index)||c.body>65535||c.index>65535)return false
        const k=c.body+':'+c.index;if(seen.has(k))return false;seen.add(k)
        return (extra()&&c.body===0x5324&&c.index<5)||maps.some(m=>m.bits===8&&m.addr===c.body&&c.index<m.rows*m.cols)
      }
      const cellsOk=same(cov,'CPU_MOVC_COVERAGE')&&Array.isArray(cov.cells)&&cov.cells.length<=5067&&cov.cells.every(cellValid)
      if(cellsOk)out.append(el('b',{textContent:'Прочитано ячеек: '+cov.cells.length}))
      else out.append(el('div',{textContent:'Чтения ячеек CPU: нет измерения.'}))
      const ports=report.portReads,pinValid=p=>p&&[p.edges,p.completeLow,p.zeroWidth].every(v=>n(v)&&v<=1000000)&&typeof p.openLow==='boolean'&&p.edges===2*(p.completeLow+p.zeroWidth)+Number(p.openLow)
      if(same(ports,'CPU_PIN_LATCH')&&ports.s500==='UNAVAILABLE'&&ports.physicalSpark==='UNAVAILABLE'&&['p12','p13','p15'].every(k=>pinValid(ports[k]))){
        out.append(el('div',{textContent:'Логические выходы CPU (не силовые): P1.2 — '+ports.p12.completeLow+', P1.3 — '+ports.p13.completeLow+', P1.5 — '+ports.p15.completeLow+' полных LOW. S500 / физическая искра: нет наблюдения.'}))
      }else out.append(el('div',{textContent:'Логические выходы CPU: нет измерения.'}))
      if(cellsOk)for(const cell of cov.cells)out.append(el('button',{textContent:hex4(cell.body)+' ['+cell.index+']',onclick:()=>{if(e!==epoch)return;$('m173Hex').value=(cell.body+cell.index).toString(16);find()}}))

    }catch(err){if(e===epoch)out.textContent='Нет измерения CPU: '+err.message}
    finally{if(e===epoch)btn.disabled=false}
  }
  $('m173Find').onclick=find;$('m173Extra').onclick=()=>{$('m173Hex').value='5324';find()}
  $('m173Hex').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();find()}}
  return{applies,reset}
})()

// ---- table
const mix=(a,b,t)=>a.map((x,i)=>Math.round(x+(b[i]-x)*t))
const PROOF={rawdef:['по описанию, RAW','Адрес и структура подтверждены точным опубликованным описанием; физическая шкала не установлена. Приведены исходные числа.'],bench:['проверено на стенде','Значение проверено на работающей прошивке 7951 на виртуальном стенде.'],sister:['по описанию M3.3.1','Название и формула взяты из опубликованных описаний Motronic M3.3.1. На стенде не проверено.'],twin:['по аналогии с 7951','В списке этого блока на том же месте стоит таблица с теми же осями, что в 7951, часто с теми же числами. Название и единицы взяты оттуда, на этом блоке отдельно не проверялись.'],m402:['по описанию 402/7098','Назначение и шкала взяты из описания 402/7098. Адрес, оси и размеры сверены в этой версии; физически не проверено.'],vm:['проверено на виртуальном ЭБУ блока','Таблицу изменили на виртуальном ЭБУ этого самого блока, и изменилось именно то, что говорит название.'],none:['назначение неизвестно','Известны только адрес, размер и оси. Числа показаны как есть.'],xdf:['по чужому описанию','Название и шкала взяты из описаний и разборов прошивки, которые сделали другие люди. На стенде пока не проверены.'],code:['выведено из кода','Роль и единицы восстановлены по коду прошивки, на стенде не проверены. Меняйте с осторожностью.']}
const UNIT={'×':'множитель, 1.00 = как есть','°':'градусы, больше = искра раньше','° позже':'на сколько градусов позже искра','%':'проценты','% топлива':'сколько топлива добавить, %','мс':'миллисекунды','об/мин':'обороты в минуту','с':'секунды','° цикла':'градусы рабочего цикла, 720° = полный'}
function table(){inPane(0,drawMain);deskCal();info()}
function sameStockDescriptor(m){
  if(!cal||!stockCal)return false
  return m.axes.every(a=>{const i=a.at-calStart-2,n=a.raw.length+2;return i>=0&&i+n<=cal.length&&i+n<=stockCal.length&&cal.subarray(i,i+n).every((v,k)=>v===stockCal[i+k])})
}
function m50Review(m){
  if(m50XdfMap(m))return 'XDF 7951 (RAW): '+(sameStockDescriptor(m)?'оси совпадают с заводским файлом':'оси текущего файла отличаются от эталона')+'. Физическая шкала — отдельно от геометрии XDF.'+(m.axes.some(a=>a.var==='CD')?' CD × 40 об/мин.':'')+' Другие шкалы по источникам каталога.'+(m.id===87?' Отдельный XDF MAF/Idle: порог сравнения ×10 об/мин, не заданный ХХ.':m.id===91?' Не путать с порогом №87 (0x7802).':'')
  if(m50MafCurve(m))return '256 слов LE16 (XDF: индекс и RAW). Вольты — расчёт по входу; кг/ч ≈ RAW/4 по сравнению с Bosch 025/B20, не измеренная кривая Bosch 011/B25.'
  if(block.id==='7951'&&(m.id===101||m.id===102||m.id>=203&&m.id<=251)){
    if(m.id===207||m.id===208)return 'Хранение — беззнаковое слово; сравнение в ЭБУ — знаковое. Нормировка внутреннего слова не является измеренным процентом топлива.'
    return 'Константа из 51 позиции KB44: точное RAW-хранение; физический смысл и шкала — по источнику каталога, не доказаны одним совпадением байтов.'
  }
  return ''
}
function drawMain(){
  $('mapTitle').replaceChildren(...titled(map));star();$('mapNote').textContent=$('mapNote').title=[map.note||'Точное назначение и единицы не подтверждены.',m50Review(map)].filter(Boolean).join(' ')
  $('partsGo').hidden=!(m31()?[9,100,102,204]:block.proto.kind==='frame'?[1000,1001]:[]).includes(map.id)
  const hp=helpOf(map);$('mapHelp').replaceChildren(...hp?[el('p',{},el('b',{textContent:'Прибавить: '}),hp.more+'.'),el('p',{},el('b',{textContent:'Убавить: '}),hp.less+'.')]:[])
  const p=PROOF[map.proof];$('proof').textContent=p[0];$('proof').title=p[1];$('proof').className='proof '+map.proof
  const s=scaleOf(map),[baseName,B]=base(),D=difference(B),me72Curve=me72MafCurve(map),m44Curve=m44MafCurve(map);$('swap').hidden=!V.row||!!V.long;$('axisOn').replaceChildren(...[['diff','разница ×'],['raw','сырые числа ×']].filter(([id])=>$(id).checked).map(([id,t])=>el('button',{textContent:t,title:'Показать обычные значения',onclick:()=>$(id).click()})))
  $('mafView').hidden=!foldable(map);$('mafView').title=me72Curve?'512 точек MLHFM, напряжение index×5/512, до отдельного MLOFS':m44Curve?'256 точек M44, напряжение index×5/256 В по XDF':'Та же кривая: таблицей по 8 точек в строке или одним столбцом'
  for(const b of $('mafView').children){b.setAttribute('aria-pressed',(b.dataset.long==='1')===curveLong(map));b.textContent=b.dataset.long==='1'?(me72Curve?'512×1':'256×1'):(me72Curve?'32×16':m44Curve?'16×16':'32×8')}
  me72MafCsv.hidden=!me72Curve;m44MafCsv.hidden=!m44Curve;m50MafCsv.hidden=!m50MafCurve(map)
  $('axisX').textContent=[V.row&&(V.up?'↑ ':'↓ ')+ax(V.row).t,ax(V.col).t+(V.row&&ax(V.col).t?' →':''),D?`разница с ${baseName}, ${s.unit}`:'ячейки: '+(UNIT[s.unit]||s.unit)+(me72Curve?' (MLHFM до MLOFS)':m44Curve?' (M44, шкала XDF)':m50MafCurve(map)&&!rawMode?' (оценка RAW/4)':'')].filter(Boolean).join('   ·   ')
  fill($('grid'));m173Archive.paint($('grid'),map,V);$('raw').parentElement.hidden=!map.scale&&!reference0659();const cn=$('grid').querySelector('.corner');if(cn)cn.title=$('axisX').textContent;fitRows();trace();guardPaint()
}
const difference=B=>diffMode&&B?i=>+show(map,rd(cal,map,i),i)-+show(map,rd(B,map,i),i):null
/** The cells of the current pane. */
function fill(grid){
  const s=scaleOf(map),D=difference(base()[1])
  let lo=1/0,hi=-1/0;for(let i=0;i<cells(map);i++){const v=signed(map,rd(cal,map,i));lo=Math.min(lo,v);hi=Math.max(hi,v)}
  let far=0;if(D)for(let i=0;i<cells(map);i++)far=Math.max(far,Math.abs(D(i)))
  const head=el('tr',{},el('th',{className:'corner',textContent:V.row?`${shortUnit(V.row)} ${V.up?'↑':'↓'}`:''})),body=el('tbody'),q=range()
  // The stored XDF knots are always available without replacing a calibrated
  // axis, including after transposition or descending-load presentation.
  const knotTip=(a,x)=>a&&m50RawAxis(a)?a.var+' = '+x+' RAW; ось из файла, не измерение':''
  for(let c=0;c<V.C;c++)head.append(el('th',{scope:'col',textContent:ax(V.col).f(V.col.raw[c]),title:knotTip(V.col,V.col.raw[c])}))
  for(let r=0;r<V.R;r++){const tr=el('tr',{},el('th',{scope:'row',textContent:V.row?ax(V.row).f(V.rowRaw(r)):'',title:V.row?knotTip(V.row,V.rowRaw(r)):''}))
    for(let c=0;c<V.C;c++){const i=V.idx(r,c),v=rd(cal,map,i),td=el('td',{textContent:show(map,v,i)});td.dataset.r=r;td.dataset.c=c
      if(D){const x=D(i);td.textContent=Math.abs(x)<1e-9?'·':(x>0?'+':'−')+Math.abs(x).toFixed(s.dec);td.style.background=heat(far?.5+x/far/2:.5)}else td.style.background=heat(hi>lo?(signed(map,v)-lo)/(hi-lo):.5);if(v!==rd(orig,map,i))td.classList.add('chg');edge(td,q);tr.append(td)}
    body.append(tr)}
  grid.replaceChildren(el('thead',{},head),body);grid.style.maxWidth=V.C<8?V.C*110+64+'px':'';grid.style.minWidth=V.C*(grid.id!=='grid'?31:document.documentElement.dataset.view==='big'?48:35)+60+'px' // a narrow panel scrolls sideways, the numbers never run into each other
}
// Fill the free height, but keep short tables looking like tables.
// rows as high as the place allows; a table that would miss by a little is pressed to fit whole, in a low panel the rows are the lowest
function fitRows(){const w=$('gridWrap'),vw=document.documentElement.dataset.view,d=document.documentElement.classList.contains('dense')||vw==='dense',low=w.closest('.panel')?.clientHeight<=580,h=Math.floor((w.clientHeight-($('grid').tHead?.offsetHeight||28)-2)/V.R)-1
  // the view «Крупный» keeps rows big for a finger and lets the table scroll; «Плотный» keeps them low like a dense look
  $('grid').style.setProperty('--rh',(vw==='big'?Math.max(38,Math.min(48,h)):d?Math.max(17,Math.min(22,h)):h>=17?Math.min(44,h):low?17:23)+'px')}
// One outline around the whole selection, a light veil inside.
function edge(td,q){const r=+td.dataset.r,c=+td.dataset.c,on=r>=q.a&&r<=q.b&&c>=q.c&&c<=q.d;td.classList.toggle('sel',on)
  td.style.boxShadow=on?[r===q.a&&'inset 0 2px',r===q.b&&'inset 0 -2px',c===q.c&&'inset 2px 0',c===q.d&&'inset -2px 0'].filter(Boolean).map(x=>x+' var(--sel)').concat('inset 0 0 0 99px var(--veil)').join(','):''}
function setSel(r,c){picked=map;sel={r0:r,c0:c,r1:r,c1:c};paintSel();panes[pane].wrap.focus({preventScroll:true})}
function paintSel(){const q=range();for(const td of panes[pane].grid.querySelectorAll('td'))edge(td,q);info()}
/** The tools for cells come with a selection the user has made. A map that was only opened says in their place what can be done. */
let picked=null
const lg23ViewOnly=()=>block?.id==='ms45_4570lg23_ref'
const siemensViewOnly=()=>lg23ViewOnly()||reference0659()
function cellBar(){hint();const on=!siemensViewOnly()&&!block.calibrationOnly&&!!map&&picked===map&&!protected402(map),q=range(),n=(q.b-q.a+1)*(q.d-q.c+1);$('cellBar').hidden=!on;$('hint').hidden=on;if(!on){$('cellMore').open=false;return}
  $('cellCount').textContent=n%10===1&&n%100!==11?`${n} ячейка`:n%10>1&&n%10<5&&(n%100<12||n%100>14)?`${n} ячейки`:`${n} ячеек`;for(const b of document.querySelectorAll('#cellBar [data-op=smooth],#cellBar [data-op=lerp]'))b.hidden=n<2}
const take_=()=>{picked=map;cellBar()}
$('setValue').oninput=()=>$('cellSet').hidden=!$('setValue').value.trim()
/** The same tools under the right button of the mouse. */
const cellMenu=el('div',{id:'cellMenu',hidden:true});cellMenu.setAttribute('role','menu');document.body.append(cellMenu)
function cellMenuAt(x,y){
  const q=range(),many=(q.b-q.a+1)*(q.d-q.c+1)>1,item=(t,f,k='')=>{const b=el('button',{onclick:()=>{cellMenu.hidden=true;f();panes[pane].wrap.focus({preventScroll:true})}},el('span',{textContent:t}),el('small',{textContent:k}));b.setAttribute('role','menuitem');return b}
  cellMenu.replaceChildren(...(siemensViewOnly()||block.calibrationOnly||protected402(map))?[]:[item('Прибавить',OPS.inc,'+'),item('Убавить',OPS.dec,'−'),item('Увеличить на 2%',OPS['pct+']),item('Уменьшить на 2%',OPS['pct-']),...many?[item('Сгладить',OPS.smooth,'S'),item('Выровнять между краями',OPS.lerp,'I')]:[]],item('Скопировать',()=>{panes[pane].wrap.focus({preventScroll:true});document.execCommand('copy')},'Ctrl+C'),...(siemensViewOnly()||block.calibrationOnly||protected402(map))?[]:[item('Вернуть как в файле',OPS.revert)])
  cellMenu.hidden=false;cellMenu.style.left=Math.min(x,innerWidth-cellMenu.offsetWidth-8)+'px';cellMenu.style.top=Math.max(8,Math.min(y,innerHeight-cellMenu.offsetHeight-8))+'px';cellMenu.firstChild.focus()}
cellMenu.onkeydown=e=>{const d={ArrowDown:1,ArrowUp:-1}[e.key];if(e.key==='Escape'){cellMenu.hidden=true;panes[pane].wrap.focus({preventScroll:true})}else if(d){e.preventDefault();const l=[...cellMenu.children];l[(l.indexOf(document.activeElement)+d+l.length)%l.length].focus()}}
addEventListener('pointerdown',e=>{if(!cellMenu.contains(e.target))cellMenu.hidden=true},true)
function info(){
  cellBar()
  const q=range(),n=(q.b-q.a+1)*(q.d-q.c+1),i=V.idx(sel.r1,sel.c1),v=rd(cal,map,i),o=rd(orig,map,i),s=scaleOf(map,i)
  const where=[V.row&&`${ax(V.row).t}: ${ax(V.row).f(V.rowRaw(sel.r1))}`,ax(V.col).t&&`${ax(V.col).t}: ${ax(V.col).f(V.col.raw[sel.c1])}`].filter(Boolean)
  $('cellInfo').replaceChildren(el('div',{className:'row'},el('h2',{textContent:n>1?`Выделено ячеек: ${n}`:'Ячейка'}),el('b',{textContent:`${show(map,v,i)} ${s.dec||s.unit!=='число ЭБУ'?s.unit:''}`})),
    el('div',{className:'muted'},...pane?[map.title,el('br')]:[],...where.flatMap(w=>[w,el('br')]),v!==o?`Было в файле: ${show(map,o,i)}`:'Как в файле',...level==='novice'?[]:[el('br'),`Адрес ${(map.addr+block.base+i*step(map)).toString(16).toUpperCase()}, в файле хранится ${v}`]),...guardCell(map,i)?[el('p',{className:'warnText',textContent:guardCell(map,i)})]:[],...storyOf(map,i))
}

// ---- edit
let chain=Promise.resolve()
function write(fn){ // edits are serialized; each one compares the bytes it was computed from, on the map and cells that were chosen when it was asked for
  if(siemensViewOnly())return toast('Справочный Siemens доступен только для просмотра.')
  if(block.calibrationOnly)return toast('Этот файл калибровок открыт только для просмотра.')
  const mine={map,V,sel:{...sel}}
  chain=chain.then(async()=>{const now={map,V,sel};let job;({map,V,sel}=mine);try{job=work(fn)}finally{({map,V,sel}=now)}if(job)takeCal(await api('write',job))}).catch(async e=>{toast(e.message);try{takeCal(await api('cal'))}catch{}})
}
/** Addresses of tables, lists of codes, marks: the program of the ECU finds its data by them, a changed one stops the engine. */
const locked=m=>m.group==='Служебные'&&/Не менять|не читает/.test(m.note)
function work(fn){
  if(protected402(map))throw Error('402: карта только для просмотра; правка этой таблицы не квалифицирована.')
  if(locked(map))throw Error('Это служебная запись блока, её не меняют.')
    const m=map,q=range(),n=step(m),half=scaleOf(m).sgn?(limit(m)+1)/2:0,o=m.addr-calStart,next=cal.slice(o,o+cells(m)*n);let a=1/0,b=-1
    for(let r=q.a;r<=q.b;r++)for(let c=q.c;c<=q.d;c++){const i=V.idx(r,c);let v=Math.max(-half,Math.min(limit(m)-half,Math.round(fn(signed(m,rd(cal,m,i)),r,c,i))));if(!Number.isFinite(v))throw Error('Введите число.')
      if(v<0)v+=2*half
      if(v===rd(cal,m,i))continue;next[i*n]=v&255;if(n===2){next[i*n+(m.be?0:1)]=v>>8;next[i*n+(m.be?1:0)]=v&255}a=Math.min(a,i);b=Math.max(b,i)}
    return b<0?null:{addr:m.addr+a*n,expected:hex(cal.slice(o+a*n,o+(b+1)*n)),next:hex(next.slice(a*n,(b+1)*n))}
}
const at=(r,c)=>signed(map,rd(cal,map,V.idx(r,c)))
const OPS={
  inc:()=>write(v=>v+1),dec:()=>write(v=>v-1),
  // A signed-offset scale has no meaningful percent, so percent always acts on the stored number.
  'pct+':()=>write(v=>Math.max(v+1,v*1.02)),'pct-':()=>write(v=>Math.min(v-1,v*.98)),
  // As in ECUMaster: "5%" and "-5%" change by a percentage, "2+" and "2-" add and subtract, "1.05*" multiplies; a plain number sets the value.
  set:()=>{const t=$('setValue').value.replace(/\s/g,''),op=/[%*+-]$/.test(t)?t.slice(-1):'',x=num(op?t.slice(0,-1):t),m=map;if(!t||t===op||!Number.isFinite(x))return toast('Введите число. Можно 5%, 2+, 2- или 1.05*.')
    write((v,r,c,i)=>op==='%'?v*(1+x/100):op==='*'?v*x:toStored(m,op?inUnits(m,v,i)+(op==='+'?x:-x):x,i))},
  revert:()=>write((v,r,c,i)=>signed(map,rd(orig,map,i))),
  smooth:()=>{const q=range();if(q.a===q.b&&q.c===q.d)return toast('Выделите несколько ячеек.');write((v,r,c)=>{let s=v*2,w=2;for(const[y,x]of[[r-1,c],[r+1,c],[r,c-1],[r,c+1]])if(y>=q.a&&y<=q.b&&x>=q.c&&x<=q.d){s+=at(y,x);w++}return s/w})},
  // Rows or columns only, for the keys H and V.
  lineH:()=>{const q=range();if(q.c===q.d)return;write((v,r,c)=>at(r,q.c)+(at(r,q.d)-at(r,q.c))*(c-q.c)/(q.d-q.c))},lineV:()=>{const q=range();if(q.a===q.b)return;write((v,r,c)=>at(q.a,c)+(at(q.b,c)-at(q.a,c))*(r-q.a)/(q.b-q.a))},
  lerp:()=>{const q=range();if(q.a===q.b&&q.c===q.d)return toast('Выделите несколько ячеек: края останутся, середина выровняется.')
    const h=q.d-q.c,w=q.b-q.a;write((v,r,c)=>{const x=h?(c-q.c)/h:0,y=w?(r-q.a)/w:0;return(at(q.a,q.c)*(1-x)+at(q.a,q.d)*x)*(1-y)+(at(q.b,q.c)*(1-x)+at(q.b,q.d)*x)*y})}
}
document.querySelectorAll('[data-op]').forEach(b=>b.onclick=()=>{$('cellMore').open=false;OPS[b.dataset.op]()})
$('undo').onclick=()=>{chain=chain.then(act(async()=>takeCal(await api('undo',{}))))}
$('redo').onclick=()=>{chain=chain.then(act(async()=>takeCal(await api('redo',{}))))}
$('setValue').onkeydown=e=>{if(e.key==='Enter'){OPS.set();panes[pane].wrap.focus()}}
$('swap').onclick=()=>{swapped=!swapped;store.set('swap',swapped?'1':'');panes.forEach((p,k)=>inPane(k,()=>{if(map){V=view(map);sel={r0:0,c0:0,r1:0,c1:0}}}));trail=[];table();surface()}
const spotOf=(v,i)=>{for(let r=0;r<v.R;r++)for(let c=0;c<v.C;c++)if(v.idx(r,c)===i)return{r,c};return{r:0,c:0}}
const me72MafCsv=el('button',{id:'me72MafCsv',textContent:'Исходная кривая CSV',title:'512 точек V, RAW и kg/h кривой MLHFM до отдельного MLOFS; только исходные байты файла',hidden:true})
$('mafView').after(me72MafCsv)
me72MafCsv.onclick=()=>{
  if(!me72MafCurve(map))return
  const lines=['index,voltage_V,raw_LE16,MLHFM_kg_h_before_MLOFS']
  for(let i=0;i<512;i++){const v=rd(orig,map,i);lines.push([i,(i*5/512).toFixed(8),v,(v*.1).toFixed(1)].join(','))}
  const url=URL.createObjectURL(new Blob([lines.join('\r\n')+'\r\n'],{type:'text/csv'}))
  el('a',{href:url,download:'ME72_6901_MLHFM_original.csv'}).click();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
// Export the original opened file, not unsaved modifications. The factory
// voltage is a calculated lower-bin value, while RAW/4 is explicitly an
// estimated flow conversion. A project-specific direct input does not turn
// either quantity into a physical sensor measurement.
const m50MafCsv=el('button',{id:'m50MafCsv',textContent:'Исходная кривая CSV',title:'256 индексов, RAW16, расчёт заводского входа и оценка RAW/4. Только исходные байты открытого файла.',hidden:true})
me72MafCsv.after(m50MafCsv)
m50MafCsv.onclick=()=>{
  if(!m50MafCurve(map))return
  const lines=['index,adc10_lower_code,factory_input_voltage_V_estimate,raw_LE16,estimated_kg_h_raw_div4']
  for(let i=0;i<256;i++){const v=rd(orig,map,i);lines.push([i,4*i,(1.899+4*i*.003175).toFixed(6),v,(v/4).toFixed(2)].join(','))}
  const url=URL.createObjectURL(new Blob([lines.join('\r\n')+'\r\n'],{type:'text/csv'}))
  el('a',{href:url,download:'7951_MAF_opened_file_curve.csv'}).click();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
const m44MafCsv=el('button',{id:'m44MafCsv',textContent:'Исходная кривая CSV',title:'256 точек по XDF: В, RAW_LE16 и кг/ч именно из открытого исходного файла, а не измерение датчика',hidden:true})
me72MafCsv.after(m44MafCsv)
m44MafCsv.onclick=()=>{
  if(!m44MafCurve(map))return
  const lines=['index,voltage_V_XDF,raw_LE16,airflow_kg_h_XDF']
  for(let i=0;i<256;i++){const v=rd(orig,map,i);lines.push([i,(i*5/256).toFixed(8),v,(v*.212).toFixed(3)].join(','))}
  const url=URL.createObjectURL(new Blob([lines.join('\r\n')+'\r\n'],{type:'text/csv'}))
  el('a',{href:url,download:block.id+'_MAF_opened_original.csv'}).click();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
for(const b of $('mafView').children)b.onclick=()=>{ // the same cell stays selected
  if(me72MafCurve(map)){me72Long=b.dataset.long==='1';store.set('me72maf512',me72Long?'1':'')}else if(m44MafCurve(map)){m44Long=b.dataset.long==='1';store.set('m44maf256',m44Long?'1':'')}else{long=b.dataset.long==='1';store.set('maf256',long?'1':'')}
  panes.forEach((p,k)=>inPane(k,()=>{if(map&&foldable(map)){const i=V.idx(sel.r1,sel.c1);V=view(map);const{r,c}=spotOf(V,i);sel={r0:r,c0:c,r1:r,c1:c}}}))
  trail=[];table();surface();$('grid').querySelector('td.sel')?.scrollIntoView({block:'nearest'})}
$('raw').onchange=e=>{rawMode=e.target.checked;table();surface()}
let diffMode=false
$('diff').onchange=e=>{diffMode=e.target.checked;table()}
/** Space, as in MaxxECU: jump to the cell the engine is in, hold to stay with it. */
function toLive(){const p=livePoint();if(!p)return toast('Рабочей точки на этой карте сейчас нет.');picked=map;sel.r0=sel.r1=Math.round(p.r);sel.c0=sel.c1=Math.round(p.c);paintSel();panes[pane].grid.querySelector(`td[data-r="${sel.r1}"][data-c="${sel.c1}"]`).scrollIntoView({block:'nearest',inline:'nearest'})}
// Copy and paste through the clipboard, tab separated: works with Excel and TunerPro.
/** The same mouse, keys and clipboard on every table. */
function wire(k){const{grid,wrap}=panes[k]
wrap.onfocus=()=>toPane(k)
wrap.addEventListener('copy',e=>{const q=range(),t=[];for(let r=q.a;r<=q.b;r++){const l=[];for(let c=q.c;c<=q.d;c++){const i=V.idx(r,c);l.push(show(map,rd(cal,map,i),i))}t.push(l.join('\t'))}e.clipboardData.setData('text/plain',t.join('\n'));e.preventDefault();toast(`Скопировано ячеек: ${(q.b-q.a+1)*(q.d-q.c+1)}`)})
wrap.addEventListener('paste',e=>{e.preventDefault();const rows=e.clipboardData.getData('text/plain').replace(/\r/g,'').replace(/\n+$/,'').split('\n').map(l=>l.split('\t').map(num)),q=range(),one=rows.length===1&&rows[0].length===1,m=map
  if(!rows[0].length||rows.some(l=>l.length!==rows[0].length||l.some(x=>!Number.isFinite(x))))return toast('В буфере не таблица чисел.')
  if(!one){if(q.a+rows.length>V.R||q.c+rows[0].length>V.C)return toast(`Не помещается: в буфере ${rows.length}×${rows[0].length}. Выделите левую верхнюю ячейку.`);sel={r0:q.a,c0:q.c,r1:q.a+rows.length-1,c1:q.c+rows[0].length-1};paintSel()}
  write((v,r,c,i)=>toStored(m,one?rows[0][0]:rows[r-q.a][c-q.c],i))})
grid.oncontextmenu=e=>{const t=cellOf(e);if(!t)return;e.preventDefault();toPane(k);const q=range(),r=+t.dataset.r,c=+t.dataset.c;if(r<q.a||r>q.b||c<q.c||c>q.d||picked!==map)setSel(r,c);cellMenuAt(e.clientX,e.clientY)}
grid.onpointerdown=e=>{const t=cellOf(e);if(!t||e.button===2)return;toPane(k);picked=map;drag=k+1;sel.r1=+t.dataset.r;sel.c1=+t.dataset.c;if(!e.shiftKey){sel.r0=sel.r1;sel.c0=sel.c1}paintSel();wrap.focus({preventScroll:true});e.preventDefault()}
grid.onpointerover=e=>{const t=cellOf(e);if(drag===k+1&&t){sel.r1=+t.dataset.r;sel.c1=+t.dataset.c;paintSel()}}
grid.ondblclick=e=>{if(!siemensViewOnly()&&!block.calibrationOnly&&cellOf(e)&&!protected402(map)){$('setValue').value=show(map,at(sel.r1,sel.c1),V.idx(sel.r1,sel.c1));$('setValue').select()}}
wrap.onkeydown=e=>{
  const mv={ArrowUp:[-1,0],ArrowDown:[1,0],ArrowLeft:[0,-1],ArrowRight:[0,1]}[e.key]
  if(mv||e.key.length===1&&!e.altKey&&!e.metaKey&&(!e.ctrlKey||/^Key[AV]$/.test(e.code)))take_()
  if(mv){sel.r1=Math.max(0,Math.min(V.R-1,sel.r1+mv[0]));sel.c1=Math.max(0,Math.min(V.C-1,sel.c1+mv[1]));if(!e.shiftKey){sel.r0=sel.r1;sel.c0=sel.c1}paintSel();grid.querySelector(`td[data-r="${sel.r1}"][data-c="${sel.c1}"]`).scrollIntoView({block:'nearest',inline:'nearest'})}
  else if(e.ctrlKey&&e.code==='KeyA'){sel={r0:0,c0:0,r1:V.R-1,c1:V.C-1};paintSel()}
  else if(e.ctrlKey||e.altKey||e.metaKey)return
  else if(e.key==='+'||e.key==='=')OPS.inc();else if(e.key==='-')OPS.dec();else if(e.code==='KeyS')OPS.smooth();else if(e.code==='KeyI')OPS.lerp();else if(e.code==='KeyH')OPS.lineH();else if(e.code==='KeyV')OPS.lineV()
  else if(e.code==='Space')toLive();else if(e.code==='KeyF')$('follow').click();else if(e.code==='KeyD')$('diff').click()
  else if(!siemensViewOnly()&&!block.calibrationOnly&&/^[0-9]$/.test(e.key)&&!protected402(map)){$('setValue').value=e.key;$('setValue').focus()}
  else return
  e.preventDefault()
}}
let drag=0
const cellOf=e=>e.target.closest('td')
addEventListener('pointerup',()=>drag=0)
wire(0)
addEventListener('keydown',e=>{if(e.altKey&&!e.ctrlKey&&seen('editor')&&(e.key==='ArrowLeft'||e.key==='ArrowRight')){e.preventDefault();$(e.key==='ArrowLeft'?'back':'forth').click()}})
addEventListener('keydown',e=>{if(e.ctrlKey&&!e.altKey&&e.target!==$('setValue')&&e.target!==$('search')){if(e.code==='KeyZ'&&!e.shiftKey){$('undo').click();e.preventDefault()}else if(e.code==='KeyY'||e.code==='KeyZ'){$('redo').click();e.preventDefault()}}})

// ---- live point: interpolate each axis variable read from the running firmware
let trail=[]
// Everything below comes from the tracker blocks: over the K-line with Full Online, straight from the emulator with stock code.
let ram=()=>null,live=null
/** Where on the air meter curve the ECU is, by the air flow it got out of it. */
const onCurve=(m,v)=>{let i=0;while(i<255&&rd(cal,m,i)<v)i++;const b=rd(cal,m,i),a=i?rd(cal,m,i-1):b;return i&&v<b?i-1+(v-a)/(b-a):i}
const liveVar=a=>{const n=a.var??a // an axis or just the name of a cell
  // The ECU takes the cell "sensor code / 4", nothing in between. The bench and the workshop protocol give the code itself; Full Online does not:
  // the ECU does not keep it, only the air flow it got, and the cell is found by that. In the fast mode the code comes and goes with the turns, the air is always there.
  if(old17()){ // the axis names the cell of the processor; the two parts of an air meter code have no cell
    const f=state.frame,c=f?.cells;if(!c)return null;if(a.no)return parseInt(c.substr(2*parseInt(a.no,16),2),16);return!(f.adc?.[0]>=0)?null:a.t?.startsWith('Сигнал расходомера')?f.adc[0]>>5:a.t?.startsWith('Прибавить')?f.adc[0]&31:null}
  if(/^MAF5?$/.test(n)&&state.frame?.adc?.[0]>=0)return Math.min(255,state.frame.adc[0]>>2)
  if(block.proto.kind==='frame'){
    const w=i=>ram(i)===null?null:ram(i)|ram(i+1)<<8
    if(ms41()){ // the cell each axis is read from was taken from the code
      const i={ECT:0xF0F0,IAT:0xF0EC}[n]??a.cell,k=a.enc==='word'?16:8,v=i?k===16?w(i):ram(i):null;return v===null?null:a.sgn&&v>>k-1?v-2**k:v}
    if(siemens()){
      const F={M32:()=>w(0x10000)/32,M8:()=>Math.min(255,w(0x10000)/8),L54:()=>w(0x10002)/256,L27:()=>w(0x10002)/256,AIR:()=>w(0x10004),TI:()=>w(0x10006),IAT:()=>ram(0x1000B),ECT:()=>ram(0x1000C),VB:()=>ram(0x1000D),TP:()=>ram(0x1000E)}[n]
      return F&&w(0x10000)!==null?F():null}
    if(n==='MAF5'){const v=w(0x8A),k=ram(0xCF)??0,m=maps.find(x=>x.id===1000);return v===null||!m?null:onCurve(m,Math.round(v*256/(256+k)))} // CF: what the program adds to the air after a hot start, fades away
    const cell=n[0]==='?'?n.slice(1):Object.keys(block.cells).find(k=>block.cells[k]===n);return cell&&n!=='1C'&&n!=='27'?ram(parseInt(cell,16)):null}
  if(n==='1C'){const a=ram(0xAB),b=ram(0x465A);return a===null||b===null?null:Math.abs(a-b)}
  if(n==='MAF'){const lo=ram(0x8C),hi=ram(0x8D),m=maps.find(x=>x.id===100);if(lo===null||hi===null||!m)return null;return onCurve(m,lo|hi<<8)}
  return/^[0-9A-F]{2}$/.test(n)?ram(parseInt(n,16)):null}
/** The camshaft is early when bits 2 and 3 of E2 agree; on MS40.1 the program itself says so in C9.2, from the camshaft sensor. */
const vanos=()=>ms41()?state.frame?.vanos===1:siemens()?(ram(0xC9)>>2&1)===1:(ram(0xE2)>>2&1)===(ram(0xE2)>>3&1)
const using=m=>!m173AddrTool.applies()&&!!live&&live.has(m.id)
// Tables that replace each other: exactly one of a row works at a time.
let trackOwn=null,rules=null // trackOwn: MS41, its cells stand in the catalogue. rules: tables of a frame program that can be judged at all
const TURNS7=[[28,31,25,27,26],[47,55,58,57],[90,91,88,89],[63,64,65],[81,79,80],[60,61],[10,11,12],[50,52],[77,78],[15,16,19],[17,18,20,21]]
let TURNS=TURNS7,MAINS=[[28,31,25,27,26],[47,55,58,57],[90,91,88,89]]
const instead=m=>{const t=TURNS.find(r=>r.includes(m.id));return t?maps.find(x=>x.id!==m.id&&t.includes(x.id)&&using(x)):null}
let liveKey='',barKey=''
/** MS41: the bench itself says which tables the program has read in the last second, one bit each in the order of the list. */
const usesOf=h=>{const on=new Set;for(let i=0;i<maps.length;i++)if(parseInt(h?.[i>>2]||'0',16)>>3-(i&3)&1)on.add(maps[i].id);return on}
function track(s){
  const t=is402()?null:s.frame?.track;const frame=block.proto.kind==='frame';ram=t?(!frame?trackRam:trackOwn||(siemens()?trackMs40:trackFrame)).reader(t):()=>null;live=m173AddrTool.applies()?null:old17()?s.frame?.uses&&s.frame.rpm>0?usesOf(s.frame.uses):null:!(t&&s.frame.rpm>0)?null:ms41()?s.source==='replay'?replay.main41():usesOf(s.frame.uses):!frame?activeMaps(ram,a=>cal[a-block.base-calStart]):siemens()?s.source==='replay'?replay.modes(rules,block.id==='ms40_1'):activeSiemens(ram,rules,block.id==='ms40_1'):activeFrame(ram,rules)
  const key=live?[...live].sort((a,b)=>a-b).join():'';if(key!==liveKey){liveKey=key;list()}
  const map=mainMap();if(!map)return
  if(live&&($('follow').checked||replay.playing())&&!pane&&!using(map)&&seen('editor')){const n=instead(map);if(n){tabSame=true;try{pick(n)}finally{tabSame=false}return}}
  const bar=[key,!!live,map.id,s.source,!!s.paused,!!s.frame].join('|');if(bar===barKey)return;barKey=bar
  if(m173AddrTool.applies()){$('liveNow').className='muted';$('liveNow').textContent='Нет подтверждённых чтений ячеек 660/661 от ЭБУ в этом сеансе. Цвет таблицы показывает значения BIN, не трекинг.';$('liveUse').replaceChildren();return}
  if(siemensViewOnly()||s.source==='none'||is402()||block.calibrationOnly){$('liveNow').className='muted';$('liveNow').textContent=block.calibrationOnly?`Только просмотр ${block.size/1024} КБ калибровок; программа ЭБУ отсутствует, стенд недоступен.`:siemensViewOnly()?'Справочный файл: только просмотр. Подтверждённого источника рабочей точки нет.':fileOnly()&&!old17()?'Для этого блока есть только правка файла: какие карты читает ЭБУ, показывает стенд, а его здесь пока нет.':'Запустите стенд или подключитесь к машине: здесь видно, читает ли ЭБУ эту карту и какие карты в работе.';$('liveUse').replaceChildren();return}
  if(s.paused){$('liveNow').className='muted';$('liveNow').textContent='Пауза: последняя подтверждённая рабочая точка, новых кадров нет.';return}
  const one=map.const||map.rows*map.cols===1,unsure=rules&&!rules[map.id]||live?.only&&!live.only.has(map.id),n=$('liveNow'),alt=live&&!one?instead(map):null,go=m=>el('button',{className:'link',textContent:m.title,onclick:()=>pick(m)})
  n.className=!live||one||unsure?'':using(map)?'yes':'no'
  n.replaceChildren(...(!live?[old17()&&s.source==='replay'?'В записи нет того, какие карты читал ЭБУ. Это видно на работающем стенде.':!s.frame?'Нет свежих данных от ЭБУ.':s.frame.rpm>0?'Жду данные от ЭБУ.':'Двигатель не крутится.']:one?['Константа, рабочей точки у неё нет.']:using(map)?['ЭБУ читает эту карту.']:unsure?['По данным K-Line не видно, работает ли эта карта сейчас.']:!rules&&NOT_TRACKED[map.id]?[NOT_TRACKED[map.id]]:['ЭБУ сейчас не читает эту карту.',...(alt?[' Вместо неё: ',go(alt)]:[])]))
  const main=live?MAINS.map(r=>maps.find(m=>r.includes(m.id)&&using(m))).filter(m=>m&&m!==map&&m!==alt):[]
  $('liveUse').replaceChildren(...(main.length?[el('span',{textContent:'Также в работе'}),...main.map(go)]:[]))
}
/** Spark on a map and spark on the plug: the ECU adds its own corrections, and right after a start they are large. */
const atPoint=p=>{let v=0;const r0=Math.floor(p.r),c0=Math.floor(p.c);for(const r of[r0,r0+1])for(const c of[c0,c0+1]){const k=(1-Math.abs(p.r-r))*(1-Math.abs(p.c-c));if(k>0&&r<V.R&&c<V.C){const i=V.idx(r,c);v+=k*inUnits(map,rd(cal,map,i),i)}}return v}
let whyAt=0
/** What the ECU does against knock at this moment. Only blocks with sensors have it; over the fast mode the numbers of the cylinders are not known. */
const KNOCK6=['5','3','6','2','4','1'],KNOCK8=['5','4','8','6','3','7','2','1'],KNOCK40=['1','5','3','6','2','4']
const cylinderName=i=>state.link?.baud===187500?null:(siemens()||ms41()?KNOCK40:block.proto.knock[2]===8?KNOCK8:KNOCK6)[i]
function knockView(f){
  const k=f?.knock;if(!block.proto.knock||!Array.isArray(k)||!(f.rpm>0))return null
  const top=Math.max(...k),deg=x=>x.toFixed(1).replace('.',',')+'°'
  return el('div',{className:'knock'+(top>0?' on':'')},el('div',{textContent:top>0?`Детонация: ЭБУ держит искру позже, до ${deg(top)}.`:'Детонации нет: ЭБУ угол не убирает.'}),
    ...top>0?[el('div',{className:'cyls',ariaLabel:'Откат угла по цилиндрам'},...k.map((v,i)=>el('span',{className:v>0?'late':'',title:cylinderName(i)?`Цилиндр ${cylinderName(i)}`:'Номер цилиндра в быстром режиме неизвестен'},el('small',{textContent:cylinderName(i)?'цил. '+cylinderName(i):'·'}),el('b',{textContent:v>0?'−'+deg(v):'0'}))))]:[])}
function why(s){
  if(Date.now()-whyAt<350)return;whyAt=Date.now();const f=s.frame,box=$('liveWhy'),out=[],p=live&&map&&/^Угол зажигания: (обычная|полный|холостой)/.test(map.title)&&!pane?livePoint():null
  if(p&&typeof f?.ign==='number'&&!f.cut){const want=atPoint(p),d=f.ign-want,lo=ram(0x4498),hi=ram(0x4499),left=m31()&&lo!==null&&hi!==null?(lo|hi<<8)/100:0,deg=x=>x.toFixed(1).replace('.',',')+'°'
    out.push(el('div',{},`По карте ${deg(want)}, искра ${deg(f.ign)}.`))
    if(left>0&&d<-1.5)out.push(el('div',{className:'muted'},`Прогрев катализатора: ЭБУ нарочно держит искру позже, ещё ${Math.ceil(left)} с. `,el('button',{className:'link',textContent:'Таблица времени',onclick:()=>pick(maps.find(m=>m.id===5))})))
    else if(Math.abs(d)>1.5)out.push(el('div',{className:'muted',textContent:/холостой/.test(map.title)?'Разницу делает сам ЭБУ: углом он держит обороты холостого хода.':'Разницу делают поправки ЭБУ: температура, обороты, переходы между режимами.'+(block.proto.kind==='frame'?' После пуска он держит искру позже, чтобы прогреть катализатор.':'')}))}
  if(m31()&&live&&ram(0x4006)&1)out.push(el('div',{className:'no',textContent:'ЭБУ считает датчик дросселя неисправным и работает по запасным таблицам. Так бывает и с исправным датчиком: ЭБУ сверяет его с ДМРВ и бракует, если воздуха минуту вдвое больше или вдвое меньше, чем ждёт. Проверьте кривую ДМРВ и подсос воздуха.'}))
  const kn=knockView(f);if(kn)out.push(kn)
  const k=out.map(x=>x.textContent).join('|');if(k!==box.dataset.k){box.dataset.k=k;box.replaceChildren(...out)}box.hidden=!out.length}
$('follow').onchange=()=>{store.set('follow',$('follow').checked?'1':'');barKey=''}
$('follow').checked=store.get('follow','')==='1'
function pos(a){const x=liveVar(a);if(x===null)return null;const r=a.raw;if(x<=r[0])return 0;for(let i=1;i<r.length;i++)if(x<=r[i])return i-1+(x-r[i-1])/(r[i]-r[i-1]);return r.length-1}
function livePoint(){if(is402()||!using(map))return null
  if(folded(map)){ // neighbours in the curve may be on different lines of the table
    const x=liveVar(map.axes[0]);if(x===null)return null;const a=Math.floor(x),f=x-a,at=i=>V.long?[i,0]:V.flip?[i&7,i>>3]:[i>>3,i&7],mix=[[...at(a),1-f],...f?[[...at(a+1),f]]:[]]
    if(V.long)return{r:x,c:0,mix};const near=at((a&7)===7&&f>.5?a+1:a),k=(a&7)===7?0:f;return V.flip?{r:near[0]+k,c:near[1],mix,line:near[1]}:{r:near[0],c:near[1]+k,mix,line:near[0]}}
  const c=pos(V.col),r=V.row?pos(V.row):0;return c===null||r===null?null:{c,r:V.up?V.R-1-r:r}}
/** A table can be longer than its panel: it goes after the working point until the user scrolls or edits, then waits. */
let hands=0;for(const e of['wheel','pointerdown','keydown'])$('gridWrap').addEventListener(e,()=>hands=Date.now(),{passive:true})
function ride(){const p=map&&(folded(map)||$('gridWrap').scrollHeight>$('gridWrap').clientHeight+4||$('gridWrap').scrollWidth>$('gridWrap').clientWidth+4)&&!pane&&seen('editor')&&Date.now()-hands>4000?livePoint():null;if(!p)return
  const w=$('gridWrap'),t=$('grid').querySelector(`td[data-r="${Math.round(p.r)}"][data-c="${Math.round(p.c)}"]`);if(!t)return;const y=t.offsetTop-w.scrollTop,h=w.clientHeight,x=t.offsetLeft-w.scrollLeft,l=w.clientWidth;if(y<60||y>h-60)w.scrollTop=t.offsetTop-h/2;if(x<70||x>l-60)w.scrollLeft=t.offsetLeft-l/2}
function fit(cv,w,h){const d=devicePixelRatio||1;if(cv.width!==Math.round(w*d)||cv.height!==Math.round(h*d)){cv.width=Math.round(w*d);cv.height=Math.round(h*d);cv.style.width=w+'px';cv.style.height=h+'px'}const g=cv.getContext('2d');g.setTransform(d,0,0,d,0,0);g.clearRect(0,0,w,h);return g}
function trace(){
  const g=fit($('trace'),$('grid').offsetWidth,$('grid').offsetHeight),first=$('grid').querySelector('td');if(!first||!seen('editor'))return
  const w=first.offsetWidth,h=first.offsetHeight,x0=first.offsetLeft+w/2,y0=first.offsetTop+h/2
  const xy=p=>[x0+p.c*w,y0+p.r*h],p=livePoint();if(!p){trail=[];return}
  const css=getComputedStyle(document.documentElement),ink=css.getPropertyValue('--ink'),bg=css.getPropertyValue('--bg')
  // The ECU blends up to four neighbouring cells; the outline is as strong as the cell's share.
  const r0=Math.floor(p.r),c0=Math.floor(p.c),mix=p.mix||[r0,r0+1].flatMap(r=>[c0,c0+1].map(c=>[r,c,(1-Math.abs(p.r-r))*(1-Math.abs(p.c-c))]));for(const[r,c,k]of mix){if(k<.05||r>=V.R||c>=V.C)continue;g.globalAlpha=.25+.75*k;g.strokeStyle=css.getPropertyValue('--ok');g.lineWidth=3;g.strokeRect(first.offsetLeft+c*w+2,first.offsetTop+r*h+2,w-4,h-4)}g.globalAlpha=1
  g.lineJoin='round';for(const[c,l]of[[bg,5],[ink,2]]){g.strokeStyle=c;g.lineWidth=l;g.beginPath();trail.forEach((t,i)=>g[i&&t.line===trail[i-1].line?'lineTo':'moveTo'](...xy(t)));g.stroke()}
  const[x,y]=xy(p);for(const[c,l]of[[bg,6],[ink,3]]){g.beginPath();g.arc(x,y,Math.min(19,h*.6),0,7);g.lineWidth=l;g.strokeStyle=c;g.stroke()}
}

// ---- surface
let yaw=-.65,tilt=.95,curveFontRequested=false
function surface(){
  const cv=$('surface'),w=cv.parentElement.clientWidth,h=cv.parentElement.clientHeight
  let mafLegend=$('m50CurveLegend');if(mafLegend)mafLegend.hidden=true
  let m44Legend=$('m44CurveLegend');if(m44Legend)m44Legend.hidden=true
  cv.setAttribute('aria-label','Трёхмерный вид карты')
  if(!map||w<50||h<50)return;const g=fit(cv,w,h)
  let lo=1/0,hi=-1/0;for(let i=0;i<cells(map);i++){const v=signed(map,rd(cal,map,i));lo=Math.min(lo,v);hi=Math.max(hi,v)}
  const R=V.R,C=V.C,z=(r,c)=>hi>lo?(at(r,c)-lo)/(hi-lo):.5,css=getComputedStyle(document.documentElement),line=css.getPropertyValue('--ink')
  if(C<2&&R<2)return
  if(m50MafCurve(map)&&V.long&&R===256&&C===1){
    const left=62,right=w-15,top=26,bottom=h-27;if(right<=left||bottom<=top)return
    const val=i=>rawMode?at(i,0):at(i,0)/4
    const mn=Math.min(...Array.from({length:256},(_,i)=>val(i))),mx=Math.max(...Array.from({length:256},(_,i)=>val(i)))
    const yy=v=>bottom-(mx===mn?.5:(v-mn)/(mx-mn))*(bottom-top),xx=i=>left+i/255*(right-left)
    g.strokeStyle=line;g.lineWidth=1;g.beginPath();g.moveTo(left,top);g.lineTo(left,bottom);g.lineTo(right,bottom);g.stroke()
    // HTML labels stay readable in narrow panels, use the app font, and
    // remain accessible even when the browser cannot render canvas fonts.
    if(!mafLegend){mafLegend=el('div',{id:'m50CurveLegend'});Object.assign(mafLegend.style,{position:'absolute',inset:'0',pointerEvents:'none',color:'var(--ink)',fontSize:'11px'});cv.parentElement.append(mafLegend)}
    const label=(t,style)=>{const e=el('span',{textContent:t});Object.assign(e.style,{position:'absolute',whiteSpace:'nowrap',...style});return e}
    const title=rawMode?'ДМРВ RAW16':'ДМРВ, кг/ч (оценка)'
    const xmin=rawMode?'0 RAW':mafVolt(0).toFixed(2)+' В ≈',xmax=rawMode?'255 RAW':mafVolt(255).toFixed(2)+' В ≈'
    mafLegend.replaceChildren(label(title,{left:left+'px',top:'3px'}),label(mx.toFixed(rawMode?0:2),{right:(w-left+4)+'px',top:(top-7)+'px'}),label(mn.toFixed(rawMode?0:2),{right:(w-left+4)+'px',top:(bottom-7)+'px'}),label(xmin,{left:left+'px',top:(bottom+5)+'px'}),label(xmax,{right:(w-right)+'px',top:(bottom+5)+'px'}))
    mafLegend.hidden=false;cv.setAttribute('aria-label',title+', '+xmin+' — '+xmax)
    g.strokeStyle=css.getPropertyValue('--acc');g.lineWidth=2;g.beginPath();for(let i=0;i<256;i++)g[i?'lineTo':'moveTo'](xx(i),yy(val(i)));g.stroke()
    const p=livePoint();if(p){const i=Math.max(0,Math.min(255,p.r)),a=Math.floor(i),b=Math.min(255,a+1),v=val(a)+(val(b)-val(a))*(i-a);g.beginPath();g.arc(xx(i),yy(v),5,0,7);g.fillStyle=line;g.fill()}return
  }
  const me72Curve=me72MafCurve(map),m44Curve=m44MafCurve(map)
  if(V.long&&C===1&&(me72Curve&&R===512||m44Curve&&R===256)){
    const left=62,right=w-15,top=26,bottom=h-27,d=me72Curve?1:2
    if(right<=left||bottom<=top)return
    const val=i=>rawMode?at(i,0):inUnits(map,rd(cal,map,i),i)
    const mn=Math.min(...Array.from({length:R},(_,i)=>val(i))),mx=Math.max(...Array.from({length:R},(_,i)=>val(i)))
    const yy=v=>bottom-(mx===mn?.5:(v-mn)/(mx-mn))*(bottom-top),xx=i=>left+i/(R-1)*(right-left)
    g.strokeStyle=line;g.lineWidth=1;g.beginPath();g.moveTo(left,top);g.lineTo(left,bottom);g.lineTo(right,bottom);g.stroke()
    if(m44Curve){
      // HTML labels stay visible with the app font even without canvas font rendering.
      if(!m44Legend){m44Legend=el('div',{id:'m44CurveLegend'});Object.assign(m44Legend.style,{position:'absolute',inset:'0',pointerEvents:'none',color:'var(--ink)',fontSize:'11px'});cv.parentElement.append(m44Legend)}
      const label=(textContent,style)=>{const e=el('span',{textContent});Object.assign(e.style,{position:'absolute',whiteSpace:'nowrap',...style});return e}
      const title=rawMode?'ДМРВ M44 RAW':'ДМРВ M44, кг/ч (XDF)',xmin='0 В',xmax='4.9805 В'
      m44Legend.replaceChildren(label(title,{left:left+'px',top:'3px'}),label(mx.toFixed(rawMode?0:d),{right:(w-left+4)+'px',top:(top-7)+'px'}),label(mn.toFixed(rawMode?0:d),{right:(w-left+4)+'px',top:(bottom-7)+'px'}),label(xmin,{left:left+'px',top:(bottom+5)+'px'}),label(xmax,{right:(w-right)+'px',top:(bottom+5)+'px'}))
      m44Legend.hidden=false;cv.setAttribute('aria-label',title+', '+xmin+' — '+xmax)
    }else{
      // Preserve the existing ME7.2 curve and its text.
      g.fillStyle=line;g.font='500 11px Golos, sans-serif'
      if(!curveFontRequested&&document.fonts?.load){curveFontRequested=true;document.fonts.load('500 11px Golos','0123456789 В MLHFM').then(()=>{if(map&&me72MafCurve(map))surface()}).catch(()=>{})}
      g.textAlign='left';g.fillText(rawMode?'MLHFM RAW':'MLHFM, кг/ч до MLOFS',left,14)
      g.textAlign='right';g.fillText(mn.toFixed(rawMode?0:d),left-4,bottom);g.fillText(mx.toFixed(rawMode?0:d),left-4,top+4)
      g.textAlign='left';g.fillText('0 В',left,bottom+15);g.textAlign='right';g.fillText('4.9902 В',right,bottom+15)
    }
    g.strokeStyle=css.getPropertyValue('--acc');g.lineWidth=2;g.beginPath();for(let i=0;i<R;i++)g[i?'lineTo':'moveTo'](xx(i),yy(val(i)));g.stroke();return
  }
  if(R<2||C<2){const n=Math.max(R,C),zz=i=>R<2?z(0,i):z(i,0),m=14;g.strokeStyle=css.getPropertyValue('--acc');g.lineWidth=2;g.beginPath();for(let c=0;c<n;c++)g[c?'lineTo':'moveTo'](m+c/(n-1)*(w-2*m),h-m-zz(c)*(h-2*m));g.stroke();const p=livePoint();if(p){const x=R<2?p.c:p.r,a=Math.floor(x),b=Math.min(n-1,a+1),v=zz(a)+(zz(b)-zz(a))*(x-a);g.beginPath();g.arc(m+x/(n-1)*(w-2*m),h-m-v*(h-2*m),5,0,7);g.fillStyle=line;g.fill()}return}
  const cy=Math.cos(yaw),sy=Math.sin(yaw),ct=Math.cos(tilt),st=Math.sin(tilt),k=Math.min(w/1.55,h/1.25)
  const pr=(r,c,v)=>{const x=c/(C-1)-.5,y=r/(R-1)-.5,X=x*cy-y*sy,Y=x*sy+y*cy;return[w/2+X*k,h/2+8+(Y*ct-(v-.5)*.62*st)*k,Y]}
  const q=[];for(let r=0;r<R-1;r++)for(let c=0;c<C-1;c++){const a=[[r,c],[r,c+1],[r+1,c+1],[r+1,c]],P=a.map(([y,x])=>pr(y,x,z(y,x)));q.push({P,d:P.reduce((s,p)=>s+p[2],0),t:a.reduce((s,[y,x])=>s+z(y,x),0)/4})}
  q.sort((a,b)=>a.d-b.d);g.lineWidth=.6;g.strokeStyle=css.getPropertyValue('--mesh').trim()||css.getPropertyValue('--panel');for(const f of q){g.fillStyle=shade(f.t);g.beginPath();f.P.forEach((p,i)=>g[i?'lineTo':'moveTo'](p[0],p[1]));g.closePath();g.fill();g.stroke()}
  const p=livePoint();if(p){const r=Math.min(R-2,Math.floor(p.r)),c=Math.min(C-2,Math.floor(p.c)),y=p.r-r,x=p.c-c,v=(z(r,c)*(1-x)+z(r,c+1)*x)*(1-y)+(z(r+1,c)*(1-x)+z(r+1,c+1)*x)*y,s=pr(p.r,p.c,v);g.beginPath();g.arc(s[0],s[1],5.5,0,7);g.fillStyle=line;g.fill();g.lineWidth=2;g.stroke()}
}
$('surface').onpointerdown=e=>e.target.setPointerCapture(e.pointerId)
$('surface').onpointermove=e=>{if(e.buttons&1){yaw+=e.movementX*.01;tilt=Math.max(.25,Math.min(1.4,tilt+e.movementY*.008));surface()}}

// ---- live state, gauges, engine
// name, unit, value, decimals, scale of the dial, start of the red zone
const G=[['Обороты','об/мин',f=>f.rpm,0,[0,7000],6400],['Нагрузка','мс',f=>f.loadMs,2,[0,10]],['Смесь','AFR',f=>f.rpm>300&&f.wide<25?f.wide:null,1,[10,20]],['Угол зажигания','°',f=>f.rpm>0?f.ign:null,1,[-10,50]],['Дроссель','%',f=>f.tps,0,[0,100]],['Двигатель','°C',f=>f.ect,0,[-20,130],105],['Момент','Н·м',f=>f.net,0,[-50,260]],['Напряжение','В',f=>f.vbat,1,[8,16]],
  ['Воздух на впуске','°C',f=>f.iat,0,[-20,80]],['Расход воздуха','кг/ч',f=>f.airGs*3.6,0,[0,700]],['Лямбда-зонд','В',f=>f.lambdaVolt,2,[0,1]],['Клапан ХХ','%',f=>f.idleValve,0,[0,100]],['Скорость','км/ч',f=>f.speed,0,[0,240]],['Передача','',f=>f.gear||null,0,[0,5]]]
let gaugeOn=new Set([0,1,2,3,4,5,6,7]);try{const l=JSON.parse(store.get('gauges','null'));if(Array.isArray(l)&&l.length)gaugeOn=new Set(l.filter(i=>G[i]))}catch{}
const BENCH_ONLY=[2,6] // mixture and torque: the ECU does not know them, only the bench does
$('gauges').replaceChildren(...G.map(([n,u])=>el('div',{className:'g'},el('span',{textContent:n}),el('b',{textContent:'—'}),el('small',{textContent:u}))));document.querySelectorAll('.g').forEach((g,i)=>{const[n,,,,[lo,hi],red]=G[i];g.style.setProperty('--hue',`var(${hueName(n)},var(--ink))`);g.style.setProperty('--r',red?(red-lo)/(hi-lo):1)}) // --v: where the reading stands on its scale, --r: where the red begins
function gaugeShow(){document.querySelectorAll('.g').forEach((g,i)=>g.hidden=!gaugeOn.has(i)||state.source==='car'&&BENCH_ONLY.includes(i))}
const roll=[]
let lastSeq=-1,prevSource='none',prevRun='',prevBlock='',prevOwner='',prevCarLive=false,lastFrameTime=null
function apply(s){
  if(!s?.file)return // an answer without the file: the program was restarting (seen once on Windows 7)
  if(s.source&&replay.on())s=replay.over(s)
  if(s.seq<lastSeq)return // an answer that was overtaken by a newer one
  const car=s.source==='car',carLive=car&&s.car?.stage==='live',on=s.source!=='none'
  const boundary=s.source!==prevSource||s.run!==prevRun||s.file.block.id!==prevBlock||(s.diagOwner||'')!==prevOwner||carLive!==prevCarLive
  // The displayed catalogue may still be loading after the backend switches
  // file. Do not decode the new ECU's bytes with the previous block's axes.
  if(s.source!=='replay'&&(!on||car&&!carLive||s.error||s.file.block.id!==block.id))s={...s,frame:null}
  const f=s.frame,clockReset=f&&Number.isFinite(f.t)&&lastFrameTime!==null&&f.t<lastFrameTime
  if(s.source!=='replay'&&(boundary||clockReset)){trail=[];roll.length=0;tape=[];lastFrameTime=null;cutAt=-1e9;whyAt=0;liveKey='reset';barKey='';journal.sourceChanged()}
  if(s.source==='replay')lastFrameTime=null // replay owns its own rolling window
  const fresh=s.seq!==lastSeq,frameNew=!!f&&s.source!=='replay'&&Number.isFinite(f.t)&&(lastFrameTime===null||f.t>lastFrameTime)
  if(frameNew)lastFrameTime=f.t
  lastSeq=s.seq;state=s;m173Archive.sync();track(s)
  document.querySelectorAll('.g b').forEach((b,i)=>{const v=f?G[i][2](f):null;const ok=typeof v==='number'&&Number.isFinite(v),g=b.parentElement,[lo,hi]=G[i][4];b.textContent=ok?v.toFixed(G[i][3]).replace(/^-(?=[0.]*$)/,''):'—';g.style.setProperty('--v',ok?Math.max(0,Math.min(1,(v-lo)/(hi-lo))).toFixed(4):0);g.classList.toggle('off',!ok)})
  $('gauges').hidden=!on||page==='road'||seen('dials');gaugeShow()
  const files=!s.file.block.bench,ran=prevSource!=='none',mode=s.source==='virtual'?'bench':car?'car':''
  if(mode&&!ran&&mode!==source&&Date.now()-switched>600)setSource(mode);if(files&&source==='bench')setSource('file')
  $('coolant').disabled=$('fwMode').disabled=on;fwModes(s.file.block.benchBauds||[]);$('fwMode').parentElement.hidden=!s.file.block.benchBauds?.length;$('engineOn').hidden=source!=='bench'||!on||s.source==='replay';$('benchMore').hidden=source!=='bench';$('carOff').hidden=car
  const q=$('quick');q.hidden=seen('home')&&page!=='road'||on||source==='file';q.textContent=source==='bench'?'Запустить двигатель':'Подключиться';$('carStop').hidden=!car;$('carRoad').hidden=!car||page==='road'
  for(const b of document.querySelectorAll('[data-src=bench]')){b.disabled=files;b.title=files?'Для этого блока стенда ещё нет':'Ваша прошивка на виртуальном процессоре и модель мотора'}
  $('srcSwitch').hidden=seen('home');$('follow').parentElement.hidden=!on
  $('blockTag').textContent=blockShort(s.file.block)+(car?', машина':s.source==='replay'?', запись':on?', стенд':'');$('fileOn').textContent=`Сейчас открыт «${s.file.name}», ${/^(ms4|file)/.test(s.file.block.family)?"":"Motronic "}${s.file.block.title}, ${s.file.block.engine}.`+(files?' Стенда для этого блока ещё нет.':'')
  carTick(s)
  const st=$('ecuState');st.className=on&&!s.paused&&f?.rpm>300?'on':s.error?'bad':'';st.textContent=s.source==='replay'?'Повтор записи':s.error?'Остановился':!on?({file:siemensViewOnly()?'Просмотр файла':'Правим файл',bench:'Стенд, мотор выключен',car:'Машина не подключена'})[source]:car&&s.car.stage!=='live'?'Подключаюсь':!f?'Включается':s.paused?'Пауза · последний кадр':f.cranking?'Крутит стартер':f.rpm<1?'Мотор стоит':f.start?'Пуск':f.cut||performance.now()-cutAt<400&&f.tps>4?(f.cut&&(cutAt=performance.now()),f.tps>4?'Отсечка':'Сброс газа'):'Работает'
  $('linkInfo').textContent=s.link?.live?`${s.link.baud} бод, ${s.link.rate.toFixed(0)} раз/с, правок ${s.link.writes}`:s.link?`${s.link.baud} бод, ${s.link.rate.toFixed(1).replace('.',',')} раз/с`:source==='bench'&&!on?`модель ${{m31:'M50',413:'M50 с VANOS',404:'M60 V8',ms41:'M52 с VANOS',ms40:s.file.block.id==='ms40_1'?'M50 с VANOS':'M50'}[s.file.block.family]||s.file.block.engine.split(' ')[0]}, ${s.file.engine.toFixed(1).replace('.',',')} л`:'';$('linkInfo').title=s.link?`Сколько раз в секунду обновляются данные по K-Line. Пропущено ответов: ${s.link.lost}`:''
  $('ecuNote').textContent=!on||!f||car?'':[(/^(413|ms41)$/.test(s.file.block.family)||s.file.block.id==='ms40_1')&&f.rpm>300?`VANOS ${vanos()?'включён':'выключен'}.`:'',f.pedal<1&&f.rpm>300&&!f.cut&&f.idleTarget?`ЭБУ держит холостой ход ${f.idleTarget} об/мин, клапан открыт на ${f.idleValve.toFixed(0)}%.`:'',f.resets?`ЭБУ перезапускался: ${f.resets}. При остановке мотора и после диагностики это обычно.`:''].filter(Boolean).join(' ')
  $('crank').hidden=!on||!f||f.rpm>400||f.cranking||s.source==='replay'
  $('undo').disabled=!s.file.undo;$('redo').disabled=!s.file.redo;$('open').disabled=on&&!car&&s.source!=='replay';saveTick(s.file)
  $('open').title=on&&!car?'Сначала выключите двигатель':'Ctrl+O'
  if(boundary){if(on&&s.source!=='replay')knobs(f?.pedal||0,f?.brake||0);hint()}prevSource=s.source;prevRun=s.run;prevBlock=s.file.block.id;prevOwner=s.diagOwner||'';prevCarLive=carLive
  pageGate()
  const dr=s.bench.drive;if(dr&&f)knobs(f.pedal,f.brake);else if(wasDrive&&on)knobs(f?.pedal||0,f?.brake||0);wasDrive=!!dr;$('drive').textContent=dr?`Остановить прогон (${Math.round(dr.progress*100)}%)`:tuneState.on&&tuneState.options.goal!=='tables'?'Проехать для настройки':'Проехать';$('drive').disabled=!on||!(f?.rpm>300)&&!dr
  roadTick();hardware(s.bench);if(document.activeElement!==$('speed'))$('speed').value=String(s.bench.speed);$('speedOut').textContent=(on&&s.bench.speed!==1&&!s.paused?s.bench.reached.toFixed(1).replace('.',','):s.bench.speed||'макс')+'×'
  if(s.error&&fresh)toast(s.error)
  if(s.recording&&!wasRec)tape=[];if(frameNew&&s.recording)tape.push(f)
  if(frameNew){f.trim=s.car?.trim;roll.push(f);if(roll.length>900)roll.shift();if(map){const p=inPane(0,livePoint);if(p){trail.push(p);if(trail.length>45)trail.shift()}else trail=[];ride()}};why(s)
  $('rec').textContent=s.recording?'Остановить запись':'Начать запись';$('rec').disabled=!on||s.source==='replay'||m43Block(s.file.block)&&s.source==='virtual'&&!s.recording&&!m43Frame(s)
  if(wasRec&&!s.recording)logNew=logPick?'keep':true;if(wasRec!==s.recording)logPick=false;wasRec=s.recording // logPick: another recording was chosen before the window heard of the end
  $('logInfo').textContent=s.recording?`Идёт запись, кадров: ${s.logCount}`+(s.marks?`, меток: ${s.marks}`:''):on?'Запись после остановки сама сохраняется в проекте.':''
  diagTick();homeTick(s)
}
/** A step is done, is the one to do now, or waits. */
const mark=(id,done,now)=>{const c=$(id).classList,n=!done&&!!now;c.toggle('done',!!done);if(c.contains('now')===n)return;c.toggle('now',n);$(id).querySelector('.srcRow button.main')?.classList.toggle('primary',n)}
function homeTick(s){
  if(!seen('home'))return;for(const k of document.querySelectorAll('.kind'))k.hidden=k.dataset.kind!==source;$('home').dataset.kind=source;$('home').toggleAttribute('data-on',s.source!=='none')
  const on=s.source==='virtual',own=s.file.name!=='Сток 7951'||!!s.file.project,n=$('fileEdits').textContent
  mark('stFile',own,true);mark('stEdit',n,own);mark('stSave',false,n);$('editSay').textContent=n?`Сейчас: ${n}.`:'Правки сохраняются в проекте сами, любую можно вернуть.';
  mark('stMotor',on,false);mark('stStart',on,true);mark('stBenchGo',false,on);$('start').hidden=on;$('benchSay').textContent=on?$('ecuState').textContent+'. Газ и нагрузка в строке сверху.':'Программа ЭБУ настоящая, мотор считает модель. В машину ничего не идёт.'
}
/** An empty journal and an empty analysis show how to get a recording and nothing else. */
function noRec(box,on,quiet){box.hidden=!on;box.parentElement.classList.toggle('empty',on);const k=[quiet,state.file.block.id,state.file.block.bench,state.file.block.carBauds.length].join();if(!on||box.dataset.k===k)return;box.dataset.k=k
  if(quiet)return box.replaceChildren(el('p',{className:'muted',textContent:'Разбор появится здесь, как только будет запись.'}))
  const b=(t,f,c='')=>el('button',{textContent:t,className:c,onclick:f})
  box.replaceChildren(el('h1',{textContent:'Записи пока нет'}),el('p',{className:'muted',textContent:'Откройте журнал из файла. Запись новых данных доступна только при подключённом источнике.'}),
    el('div',{className:'srcRow'},b('Открыть запись…',()=>$('logFile').click(),'primary'),...state.file.block.bench?[b('Запустить стенд',()=>{setSource('bench');$('start').click()})]:[],...state.file.block.carBauds.length?[b('Подключить машину',()=>{setSource('car');go('home')})]:[]))}
function hint(){$('hint').textContent=siemensViewOnly()?'Справочный Siemens: только просмотр и копирование значений.':block.calibrationOnly?'Только просмотр. Выделите ячейки и скопируйте значения; изменение недоступно.':protected402(map)?'402: только просмотр. Назначение и шкала этой таблицы не подтверждены для правки; значения можно выделить и скопировать.':state.source==='car'?'Правки остаются в проекте, в ЭБУ машины они не отправляются. Зелёные рамки: ячейки, из которых ЭБУ сейчас берёт значение.':state.source==='virtual'?'Каждая правка сразу записывается в ЭБУ и проверяется чтением. Зелёные рамки: ячейки, из которых ЭБУ сейчас берёт значение. Кольцо: точная рабочая точка.':'Выделите ячейки мышью. Клавиши + и − меняют значение, цифра задаёт новое.'}
let frames=0,sound=null,wasDrive=false,source=store.get('src','file'),switched=0
function knobs(p,l){$('pedal').value=p;$('load').value=l;$('pedalOut').textContent=Math.round(p)+'%';$('loadOut').textContent=Math.round(l)+' Н·м'}
const volume=()=>+$('vol').value/100
function volLabel(){$('volOut').textContent=+$('vol').value?$('vol').value+'%':'выключен';store.set('volume',$('vol').value)}
$('vol').value=store.get('volume','35');$('vol').oninput=()=>{volLabel();hear()};volLabel()
// Browsers allow audio only after a click, so the engine is built on the first "start" or volume change.
function hear(){if(!volume())return;try{sound??=new EngineSound(new AudioContext());sound.ctx.resume()}catch{sound=null}}
let cutAt=-1e9 // on the limiter the fuel goes on and off many times a second: the word stays
async function loop(){try{apply(await api('state'));sound?.update(state.paused||state.source==='car'||state.source==='replay'?null:state.frame,volume());if(map&&seen('editor'))inPane(0,trace);if(map&&seen('surface')&&state.frame&&frames++%2===0)surface();deskTick();if(seen('log'))await logTick();replay.tick();if(seen('auto')&&!gateOf('auto'))await auto();if(seen('engine')&&!gateOf('engine'))engineView.update();studyTick();await pullTick();trimTick();analyzeTick();await whyTick()}catch(e){if(!(e instanceof TypeError&&/fetch/i.test(e.message)))console.error(e);sound?.update(null,0);$('ecuState').textContent='нет связи с программой'}setTimeout(loop,80)}
$('fwMode').value=store.get('fwMode','31250');$('fwMode').onchange=()=>store.set('fwMode-'+(state.file?.block.id||''),$('fwMode').value)
/** The speeds of the Full Online this block has on the bench, and the factory program. Each block keeps its own choice; Bosch starts on Full Online 31250, MS40 on the factory program, which also has the hidden mode. */
const mapsInRam=()=>state.file?.block.family==='ms41'
let fwFor='';function fwModes(l){const k=l.join()+state.file?.block.family;if(k===fwFor)return;fwFor=k;$('fwMode').replaceChildren(...l.map(b=>el('option',{value:b,textContent:mapsInRam()?'Full Online, карты в памяти':`Full Online, ${b} бод`})),el('option',{value:'0',textContent:'заводская'}));const id=state.file?.block.id||'',w=store.get('fwMode-'+id,state.file?.block.family!=='m31'?'0':store.get('fwMode','31250'));$('fwMode').value=[...l.map(String),'0'].includes(w)?w:'0'}
$('start').onclick=act(async()=>{hear();$('start').disabled=true;try{apply(await api('ecu/start?coolant='+$('coolant').value+'&baud='+$('fwMode').value,{}))}finally{$('start').disabled=false}})
$('stop').onclick=act(async()=>apply(await api('ecu/stop',{})))
$('crank').onclick=act(()=>{hear();return api('control',{what:'start',value:1})})
const slider=(id,out,unit)=>{
  let busy=false,want=null
  const current=o=>state.source==='virtual'&&!!o&&state.diagOwner===o
  const send=async()=>{
    if(busy||want===null)return
    const v=want;want=null
    // A pending slider event belongs to the previous engine even if its
    // predecessor returns after another source has been attached.
    if(!current(v.owner))return
    busy=true
    try{await api('control',{what:id,value:v.value,owner:v.owner})}
    catch(e){if(current(v.owner))toast(e.message)}
    finally{busy=false;send()}
  }
  $(id).oninput=e=>{const owner=state.diagOwner;if(!current(owner))return;$(out).textContent=e.target.value+unit;want={value:+e.target.value,owner};send()}
}
slider('pedal','pedalOut','%');slider('load','loadOut',' Н·м')

$('speed').onchange=act(async()=>{await api('control',{what:'speed',value:+$('speed').value});$('speed').blur()})
$('drive').onclick=act(async()=>apply(await api('control',{what:'drive',value:state.bench?.drive?0:1})))

// ---- parts on the bench engine: injectors, MAF, unplugged sensors
const BREAK={maf:'ДМРВ',tps:'Датчик дросселя',ect:'Датчик температуры двигателя',iat:'Датчик температуры воздуха',lambda:'Лямбда-зонд',cam:'Датчик распредвала',injector:'Форсунка одного цилиндра',crank:'Датчик коленвала (двигатель заглохнет)',ews:'Блок EWS молчит (ключ не узнан)'}
const bench=(what,value)=>api('bench',{what,value}).then(apply)
let breaking=0 // a frame on its way must not turn a fresh click back
$('breaks').replaceChildren(...Object.entries(BREAK).map(([k,t])=>{const i=el('input',{type:'checkbox',id:'brk-'+k});i.onchange=act(()=>{breaking=Date.now();return bench(k,i.checked?1:0)});return el('label',{},i,t)}))
$('litres').onchange=act(async()=>{if($('litres').value==='own')return;if(state.bench.own)apply(await api('bench/engine',{csv:'',name:''}));await bench('litres',+$('litres').value)})
$('volt').onchange=act(()=>bench('volt',+$('volt').value))
$('fuel').onchange=act(()=>bench('fuel',+$('fuel').value))
$('lambda').onchange=act(()=>bench('lambda',$('lambda').checked?0:1))
let sliding=0
for(const[id,what]of[['injectors','injectors'],['opening','opening'],['maf','maf-scale'],['shape','maf-shape']]){$(id).oninput=()=>{sliding=Date.now();$(id+'Out').textContent=$(id).value+'%'};$(id).onchange=act(async()=>{await bench(what,+$(id).value/100);sliding=0})}
$('hwStock').onclick=act(async()=>{await bench('injectors',1);await bench('maf-scale',1);await bench('maf-shape',0);if(state.file.block.family!=='ms40')await bench('opening',1);await bench('volt',0);await bench('lambda',0);if(state.bench.own)apply(await api('bench/engine',{csv:'',name:''}));await bench('litres',0);if(block.proto.knock)await bench('fuel',0);apply(await api('bench/sensor',{name:'',curve:null}))})
function hardware(b){
  if(Date.now()-breaking>1000)for(const k in BREAK)$('brk-'+k).checked=b.broken.includes(k)
  $('brk-ews').parentElement.hidden=!ms41() // only the bench of MS41 asks the immobiliser
  const off=b.broken.includes('lambda');$('lambda').checked=!off
  if(Date.now()-sliding>3000)for(const[id,v]of[['injectors',b.injectors],['opening',b.opening],['maf',b.maf],['shape',b.shape]]){$(id).value=Math.round(v*100);$(id+'Out').textContent=Math.round(v*100)+'%'}
  $('openBox').hidden=state.file?.block.family==='ms40';if(document.activeElement!==$('volt'))$('volt').value=String(b.volt)
  $('litres').parentElement.hidden=$('brk-cam').parentElement.hidden=old17() // the engine is told by the file, and the camshaft is not modelled there
  $('fuelBox').hidden=!block.proto.knock;if(document.activeElement!==$('fuel'))$('fuel').value=String(b.fuel)
  $('litres').lastElementChild.hidden=!b.own;for(const o of $('litres').options)if(+o.value>2.6)o.hidden=!ms41();if(document.activeElement!==$('litres'))$('litres').value=b.own?'own':String(b.litres);const n=[b.own&&'мотор по записи',block.proto.knock&&b.fuel>0&&(b.fuel>3?'плохой бензин':'бензин похуже'),!b.own&&b.litres&&`мотор ${String(b.litres).replace('.',',')} л`,b.sensor&&'ДМРВ: '+b.sensor.replace(/,.*/,''),b.injectors!==1&&`форсунки ${Math.round(b.injectors*100)}%`,b.opening!==1&&`открытие ${Math.round(b.opening*100)}%`,b.volt>0&&`${String(b.volt).replace('.',',')} В`,b.maf!==1&&`ДМРВ ${Math.round(b.maf*100)}%`,b.shape!==0&&`форма ДМРВ ${Math.round(b.shape*100)}%`,off&&'без лямбды',...b.broken.filter(x=>x!=='lambda').map(x=>'отключено: '+BREAK[x].replace(/ \(.*/,'').toLowerCase())].filter(Boolean);$('hwNote').textContent=n.length?': '+n.join(', '):'';$('hw').firstElementChild.title=n.join(', ')||'Всё заводское'
}

// ---- AutoTune
let tab=27,tuneState={on:false},autoPick=-1 // autoPick: the chosen cell, counted from the first fuel table
/** The fuel tables of this ECU that the tuning knows, with the names of their tabs: three on M3.1 and the V8, five with VANOS. */
const tuneSet=()=>state.file?.block.tune||[]
function tuneTabs(){
  const box=document.querySelector('.autoTabs'),key=block.id+tuneSet().length;if(box.dataset.k===key)return;box.dataset.k=key;autoPick=-1;tab=(tuneSet().find(t=>t.mode===1&&t.vanos!==false)||tuneSet()[0])?.id??27
  const goals=state.file.block.goals||[];document.querySelectorAll('[name=goal]').forEach(r=>r.parentElement.hidden=!goals.includes(r.value));if(!goals.includes(radio('goal')))setRadio('goal','tables')
  box.replaceChildren(...tuneSet().map(t=>{const b=el('button',{textContent:t.name,onclick:act(()=>{tab=t.id;return auto()})});b.dataset.t=t.id;b.setAttribute('role','tab');return b}),$('aLegend'))}
// Tuning from a finished recording: '' live engine, '?' nothing chosen yet, otherwise a saved recording or an opened file.
let tuneFrom='',tuneFiles=new Map,tuneRange=[0,1e9]
async function tuneLists(){
  const opt=(v,t)=>el('option',{value:v,textContent:t}),names=await api('logs'),nice=n=>{const m=n.match(/^(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)/);return'запись '+(m?`${+m[3]}.${m[2]}, ${m[4]}:${m[5]}`:n)}
  $('aLog').replaceChildren(opt('','работающий двигатель'),...tuneFrom==='?'?[opt('?','выберите запись…')]:[],...[...tuneFiles.keys()].map(k=>opt('f:'+k,k)),...names.map(n=>opt(n,nice(n))),opt('open','открыть файл…'));$('aLog').value=tuneFrom;if($('aLog').value!==tuneFrom)$('aLog').value=tuneFrom=''
  pageGate()}
async function tuneByLog(){
  if(!tuneFrom||tuneFrom==='?')return;let csv
  if(tuneFrom.startsWith('f:'))csv=tuneFiles.get(tuneFrom.slice(2));else{const r=await fetch('/api/logs/get?name='+encodeURIComponent(tuneFrom),{headers:{'X-Key':KEY}});if(!r.ok)throw Error('Запись не читается.');csv=await r.text()}
  const t=await api('tune/log',{csv,name:$('aLog').selectedOptions[0].textContent,from:tuneRange[0],to:tuneRange[1],options:tuneOptions()});setRadio('sensor',t.options.sensor)
  if(t.cause&&t.cause!=='none'&&t.cause!==t.options.goal){const g=t.cause;await api('tune/goal?goal='+g,{});setRadio('goal',g)}
  tuneTabs();if(t.tables&&!t.tables.find(x=>x.id===tab).data.some(x=>x>=1))tab=t.tables.map(x=>[x.id,x.data.filter(y=>y>=1).length]).sort((a,b)=>b[1]-a[1])[0][0]
  gateKey='';pageGate();await auto()}
$('aLog').onchange=act(async()=>{const v=$('aLog').value;if(v==='open'){$('aLog').value=tuneFrom;$('aLogFile').click();return}tuneFrom=v;tuneRange=[0,1e9];await tuneLists();await tuneByLog();await auto()})
$('aLogFile').onchange=act(async e=>{const f=e.target.files[0];e.target.value='';if(!f)return;if(f.size>25<<20)throw Error('Файл слишком большой.');tuneFiles.set(f.name,await f.text());tuneFrom='f:'+f.name;tuneRange=[0,1e9];await tuneLists();await tuneByLog()})
const radio=n=>document.querySelector(`[name=${n}]:checked`).value,setRadio=(n,v)=>{document.querySelector(`[name=${n}][value="${v}"]`).checked=true},autoOn=()=>radio('mode')==='1'
const GOAL={tables:'карты топлива',maf:'кривую ДМРВ',injectors:'форсунки'}
for(const n of['mode','sensor','goal'])document.querySelectorAll(`[name=${n}]`).forEach(r=>r.onchange=act(async()=>{if(n==='goal'&&(tuneState.on||tuneState.log))await api('tune/goal?goal='+radio('goal'),{});else if(n==='sensor'&&tuneFrom)await tuneByLog();await auto()}))
$('aGo').onclick=act(async()=>{
  if(tuneState.on)await api('tune/stop',{})
  else if(tuneFrom)return tuneByLog()
  else await api('tune/start',tuneOptions())
  await auto()})
function tuneOptions(){const o={auto:autoOn()&&!tuneFrom,sensor:radio('sensor'),goal:radio('goal'),pull:$('aPull').checked,lock:[...locks()]};for(const[k,id,n]of[['idle','aIdle','Цель на холостом ходу'],['part','aPart','Цель на обычной езде'],['wot','aWot','Цель на полном газе'],['step','aStep','Шаг'],['limit','aLimit','Предел'],['lag','aLag','Задержка лямбды'],['need','aNeed','Замеров на ячейку'],['sure','aSure','Достоверность'],['minRpm','aMin','Обороты от'],['maxRpm','aMax','Обороты до']]){o[k]=num($(id).value);if(!Number.isFinite(o[k])||!$(id).value.trim())throw Error(n+': введите число.')}return o}
$('aApply').onclick=act(async()=>{takeCal(await api('tune/apply',{}));toast(tuneFrom?'Записано в проект. Поездка с новой прошивкой проверит поправку.':'Записано. Проедьте ещё раз: программа сама сверит, что вышло. Отмена: «Вернуть как было».');await auto()})
$('aHalf').onclick=act(async()=>{takeCal(await api('tune/apply?part=0.5',{}));toast('Записана половина поправки. Проедьте ещё раз.');await auto()})
$('aPulls').onclick=act(async()=>apply(await api('control',{what:'drive',value:state.bench?.drive?0:2})))
// Locked cells: kept per ECU in the browser, sent with the start and on every change.
const locks=()=>{try{return new Set(JSON.parse(store.get('lock-'+block.id,'[]')))}catch{return new Set}},lockBase=()=>Math.min(...maps.filter(m=>tuneSet().some(t=>t.id===m.id)).map(m=>m.addr))
$('aRevert').onclick=act(async()=>{$('aLogInfo').dataset.k='';takeCal(await api('tune/revert',{}));await auto()})
$('aCause').querySelector('button').onclick=act(async()=>{const g=$('aCause').dataset.goal;await api('tune/goal?goal='+g,{});setRadio('goal',g);await auto()})
const HELP={
  tables:'Правит отдельные ячейки. Подходит, когда железо штатное, а смесь местами не та.',
  maf:'Правит кривую «напряжение → воздух». Для ДМРВ от другой машины. Карты топлива должны быть исправными: по ним программа знает, какую смесь хотел ЭБУ.',
  injectors:'Правит одно число, общий множитель топлива. Для форсунок другой производительности. Нагрузка и угол зажигания не меняются.'}
/** What the recording gave: how much of it was usable, and why the rest was not. */
function logSummary(t){const l=t.log,k=t.accepted+'|'+l.name+l.note+t.ready;if($('aLogInfo').dataset.k===k)return;$('aLogInfo').dataset.k=k
  const mm=s=>s>=90?`${Math.floor(s/60)} мин ${s%60} с`:s+' с',big=l.seconds?l.used/l.seconds:0
  $('aLogInfo').replaceChildren(el('p',{},el('b',{textContent:`${l.name}: из ${mm(l.seconds)} для настройки подошло ${mm(l.used)}.`}),' ',l.why.length?'Остальное: '+l.why.map(x=>`${x.text} ${mm(x.seconds)}`).join(', ')+'.':''),
    ...l.note?[el('p',{className:'warnText',textContent:l.note})]:[],...l.used<20?[el('p',{className:'warnText',textContent:'Этого мало. Для записи держите ровно газ и обороты по 5–10 секунд на разных нагрузках, мотор прогрет.'})]:big<.1&&l.rate<3?[el('p',{className:'muted',textContent:`В записи ${String(l.rate).replace('.',',')} точки в секунду, поэтому в счёт идут только ровные участки.`})]:[])}
async function auto(){
  if(!tuneSet().length)return;tuneTabs();$('partsGo2').hidden=!m31()&&!maps.some(m=>m.id===1102)
  const t=tuneState=await api('tune'),lock=!!t.on,done=!t.on&&t.log&&tuneFrom,m=maps.find(x=>x.id===tab),v=view(m),T=t.tables?.find(x=>x.id===tab),sg=x=>Math.round(x)?(x>0?'+':'−')+Math.abs(x).toFixed(0):'0'
  const goal=t.on||done?t.options.goal:radio('goal'),narrow=(t.on||done?t.options.sensor:radio('sensor'))==='narrow'
  if(t.changed!==undefined&&t.options.auto&&t.on&&frames++%6===0)takeCal(await api('cal'))
  $('aGo').textContent=lock?'Остановить':tuneFrom?'Разобрать запись':'Начать';$('aGo').disabled=!lock&&(tuneFrom?tuneFrom==='?':!(state.frame?.rpm>300));$('autoMode').hidden=!!tuneFrom;$('autoFrom').disabled=lock;if($('aLog').options.length<2)tuneLists()
  $('aLogInfo').hidden=!done;if(done)logSummary(t)
  $('aGo').classList.toggle('primary',!lock);$('auto').classList.toggle('run',lock)
  for(const i of document.querySelectorAll('#auto fieldset'))i.disabled=lock&&i.id!=='autoGoal'
  $('autoTarget').hidden=narrow||goal!=='tables';$('autoLimits').hidden=goal==='injectors'
  const n0=x=>String(x).replace('.',',');$('aHelp').textContent=lock?[narrow?'Штатная лямбда':'Широкополосный зонд',t.options.auto?'программа правит сама':'применяете вы',...narrow||goal!=='tables'?[]:[`нужная смесь: холостой ход ${n0(t.options.idle)}, езда ${n0(t.options.part)}, полный газ ${n0(t.options.wot)}`],`достоверность от ${n0(t.options.sure)} %`].join(', ')+'.':(goal==='injectors'&&ms41()?'Удлиняет или укорачивает весь впрыск одним числом: у MS41 нет общего множителя, поэтому число вписывается сразу во все ячейки «Топливо: время впрыска» и добавки при VANOS. Время открытия форсунок и пуск правятся отдельно.':HELP[goal])+(narrow?' Штатная лямбда видит только 14,7, поэтому полный газ и холодный мотор так не настроить. На машине на это время заглушите шланг вентиляции бака: пары бензина исказят результат.':'')
  $('aApply').hidden=lock?t.options.auto:tuneFrom?!done:autoOn();$('aApply').disabled=!t.ready;$('aApply').textContent=goal==='tables'&&t.ready?`Применить (ячеек: ${t.ready})`:'Применить'
  $('aRevert').disabled=!t.changed;$('aHalf').hidden=$('aApply').hidden;$('aHalf').disabled=!t.ready;$('aPulls').hidden=state.source!=='virtual'||narrow||!lock;$('aPulls').textContent=state.bench?.drive?'Остановить':'Сделать разгоны';$('aMore').hidden=lock
  $('aStatus').textContent=tuneFrom?done?'':tuneFrom==='?'?'Выберите запись в списке слева.':'':t.status??(state.source==='none'?'Запустите двигатель на стенде, кнопка вверху.':'Нажмите «Начать» и поездите на разных оборотах и нагрузке.');$('aStatus').style.color=t.collecting&&t.on?'var(--ok)':''
  $('aAlarm').hidden=!t.alarm||!t.on;$('aAlarm').textContent=t.alarm||''
  const o=t.overall,pc0=o&&sg((o.factor-1)*100),other=t.cause&&t.cause!=='none'&&t.cause!==goal
  $('aCause').hidden=!(t.cause==='none'||other);$('aCause').dataset.goal=t.cause||''
  if(t.cause)$('aCause').firstChild.textContent={none:'Смесь правильная во всём проверенном диапазоне, править нечего.',injectors:`Ошибка везде одинаковая, ${pc0}% топлива. Так бывает с другими форсунками: лучше поправить одно число, чем все карты.`,maf:'Ошибка зависит от расхода воздуха. Похоже на ДМРВ с другой кривой: лучше поправить её, чем карты.',tables:'Ошибка разная при одном и том же расходе воздуха. ДМРВ и форсунки тут ни при чём, правьте карты.'}[t.cause]
  $('aCause').querySelector('button').hidden=!other;$('aCause').querySelector('button').textContent=other?'Поправить '+GOAL[t.cause]:''
  for(const[id,g]of[['aTables','tables'],['aMaf','maf'],['aInj','injectors']])$(id).hidden=g!==goal
  await autoSide(t)
  if(goal==='maf')return curve(t.maf,t.options?.sure??50)
  if(goal==='injectors'){const f=t.fuel;$('aInjBox').replaceChildren(...!f?[el('p',{className:'muted',textContent:'После пуска здесь появится найденный множитель.'})]:[el('table',{id:'aInjTable'},...[['Множитель топлива в начале',f.was.toFixed(3)],['Сейчас',f.now.toFixed(3)],['Нужно',f.next?f.next.toFixed(3):o?'уже верно':'мало данных'],['Проверено участков по расходу',o?o.points:0],['Разброс между участками',o?'±'+(o.spread*100).toFixed(1).replace('.',',')+'%':'—'],['Достоверность',o?o.sure+'%':'—']].map(([a,b])=>el('tr',{},el('td',{textContent:a}),el('td',{textContent:b})))),...o&&o.spread>.035?[el('p',{className:'warnText',textContent:'Участки просят разного. Одним числом это не исправить, смотрите подсказку выше.'})]:[],...(f.next||f.now)>1.4?[el('p',{className:'warnText',textContent:'Выше 1,4 с подключённым лямбда-зондом ЭБУ на стенде записал ошибку зонда.'})]:[],el('p',{className:'muted',textContent:'Время открытия новых форсунок этот режим не находит. Его берут из их паспорта: карта «Время открытия форсунок».'})]);return}
  document.querySelectorAll('.autoTabs [data-t]').forEach(b=>{const q=t.tables?.find(x=>x.id==b.dataset.t);b.setAttribute('aria-selected',+b.dataset.t===tab);b.textContent=tuneSet().find(x=>x.id==b.dataset.t)?.name+(q?` (${q.data.filter(x=>x>=1).length} из ${q.data.length})`:'')})
  $('aLegend').textContent=`${ax(v.col).t} →${v.row?', '+(v.up?'↑ ':'↓ ')+ax(v.row).t.toLowerCase():''}. Процент: сколько топлива добавить. Полоска: достоверность, «?» ниже порога`
  const cur=using(m),pc=cur?pos(v.col):null,pr=cur?(v.row?pos(v.row):0):null,nr=pr===null?-1:Math.round(v.up?v.R-1-pr:pr),nc=pc===null?-1:Math.round(pc)
  const L=locks(),off=m.addr-lockBase()
  const head=el('tr',{},el('th')),body=el('tbody');for(let c=0;c<v.C;c++)head.append(el('th',{textContent:ax(v.col).f(v.col.raw[c])}))
  for(let r=0;r<v.R;r++){const tr=el('tr',{},el('th',{textContent:v.row?ax(v.row).f(v.rowRaw(r)):''}))
    for(let c=0;c<v.C;c++){const i=v.idx(r,c),x=T?.error[i],q=T?.data[i]||0,val=rd(cal,m,i),td=el('td');td.dataset.i=off+i;if(off+i===autoPick)td.classList.add('sel');if(L.has(off+i)){td.classList.add('locked');td.title='Замок: автонастройка не тронет эту ячейку'}td.append(show(m,val,i))
      if(T){const done=T.was[i]!==val,p=q>=1?(t.options.auto?null:x):null;if(q>=1){td.classList.add('has');td.style.background=tint(x,1);td.style.setProperty('--q',T.sure[i]+'%');if(T.sure[i]<t.options.sure)td.classList.add('unsure')}else if(q>0)td.style.background=`linear-gradient(to right,var(--btnH) ${q*100}%,transparent 0)`
        const tot=(val/T.was[i]-1)*100;td.append(el('small',{textContent:p!==null&&p!==undefined&&Math.abs(p)>=1.2?sg(p)+'%'+(T.sure[i]<t.options.sure?'?':''):done?'было '+show(m,T.was[i]):q>=1?'верно':''}));td.title=done?`Было ${show(m,T.was[i])}, изменено на ${sg(tot)}%`:''}
      if(r===nr&&c===nc)td.classList.add('now');tr.append(td)}
    body.append(tr)}
  $('aGrid').replaceChildren(el('thead',{},head),body);$('aGrid').style.maxWidth=v.C<8?v.C*110+64+'px':''
}
/** MAF curve: start, now, proposed, and above it the measured error at every visited air flow. */
function curve(d,need=0){
  const cv=$('aCurve'),box=cv.parentElement,w=box.clientWidth,h=Math.max(260,box.clientHeight),g=fit(cv,w,h),css=getComputedStyle(document.documentElement),C=n=>css.getPropertyValue(n)
  g.font='13px '+face();const m=maps.find(x=>x.id===100&&cells(x)===256||x.id===1000||ms41()&&x.id===20000+0x2B4A),per=ms41()?Math.round(1/m.scale.k):4,D=d||{was:[...Array(256).keys()].map(i=>rd(cal,m,i)),now:[],next:null,error:[],data:[]},L=54,B=26,T=74,X=i=>L+i/255*(w-L-10),kg=x=>x/per,top=Math.max(...D.was,...D.next||[])*1.02,Y=v=>h-B-v/top*(h-B-T)
  g.strokeStyle=C('--line');g.fillStyle=C('--soft');g.lineWidth=1;g.textAlign='right';for(let k=0;k<=kg(top);k+=200){g.beginPath();g.moveTo(L,Y(k*per));g.lineTo(w-10,Y(k*per));g.stroke();g.fillText(k,L-6,Y(k*per)+4)}
  g.textAlign='center';const straight=mafDirect()||block.proto.kind==='frame';for(let v=straight?.5:2;v<=5;v+=.5){const i=straight?v*1023/20:(v-1.899)/.003175/4;if(i>=0&&i<256)g.fillText(v.toFixed(1).replace('.',',')+' В',X(i),h-8)}
  g.textAlign='left';g.fillText('Воздух, кг/ч',L,T-6);g.fillText('Ошибка топлива по расходу',L,14)
  const line=(a,c,wd,dash=[])=>{if(!a?.length)return;g.strokeStyle=c;g.lineWidth=wd;g.setLineDash(dash);g.beginPath();a.forEach((v,i)=>g[i?'lineTo':'moveTo'](X(i),Y(v)));g.stroke();g.setLineDash([])}
  line(D.was,C('--soft'),1.5,[4,4]);line(D.now,C('--ink'),2);line(D.next,C('--ok'),2.5)
  const y0=38,bw=(w-L-10)/16*.8;D.error.forEach((e,i)=>{const q=D.data[i];if(!q)return;const x=Math.max(L,Math.min(w-10-bw,X(Math.min(255,i*16))-bw/2));g.globalAlpha=q>=1&&(d.sure?.[i]??100)>=need?1:.35;g.fillStyle=q>=1?tint(e,1):C('--btnH');g.fillRect(x,y0-14,bw,20);g.globalAlpha=1;g.fillStyle=C('--ink');g.textAlign='center';if(q>=1)g.fillText((Math.round(e)?(e>0?'+':'−'):'')+Math.abs(e).toFixed(0)+'%',x+bw/2,y0+1)})
  g.textAlign='right';let x=w-12;for(const[n,c]of[...D.next?[['предлагаю','--ok']]:[],['сейчас','--ink'],['в начале','--soft']]){g.fillStyle=C(c);g.fillText(n,x,h-B-10);x-=g.measureText(n).width+16}
}
// Correct cells are green; the further from the target, the stronger the colour: blue takes fuel away, red adds.
function tint(x){const l=lightLook(),g=l?[190,228,200]:[38,92,62],far=x<0?(l?[150,196,240]:[27,82,150]):(l?[246,172,150]:[150,56,34]);return`rgb(${mix(g,far,Math.min(1,Math.max(0,Math.abs(x)-1.2)/12))})`}

// ---- log
const CH=[['Обороты','об/мин',1,0],['Нагрузка','мс',2,2],['Смесь','AFR',3,1],['Угол зажигания','°',4,1],['Дроссель','%',5,0],['Момент','Н·м',7,0],['Двигатель','°C',6,0],['Напряжение','В',8,1],['Воздух','кг/ч',10,0],['Откат по детонации','°',11,1],['Впрыск','мс',13,2],['АЦП ДМРВ','из 1023',14,0],['Лямбда','поправка, %',15,1]]
const logRow=f=>[f.t,f.rpm,f.loadMs,f.wide<25?f.wide:null,f.ign,f.tps,f.ect,f.net,f.vbat],rollRows=()=>roll.map(logRow)
/** The small chart on the desk: the last 70 seconds. */
function chart(cv,w,h,list){
  const d=rollRows(),g=fit(cv,w,h),css=getComputedStyle(document.documentElement),C=n=>css.getPropertyValue(n),F=face();g.font='13px '+F;if(d.length<2){g.fillStyle=C('--soft');g.fillText('Пока нет данных.',8,24);return}
  const L=180,t0=d[0][0],t1=d[d.length-1][0],X=t=>L+(t-t0)/(t1-t0||1)*(w-L-12),H=(h-4)/list.length,last=d[d.length-1]
  list.forEach(([n,u,k,dec],j)=>{const y=j*H,vs=d.map(r=>r[k]).filter(v=>typeof v==='number');if(!vs.length)return;let lo=Math.min(...vs),hi=Math.max(...vs);if(k===3){lo=Math.min(lo,12);hi=Math.max(hi,16)}if(hi-lo<1){lo-=.5;hi+=.5}
    g.strokeStyle=C('--line');g.lineWidth=1;g.beginPath();g.moveTo(0,y+H);g.lineTo(w,y+H);g.stroke()
    g.fillStyle=C('--soft');g.fillText(n+', '+u,4,y+18);g.fillStyle=C('--ink');g.font='600 20px '+F;g.fillText(typeof last[k]==='number'?last[k].toFixed(dec):'—',4,y+42);g.font='13px '+F
    g.fillStyle=C('--soft');g.textAlign='right';g.fillText(hi.toFixed(dec),L-8,y+16);g.fillText(lo.toFixed(dec),L-8,y+H-6);g.textAlign='left'
    g.strokeStyle=hue(n);g.lineWidth=1.8;g.beginPath();let pen=false;for(const r of d){const v=r[k];if(typeof v!=='number'){pen=false;continue}g[pen?'lineTo':'moveTo'](X(r[0]),y+H-6-(v-lo)/(hi-lo)*(H-14));pen=true}g.stroke()})
}
$('rec').onclick=act(async()=>apply(await api('record?on='+!state.recording,{})))

// ---- diagnostics live in diag.js
const blockShort=b=>b.title.replace(/0 261 20\d /g,'').replace(/^Siemens /,'').replace(/^404 с EWS$/,'404 EWS')
let homeShown=()=>{},diagFaults=()=>{},carTick=()=>{},diagTick=()=>{},diagShown=()=>{},fileShown=()=>{},compareCar=async()=>{}

// ---- reference: every table and constant in plain words
function reference(){
  const q=$('refSearch').value.trim().toLowerCase(),only=$('refProof').value,rows=[];let g=''
  const span=a=>{const x=ax(a);return x.t?`${x.t}: ${x.f(a.raw[0])} … ${x.f(a.raw[a.raw.length-1])}`:''}
  for(const kind of[false,true])for(const group of[...new Set(maps.map(m=>m.group))])for(const m of maps){
    if(!!m.const!==kind||m.group!==group||only&&m.proof!==only)continue
    if(q&&!(m.title+' '+m.note+' '+m.group+' №'+noOf(m)+' '+addrOf(m).toLowerCase()+' '+(m.std||'')).toLowerCase().includes(q))continue
    const head=(kind?'Константы: ':'')+group;if(head!==g)rows.push(el('tr',{className:'group'},el('th',{colSpan:4,textContent:g=head})))
    const V=[...Array(cells(m)).keys()].map(i=>+show(m,rd(cal,m,i),i)),lo=Math.min(...V),hi=Math.max(...V),s=scaleOf(m),b=el('button',{className:'link',textContent:m.title,onclick:()=>{pick(m);go('tune')}})
    rows.push(el('tr',{},el('td',{},b,el('div',{className:'muted',textContent:m.note})),el('td',{},...m.axes.map(span).filter(Boolean).flatMap(t=>[t,el('br')])),el('td',{textContent:`${lo===hi?lo.toFixed(s.dec):lo.toFixed(s.dec)+' … '+hi.toFixed(s.dec)} ${s.unit}`}),el('td',{},el('span',{className:'proof '+m.proof,textContent:PROOF[m.proof][0],title:PROOF[m.proof][1]}),el('div',{className:'muted',textContent:`${m.const||!noOf(m)?'':'№'+noOf(m)+', '}${addrOf(m)}`}))))
  }
  $('refBody').replaceChildren(...rows);$('refCount').textContent=`Показано: ${rows.filter(r=>r.className!=='group').length} из ${maps.length}`
}
$('refSearch').oninput=$('refProof').onchange=reference

// ---- shell
// The window is a desk of panels, dock.js. go('log') brings a panel into sight wherever it stands; 'tune' is the big table, 'road' lies over the whole desk.
let page=store.get('first','home')==='tune'?'tune':'home',gateKey='',gateKeys={}
const go=p=>{page=p;$('road').hidden=p!=='road';$('dock').hidden=p==='road';gateKey=barKey='';if(p!=='road')dock.reveal(p==='tune'?'editor':p)}
/** Why a panel cannot work now: title, text, button and what it does. */
function gateOf(page){
  if(!['engine','auto','diag'].includes(page)||!state.file)return page==='trim'?trimGate():null
  if(page==='diag'&&(state.source==='replay'||replay.on()))return['Диагностика недоступна при воспроизведении','Запись показывает сохранённые параметры, но не отвечает на запросы ЭБУ. Сначала вернитесь к текущему сеансу.']
  const b=state.file.block,what={engine:'Рисунок двигателя показывает датчики живьём.',auto:'Автонастройка ездит на разных режимах, измеряет смесь и предлагает правки карт.',diag:'Диагностика читает ошибки и показания, проверяет узлы.'}[page]
  if(b.family==='404'&&page==='engine')return['Рисунок есть только для рядной шестёрки',`У ${b.title} мотор V8. Работают карты, стенд, журнал, приборы и чтение из машины.`]
  // A functional four-cylinder session card or a clear unavailable state;
  // never render the M50 six-cylinder simulation for an M43 image.
  if(m43Block(b)&&page==='engine')return null
  if(m43Block(b)&&!(page==='auto'?b.tune:b.diag))return[
    page==='auto'?'Автонастройка: UNAVAILABLE':'Диагностика: UNAVAILABLE',
    what+' Для этого профиля штатный источник этого раздела пока не подтверждён. Данные не имитируются.'
  ]
  if(old17()&&page==='engine')return['Рисунок двигателя для этого профиля недоступен',`У ${b.title} двигатель ${b.engine}. При наличии подтверждённого стенда доступны карты, прокатка, журнал и приборы.`]
  if(old17()&&!(page==='auto'?b.tune:b.diag))return[page==='auto'?'Автонастройка: UNAVAILABLE':'Диагностика: UNAVAILABLE',what+` Для ${b.title} штатный источник этого раздела пока не подтверждён. Данные не имитируются.`]
  if(b.bench&&page!=='engine'&&!(page==='auto'?b.tune:b.diag))return[page==='auto'?'Автонастройка для этого блока ещё не сделана':'Диагностика для этого блока ещё не сделана',what+` Для ${b.title} работают карты, стенд, ${b.family==='404'?'':'рисунок двигателя, '}журнал и чтение из машины.`]
  if(!b.bench)return['Для этого блока пока нет стенда',what+` Для ${b.title} этот раздел ещё не сделан. Работают карты, файл, журнал и чтение из машины.`]
  if(page==='diag'&&source==='car')return state.car?.stock||state.car?.fast?null:state.car?['Подключение идёт через Full Online','Заводская диагностика при этом молчит. Отключитесь и подключитесь с прошивкой «заводская».']:['Сначала подключитесь к машине','Раздел «Подключение» проведёт по шагам. Или переключитесь на стенд.','К подключению',()=>go('home')]
  if(page==='auto'&&(tuneFrom||state.source!=='virtual'&&tuneState.log))return null
  if(page==='auto'&&state.source!=='virtual')return['Нужен работающий двигатель или готовая запись',what+' Запустите свою прошивку на стенде: в машину ничего не идёт. Или возьмите запись поездки, сделанную в «Журнале».','Запустить на стенде',async()=>{if(state.source==='car')throw Error('Сначала отключитесь от машины.');await choose('bench');$('start').click()},'Взять запись',()=>{tuneFrom='?';return tuneLists()}]
  if(state.source==='replay'&&page==='engine')return null
  if(state.source==='car')return page==='engine'?null:['Пока только на стенде',what+' С машиной программа сейчас только читает данные, поэтому раздел работает на виртуальном моторе.']
  if(source!=='bench'&&page!=='diag')return['Нужен работающий двигатель',what+' Запустите свою прошивку на стенде, это безопасно: в машину ничего не идёт.','Запустить на стенде',async()=>{await choose('bench');$('start').click()}]
  return null}
const trimGateFor={f:()=>null},trimGate=()=>state.file?trimGateFor.f():null
function pageGate(){
  if(!gateKey){gateKeys={};gateKey='now'}
  for(const id of['engine','auto','diag','trim'])if(seen(id)){const g=gateOf(id),k=g?g[0]+g[1]:'open',was=gateKeys[id];if(was===k)continue;gateKeys[id]=k;const box=dock.gates[id];dock.panels[id][2].hidden=!!g;box.hidden=!g
    if(g){const[h,p,b,b2]=box.children;h.textContent=g[0];p.textContent=g[1];for(const[x,i]of[[b,2],[b2,4]]){x.hidden=!g[i];x.textContent=g[i]||'';x.onclick=g[i+1]?act(g[i+1]):null}}else dock.wake(id)}}
document.querySelectorAll('[data-go]').forEach(b=>b.onclick=()=>go(b.dataset.go))
// Panels that drop down from the source bar close like menus.
addEventListener('pointerdown',e=>document.querySelectorAll('.pop[open]').forEach(d=>d.contains(e.target)||(d.open=false)))
addEventListener('keydown',e=>{if(e.key==='Escape')document.querySelectorAll('.pop[open]').forEach(d=>d.open=false)
  else if(e.ctrlKey&&!e.altKey&&!e.shiftKey&&(e.code==='KeyS'||e.code==='KeyO')){e.preventDefault();const b=$(e.code==='KeyS'?'save':'open');if(!b.disabled)b.click()}})
// Catalogue keyboard navigation is deliberately separate from the table editor
// and the existing global Ctrl+K command palette. A typed query is not an edit.
function mapResults(){return [...$('mapList').querySelectorAll('button.map')]}
const focusMapResult=b=>{b.focus({preventScroll:true});b.scrollIntoView({block:'nearest'})}
const plainMapKey=e=>!e.defaultPrevented&&!e.isComposing&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&!e.shiftKey
$('search').oninput=list
$('search').onkeydown=e=>{
  if(!plainMapKey(e)||!$('search').value.trim())return
  const results=mapResults()
  if(e.key==='Enter'){e.preventDefault();if(results.length===1)results[0].click()}
  else if(results.length&&(e.key==='ArrowDown'||e.key==='ArrowUp')){
    e.preventDefault();focusMapResult(e.key==='ArrowDown'?results[0]:results[results.length-1])
  }
}
$('mapList').onkeydown=e=>{
  if(!plainMapKey(e)||!$('search').value.trim())return
  const results=mapResults(),i=results.indexOf(e.target)
  if(i<0)return
  if(e.key==='Escape'){e.preventDefault();$('search').focus()}
  else if(e.key==='ArrowDown'||e.key==='ArrowUp'){
    e.preventDefault();const j=i+(e.key==='ArrowDown'?1:-1)
    if(j<0)$('search').focus();else if(j<results.length)focusMapResult(results[j])
  }
}
addEventListener('keydown',e=>{
  if(!plainMapKey(e)||e.key!=='/'||!map||!seen('maps'))return
  const search=$('search'),target=e.target
  if(!search.getClientRects().length||document.querySelector('dialog[open],.pop[open]')||target instanceof Element&&target.closest('input,textarea,select,[contenteditable]:not([contenteditable="false"]),[role="textbox"]'))return
  e.preventDefault();e.stopPropagation();search.focus();search.select()
},true)
$('open').onclick=$('homeOpen').onclick=()=>$('openFile').click();$('homeSave').onclick=()=>$('save').click()
$('quick').onclick=()=>source==='bench'?$('start').click():go('home')
$('openFile').onchange=act(async e=>{const f=e.target.files[0];e.target.value='';if(!f)return;await load(f)})
async function load(f){if(f.size>1048576)throw Error('Файл больше 1 МБ, это не прошивка такого блока.');await openCal(await api('open?name='+encodeURIComponent(f.name),await f.arrayBuffer(),true));list();table();surface();if(seen('ref'))reference();if(seen('file'))fileShown();if(!['editor','ref','file','home'].some(seen))go('tune');{const n=meterFalls(orig);toast(n>2?`Открыто: ${f.name}. Кривая ДМРВ в нём проваливается в ${n} местах. Похоже, файл испорчен: не записывайте его в блок, пока не исправите кривую.`:`Открыто: ${f.name}. Блок ${block.title}, ${block.engine}. Прежняя работа сохранена в проектах.`)}}
const save=zc=>{el('a',{href:'/api/save?k='+KEY+(zc?'&zc='+zc:''),download:''}).click();toast(siemensViewOnly()?'Исходный справочный Siemens сохранён побайтно, без пересчёта.':block.calibrationOnly?`Исходные калибровки ${block.size/1024} КБ сохранены без изменения байтов и контрольных сумм.`:`Файл ${block.size/1024} КБ с пересчитанной контрольной суммой ${zc?` и Full Online на ${zc} бод`:''} сохранён в «Загрузки».`)}
$('save').onclick=()=>guard(()=>save(0))
addEventListener('resize',()=>{if(map)surface()});new ResizeObserver(()=>{if(map)inPane(0,()=>{fitRows();trace()})}).observe($('gridWrap'))
theme(store.get('theme','dark'),store.get('paint','look'),store.get('dense',''))
m173Archive.bind();
act(async()=>{const c=await api('cal');if(document.readyState==='loading')await new Promise(o=>addEventListener('DOMContentLoaded',o,{once:true}));await openCal(c);hint();await loop();for(const id of seenNow)dock.wake(id)})() // the program may answer before the scripts below this one are there; a panel that stood on the desk before that answer is filled now
