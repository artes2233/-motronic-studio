// The opening of the injectors of 413, the M3 and the V8 from a recording of their benches, without a window: injectors 40 % slower than the table says, that is 0.0465 ms more for every volt less.
// The page's own analysis (ui/analyze.js) finds it, its new table goes into the map, the same drive again finds nothing left. Usage: node open_frame.cjs [block,...]
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert/strict'),wait=t=>new Promise(r=>setTimeout(r,t)),root=path.join(__dirname,'../../..'),blocks=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/blocks.json')))
/** The analysis part of the page with nothing drawn. */
function page(block,cal,start,want){
  const none=()=>new Proxy(function(){},{get:(t,k)=>k==='children'?[]:k===Symbol.toPrimitive?()=>'':k===Symbol.iterator?function*(){}:none(),set:()=>true,apply:()=>none(),construct:()=>none()})
  const c={maps:block.maps,cal,calStart:start,orig:cal,stockCal:cal,state:{file:{block:{full:!block.proto,family:block.proto?.tele??'m31',id:block.id}}},store:{get:(k,d)=>k==='warmWant'?JSON.stringify(want):d,set(){}},ms41:()=>block.proto?.tele==='ms41',mass:()=>['ms40','ms41'].includes(block.proto?.tele),old17:()=>!!block.bench17,window:{},document:none(),$:none,el:none,fit:none(),journal:none(),dock:none(),act:f=>f,requestAnimationFrame(){},
    rd:(src,m,i)=>{const o=m.addr-start+i*(m.bits/8);return m.bits===16?src[o]|src[o+1]<<8:src[o]},cells:m=>m.rows*m.cols};vm.createContext(c)
  try{vm.runInContext(fs.readFileSync(path.join(__dirname,'../ui/analyze.js'),'utf8'),c)}catch(e){if(!c.window.analyse)throw e}return c.window.analyse}
