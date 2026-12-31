// «Расчёт ЭБУ» of Siemens MS40.0 and MS40.1: the sum of the steps must be the very spark and injection the factory program worked out, through a start, idle, load, full throttle and overrun, without a window.
// The marks are in tools/worker12/ms40.inc, the steps in Core/WhyMs40.cs. Usage: node why_ms40.cjs [block:coolant,...]
const fs=require('fs'),path=require('path'),assert=require('assert/strict'),wait=t=>new Promise(r=>setTimeout(r,t)),root=path.join(__dirname,'../../..'),blocks=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/blocks.json')))
async function one(id,cold){
  const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1],block=blocks.find(b=>b.id===id),title=i=>block.maps.find(m=>m.id===i)?.title||'?'+i
  const api=async(p,b,bin)=>{const r=await fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':bin?'application/octet-stream':'application/json'},body:b===undefined?undefined:bin?b:JSON.stringify(b)}),j=await r.json();if(!r.ok)throw Error(j.error);return j},set=(what,value)=>api('control',{what,value})
  const time=async()=>(await api('state')).frame?.t||0,life=async n=>{const a=await time();while(await time()<a+n)await wait(30)}
  try{
    await api('open?name=x.bin',fs.readFileSync(path.join(root,`firmware/blocks/${id}.bin`)),true);await api(`ecu/start?coolant=${cold}&baud=0`,{});await api('record?on=true',{})
    await life(14);await set('pedal',14);await life(.6);await set('load',45);await life(8);await set('pedal',100);await set('load',100);await life(6);await set('load',0);await life(3);await set('pedal',0);await life(8)
    const lines=(await(await fetch(url+'/api/log.csv',{headers:{'X-Key':key}})).text()).trim().split('\n'),h=lines[1].split(','),I=n=>{const i=h.indexOf(n);assert(i>=0,n);return i},c={t:I('Time_s'),ign:I('Spark_deg'),fuelWord:I('FuelWord'),cut:I('FuelCut')},l=[]
    await api('record?on=false',{});for(const row of lines.slice(2).map(r=>r.split(','))){const f=Object.fromEntries(Object.entries(c).map(([k,i])=>[k,+row[i]])),s=await api('why?t='+f.t);if(s.spark||s.fuel)l.push({...s,f})}
    const sp=l.filter(x=>x.spark),fu=l.filter(x=>x.fuel),odd=q=>q.filter(s=>s.rows.some(r=>r.k==='gap')),say=s=>(JSON.stringify(s)||'').slice(0,900)
    assert(sp.length>150&&fu.length>150,`${sp.length} ${fu.length}`);const gs=odd(sp.map(x=>x.spark)),gf=odd(fu.map(x=>x.fuel));if(process.env.SAY){for(const s of[...gs.slice(0,3),...gf.slice(0,3)])console.log(say(s))}
    const ds=sp.map(x=>Math.abs(x.spark.rows.reduce((a,r)=>a+(r.d||0),0)-x.spark.value)),df=fu.map(x=>Math.abs(x.fuel.rows.reduce((a,r)=>typeof r.x==='number'?a*r.x:a+(r.ms||0),0)/x.fuel.value-1))
    assert(Math.max(...ds)<.01,'spark '+Math.max(...ds))
    // the end of the sum against what left the ECU: the spark of the bench, the word for the injectors without the dead time
    const same=sp.filter(x=>Math.abs(x.f.t-x.t)<.05),es=same.map(x=>Math.abs(x.spark.value-x.f.ign)).sort((a,b)=>a-b),live=fu.filter(x=>!x.f.cut&&x.f.fuelWord>0&&Math.abs(x.f.t-x.t)<.05),ef=live.map(x=>Math.abs(x.fuel.value*1000/x.f.fuelWord-1)).sort((a,b)=>a-b)
    const names=new Set(l.flatMap(s=>[...s.spark?.rows||[],...s.fuel?.rows||[]].flatMap(r=>[r,...r.with||[]]).map(r=>r.k==='map'?title(r.id):r.k)))
    if(process.env.SAY)console.log(id,[...names].join(' | '),say(sp.at(-60)?.spark),say(fu.at(-60)?.fuel))
    assert(gs.length===0&&gf.length===0,`not understood: spark ${gs.length} of ${sp.length}, fuel ${gf.length} of ${fu.length}: ${say(gs[0]||gf[0])}`);assert(Math.max(...df)<.004,'injection '+Math.max(...df))
    assert(es.length>30&&es[es.length>>1]<.8,'at the bench '+es[es.length>>1]);assert(ef.length>30&&ef[ef.length>>1]<.02,`at the injectors ${ef.length} ${ef[ef.length>>1]}`)
    for(const w of[/^Угол зажигания/,/^Топливо: время впрыска/,...cold<=0?[/^Угол: поправка на температуру мотора/]:[],...cold<50?[/^Прогрев: множитель по оборотам/]:[]])assert([...names].some(n=>w.test(n)),`${w} never at work: ${[...names].join()}`)
    console.log(`PASS ${id} from ${cold} °C: ${sp.length} sparks add up exactly, ${fu.length} injections within ${(Math.max(...df)*100).toFixed(2)} %, nothing left unexplained`)
  }finally{srv.kill()}}
;(async()=>{const q=(process.argv[2]||'ms40_0:0,ms40_0:80,ms40_1:0,ms40_1:80,ms40_0:20,ms40_1:20').split(',').map(x=>x.split(':'));let bad=0;await Promise.all([1,2].map(async()=>{for(let x;x=q.shift();)try{await one(x[0],+(x[1]??80))}catch(e){bad++;console.error('FAIL',x[0],x[1],e.message.slice(0,1500),e.stack.split('\n').find(l=>/why_ms40/.test(l)))}}));process.exit(bad?1:0)})()
