'use strict'
// A finished recording runs again: while the replay is on, the whole window shows its moment instead of the live engine. The point goes over the maps, the dials move, the chart follows.
const replay=(()=>{
let on=false,play=false,t=0,wall=0,moved=true,rows=[],trailAt=0
const len=()=>rows.at(-1)?.[0]||0,ok=x=>typeof x==='number'&&Number.isFinite(x)
function idx(x){let a=0,b=rows.length-1;while(a<b){const m=a+b+1>>1;if(rows[m][0]<=x)a=m;else b=m-1}return a} // the last row at or before x
/** Once a recording: what the strip under it needs, and how long a silence may be before it is a break of the line. The fast mode of the factory programs stops the frames
 * for 0.11–0.19 s each time it asks for another pair of cells, the factory diagnostics give a point every 0.6–0.7 s: three times the longest usual step, 0.5–1.7 s, is a break. */
let meta={top:1000,marks:[],brk:1.7}
function prep(){let top=1000;const marks=[],d=[];for(let i=0;i<rows.length;i++){const r=rows[i];if((r[1]||0)>top)top=r[1];if(r[9])marks.push(r[0]);if(i)d.push(r[0]-rows[i-1][0])}
  d.sort((a,b)=>a-b);meta={top,marks,brk:Math.min(1.7,Math.max(.5,3*(d[Math.floor(d.length*.95)]||0)))}}
// Numbers that change smoothly go straight from one row to the next; the marks, the knock, VANOS, the flags and the cut of the fuel come from the nearer row. Only the picture gets these:
// AutoTune and the analyses read the rows of the recording themselves, never a moment between two of them.
const SMOOTH=[1,2,3,4,5,6,7,8,10,14,15,17]
function at(){const a=idx(t),r0=rows[a],r1=rows[a+1];if(!r1||t<=r0[0])return{r:r0,gap:false}
  const d=r1[0]-r0[0],k=(t-r0[0])/d,n=k<.5?r0:r1;if(d>meta.brk)return{r:n,gap:true}
  const r=n.slice();r[0]=t;for(const i of SMOOTH)if(ok(r0[i])&&ok(r1[i]))r[i]=r0[i]+(r1[i]-r0[i])*k
  if(r0[13]>0&&r1[13]>0)r[13]=r0[13]+(r1[13]-r0[13])*k;return{r,gap:false}}
function row(){return at().r}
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
const plain=r=>({t:r[0],rpm:r[1]??0,ecuRpm:ok(r[20])?r[20]:null,loadMs:r[2],wide:r[3]??99,ign:r[4],tps:r[5],ect:r[6],net:r[7],vbat:r[8],airGs:ok(r[10])?r[10]/3.6:null,knock:ok(r[11])?[r[11]]:null,vanos:r[12],fuelWord:ok(r[13])?r[13]*(mass()||old17()?1000:500):0,cut:r[13]===0,adc:[ok(r[14])?r[14]:-1],trim:r[15],lambdaVolt:r[17],pedal:0,brake:0,start:ok(r[16])&&!!(r[16]&4),cranking:false})
/** The state of the program with the moment of the recording in it. */
function step(){const w=performance.now();if(play){t+=(w-wall)/1000*+$('rpSpeed').value;moved=true;if(t>=len()){t=len();play=false;face_()}}wall=w}
function over(s){
  if(record!==journal.get()||journal.mapMismatch()){stop();return s}
  step();const{r,gap}=at(),f={...plain(r),track:track(r)},was=moved;moved=false;broken=gap
  if(was){journal.mark(t);if(Math.abs(t-trailAt)>1.5)trail=[];trailAt=t;if(seen('chart')){const d=rows.slice(idx(t-70)+(rows[0]?.[0]>t-70?0:1),idx(t)+1),k=Math.max(1,Math.floor(d.length/500));roll.length=0;roll.push(...d.filter((_,i)=>i%k===0).map(plain))}
    queueMicrotask(()=>{if(map&&on){const p=inPane(0,livePoint);if(p){trail.push(p);if(trail.length>45)trail.shift()}ride()}})}
  return{...s,source:'replay',run:record.run||'',diagOwner:'',diag:false,frame:f,link:null,car:null,error:'',recording:false,seq:lastSeq+(was?1:0)}}
/** While it plays, the point on the table moves with every picture of the screen, not only with each turn of the loop (every 80 ms and more): the rest of the window follows the loop. */
let raf=0,broken=false
function anim(){raf=0;if(!on||!play)return;if(record!==journal.get()||journal.mapMismatch()){stop();return}step();if(state.source==='replay'){const{r,gap}=at();broken=gap;state.frame={...plain(r),track:track(r)};const k=block.proto.kind==='frame';ram=(!k?trackRam:trackOwn||(siemens()?trackMs40:trackFrame)).reader(state.frame.track);if(map&&seen('editor'))inPane(0,trace)}
  draw();if(play)raf=requestAnimationFrame(anim)}
function start(){syncRecord();if(record!==journal.get()||journal.mapMismatch())return false;if(on)return true;if(!rows.length)return false;on=true;roll.length=0;trail=[];document.body.classList.add('replaying');face_();return true}
function stop(){if(!on){return}on=play=false;lastSeq=-1;prevSource='none';roll.length=0;trail=[];document.body.classList.remove('replaying');journal.mark(null);face_()}
function seek(x){syncRecord();if(!rows.length)return;t=Math.max(0,Math.min(len(),x));if(!start()){stop();journal.mark(t);return}moved=true;wall=performance.now();draw()}
const clock=x=>`${Math.floor(x/60)}:${(x%60).toFixed(1).replace('.',',').padStart(4,'0')}`
const face_=()=>{$('rpPlay').textContent=play?'Пауза':'Проиграть';$('rpLive').hidden=!on}
let drawn=''
function draw(){
  const cv=$('rpBar'),w=cv.parentElement.clientWidth,h=cv.parentElement.clientHeight;if(w<40||!rows.length)return;$('rpTime').textContent=`${clock(on?t:0)} из ${clock(len())}`+(on&&broken?', связь прерывалась':'');cv.setAttribute('aria-valuenow',t.toFixed(1));cv.setAttribute('aria-valuemax',len().toFixed(1))
  // Keep the CSS box on the flex line even before the next draw (e.g. the play button changes its text).
  // Resize only the backing store; fit() would freeze the old CSS width until the loop draws again.
  const d=devicePixelRatio||1,key=[w,h,d,on,t.toFixed(2),rows.length,look,broken].join();if(key===drawn)return;drawn=key
  const bw=Math.round(w*d),bh=Math.round(h*d);if(cv.width!==bw||cv.height!==bh){cv.width=bw;cv.height=bh}
  const g=cv.getContext('2d');g.setTransform(d,0,0,d,0,0);g.clearRect(0,0,w,h)
  const css=getComputedStyle(document.documentElement),C=n=>css.getPropertyValue(n),X=x=>x/(len()||1)*(w-2)+1,top=meta.top,k=Math.max(1,Math.floor(rows.length/1500))
  g.fillStyle=C('--line');g.beginPath();g.moveTo(1,h);for(let i=0;i<rows.length;i+=k)g.lineTo(X(rows[i][0]),h-2-(rows[i][1]||0)/top*(h-6));g.lineTo(w-1,h);g.fill()
  g.fillStyle=C('--warn');for(let i=k;i<rows.length;i+=k)if(rows[i][5]>75)g.fillRect(X(rows[i-k][0]),h-3,Math.max(1,X(rows[i][0])-X(rows[i-k][0])+.5),3)
  g.fillStyle=C('--ok');for(const m of meta.marks)g.fillRect(X(m)-1,0,2,h)
  if(on){g.fillStyle=C('--acc');g.fillRect(X(t)-1.5,0,3,h)}}
$('rpPlay').onclick=()=>{if(play)play=false;else{if(!start())return;if(t>=len()-.05)t=0;play=true;wall=performance.now();if(!raf)raf=requestAnimationFrame(anim)}face_()};$('rpBack').onclick=()=>seek(t-1);$('rpNext').onclick=()=>seek(t+1)
$('rpLive').onclick=()=>{stop();journal.toLive()}
// Use the current displayed rectangle, not offsetX (which depends on the event target/capture).
// Match the one-pixel margins used to draw the timeline, including if the browser scales the canvas.
const cv=$('rpBar'),to=e=>{const r=cv.getBoundingClientRect(),w=cv.clientWidth;if(r.width>0&&w>2)seek(((e.clientX-r.left)*w/r.width-1)/(w-2)*len())};cv.onpointerdown=e=>{if(e.button!==0)return;to(e);cv.setPointerCapture(e.pointerId);cv.onpointermove=to};cv.onpointerup=cv.onpointercancel=cv.onlostpointercapture=()=>cv.onpointermove=null
cv.onkeydown=e=>{const d={ArrowLeft:-.2,ArrowRight:.2,PageDown:-5,PageUp:5}[e.key];if(d){e.preventDefault();seek(t+d)}else if(e.key===' '){e.preventDefault();$('rpPlay').click()}}
/** Every turn of the loop: another recording may have been chosen in the journal. */
let record=null;function syncRecord(){const a=journal.get();if(record!==a){record=a;stop();rows=journal.live()?[]:a.d;prep();t=0;drawn='';face_()}}
function tick(){syncRecord();const none=journal.live(),mismatch=journal.mapMismatch();if(mismatch&&on)stop();$('replay').hidden=none||!!mismatch||page==='road'&&!on;if(!none&&!mismatch)draw()}
face_()
return{on:()=>on,modes,main41,playing:()=>on&&play,over,seek,stop,tick,time:()=>t}
})()
