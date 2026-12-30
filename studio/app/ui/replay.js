'use strict'
// A finished recording runs again: while the replay is on, the whole window shows its moment instead of the live engine. The point goes over the maps, the dials move, the chart follows.
const replay=(()=>{
let on=false,play=false,t=0,wall=0,moved=true,own='',rows=[],trailAt=0
const len=()=>rows.at(-1)?.[0]||0,ok=x=>typeof x==='number'&&Number.isFinite(x)
function row(){let a=0,b=rows.length-1;while(a<b){const m=a+b+1>>1;if(rows[m][0]<=t)a=m;else b=m-1}return rows[a+1]&&rows[a+1][0]-t<t-rows[a][0]?rows[a+1]:rows[a]} // the nearest one, as the journal shows it
/** The cells the map tracker needs, made back from the numbers of the recording: speed, load, throttle, temperature, air and the flags. The rest stays unknown, and nothing is said about the maps that depend on it. */
function track(r){
  const at=new Map,put=(a,v,n=1)=>{if(ok(v))for(let i=0;i<n;i++)at.set(a+i,Math.max(0,Math.min(n===2?65535:255,Math.round(v)))>>8*i&255)},line=blocks=>blocks.map(([a,n])=>[...Array(n).keys()].map(i=>at.has(a+i)?at.get(a+i).toString(16).padStart(2,'0'):'--').join('')).join('')
  const f=ok(r[16])?r[16]:(r[5]>65?1:r[5]<1.5?2:0),air=ok(r[10])?r[10]*4:null;put(0xB6,f&255);if(ok(r[16]))put(0xB7,f>>8)
  if(siemens()){put(0x10000,r[1],2);put(0x10002,ok(r[2])?r[2]*256/(block.id==='ms40_1'?2.71285:5.4257):null,2);put(0x10004,air,2);put(0x1000D,ok(r[8])?r[8]*10:null);put(0x1000E,ok(r[5])?r[5]*1.93:null);return line(TRACK_MS40)}
  if(ms41()){put(0xFAE4,r[1],2);put(0xFAE6,r[1]/32);if(ok(r[2])){put(0xE8E4,r[2]/.0212,2);put(0xE8E5,r[2]/5.447);put(0xE80A,r[2]/.0848,2)}put(0xE8D0,ok(r[5])?r[5]*1.8:null);put(0xF0F0,ok(r[6])?(r[6]+48)/.75:null);put(0xFB47,ok(r[8])?r[8]/.10196:null);put(0xFAFE,air,2);return line(block.proto.watch)}
  if(block.proto.kind!=='frame'){put(0xCD,r[1]/40);put(0xD2,ok(r[2])?r[2]/.05:null);put(0xCB,ok(r[5])?r[5]*2:null);put(0xD4,ok(r[6])?(r[6]+48)/.75:null);put(0xD5,ok(r[8])?r[8]/.0681:null);put(0x8C,air,2);return line(TRACK_BLOCKS)}
  put(0xD0,r[1]/40);put(0xD5,ok(r[2])?r[2]/.05:null);put(0xCC,ok(r[5])?r[5]/.392:null);put(0xD7,ok(r[6])?(r[6]+48)/.75:null);put(0xD8,ok(r[8])?r[8]/.0681:null);put(0x14CC,r[1]*4,2);put(0x8A,air,2);if(ok(r[12]))put(0xE2,r[12]?0:4);return line(TRACK_FRAME)}
/** MS40 keeps its modes in flags that no recording has. Throttle and speed tell the main ones; a table that hangs on any other flag is not judged. */
/** MS41: a recording has no list of tables. Only what follows from the throttle and the speed is told. */
function main41(){const r=row(),on=new Set([22552,31082]);if(!(r[1]>400))return null;on.add(r[5]<1.5&&r[1]<1200?27984:23622);on.only=new Set([22552,31082,...r[5]<1.5?[]:[23622,27984]]);return on}
function modes(rules,late){
  const r=row(),o=late?0:-2,base={[0xB8+o]:(r[5]>70?4:0)|(r[5]<1.5?8:0),[0xB9+o]:0,[0xBB+o]:0,[late?0xC4:0xC0]:0,0xC9:r[12]?4:0,0xB1:0},of=f=>activeSiemens(a=>f[a]??null,rules,late),first=of(base),ids=Object.keys(rules).map(Number),all=[first]
  for(const[a,bits]of[[0xB8+o,r[1]>600?[6,5]:[7,6,5]],[0xB9+o,[7,6,5,4,3,2,1]],[0xBB+o,[5,3]],[late?0xC4:0xC0,[6]],[0xB1,[4,2]],...ok(r[12])||!late?[]:[[0xC9,[2]]]])for(const b of bits)all.push(of({...base,[a]:base[a]^1<<b}))
  const sure=new Set([...first].filter(i=>all.every(q=>q.has(i))));sure.only=new Set(ids.filter(i=>all.every(q=>q.has(i)===first.has(i))));return sure}
const plain=r=>({t:r[0],rpm:r[1]??0,ecuRpm:r[1]??0,loadMs:r[2],wide:r[3]??99,ign:r[4],tps:r[5],ect:r[6],net:r[7],vbat:r[8],airGs:ok(r[10])?r[10]/3.6:null,knock:ok(r[11])?[r[11]]:null,vanos:r[12],fuelWord:ok(r[13])?r[13]*(mass()?1000:500):0,cut:r[13]===0,adc:[ok(r[14])?r[14]:-1],trim:r[15],lambdaVolt:r[17],pedal:0,brake:0,start:ok(r[16])&&!!(r[16]&4),cranking:false})
/** The state of the program with the moment of the recording in it. */
function over(s){
  const w=performance.now();if(play){t+=(w-wall)/1000*+$('rpSpeed').value;moved=true;if(t>=len()){t=len();play=false;face_()}}wall=w
  const r=row(),f={...plain(r),track:track(r)},was=moved;moved=false
  if(was){journal.mark(t);if(Math.abs(t-trailAt)>1.5)trail=[];trailAt=t;if(seen('chart')){const d=rows.filter(x=>x[0]>t-70&&x[0]<=t),k=Math.max(1,Math.floor(d.length/500));roll.length=0;roll.push(...d.filter((_,i)=>i%k===0).map(plain))}
    queueMicrotask(()=>{if(map&&on){const p=inPane(0,livePoint);if(p){trail.push(p);if(trail.length>45)trail.shift()}ride()}})}
  return{...s,source:'replay',frame:f,link:null,car:null,error:'',recording:false,seq:lastSeq+(was?1:0)}}
function start(){if(on||!rows.length)return;on=true;roll.length=0;trail=[];document.body.classList.add('replaying');face_();if(own!==block.id)toast(`Запись от другого блока (${own}): точка на картах может стоять не там.`)}
function stop(){if(!on){return}on=play=false;lastSeq=-1;prevSource='none';roll.length=0;trail=[];document.body.classList.remove('replaying');journal.mark(null);face_()}
function seek(x){if(!rows.length)return;start();t=Math.max(0,Math.min(len(),x));moved=true;wall=performance.now();draw()}
const clock=x=>`${Math.floor(x/60)}:${(x%60).toFixed(1).replace('.',',').padStart(4,'0')}`
const face_=()=>{$('rpPlay').textContent=play?'Пауза':'Проиграть';$('rpLive').hidden=!on}
let drawn=''
function draw(){
  const cv=$('rpBar'),w=cv.parentElement.clientWidth,h=cv.parentElement.clientHeight;if(w<40||!rows.length)return;$('rpTime').textContent=`${clock(on?t:0)} из ${clock(len())}`;cv.setAttribute('aria-valuenow',t.toFixed(1));cv.setAttribute('aria-valuemax',len().toFixed(1))
  const key=[w,h,on,t.toFixed(2),rows.length,look].join();if(key===drawn)return;drawn=key;const g=fit(cv,w,h),css=getComputedStyle(document.documentElement),C=n=>css.getPropertyValue(n),X=x=>x/(len()||1)*(w-2)+1,top=rows.reduce((m,r)=>Math.max(m,r[1]||0),1000),k=Math.max(1,Math.floor(rows.length/1500))
  g.fillStyle=C('--line');g.beginPath();g.moveTo(1,h);for(let i=0;i<rows.length;i+=k)g.lineTo(X(rows[i][0]),h-2-(rows[i][1]||0)/top*(h-6));g.lineTo(w-1,h);g.fill()
  g.fillStyle=C('--warn');for(let i=k;i<rows.length;i+=k)if(rows[i][5]>75)g.fillRect(X(rows[i-k][0]),h-3,Math.max(1,X(rows[i][0])-X(rows[i-k][0])+.5),3)
  g.fillStyle=C('--ok');for(const r of rows)if(r[9])g.fillRect(X(r[0])-1,0,2,h)
  if(on){g.fillStyle=C('--acc');g.fillRect(X(t)-1.5,0,3,h)}}
$('rpPlay').onclick=()=>{if(play)play=false;else{start();if(t>=len()-.05)t=0;play=true;wall=performance.now()}face_()};$('rpBack').onclick=()=>seek(t-1);$('rpNext').onclick=()=>seek(t+1)
$('rpLive').onclick=()=>{stop();journal.toLive()}
const cv=$('rpBar'),to=e=>seek((e.offsetX-1)/(cv.clientWidth-2)*len());cv.onpointerdown=e=>{cv.setPointerCapture(e.pointerId);to(e);cv.onpointermove=to};cv.onpointerup=cv.onpointercancel=()=>cv.onpointermove=null
cv.onkeydown=e=>{const d={ArrowLeft:-.2,ArrowRight:.2,PageDown:-5,PageUp:5}[e.key];if(d){e.preventDefault();seek(t+d)}else if(e.key===' '){e.preventDefault();$('rpPlay').click()}}
/** Every turn of the loop: another recording may have been chosen in the journal. */
let id='';function tick(){const a=journal.get(),none=journal.live();if(id!==a.id){id=a.id;stop();rows=none?[]:a.d;own=a.block||block.id;t=0;face_()}$('replay').hidden=none||page==='road'&&!on;if(!none)draw()}
face_()
return{on:()=>on,modes,main41,playing:()=>on&&play,over,seek,stop,tick,time:()=>t}
})()