/** A row of the journal, as ui/log.js reads it from the file. */
const rows0=csv=>{const l=csv.trim().split('\n'),h=l[1].split(','),I=n=>h.indexOf(n),num=(c,i)=>c[i]?+c[i]:null;return l.slice(2).map(r=>{const c=r.split(','),x=c.slice(0,9).map(v=>v===''?null:+v);if(x[3]>=25)x[3]=null;x.push(0,num(c,I('Air_kgh')),null,num(c,I('VANOS')),c[I('FuelCut')]==='1'?0:num(c,I('FuelWord'))/(l[0].includes('_ms40')?1000:500)||null,null,num(c,I('Lambda_trim_pct')),num(c,I('ECU_flags')),null);return x})}
/** And the correction of the frame programs, as ui/log.js reads it. */
const rows=(csv)=>{const l=csv.trim().split('\n'),h=l[1].split(','),c=h.indexOf('Fuel_corr_pct');return rows0(csv).map((x,i)=>{const v=l[i+2].split(',')[c];return[...x,v!==''&&Number.isFinite(+v)?+v:null]})}
async function one(id){
  const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1],block=blocks.find(b=>b.id===id)
  const api=async(p,b,bin)=>{const r=await fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':bin?'application/octet-stream':'application/json'},body:b===undefined?undefined:bin?b:JSON.stringify(b)}),j=await r.json();if(!r.ok)throw Error(j.error);return j}
  const time=async()=>(await api('state')).frame?.t??0,secs=async n=>{const t=await time();while(await time()<t+n)await wait(40)},knob=(what,value)=>api('control',{what,value})
  /** A warm engine, the recorder on: idle and two loads at six voltages, as tests/analyze.cjs does for the 405. */
  const drive=async()=>{await api('ecu/stop',{});while((await api('state')).source!=='none')await wait(50);await knob('speed',0);await api('ecu/start?coolant=82&baud=0',{})
    for(const end=Date.now()+30000;;){await wait(60);const s=await api('state');if(s.error)throw Error(s.error);if(s.frame?.rpm>600&&!s.frame.start)break;assert(Date.now()<end,'the engine does not start')}
    await secs(60);await api('record?on=true',{});for(const v of[14.5,12.7,13.3,12,14.5,12]){for(const[a,l]of[[0,0],[9,40],[14,110]]){await api('bench',{what:'volt',value:v});await knob('pedal',a);await knob('load',l);await secs(14)}await knob('load',0);await knob('pedal',4);await secs(3)} // off the load gently: the V8 runs open loop and, on slow injectors, a snap to idle leaves it too lean to runawait knob('pedal',0);await knob('load',0)
    const t=await(await fetch(url+'/api/log.csv',{headers:{'X-Key':key}})).text();if(process.env.KEEP)fs.writeFileSync(path.join(process.env.KEEP,'open_'+id+'.csv'),t);await api('record?on=false',{});await api('ecu/stop',{});await api('bench',{what:'volt',value:0});while((await api('state')).source!=='none')await wait(50);return rows(t)}
  try{
    await api('open?name=x.bin',fs.readFileSync(path.join(root,`firmware/blocks/${id}.bin`)),true);const look=async()=>{const c=await api('cal');return[Buffer.from(c.data,'hex'),c.start]}
    // The V8 of the bench does not close its loop; 40 % slower injectors make it so lean at idle on 12.7 V that it stops, so it gets 25 %
    const slow=block.proto?.tele==='404'?1.25:1.4;await api('bench',{what:'opening',value:slow});let[cal,start]=await look(),A=page(block,cal,start,[]);const o=A.opening(await drive())
    // The truth from the block's own table: the bench's injectors take 40 % longer to open than it says, at the voltages of the drive, straight line through them
    const tm=block.maps.find(x=>x.title==='Время открытия форсунок'),tv=tm.axes[0].raw.map(x=>x*.0681),tt=tv.map((_,i)=>cal[tm.addr-start+i]*.01),T=v=>{let i=0;while(i<3&&v>tv[i+1])i++;return tt[i]+(tt[i+1]-tt[i])*(v-tv[i])/(tv[i+1]-tv[i])}
    const V=[14.5,12.7,13.3,12,14.5,12],mv=V.reduce((a,b)=>a+b)/V.length,my=V.reduce((a,v)=>a+(slow-1)*T(v),0)/V.length,truth=-V.reduce((a,v)=>a+(v-mv)*((slow-1)*T(v)-my),0)/V.reduce((a,v)=>a+(v-mv)**2,0)
    // within its own ± too: the M3 of the bench runs lean at idle and its correction swings by 10 %, the page says so with a wider ±. It comes out .004 to .0085 too steep in every run, .006 in the mean
    assert(!o.why&&Math.abs(o.slope)>2*o.err&&Math.abs(o.slope-truth)<Math.max(id==='413m3'?.011:.008,truth*.25,1.5*o.err),JSON.stringify({...o,truth,dots:0}))
    const plan=A.openPlan(o);assert(plan.length===1&&plan[0].m.title==='Время открытия форсунок',JSON.stringify(plan.map(p=>p.m.title)))
    const hex=b=>Buffer.from(b).toString('hex').toUpperCase(),{m,next}=plan[0],at=m.addr-start,old=cal.subarray(at,at+5),nb=Buffer.from(old);next.forEach((v,i)=>{if(v!==null)nb[i]=v});await api('patch',[{addr:m.addr,expected:hex(old),next:hex(nb)}]);[cal,start]=await look()
    const o2=page(block,cal,start,[]).opening(await drive());assert(!o2.why&&Math.abs(o2.slope)<Math.max(.008,truth*.25),JSON.stringify([o2.slope,o2.err]))
    console.log(`PASS ${id}: injectors ${Math.round(slow*100-100)} % slower, ${o.slope.toFixed(3)} ms per volt found (${truth.toFixed(3)} is true), ${o2.slope.toFixed(3)} after the edit of «${m.title}»`)
  }finally{srv.kill()}}
;(async()=>{const q=(process.argv[2]||'413,413m3,404,484').split(',');let bad=0;await Promise.all([1,2,3,4].map(async()=>{for(let id;id=q.shift();)try{await one(id)}catch(e){bad++;console.error('FAIL',id,e.message.slice(0,900),e.stack.split('\n').find(l=>/open_frame/.test(l)))}}));process.exit(bad?1:0)})()
