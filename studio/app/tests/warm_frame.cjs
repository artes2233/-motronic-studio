// The start and the warm-up of 413, the M3, the V8 and MS40 from a recording of their benches, without a window: the page's own analysis (ui/analyze.js) runs on a cold drive, its new points go into the maps,
// and the same drive again must come nearer to the wish. Usage: node warm_frame.cjs [block,...]
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert/strict'),wait=t=>new Promise(r=>setTimeout(r,t)),root=path.join(__dirname,'../../..'),blocks=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/blocks.json')))
/** The analysis part of the page with nothing drawn. */
function page(block,cal,start,want){
  const none=()=>new Proxy(function(){},{get:(t,k)=>k==='children'?[]:k===Symbol.toPrimitive?()=>'':k===Symbol.iterator?function*(){}:none(),set:()=>true,apply:()=>none(),construct:()=>none()})
  const c={maps:block.maps,cal,calStart:start,orig:cal,stockCal:cal,state:{file:{block:{full:!block.proto,family:block.proto?.tele??'m31',id:block.id}}},store:{get:(k,d)=>k==='warmWant'?JSON.stringify(want):d,set(){}},ms41:()=>block.proto?.tele==='ms41',mass:()=>['ms40','ms41'].includes(block.proto?.tele),window:{},document:none(),$:none,el:none,fit:none(),journal:none(),dock:none(),act:f=>f,requestAnimationFrame(){},
    rd:(src,m,i)=>{const o=m.addr-start+i*(m.bits/8);return m.bits===16?src[o]|src[o+1]<<8:src[o]},cells:m=>m.rows*m.cols};vm.createContext(c)
  try{vm.runInContext(fs.readFileSync(path.join(__dirname,'../ui/analyze.js'),'utf8'),c)}catch(e){if(!c.window.analyse)throw e}return c.window.analyse}
/** A row of the journal, as ui/log.js reads it from the file. */
const rows=csv=>{const l=csv.trim().split('\n'),h=l[1].split(','),I=n=>h.indexOf(n),num=(c,i)=>c[i]?+c[i]:null;return l.slice(2).map(r=>{const c=r.split(','),x=c.slice(0,9).map(v=>v===''?null:+v);if(x[3]>=25)x[3]=null;x.push(0,num(c,I('Air_kgh')),null,num(c,I('VANOS')),c[I('FuelCut')]==='1'?0:num(c,I('FuelWord'))/(l[0].includes('_ms40')?1000:500)||null,null,num(c,I('Lambda_trim_pct')),num(c,I('ECU_flags')),null);return x})}
async function one(id){
  const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1],block=blocks.find(b=>b.id===id)
  const api=async(p,b,bin)=>{const r=await fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':bin?'application/octet-stream':'application/json'},body:b===undefined?undefined:bin?b:JSON.stringify(b)}),j=await r.json();if(!r.ok)throw Error(j.error);return j}
  const time=async()=>(await api('state')).frame?.t??0,secs=async n=>{const t=await time();while(await time()<t+n)await wait(40)},knob=(what,value)=>api('control',{what,value})
  /** A cold start with the recorder on, the first minute at idle, then idle and two loads in turn. */
  const drive=async ect=>{await api('diag/start',{});await api('ecu/stop',{});while((await api('state')).source!=='none')await wait(50);await knob('speed',1);await api(`ecu/start?coolant=${ect}&baud=0`,{});await api('record?on=true',{});await knob('speed',0); // at full speed the start would be over before the recorder is on
    for(const end=Date.now()+30000;;){await wait(60);const s=await api('state');if(s.error)throw Error(s.error);if(s.frame?.rpm>600&&!s.frame.start)break;assert(Date.now()<end,'the engine does not start')}
    await api('bench',{what:'lambda',value:1});await secs(62);for(let i=0;i<3;i++)for(const[a,l]of[[0,0],[10,40],[14,100]]){await knob('pedal',a);await secs(.6);await knob('load',l);await secs(a?13:10);await knob('load',0)}await knob('pedal',0)
    const t=await(await fetch(url+'/api/log.csv',{headers:{'X-Key':key}})).text();await api('record?on=false',{});await api('ecu/stop',{});while((await api('state')).source!=='none')await wait(50);return rows(t)}
  try{
    await api('open?name=x.bin',fs.readFileSync(path.join(root,`firmware/blocks/${id}.bin`)),true);const want=[14.4,14.4,14.4,14.4,14.5,14.7],look=async()=>{const c=await api('cal');return[Buffer.from(c.data,'hex'),c.start]}
    const miss=w=>w.bins.filter(b=>!b.cat).reduce((s,b)=>s+b.w*Math.abs(b.need-1),0)/w.bins.filter(b=>!b.cat).reduce((s,b)=>s+b.w,0)*100
    let[cal,start]=await look(),A=page(block,cal,start,want),d=await drive(5);const st=A.starts(d);assert.equal(st.length,1,'starts '+st.length);assert(!st[0].failed&&st[0].stall===null&&st[0].flare>800&&st[0].idle>600,JSON.stringify(st));const w1=A.warm(d);assert(w1.late&&w1.bins.length>2,JSON.stringify(w1.bins))
    const plan=A.warmPlan(w1);assert(plan.length>0&&plan.every(p=>/^Прогрев: добавка (топлива|по температуре мотора)/.test(p.m.title)),JSON.stringify(plan.map(p=>p.m.title)))
    const rd0=(m,i)=>cal[m.addr-start+i],floor=id==='ms40_0'&&plan.every(({m,next})=>next.every((v,i)=>v===null||v===Math.round(rd0(m,i)*.5))),hex=b=>Buffer.from(b).toString('hex').toUpperCase();await api('patch',plan.map(({m,next})=>{const o=m.addr-start,old=cal.subarray(o,o+m.rows*m.cols),b=Buffer.from(old);next.forEach((v,i)=>{if(v!==null)b[i]=v});return{addr:m.addr,expected:hex(old),next:hex(b)}}));[cal,start]=await look()
    // The stock MS40.0 runs rich warm too (its fuel map has a step, see README): the warm-up table cannot take more than it adds. There each cell goes down to its limit, half of what it was, and the error still shrinks.
    const w2=page(block,cal,start,want).warm(await drive(5)),a=miss(w1),b=miss(w2);// below 2.5 % two cold starts of the bench scatter by about as much as the error itself: there the edit must not make it worse
    assert(a>1&&(b<a*.75||floor&&b<a-2||a<2.5&&b<a+.5),`${a.toFixed(1)} % -> ${b.toFixed(1)} %: ${JSON.stringify(plan.map(p=>p.next))} ${JSON.stringify(w2.bins.map(b=>[b.idle,b.t,+b.need.toFixed(3)]))}`)
    console.log(`PASS ${id}: start at 5 °C cranks ${st[0].crank.toFixed(1)} s, up to ${st[0].flare.toFixed(0)}, settles at ${st[0].idle.toFixed(0)} rpm; warm-up maps ${a.toFixed(1)} % off the wish, ${b.toFixed(1)} % after one edit`)
  }finally{srv.kill()}}
;(async()=>{const q=(process.argv[2]||'413,413m3,404,484,ms40_0,ms40_1').split(',');let bad=0;await Promise.all([1,2,3,4].map(async()=>{for(let id;id=q.shift();)try{await one(id)}catch(e){bad++;console.error('FAIL',id,e.message.slice(0,900),e.stack.split('\n').find(l=>/warm_frame/.test(l)))}}));process.exit(bad?1:0)})()
