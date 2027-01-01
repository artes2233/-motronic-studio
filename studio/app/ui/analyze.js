'use strict'
// What a recording says about the start, the warm-up, the answer to the pedal, the idle, the opening of the injectors; and air meters side by side.
// Each part first says whether the recording is good enough. The borders between "good" and "bad" are rules of thumb of this program, not of BMW, and the page says so.
;(()=>{
const mean=a=>a.reduce((x,y)=>x+y,0)/a.length,sd=a=>{const m=mean(a);return Math.sqrt(mean(a.map(x=>(x-m)**2)))},part=(a,p)=>{const s=[...a].sort((x,y)=>x-y);return s[Math.min(s.length-1,Math.floor(p*s.length))]},med=a=>part(a,.5)
const is=x=>typeof x==='number'&&Number.isFinite(x),shut=r=>is(r[16])?!!(r[16]&2):r[5]<1.5,floor=r=>is(r[16])?!!(r[16]&1):r[5]>75,off=r=>r[13]===0||is(r[16])&&false,air=r=>is(r[3])&&r[3]>9&&r[3]<20?r[3]:null
const rate=d=>{const s=[];for(let i=1;i<d.length;i++)s.push(d[i][0]-d[i-1][0]);return s.length?1/(med(s)||1):0}
const n1=(v,d=1,sign)=>(v<0?'−':sign&&v>0?'+':'')+Math.abs(v).toFixed(d).replace('.',','),bosch=()=>!!state.file?.block.full,frame=()=>/^(413|404)$/.test(state.file?.block.family||'')
// The programs of 413, the M3 and the V8 work the cold engine out as the 7951 does (read at 5E40 of the 413, 5DC6 of the 404), only the tables have other numbers and are found by name. Of the two sets of the 413 the first is for a manual gearbox and P/N.
const NAMED={6:'Прогрев катализатора: сколько секунд, смесь',15:/^Прогрев: добавка топлива(, набор 1)?$/,16:'Прогрев катализатора: топливо по температуре',17:/^Прогрев: доля по оборотам и нагрузке(, набор 1)?$/,18:'Прогрев катализатора: топливо, доля по оборотам',19:/^Прогрев: добавка топлива на холостом ходу(, механика или P\/N)?$/,
  20:'Прогрев на ХХ: доля, если обороты ниже цели',21:'Прогрев на ХХ: доля, если обороты выше цели',22:'После пуска: добавка топлива',25:'Топливо: холостой ход',27:/^Топливо: обычная езда(, VANOS выключен)?$/,28:'Пуск: доза топлива',29:'Пуск: спад дозы по циклам',31:'Горячий пуск: доза топлива',
  34:/^Резкое нажатие газа: (внеочередной впрыск|добавка по оборотам и нагрузке)$/,36:'Разгон: добавка топлива',37:'Разгон: поправка на температуру',38:'Разгон: скорость спада добавки',91:'Обороты ХХ',487:'ХХ держать углом: обороты ниже цели',488:'ХХ держать углом: обороты выше цели',489:'Разгон: добавка топлива от скорости изменения воздуха',
  9:'Время открытия форсунок',100:'Характеристика ДМРВ',242:'ДМРВ: ошибка, если расход больше',243:'ДМРВ: ошибка, если расход меньше',490:'После пуска: множитель впрыска по вспышкам',491:'После пуска: множитель впрыска по вспышкам, холодный',497:'Регулятор ХХ: накопление, обороты ниже цели',498:'Регулятор ХХ: накопление, обороты выше цели',499:'Регулятор ХХ: быстрый отклик'}
const NAMED17={9:/^Время открытия форсунок/,15:/^Прогрев: добавка топлива, вариант 1/,19:/^Прогрев: добавка топлива на холостом ходу, вариант 1/,22:/^После пуска: добавка топлива, вариант 1/,28:/^Пуск: доза топлива, вариант 1/,36:/^Разгон: добавка топлива, вариант 1/,37:/^Разгон: поправка на температуру, вариант 1/,91:/^Обороты ХХ \(/}
const byId=i=>{if(!frame()&&!mass()&&!old17())return maps.find(m=>m.id===i);const n=(old17()?NAMED17:ms41()?NAMED41:sie()?NAMED40:NAMED)[i];return n&&maps.find(m=>typeof n==='string'?m.title===n:n.test(m.title))}
/** The tables of the start and the warm-up are known. */
const known=()=>bosch()||frame()
/** Siemens works it out in its own way: the tables are named for the user, numbers for them are not proposed. */
const sie=()=>state.file?.block.family==='ms40',NAMED41={9:'Задержка форсунки от напряжения',15:'Прогрев: добавка топлива по температуре',22:'После пуска: обогащение',28:'Пуск: время впрыска',91:'Холостой ход: обороты',100:'Характеристика ДМРВ'},NAMED40={9:'Задержка форсунки от напряжения',15:'Прогрев: добавка по температуре мотора',17:'Прогрев: множитель по оборотам и нагрузке',19:'Прогрев: добавка сразу после пуска, ХХ',22:'После пуска: добавка топлива',28:'Пуск: время впрыска',29:'Пуск: как убывает впрыск',31:'Пуск: время впрыска',490:'После пуска: общая поправка топлива',491:'После пуска: общая поправка топлива'}
/** A table of the program at any point, as the ECU reads it: straight lines between the breakpoints. Raw axis values in, stored value out. */
function look(id,...xs){const m=byId(id),two=m.axes.length>1,p=m.axes.map((a,k)=>{const r=a.raw,x=xs[k];if(r.length<2||x<=r[0])return[0,0];for(let i=1;i<r.length;i++)if(x<=r[i])return[i-1,(x-r[i-1])/(r[i]-r[i-1])];return[r.length-2,1]}),v=(r,c)=>rd(cal,m,two?r*m.cols+c:r)
  if(!two){const[i,f]=p[0];return v(i)*(1-f)+(f?v(i+1)*f:0)}const[[r,a],[c,b]]=p;let s=0;for(const[i,x]of[[r,1-a],[r+1,a]])for(const[j,y]of[[c,1-b],[c+1,b]])if(x*y>0)s+=x*y*v(i,j);return s}
// degrees to the number of the ECU: Bosch counts 0.75° from −48; Siemens reads its sensor through 1 kOhm and puts the code itself on the axis, colder is a bigger number
const NTC40=[[-30,26114],[-20,15462],[-10,9397],[0,5896],[10,3792],[20,2500],[30,1707],[40,1175],[50,834],[60,596],[70,436],[80,323],[90,243],[100,187],[110,144],[120,113],[130,89]]
const ntcOf=t=>{let i=1;while(i<NTC40.length-1&&t>NTC40[i][0])i++;const[a,ra]=NTC40[i-1],[b,rb]=NTC40[i],r=Math.exp(Math.log(ra)+(Math.log(rb)-Math.log(ra))*(t-a)/(b-a));return 256*r/(1000+r)}
const degOf=x=>{if(!sie())return x*.75-48;const r=1000*x/(256-Math.min(255.5,x));let i=1;while(i<NTC40.length-1&&r<NTC40[i][1])i++;const[a,ra]=NTC40[i-1],[b,rb]=NTC40[i];return a+(b-a)*Math.log(r/ra)/Math.log(rb/ra)}
const cold=t=>sie()?ntcOf(t):(t+48)/.75

// ---- start
/** Every time the starter turned the engine. Rows as in the journal. */
function starts(d){
  const o=[];let i=0;if(d.length&&d[0][1]>=400)while(i<d.length&&d[i][1]>30)i++ // the recording began with a running engine
  for(;i<d.length;i++){if(!(d[i][1]>30))continue
    let f=i;while(f<d.length&&d[f][1]<450&&d[f][1]>30)f++
    const a=d[i],crank=(f<d.length?d[f][0]:d.at(-1)[0])-a[0],turn=d.slice(i,f),volt=turn.map(r=>r[8]).filter(is),base={t:a[0],ect:a[6],crank,volt:volt.length>2?Math.min(...volt):null}
    if(f>=d.length||d[f][1]<=30){if(crank>.4)o.push({...base,failed:true});i=f;continue}
    const t0=d[f][0];let e=f;while(e<d.length&&d[e][1]>=300)e++
    const run=d.slice(f,e).filter(r=>r[0]<=t0+40),stall=e<d.length&&d[e][0]<t0+30?d[e][0]-t0:null,foot=run.find(r=>!shut(r)),free=foot?run.filter(r=>r[0]<foot[0]):run,pick=(a,b)=>free.filter(r=>r[0]>=t0+a&&r[0]<=t0+b)
    const top=pick(0,5).reduce((m,r)=>!m||r[1]>m[1]?r:m,null),low=top&&free.filter(r=>r[0]>top[0]&&r[0]<=t0+15).reduce((m,r)=>!m||r[1]<m[1]?r:m,null),calm=pick(12,40).map(r=>r[1]),afr=[3,8,15,30].map(s=>{const v=run.filter(r=>Math.abs(r[0]-t0-s)<=1).map(air).filter(is);return v.length?mean(v):null})
    o.push({...base,t0,flare:top?.[1]??null,dip:low?.[1]??null,dipAt:low?low[0]-t0:null,idle:calm.length>3?mean(calm):null,stall,foot:foot?foot[0]-t0:null,afr});while(i<d.length&&d[i][1]>30)i++}
  return o}

// ---- warm-up
const WANT=[[-20,11.5],[0,12.3],[20,13],[40,13.8],[60,14.4],[75,14.7]] // what a cold engine usually likes; the user changes it
const want=t=>{const w=wants();if(t<=w[0][0])return w[0][1];for(let i=1;i<w.length;i++)if(t<=w[i][0])return w[i-1][1]+(w[i][1]-w[i-1][1])*(t-w[i-1][0])/(w[i][0]-w[i-1][0]);return w.at(-1)[1]}
const wants=()=>{try{const w=JSON.parse(store.get('warmWant','null'));if(Array.isArray(w)&&w.length===WANT.length)return WANT.map(([t],i)=>[t,Math.max(10,Math.min(16,+w[i]||WANT[i][1]))])}catch{}return WANT}
function steady(d,span=1.2){let a=0;return d.map((r,i)=>{while(d[a][0]<r[0]-span)a++;const q=d.slice(Math.min(a,Math.max(0,i-1)),i+1);if(r[0]-q[0][0]>span*1.6||i<1)return false;const s=k=>{let lo=1/0,hi=-1/0,gone=0;for(const x of q){if(!is(x[k])){gone++;continue}lo=Math.min(lo,x[k]);hi=Math.max(hi,x[k])}return gone===q.length?0:gone?1/0:hi-lo/* a channel the recording never had says nothing, a hole in one means unknown */};return s(1)<Math.max(100,r[1]*.07)&&s(2)<(mass()?Math.max(8,r[2]*.05):old17()?Math.max(4,r[2]*.05):.3)&&s(5)<2.5&&!q.some(off)})} // MS40 gives its load in mg of air a stroke, not in ms
/** The usual warm-up: how much of the table acts at this point. Table 17 when driving, 20 or 21 at idle. */
const share=r=>{if(sie())return look(17,r[1]/32,r[2]/(state.file.block.id==='ms40_1'?2.71285:5.4257))/128 // MS40: one multiplier by speed and load, at idle too
  const x=cold(r[6]);if(shut(r)){if(!byId(20))return 1;/* the V8 has no share at idle */const diff=(r[1]-look(91,x)*10)/10;return(diff<0?look(20,-diff):look(21,diff))/256}return look(17,r[1]/40,r[2]/.05)/256}
/** After some starts the ECU heats the catalyst for a minute or two: tables 16 and 18 instead of the usual warm-up, a leaner mixture. The injection gives it away. */
const heats=r=>{if(!known()||!byId(16)||!is(r[13])||!r[13])return false;const add=look(shut(r)?19:15,cold(r[6]))/128*share(r),got=r[13]/(2*r[2]*look(shut(r)?25:27,r[1]/40,r[2]/.05)/128)/(is(r[15])?1+r[15]/100:1);return add>.02&&got<1+.35*add}
/** Cold engine by ten degrees. need: how many times the fuel it got. */
function warm(d){
  const st=starts(d).filter(s=>!s.failed).map(s=>s.t0),ok=steady(d),bins=new Map,rows=[]
  d.forEach((r,i)=>{if(!ok[i]||!(r[1]>400)||!is(r[6])||r[6]>=84||floor(r)||st.some(t=>r[0]>=t&&r[0]<t+60))return;const loop=is(r[15]),a=air(r);if(!loop&&a===null)return
    const goal=loop?14.7:want(r[6]),need=(a===null?1:a/goal)*(loop?1+r[15]/100:1),w=Math.min(1,r[0]-d[i-1][0]),cat=heats(r),k=(cat?2:shut(r)?0:1)+'|'+Math.floor(r[6]/10)*10;rows.push({r,need,w,cat});let b=bins.get(k);if(!b)bins.set(k,b={idle:shut(r),cat,t:Math.floor(r[6]/10)*10,w:0,a:0,g:0,n:0,aw:0,loop:0});b.w+=w;b.n+=w*need;if(a!==null){b.a+=w*a;b.aw+=w}b.g+=w*goal;if(loop)b.loop+=w})
  return{rows,late:st.length>0,bins:[...bins.values()].filter(b=>b.w>=2).map(b=>({...b,afr:b.aw?b.a/b.aw:null,goal:b.g/b.w,need:b.n/b.w,loop:b.loop>b.w/2})).sort((a,b)=>a.cat-b.cat||a.idle-b.idle||a.t-b.t)}}
/** New points of table 15 (driving) and 19 (idle). The fuel of a cold engine is 1 + table x share; the share comes from table 17, at idle from 20 or 21. */
// MS40 measured on its bench: the same form, 1 + table x multiplier, one table (0.39 % a step) for idle and driving, the multiplier by speed and load (1/128)
function warmPlan(q){
  const out=[],u=sie()?.00390625:1/128;for(const[id,idle]of sie()?[[15,null]]:[[15,false],[19,true]]){const m=byId(id),ax0=m.axes[0].raw,n=ax0.map(()=>0),s=n.slice()
    for(const{r,need,w,cat}of q.rows){if(cat||idle!==null&&shut(r)!==idle||r[6]>=76)continue;const x=cold(r[6]),part=share(r);if(part<.12)continue;const e=((1+look(id,x)*u*part)*need-1)/part/u;for(let i=1;i<ax0.length;i++)if(x<=ax0[i]||i===ax0.length-1){const f=Math.max(0,Math.min(1,(x-ax0[i-1])/(ax0[i]-ax0[i-1])));for(const[j,g]of[[i-1,1-f],[i,f]])if(g>.15&&(sie()?degOf(ax0[j])<76:ax0[j]<165)){n[j]+=w*g;s[j]+=w*g*e}break}}
    const next=n.map((k,i)=>k>=5?Math.max(0,Math.min(255,Math.round(s[i]/k))):null).map((v,i)=>v===null?null:Math.max(Math.round(rd(cal,m,i)*.5),Math.min(Math.max(8,Math.round(rd(cal,m,i)*2)),v)));if(next.some((v,i)=>v!==null&&Math.abs(v-rd(cal,m,i))>=2))out.push({m,next})}
  return out}

// ---- the pedal
/** Every quick press: how lean and how rich the mixture went before it settled. */
function tips(d){
  const o=[];let a=0,rest=-9
  for(let i=1;i<d.length;i++){const r=d[i];while(d[a][0]<r[0]-.4)a++;const b=d[a];if(r[0]<rest||!(r[5]-b[5]>=8)||r[1]<500)continue
    let s=a;while(s<i&&d[s+1][5]<b[5]+1.5)s++;const t=d[s][0],calm=d.filter(x=>x[0]>t-1&&x[0]<=t);if(calm.length<3||t-calm[0][0]<.5||Math.max(...calm.map(x=>x[5]))-Math.min(...calm.map(x=>x[5]))>3||calm.some(off)){continue}
    const lag=.07+480/Math.max(600,d[s][1]),win=(x,y)=>d.filter(r=>r[0]>=t+x&&r[0]<=t+y),before=win(-1,.02).map(air).filter(is),stop=win(0,3).find(r=>off(r)||r[1]>6000),last=Math.min(lag+1.2,stop?stop[0]-t-.3:9),seen=win(.03,last),v=seen.map(air),end=win(last,Math.min(last+1.2,stop?stop[0]-t-.3:9)),still=end.length&&!end.some(off)&&Math.max(...end.map(x=>x[5]))-Math.min(...end.map(x=>x[5]))<12,after=still?end.map(air).filter(is):[];rest=t+3
    if(!before.length||v.filter(is).length<3)continue;const w=mean(before),z=after.length>2?mean(after):w,hi=Math.max(w,z),lo=Math.min(w,z),top=Math.max(...v.map(x=>x??0)),bot=Math.min(...v.map(x=>x??99))
    let long=0;for(let k=1;k<seen.length;k++)if((v[k]??25)>hi+.5)long+=seen[k][0]-seen[k-1][0]
    const peak=win(0,.6).reduce((m,x)=>Math.max(m,x[5]),0),sag=d[s][1]-win(0,1).reduce((m,x)=>Math.min(m,x[1]),1e9);o.push({t,last,from:d[s][5],to:peak,rpm:d[s][1],ect:d[s][6],load:d[s][2],lean:seen.filter((x,k)=>v[k]===null&&x[3]>=20).length>2?9:Math.max(0,top-hi),rich:Math.max(0,lo-bot),long,sag:Math.max(0,sag)})}
  return o}

// ---- idle
/** Stretches of closed throttle: how even the speed is, and whether it swings with a beat of its own. */
function idles(d){
  const seg=[];let a=-1;for(let i=0;i<=d.length;i++){const r=d[i],in1=r&&shut(r)&&r[1]>350&&r[1]<1500&&!off(r)&&(!i||r[0]-d[i-1][0]<2);if(in1&&a<0)a=i;else if(!in1&&a>=0){const q=d.slice(a,i).filter(x=>x[0]>=d[a][0]+4);if(q.length>5&&q.at(-1)[0]-q[0][0]>=8)seg.push(q);a=-1}}
  return seg.map(q=>{
    const T=q.at(-1)[0]-q[0][0],step=Math.max(.08,1/rate(q)),n=Math.floor(T/step),x=[];let k=0;for(let i=0;i<=n;i++){const t=q[0][0]+i*step;while(k<q.length-1&&q[k+1][0]<=t)k++;x.push(q[k][1])}
    const w=Math.max(3,Math.round(8/step)),flat=x.map((v,i)=>v-mean(x.slice(Math.max(0,i-w),i+w+1))),dev=sd(flat),v0=dev*dev;const own=[];for(let L=1;L<=Math.min(n>>1,Math.round(12/step));L++){let c=0;for(let i=L;i<flat.length;i++)c+=flat[i]*flat[i-L];own.push(c/(flat.length-L)/(v0||1))}const under=own.findIndex(c=>c<0),best=under<0?0:Math.max(0,...own.slice(under));let period=null;for(let i=Math.max(1,under);under>=0&&i<own.length-1;i++)if(own[i]>=best*.8&&own[i]>=own[i-1]&&own[i]>=own[i+1]){period=(i+1)*step;break} // the first of the equal beats, once the curve has been below zero
    const col=k=>{const a=q.map(r=>r[k]).filter(is);return a.length>5?a:null},af=q.map(air).filter(is),ect=mean(q.map(r=>r[6]).filter(is))
    return{t:q[0][0],T,q,rpm:mean(x),dev,low:part(x,.02),high:part(x,.98),period:best>.35&&dev>6?period:null,beat:best,ect,aim:known()&&byId(91)?look(91,cold(ect))*10:null,load:col(2)&&mean(col(2)),spark:col(4)&&mean(col(4)),sparkDev:col(4)&&sd(col(4)),afr:af.length>5?mean(af):null,afrDev:af.length>5?sd(af):null,trim:col(15)&&mean(col(15)),volt:col(8)&&mean(col(8))}}).sort((a,b)=>b.dev-a.dev)}

// ---- how long the injectors open
/** Compares the same load at different voltages: whatever else is wrong with the fuel stays the same there. ms more for every volt less. */
function opening(d){
  const v=d.map(r=>r[8]).filter(is),o={volts:v.length?[part(v,.02),part(v,.98)]:null};if(!o.volts)return{...o,why:'volt'}
  // By the correction of the ECU; when it does not listen to its sensor, by the wideband one.
  // 413, the M3 and the V8: when the loop is closed (a correction other than exactly none), the correction stands apart from the injection word, the output chip multiplies them, so it is taken as a measured error of the mixture
  const flow=d.filter(r=>is(r[10])&&r[10]>0).length>=d.length*.6,viaCorr=frame()&&d.filter(r=>is(r[18])).length>=d.length*.6&&d.some(r=>Math.abs(r[18])>.05),loop=!viaCorr&&d.filter(r=>is(r[15])).length>=d.length*.1;if(!loop&&!viaCorr&&d.filter(r=>air(r)!==null).length<d.length*.3)return{...o,why:'loop'}
  // With a wideband sensor in the recording too, what is left of the error after the correction is added: the M3's loop swings by 10 % and lags, the sensor sees the rest
  const both=viaCorr&&d.filter(r=>air(r)!==null).length>=d.length*.9,mix=r=>loop?r[15]:both&&air(r)!==null?((1+r[18]/100)*air(r)/14.7-1)*100:viaCorr?r[18]:(air(r)/14.7-1)*100
  const w=[];let a=0;while(a<d.length){let b=a;while(b<d.length&&d[b][0]<d[a][0]+4)b++;const q=d.slice(a,b),s=k=>{const x=q.map(r=>r[k]);return Math.max(...x)-Math.min(...x)};a=b
    if(q.length<4||q.at(-1)[0]-q[0][0]<2.5||flow&&q.some(r=>!(r[10]>0))||q.some(r=>(loop?!is(r[15]):viaCorr?!is(r[18]):air(r)===null)||!is(r[8])||off(r)||floor(r)||!(r[6]>=70)||!(r[1]>400))||s(1)>Math.max(140,mean(q.map(r=>r[1]))*.07)||s(2)>(sie()?Math.max(8,mean(q.map(r=>r[2]))*.05):.36)||s(8)>.35||new Set(q.map(shut)).size>1)continue
    const h=q.length>>1,tr=q.map(mix);if(Math.abs(mean(tr.slice(0,h))-mean(tr.slice(h)))>1.6)continue
    const rpm=mean(q.map(r=>r[1])),load=mean(q.map(r=>r[2])),B=mass()?load:load*look(shut(q[0])?25:27,rpm/40,load/.05)/128,own=q.map(r=>mass()&&is(r[19])?r[19]:r[13]).filter(is);w.push({t:q[0][0],v:mean(q.map(r=>r[8])),inj:own.length===q.length?loop?mean(own):mean(own)*(1+mean(tr)/100):2.09*B*(1+mean(tr)/100),B:flow?mean(q.map(r=>r[10]/r[1])):B,k:[+shut(q[0]),Math.round(rpm/500),Math.round(load/(sie()?30:.6))].join()})}
  const g=new Map;for(const x of w)g.set(x.k,[...g.get(x.k)||[],x]);const use=[...g.values()].filter(l=>l.length>=3&&Math.max(...l.map(x=>x.v))-Math.min(...l.map(x=>x.v))>=.5);o.count=use.flat().length;o.span=use.length?Math.max(...use.map(l=>Math.max(...l.map(x=>x.v))-Math.min(...l.map(x=>x.v)))):0
  if(o.volts[1]-o.volts[0]<.8||o.span<.8)return{...o,why:'range'};if(o.count<8)return{...o,why:'few'}
  // Unknown: the volts and a slow drift with time (a warming engine), after each group is brought to its own middle and, in proportion, to its own air. The load the ECU reports is rounded to 0.05 ms,
  // 2 % at small loads, so the air flow is taken when the recording has it: ten recordings with a known answer come out within 0.005 ms. Without it the load is a third unknown,
  // and with the ECU not listening to its sensor even that fails, because the load goes hand in hand with the volts: 0.02.
  const free=loop&&!flow,cols=free?['v','t','B']:['v','t'],rows=[];for(const l of use){const m=k=>mean(l.map(x=>x[k])),c=cols.map(m),y=m('inj'),b=m('B');for(const x of l)rows.push({x:cols.map((k,i)=>x[k]-c[i]),y:x.inj-y-(free?0:y/b*(x.B-b)),v:x.v})}
  const size=cols.map((_,i)=>Math.sqrt(mean(rows.map(r=>r.x[i]**2)))),on=cols.map((_,i)=>i).filter(i=>size[i]>[.05,20,.02][i]),fit=()=>solve(rows.map(r=>on.map(i=>r.x[i]/size[i])),rows.map(r=>r.y));let f=fit();if(!f)return{...o,why:'few'}
  const usual=1.48*med(f.rest.map(Math.abs)),odd=f.rest.map(e=>Math.abs(e)>3*Math.max(usual,.004));if(odd.some(x=>x)&&odd.filter(x=>x).length<rows.length*.25){for(let i=rows.length-1;i>=0;i--)if(odd[i])rows.splice(i,1);f=fit()} // a stretch or two that stand apart from all the others
  const at=on.indexOf(0),left=f.rest.reduce((t,e)=>t+e*e,0)/Math.max(1,rows.length-use.length-on.length),stays=w.reduce((n,x,i)=>n+(!i||w[i-1].k!==x.k||Math.abs(w[i-1].v-x.v)>.2),0),err=Math.sqrt(left*f.inv[at]*Math.max(1,rows.length/Math.max(1,stays)))/size[0] // stretches in a row are one measurement
  const slope=-f.c[at]/size[0];return{...o,slope,err:Math.hypot(err,!flow&&!loop?.02:rate(d)<4?.008:.003),dots:rows.map((r,i)=>[r.v,f.rest[i]]),usual:Math.min(13.9,Math.max(13,o.volts[1]))}}
/** Least squares: the coefficients, what is left over, and the diagonal of the inverse for their errors. */
function solve(X,y){const n=X[0].length,A=Array.from({length:n},(_,i)=>[...Array.from({length:n},(_,j)=>X.reduce((s,r)=>s+r[i]*r[j],0)),...Array.from({length:n},(_,j)=>+(i===j)),X.reduce((s,r,k)=>s+r[i]*y[k],0)])
  for(let i=0;i<n;i++){let b=i;for(let k=i+1;k<n;k++)if(Math.abs(A[k][i])>Math.abs(A[b][i]))b=k;if(Math.abs(A[b][i])<1e-6)return null;[A[i],A[b]]=[A[b],A[i]];const d=A[i][i];A[i]=A[i].map(v=>v/d);for(let k=0;k<n;k++)if(k!==i){const g=A[k][i];A[k]=A[k].map((v,j)=>v-g*A[i][j])}}
  const c=A.map(r=>r[2*n]);return{c,inv:A.map((r,i)=>r[n+i]),rest:X.map((r,k)=>y[k]-r.reduce((s,v,i)=>s+v*c[i],0))}}
/** Table 9 with the found slope: at the usual voltage it stays as it is, beyond the qualified extent it goes on level. */
/** The table of the opening time: number 9 in the M3.1, found by its title in the other programs (40 in the 413 and the M3, 22 in the V8, «Задержка форсунки от напряжения» in MS40). */
const openMap=()=>byId(9)
// Bosch: an axis of 0.0681 V and cells of 0.01 ms; Siemens: 0.1 V and 0.032 ms, eight cells
function openPlan(o){
  const m=openMap(),[volt,ms]=ms41()?[.10196,.0426667]:sie()?[.1,.032]:[.0681,.01],axis=m.axes[0].raw.map(x=>x*volt)
  // The ECU interpolates between adjacent breakpoints. Keep the requested line over every segment that overlaps the measured voltage range; clipping a bounding node to the measured edge would flatten part of that line inside the range.
  // Retain the existing flat extrapolation beyond the bounding nodes and the 0.3 V margin elsewhere.
  let lo=o.volts[0]-.3,hi=o.volts[1]+.3
  // Only the qualified V8 family uses this correction. Other families have
  // their own observed estimator behavior and retain the calibrated rule.
  if(state.file?.block.family==='404'){
    const left=axis.filter(v=>v<=o.volts[0]),right=axis.filter(v=>v>=o.volts[1])
    if(left.length)lo=Math.min(lo,Math.max(...left))
    if(right.length)hi=Math.max(hi,Math.min(...right))
  }
  const next=axis.map((v,i)=>{const at=Math.max(lo,Math.min(hi,v));return Math.max(0,Math.min(255,Math.round(rd(cal,m,i)+o.slope*(o.usual-at)/ms)))})
  return next.some((v,i)=>v!==rd(cal,m,i))?[{m,next}]:[]
}

window.analyse={share,heats,starts,warm,warmPlan,tips,idles,opening,openPlan,look,rate,openMap,airPlan,curve:()=>{const m=byId(100);return m&&{title:m.title,direct:frame()||ms41()||mafDirect(),kg:i=>rd(cal,m,i)/(ms41()?64:4)}}} // curve: the air meter's table, for tests without a window

// ---- the page
const KINDS=[['start','Пуск'],['warm','Прогрев'],['tip','Нажатие газа'],['idle','Холостой ход'],['open','Форсунки'],['meter','ДМРВ']];let kind=store.get('anKind','start'),key='',late=0;if(!KINDS.some(k=>k[0]===kind))kind='start'
$('anKinds').append(...KINDS.map(([id,t])=>el('button',{textContent:t,onclick:()=>{kind=id;store.set('anKind',id);key='';tick()}})));[...$('anKinds').children].forEach((b,i)=>b.dataset.an=KINDS[i][0])
const p=(t,c='')=>el('p',{textContent:t,className:c}),head=(t,c='')=>el('h2',{textContent:t,className:c}),grid=(h,rows)=>el('div',{className:'anTable'},el('table',{},el('thead',{},el('tr',{},...h.map(t=>el('th',{textContent:t})))),el('tbody',{},...rows.map(r=>el('tr',{},...r.map(c=>c instanceof Node?el('td',{},c):el('td',{textContent:c})))))))
/** Maps to look at, each with a reason. */
const fix=l=>{const have=new Set,q=l.filter(([id])=>{const m=byId(id);return m&&!have.has(m)&&have.add(m)});return q.length?[el('h3',{textContent:'Где это правят'}),el('ul',{className:'anFix'},...q.map(([id,why])=>el('li',{},el('button',{className:'link',textContent:byId(id).title,onclick:()=>{if(!seen('editor'))dock.reveal('editor');pick(byId(id))}}),el('span',{className:'muted',textContent:why}))))]:[]}
const facts=l=>el('dl',{className:'anFacts'},...l.filter(x=>x&&x[1]!==null&&x[1]!==undefined).map(([a,b])=>el('div',{},el('dt',{textContent:a}),el('dd',{textContent:b}))))
/** The bench knows little about fuel on cold walls: the numbers of such a recording are for comparing two variants, not for the car. */
const toy=(q,t)=>q.car?[]:[p('Это запись со стенда. '+t,'muted')]
const RULE='Границы «хорошо» и «плохо» здесь мои, это ориентир, а не норма BMW.'
/** A small chart: lines or dots over one pair of axes. */
function plot(sets,{x='',y='',h=230,zero=false,marks=[]}={}){const cv=el('canvas',{className:'anPlot'});cv.setAttribute('role','img');cv.setAttribute('aria-label',y+', '+x)
  const go=()=>{const w=cv.parentElement?.clientWidth;if(!w)return;const g=fit(cv,w,h),css=getComputedStyle(document.documentElement),C=n=>css.getPropertyValue(n),all=sets.flatMap(s=>s.pts).filter(q=>is(q[0])&&is(q[1]));if(!all.length)return;let x0=Math.min(...all.map(q=>q[0])),x1=Math.max(...all.map(q=>q[0])),y0=Math.min(...all.map(q=>q[1])),y1=Math.max(...all.map(q=>q[1]));if(zero)y0=Math.min(0,y0);if(y1-y0<1e-6)y1=y0+1;const pad=(y1-y0)*.07;if(!zero)y0-=pad;y1+=pad
    const L=54,B=34,T=24,X=v=>L+(v-x0)/(x1-x0||1)*(w-L-22),Y=v=>h-B-(v-y0)/(y1-y0)*(h-B-T),nice=(a,b,n)=>{const s=(b-a)/n,k=10**Math.floor(Math.log10(s)),m=[1,2,5,10].find(m=>m*k>=s)*k,o=[];for(let v=Math.ceil(a/m)*m;v<=b+1e-9;v+=m)o.push(+v.toFixed(6));return o},num=v=>String(v).replace('.',',').replace('-','−')
    g.font='12.5px '+face();g.strokeStyle=C('--line');g.fillStyle=C('--soft');g.lineWidth=1;g.textAlign='right';for(const v of nice(y0,y1,5)){g.beginPath();g.moveTo(L,Y(v));g.lineTo(w-12,Y(v));g.stroke();g.fillText(num(v),L-7,Y(v)+4)}g.textAlign='center';for(const v of nice(x0,x1,8))g.fillText(num(v),X(v),h-B+16);g.textAlign='left';g.fillText(y,4,13);g.textAlign='right';g.fillText(x,w-12,h-4)
    for(const[v,t]of marks){if(v<x0||v>x1)continue;g.strokeStyle=C('--soft');g.setLineDash([4,4]);g.beginPath();g.moveTo(X(v),T);g.lineTo(X(v),h-B);g.stroke();g.setLineDash([]);g.textAlign='left';g.fillText(t,X(v)+4,T+10)}
    let lx=w-12;for(const s of sets){const c=s.color.startsWith('--')?C(s.color):s.color;g.strokeStyle=g.fillStyle=c;g.lineWidth=2;if(s.dots)for(const q of s.pts){g.beginPath();g.arc(X(q[0]),Y(q[1]),3,0,7);g.fill()}else{g.setLineDash(s.dash||[]);g.beginPath();let pen=false;for(const q of s.pts){if(!is(q[1])){pen=false;continue}g[pen?'lineTo':'moveTo'](X(q[0]),Y(q[1]));pen=true}g.stroke();g.setLineDash([])}}
    for(const s of[...sets].reverse())if(s.name){g.fillStyle=s.color.startsWith('--')?C(s.color):s.color;g.textAlign='right';g.fillText(s.name,lx,13);lx-=g.measureText(s.name).width+16}}
  requestAnimationFrame(go);cv.redraw=go;return cv}
const moment=(t,text)=>el('button',{className:'link',textContent:text,title:'Показать в журнале',onclick:()=>{if(!seen('log'))dock.reveal('log');journal.show?.(Math.max(0,t-2),t+15)}})
const put=async(plan,say)=>{takeCal(await api('patch',plan.map(({m,next})=>{const o=m.addr-calStart,old=cal.slice(o,o+cells(m)),b=old.slice();next.forEach((v,i)=>{if(v!==null)b[i]=v});return{addr:m.addr,expected:hex(old),next:hex(b)}})));key='';toast(say)}
const planTable=({m,next})=>grid([m.title,...m.axes[0].raw.map(ax(m.axes[0]).f)],[['сейчас',...next.map((_,i)=>show(m,rd(cal,m,i),i))],['станет',...next.map((v,i)=>v===null?'—':show(m,v,i))]])

const PAGE={
  start(q){const l=starts(q.d);if(!l.length)return[head('В записи нет пуска'),p('Начните запись при включённом зажигании, до стартера, и держите её ещё полминуты после запуска, не трогая газ. На стенде: «Начать запись», «Выключить», «Завести».')]
    const r=rate(q.d),out=[];l.forEach((s,i)=>{const cool=s.ect<40,say=[];let bad=false;const no=t=>{say.push(t);bad=true}
      if(s.failed)no(`Стартер крутил ${n1(s.crank)} с, мотор не запустился.`);else{
        if(s.crank>(s.ect<0?2.5:1.5))no(`Заводится долго: ${n1(s.crank)} с.`);if(s.stall!==null)no(`Заглох через ${n1(s.stall)} с после пуска.`)
        const aim=s.idle??(known()&&byId(91)?look(91,cold(s.ect))*10:null);if(s.stall===null&&aim&&s.dip!==null&&aim-s.dip>200)no(`После подхвата обороты провалились до ${s.dip.toFixed(0)}.`);if(s.flare&&aim&&s.flare-aim>900)no(`Слишком высоко подхватывает: ${s.flare.toFixed(0)} об/мин.`)
        const a=[s.afr[0],s.afr[1]].filter(is);if(a.length){const m=mean(a);if(m>15.3)no(`Первые секунды смесь бедная: ${n1(m)}.`);else if(m<(cool?10.5:12))no(`Первые секунды смесь слишком богатая: ${n1(m)}.`)}}
      if(s.volt!==null&&s.volt<9.5)no(`При пуске напряжение падает до ${n1(s.volt)} В: проверьте аккумулятор и массу.`)
      out.push(head((l.length>1?`Пуск ${i+1}: `:'')+(bad?say[0]:'Пуск ровный.'),bad?'warnText':'good'),...say.slice(1).map(t=>p(t)),facts([['Двигатель',is(s.ect)?s.ect.toFixed(0)+' °C':null],['Стартер крутил',n1(s.crank)+' с'],['Подхватил до',s.flare&&s.flare.toFixed(0)+' об/мин'],['Самый низ потом',s.dip&&s.dip.toFixed(0)+' об/мин'],['Успокоился на',s.idle&&s.idle.toFixed(0)+' об/мин'],['Напряжение при пуске',s.volt&&n1(s.volt)+' В'],...['3 с','8 с','15 с','30 с'].map((t,k)=>['Смесь через '+t,s.afr?.[k]&&n1(s.afr[k])])]),
        ...s.foot!==null&&s.foot!==undefined&&s.foot<12?[p(`На ${n1(s.foot)}-й секунде нажали газ, дальше пуск не оценивается.`,'muted')]:[])
      if(!s.failed)out.push(plot([{pts:q.d.filter(x=>x[0]>=s.t-1&&x[0]<=s.t0+20).map(x=>[x[0]-s.t0,x[1]]),color:'--acc',name:'обороты'}],{x:'секунд от запуска',y:'об/мин',zero:true}))
      if(bad)out.push(...fix([...s.failed||s.crank>1.5?[[s.ect>75?31:28,'доза, пока крутит стартер. Свечи мокрые: убавьте, сухие: прибавьте. По записи этого не видно'],[29,'как быстро доза уменьшается']]:[],...s.stall!==null&&!s.failed||say.some(t=>/провал|бедная|богатая/.test(t))?[[22,'топливо в первую минуту'],[s.ect<20?491:490,'топливо в первые вспышки']]:[],...say.some(t=>/высоко/.test(t))?[[91,'обороты, которые держит ЭБУ']]:[]]));out.push(el('div',{},moment(s.t,'Показать в журнале')))})
    if(r<4)out.push(p(`В записи ${n1(r)} точки в секунду, время пуска примерное.`,'muted'));out.push(...toy(q,'Испарение холодного топлива в модели примерное, поэтому смесь при пуске здесь только для сравнения двух вариантов карт.'));out.push(p(RULE,'muted'));return out},
  warm(q){const w=warm(q.d);if(!w.bins.length)return[head('Холодного мотора в записи нет'),p('Нужна запись прогрева: мотор холоднее 80 °C, ровная езда или холостой ход, и широкополосный зонд. По штатной лямбде видно только то время, когда ЭБУ её уже слушает.'),...goals()]
    const err=b=>(b.need-1)*100,big=w.bins.filter(b=>Math.abs(err(b))>4),plan=known()&&byId(15)&&(sie()?byId(17):byId(19))?warmPlan(w):[]
    return[head(!big.length?'Прогрев близок к цели':big.every(b=>err(b)>0)?'На холодном не хватает топлива':big.every(b=>err(b)<0)?'На холодном лишнее топливо':'Местами бедно, местами богато',big.length?'warnText':'good'),
      grid(['Двигатель, °C','Режим','Смесь','Цель','Топлива','Замеров'],w.bins.map(b=>[`${b.t}…${b.t+10}`.replace(/-/g,'−'),b.cat?'катализатор':b.idle?'холостой':'езда',b.afr===null?'по лямбде':n1(b.afr),b.loop?'14,7, ЭБУ сам':n1(b.goal),(Math.abs(err(b))<1?'верно':n1(err(b),0,true)+' %'),b.w.toFixed(0)+' с'])),
      ...w.bins.some(b=>b.cat)?[p(`${w.bins.filter(b=>b.cat).reduce((s,b)=>s+b.w,0).toFixed(0)} с после пуска ЭБУ грел катализатор: смесь тогда считается по своим картам, а обычный прогрев не действует. Для карт прогрева эти секунды не годятся.`)]:[],
      p((w.late?'Первая минута после пуска не считается: там своя добавка. ':'')+'«+» значит: добавить топлива.','muted'),
      ...sie()&&plan.length?[p('У MS40 одна карта прогрева на холостой ход и езду, её доля зависит от «Прогрев: множитель по оборотам и нагрузке». Первая минута после пуска идёт по своим картам.','muted')]:[],...plan.length&&byId(15).title.endsWith('набор 1')?[p('Правятся карты для механики. У АКПП с включённым D своя пара карт, набор 2.','muted')]:[],...plan.length?[el('h3',{textContent:'Предлагаю для карт прогрева'}),...plan.map(planTable),el('div',{className:'tools'},el('button',{className:'primary',id:'anWarm',textContent:'Записать в карты',onclick:act(()=>put(plan,'Карты прогрева изменены. Проверьте следующим холодным пуском. Отмена: Ctrl+Z.'))})),p('Программа учла долю прогрева по оборотам и нагрузке. За раз точка меняется не больше чем вдвое.','muted')]:[],...toy(q,'Сколько топлива холодный мотор теряет на стенках, модель знает примерно. Карты прогрева для машины настраивайте по записи с машины.'),...goals(),...fix([[15,'езда'],[19,'холостой ход'],[17,'какая часть добавки действует'],...w.bins.some(b=>b.cat)?[[16,'пока греется катализатор'],[6,'сколько секунд он греется']]:[],[22,'первая минута']]),p('Цель по смеси выше тоже моя, это ориентир. Впишите свою.','muted')]},
  tip(q){const r=rate(q.d),l=tips(q.d);if(r<4)return[head('Запись слишком редкая'),p(`В ней ${n1(r)} точки в секунду, а провал при нажатии газа длится доли секунды. Подойдёт запись со стенда или через Full Online: там от 9 точек в секунду.`)]
    if(!q.d.some(x=>air(x)!==null))return[head('В записи нет смеси'),p('Провал при нажатии газа видно только широкополосным зондом: штатная лямбда показывает «богаче» или «беднее», но не на сколько.')]
    if(!l.length)return[head('Резких нажатий газа в записи нет'),p('Прогретый мотор, ровная езда секунду, резко нажать газ и подержать три секунды. Повторите 5–6 раз с разных оборотов.')]
    const groups=[['Прогретый',l.filter(e=>e.ect>=70)],['Холодный',l.filter(e=>e.ect<70)]].filter(g=>g[1].length),out=[]
    for(const[name,g]of groups){const lean=med(g.map(e=>e.lean)),rich=med(g.map(e=>e.rich)),long=med(g.map(e=>e.long)),k=q.car?1:2.2,bad=lean>k||lean>.6*k&&long>.35*k*k,fat=!bad&&rich>1.6*k,hot=name==='Прогретый'
      out.push(head(`${name} мотор: ${bad?`бедный провал, в среднем на ${n1(lean)} AFR`:fat?`лишнее топливо при нажатии, на ${n1(rich)} AFR`:q.car?'на нажатие отвечает ровно':`провал ${n1(lean)} AFR, для стенда это обычно`}`,bad||fat?'warnText':'good'),...bad||fat?fix([[34,(bad?'прибавить':'убавить')+': внеочередной впрыск сразу после нажатия'],[36,(bad?'прибавить':'убавить')+': добавка, пока растёт нагрузка'],[hot?489:37,hot?'добавка от скорости изменения воздуха':'насколько холодному нужно больше'],[38,'как быстро добавка кончается']]):[])}
    out.push(grid(['Когда','Газ, %','Обороты','°C','Беднее на','Богаче на','Бедно, с'],l.slice(0,40).map(e=>[moment(e.t,n1(e.t,0)+' с'),`${e.from.toFixed(0)} → ${e.to.toFixed(0)}`,e.rpm.toFixed(0),is(e.ect)?e.ect.toFixed(0):'—',e.lean>=9?'не горит':n1(e.lean),n1(e.rich),n1(e.long,2)])),
      plot(l.slice(0,12).map((e,i)=>({pts:q.d.filter(x=>x[0]>=e.t-1&&x[0]<=e.t+e.last).map(x=>[x[0]-e.t,air(x)]),color:i?'--soft':'--acc'})),{x:'секунд от нажатия',y:'смесь, AFR'}),...toy(q,'У модели зонд без задержки, а топливной плёнки на стенках нет, поэтому провал резче, чем на машине. Заводская 7951 даёт здесь около 1,8 AFR.'),p(q.car?'Показания зонда опаздывают на 0,2–0,9 с, это учтено. '+RULE:RULE,'muted'));return out},
  idle(q){const l=idles(q.d);if(!l.length)return[head('Ровного холостого хода в записи нет'),p('Отпустите газ и подождите не меньше 15 секунд.')]
    const out=[],worst=l.filter(s=>s.T>=8).slice(0,4);for(const s of worst.slice(0,1)){const level=s.dev<=14?0:s.dev<=32?1:2
      out.push(head(['Холостой ход ровный','Холостой ход слегка гуляет','Холостой ход плавает'][level]+(level&&s.period?`, качается раз в ${n1(s.period)} с`:''),level===2?'warnText':level?'':'good'))
      const why=[];if(level&&s.period)why.push('Ровный ритм обычно значит, что регулятор раскачивает мотор сам: перебирает воздух и возвращает.');else if(level)why.push('Ритма нет. Так бывает от пропусков, подсоса воздуха и грязного клапана ХХ, картами это не лечат.')
      if(s.aim&&s.rpm-s.aim>90)why.push(`Обороты выше цели на ${(s.rpm-s.aim).toFixed(0)}: похоже на подсос воздуха или приоткрытый дроссель.`);if(s.aim&&s.aim-s.rpm>70)why.push(`Обороты ниже цели на ${(s.aim-s.rpm).toFixed(0)}: ЭБУ не хватает воздуха, проверьте клапан ХХ.`);if(is(s.trim)&&Math.abs(s.trim)>8)why.push(`ЭБУ по лямбде правит топливо на ${n1(s.trim,0,true)} %.`)
      out.push(...why.map(t=>p(t)),facts([['Обороты',s.rpm.toFixed(0)+' об/мин'],['Цель ЭБУ',s.aim&&s.aim.toFixed(0)+' об/мин'],['Разброс','± '+s.dev.toFixed(0)],['От и до',`${s.low.toFixed(0)}–${s.high.toFixed(0)}`],['Двигатель',s.ect.toFixed(0)+' °C'],['Смесь',s.afr&&`${n1(s.afr)} ± ${n1(s.afrDev)}`],['Угол',is(s.spark)?`${n1(s.spark)}° ± ${n1(s.sparkDev)}`:null],['Поправка по лямбде',is(s.trim)?n1(s.trim,1,true)+' %':null],['Напряжение',s.volt&&n1(s.volt)+' В']]),
        plot([{pts:s.q.filter(x=>x[0]<=s.t+40).map(x=>[x[0]-s.t,x[1]]),color:'--acc',name:'обороты'},...s.aim?[{pts:[[0,s.aim],[Math.min(40,s.T),s.aim]],color:'--soft',dash:[5,5],name:'цель'}]:[]],{x:'секунд',y:'об/мин'}),...level&&s.period?fix([[499,'попробуйте меньше'],[497,'попробуйте меньше'],[498,'попробуйте меньше'],[487,'меньше градусов: искра перестанет раскачивать'],[488,'то же вниз']]):s.aim&&Math.abs(s.rpm-s.aim)>70?fix([[91,'какие обороты держать']]):[])}
    if(worst.length>1)out.push(grid(['Когда','°C','Обороты','Разброс','Ритм, с'],worst.map(s=>[moment(s.t,`${n1(s.t,0)} с, ${s.T.toFixed(0)} с подряд`),s.ect.toFixed(0),s.rpm.toFixed(0),'± '+s.dev.toFixed(0),s.period?n1(s.period):'нет'])));out.push(p(RULE,'muted'));return out},
  open(q){if(!(known()||mass())||!openMap())return[head(old17()?'Разбор форсунок для этого блока ещё не сделан':'У этого блока нет таблицы времени открытия форсунок')]
    const o=opening(q.d),how=p('Прогретый мотор на холостом или на ровных оборотах, штатная лямбда подключена и включена в прошивке, либо широкополосный зонд. По 20–30 секунд: без нагрузки, потом с фарами, печкой и обогревом стекла, и так три раза. Чем больше разница напряжений, тем точнее.'),v=o.volts?`${n1(o.volts[0])}–${n1(o.volts[1])} В`:''
    if(o.why)return[head({volt:'В записи нет напряжения',loop:'В записи нет ни поправки по лямбде, ни широкополосного зонда',range:`Напряжение почти не менялось: ${v}`,few:'Ровных участков мало'}[o.why]),p('Время открытия форсунок видно только по тому, как меняется смесь при разном напряжении. Нужна разница хотя бы 0,8 В на одном и том же режиме.'),how]
    const sure=Math.abs(o.slope)>2*o.err,big=sure&&Math.abs(o.slope)>=.008,plan=big?openPlan(o):[]
    return[head(!big?'Карта времени открытия подходит этим форсункам':o.slope>0?'При низком напряжении форсунки не доливают':'При низком напряжении форсунки переливают',big?'warnText':'good'),
      p(big?`На каждый вольт ниже обычного форсункам нужно на ${n1(Math.abs(o.slope),3)} мс (± ${n1(o.err,3)}) ${o.slope>0?'больше':'меньше'}, чем записано в карте.`:`Расхождение ${n1(o.slope,3,true)} мс на вольт (± ${n1(o.err,3)}) не больше погрешности.`),facts([['Напряжение',v],['Участков в счёте',String(o.count)]]),
      plot([{pts:o.dots.map(([v,y])=>[v,(-o.slope*(v-o.usual)+y)]),dots:true,color:'--acc'},{pts:o.volts.map(v=>[v,-o.slope*(v-o.usual)]),color:'--soft'}],{x:'напряжение, В',y:'сколько впрыска не хватает, мс'}),
      ...plan.length?[...plan.map(planTable),el('div',{className:'tools'},el('button',{className:'primary',id:'anOpen',textContent:'Записать в карту',onclick:act(()=>put(plan,'Карта времени открытия изменена. Отмена: Ctrl+Z.'))}))]:[],
      p('Так находится только зависимость от напряжения. Общий сдвиг, одинаковый при любом напряжении, по записи не отличить от ошибки карт топлива на холостом, поэтому при обычных 13–14 В карта остаётся прежней. Точное время берут из паспорта форсунок.','muted'),p('Как записать точнее: '+how.textContent.charAt(0).toLowerCase()+how.textContent.slice(1),'muted')]},
  meter:()=>meters()}
function goals(){const w=wants();return[el('h3',{textContent:'Какую смесь хочу на холодном'}),el('div',{className:'tools anWant'},...w.map(([t,a],i)=>{const x=el('input',{value:n1(a),inputMode:'decimal',onchange:()=>{const v=num(x.value);if(!(v>=10&&v<=16)){x.value=n1(a);return toast('Смесь от 10 до 16.')}const n=wants().map(q=>q[1]);n[i]=v;store.set('warmWant',JSON.stringify(n));key='';tick()}});return el('label',{},`${String(t).replace('-','−')} °C `,x)}),el('button',{textContent:'Как было',onclick:()=>{store.set('warmWant','null');key='';tick()}}))]}

// ---- air meters
let more=[]
/** The factors of the addition from a recording: where the ECU had to add fuel at a flow, the sensor read that much too little air there. Steady stretches of a warm engine. */
function airPlan(d,k){const ok=steady(d),n=k.map(()=>0),s=k.map(()=>0)
  d.forEach((r,i)=>{if(!ok[i]||!is(r[10])||!(r[10]>0)||!(r[6]>=75)||off(r)||floor(r))return;const loop=is(r[15]),a=air(r);if(!loop&&a===null)return;const need=loop?1+r[15]/100:a/14.7,w=Math.min(1,r[0]-d[i-1][0]),x=Math.min(16,r[10]/64),j=Math.min(15,Math.floor(x)),f=x-j
    for(const[q,g]of[[j,1-f],[j+1,f]])if(g>0){n[q]+=w*g;s[q]+=w*g*need}})
  return k.map((v,i)=>n[i]>=4?Math.max(.5,Math.min(2,Math.round(v*s[i]/n[i]*100)/100)):null)}
/** MS40: the curve is in the other processor; another sensor is put right by a factor on the air word, by flow. */
function air40Page(){
  const out=[head('Другой ДМРВ на MS40'),p('Кривая датчика лежит в другом процессоре блока, 87C51GB, и в этот файл не попадает. Программа может дописать в программу ЭБУ поправку: воздух от датчика умножается на число из таблицы, 17 точек через 64 кг/ч, между ними по прямой. Нагрузка, впрыск и всё, что ЭБУ считает по воздуху, идут за ним.'),
    p('Проверено на стенде MS40.0 и MS40.1: датчик, который показывает на 20 % меньше, с поправкой 1,25 даёт ту же нагрузку и тот же впрыск, что штатный. На машине не проверено: неизвестно, сверяет ли настоящий ЭБУ байты своей программы, поэтому сохраните исходный файл. Карты топлива сначала настройте со штатным датчиком.','muted')]
  const go=k=>act(async()=>{takeCal(await api('air40',{k}));key='';tick();toast(k?'Поправка расхода записана. Стенд возьмёт её при следующем пуске. Отмена: Ctrl+Z.':'Вставка убрана.')})
  if(!air40?.on){out.push(air40?.free===false?p('В этом файле место для вставки занято: файл уже кем-то изменён.','warnText'):el('div',{className:'tools'},el('button',{className:'primary',id:'anAir40',textContent:'Встроить поправку расхода',onclick:go(Array(17).fill(1))})));return out}
  const k=air40.k,plan=airPlan(whole(),k),pct=v=>v===null?'—':n1((v-1)*100,0,true)+' %',boxes=k.map((v,i)=>{const b=el('input',{type:'number',step:'1',min:'-50',max:'100',value:String(Math.round((v-1)*100))});b.setAttribute('aria-label',`Поправка при ${i*64} кг/ч, %`);return b})
  out.push(el('h3',{textContent:'Поправка по расходу'}),grid(['Расход, кг/ч',...k.map((_,i)=>String(i*64))],[['сейчас',...k.map(pct)],['по записи',...plan.map(pct)],['новая, %',...boxes]]),
    p(plan.some(v=>v!==null)?'«По записи»: сколько топлива ЭБУ добавлял по лямбде на этом расходе, прогретый мотор, ровная езда. «+» значит: датчик показывает меньше, чем идёт.':'Чтобы программа предложила числа, нужна запись прогретого мотора на разных расходах со штатной лямбдой или широкополосным зондом.','muted'),
    el('div',{className:'tools'},...plan.some(v=>v!==null)?[el('button',{textContent:'Взять из записи',onclick:()=>plan.forEach((v,i)=>{if(v!==null)boxes[i].value=String(Math.round((v-1)*100))})})]:[],
      el('button',{className:'primary',id:'anAir40Put',textContent:'Записать в программу ЭБУ',onclick:()=>go(boxes.map(b=>Math.max(.5,Math.min(2,1+(+b.value||0)/100))))()}),el('button',{id:'anAir40Off',textContent:'Убрать вставку',onclick:go(null)})))
  return out}
function meters(){
  const m=byId(100);if(sie())return air40Page();if(!(known()||ms41())||!m)return[head(old17()?'Здесь расходомер с заслонкой':'Кривой ДМРВ у этого блока в прошивке нет'),...old17()?[p('Кривой по вольтам, как у ДМРВ, в этой прошивке нет: ЭБУ складывает воздух из множителей. Они в группе карт «Расходомер».')]:[]]
  // 413, the M3 and the V8 read the sensor straight, 0 to 5 V; the 32 KB programs only above 1.9 V unless the input was changed
  const per=ms41()?Math.round(1/m.scale.k):4,wire=()=>frame()||ms41()||mafDirect()
  // A curve of a program is known at 256 codes of the ADC; what voltage a code is depends on the input of that ECU. A sensor from the wizard is known in volts.
  const volts=direct=>i=>direct?(4*i+2)/1023*5:1.899+(4*i+2)*.003175,table=(v,direct)=>{const u=volts(direct);return{v,direct,pts:v.map((y,i)=>[u(i),y]),at:x=>x<u(0)-.02||x>u(255)+.02?null:v[Math.max(0,Math.min(255,Math.round(direct?(x*1023/5-2)/4:((x-1.899)/.003175-2)/4)))]}}
  const from=(c,name,color)=>({name,color,...table(Array.from({length:256},(_,i)=>rd(c,m,i)/per),wire())}),same=(a,b)=>a.v.every((x,i)=>x===b.v[i]),stock={...from(stockCal,'заводской','--soft'),...table(Array.from({length:256},(_,i)=>rd(stockCal,m,i)/per),frame()||ms41())},now=from(cal,'в проекте','--acc'),list=[stock];const file=from(orig,'в открытом файле','--warn');if(!same(file,stock))list.push(file);if(!list.some(c=>same(c,now)))list.push(now)
  const COLOR=['#2fa866','#b06be0','#d9822b','#2b9fb8'];for(const[i,x]of more.entries())list.push({...x,...x.flow?{at:x.flow,pts:Array.from({length:246},(_,k)=>[.1+k*.02,x.flow(.1+k*.02)]),limit:x.flow(5)}:table(x.v,x.direct),color:COLOR[i%4]});const V=[1,1.25,1.5,1.75,2,2.25,2.5,2.75,3,3.25,3.5,3.75,4,4.25,4.5,4.75],kg=x=>x===null?'—':x<10?n1(x):x.toFixed(0),top=c=>c.limit??c.v[255]
  const need=Math.max(...journalNow().map(r=>is(r[10])?r[10]:0),0),out=[head(list.length>1?'Датчики рядом':'В проекте заводская кривая'),plot(list.map(c=>({pts:c.pts,color:c.color,name:c.name})),{x:'вольты на датчике',y:'воздух, кг/ч',zero:true,h:260}),
    grid(['Датчик',...V.map(v=>n1(v,2).replace(/0$/,'')+' В')],list.flatMap((c,k)=>{const like=list.slice(0,k).find(x=>!!(x.flow||x.direct||x.limit)===!!(c.flow||c.direct||c.limit));return[[c.name,...V.map(v=>kg(c.at(v)))],...like?[[`к «${like.name}»`,...V.map(v=>{const a=like.at(v),b=c.at(v);return a>4&&b!==null?n1((b/a-1)*100,0,true)+' %':'—'})]]:[]]})),
    p(list.map(c=>`${c.name}: до ${kg(top(c))} кг/ч`).join('; ')+'.','muted'),...need?[p(`В записи мотор брал до ${need.toFixed(0)} кг/ч.${list.map(c=>top(c)<need*1.05?` У датчика «${c.name}» запаса нет.`:'').join('')}`)]:[],
    ...more.filter(x=>x.v&&x.m31).map(x=>el('label',{className:'check'},el('input',{type:'checkbox',checked:x.direct,onchange:e=>{x.direct=e.target.checked;key='';tick()}}),` «${x.name}»: вход ЭБУ переделан, сигнал идёт прямо (без вычета 1,9 В)`))]
  out.push(el('div',{className:'tools'},el('button',{textContent:'Кривая из другой прошивки…',id:'anFile',onclick:()=>$('anOther').click()}),...[['rx8','ZL01 из RX-8'],['zl01','ZL01 из Mazda 3']].filter(([id])=>window.meterMazda&&!more.some(x=>x.zl===id)).map(([id,name])=>el('button',{textContent:name,title:'Пересчитана на ваш корпус из мастера «Другой ДМРВ»',onclick:()=>{more.push({zl:id,name:`${name}, ${$('paD2').value} мм`,flow:meterMazda(id)});if(more.length>4)more.shift();key='';tick()}})),...more.length?[el('button',{textContent:'Убрать добавленные',onclick:()=>{more=[];key='';tick()}})]:[]),
    p('Это кривые, которые записаны в прошивках: какой воздух ЭБУ считает при таком напряжении. Подходит ли кривая датчику на машине, покажет настройка по смеси, цель «Кривую ДМРВ».','muted'),...fix([[100,'сама кривая'],[242,'верхний порог'],[243,'нижний порог']]));return out}
$('anOther').onchange=act(async e=>{const f=e.target.files[0];e.target.value='';if(!f)return;if(f.size>1048576)throw Error('Файл больше 1 МБ, это не прошивка такого блока.');const r=await api('meter?name='+encodeURIComponent(f.name),await f.arrayBuffer(),true),v=r.curve.map(x=>x/4);more.push({name:f.name.replace(/\.bin$/i,'').slice(0,28),v,m31:r.m31,direct:!r.m31||v.findIndex(x=>x>14)>45});if(more.length>4)more.shift();key='';tick()})

// ---- what is looked at: the recording chosen in the journal, or the one that is being made
const whole=()=>journal.live()?state.recording&&tape.length>1?tape.map(journal.full):journal.data():journal.data(),journalNow=()=>whole()
function tick(){
  if(!seen('analyze'))return;const s=$('anFrom'),o=[...$('logA').options].map(x=>x.value+'='+x.textContent).join();if(s.dataset.o!==o){s.dataset.o=o;s.replaceChildren(...[...$('logA').options].map(x=>el('option',{value:x.value,textContent:x.value==='live'?'то, что идёт сейчас':x.textContent})))}if(s.value!==$('logA').value)s.value=$('logA').value
  const live=journal.live(),A=journal.get(),k=[kind,live?state.recording?'rec'+Math.floor(tape.length/25):'live'+Math.floor((state.seq||0)/50):A.id,state.file?.revision,block.id,look1(),more.length].join('|');if(k===key)return;if(live&&key.split('|')[0]===kind&&performance.now()-late<1500&&key.split('|')[2]===String(state.file?.revision))return;key=k;late=performance.now()
  ;[...$('anKinds').children].forEach(b=>b.setAttribute('aria-pressed',b.dataset.an===kind));$('anSource').hidden=kind==='meter'
  const d=kind==='meter'?[]:whole(),y=$('anBox').scrollTop;let l;try{l=kind!=='meter'&&d.length<20?[head('Пока нет данных'),p(live?'Запустите запись на стенде или на машине, либо выберите готовую запись выше.':'В этой записи слишком мало точек.')]:PAGE[kind]({d,car:live?state.source==='car':A.car})}catch(e){l=[head('Не получилось разобрать'),p(e.message)]}
  $('anBox').replaceChildren(...l);$('anBox').scrollTop=y}
const look1=()=>document.documentElement.dataset.theme+$('anBox').clientWidth
$('anFrom').onchange=act(async()=>{$('logA').value=$('anFrom').value;await $('logA').onchange();key='';tick()});$('anOpen1').onclick=()=>$('anLog').click();$('anLog').onchange=act(async e=>{const f=e.target.files[0];e.target.value='';await journal.open(f);key='';tick()})
analyzeTick=tick
})()
