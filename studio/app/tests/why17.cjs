// «Расчёт ЭБУ» of Motronic 1.3 and 1.7: the sum of the steps must be the very spark and injection the factory program worked out, through a start, idle, load, full throttle and overrun, without a window.
// The places are in tools/worker12/why17.inc, the steps in Core/WhyM17.cs. No program of these blocks is in the repository: BENCH17=<own files, separated by ;>, without them nothing is run.
// Usage: node why17.cjs [coolant]
const fs=require('fs'),path=require('path'),assert=require('assert/strict'),wait=t=>new Promise(r=>setTimeout(r,t)),blocks=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/blocks.json')))
const mine=(process.env.BENCH17||'').split(';').filter(Boolean),cold=+(process.argv[2]??80)
async function one(file){
  const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1]
  const api=async(p,b,bin)=>{const r=await fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':bin?'application/octet-stream':'application/json'},body:b===undefined?undefined:bin?b:JSON.stringify(b)}),j=await r.json();if(!r.ok)throw Error(j.error);return j},set=(what,value)=>api('control',{what,value})
  const time=async()=>(await api('state')).frame?.t||0,life=async n=>{const a=await time();while(await time()<a+n)await wait(30)}
  try{
    await api('open?name=x.bin',fs.readFileSync(file),true);const id=(await api('state')).file.block.id,block=blocks.find(b=>b.id===id),title=i=>block.maps.find(m=>m.id===i)?.title||'?'+i
    if(!block.bench17)return console.log('SKIP',path.basename(file),id,'no bench')
    await api(`ecu/start?coolant=${cold}&baud=0`,{});await api('record?on=true',{})
    await life(12);await set('pedal',20);await life(5);await set('pedal',45);await set('load',45);await life(6);await set('pedal',100);await set('load',100);await life(5);await set('load',0);await set('pedal',0);await life(6)
    const lines=(await(await fetch(url+'/api/log.csv',{headers:{'X-Key':key}})).text()).trim().split('\n'),h=lines[1].split(','),I=n=>{const i=h.indexOf(n);assert(i>=0,n);return i},c={t:I('Time_s'),ign:I('Spark_deg'),fuelWord:I('FuelWord'),cut:I('FuelCut')},l=[]
    await api('record?on=false',{});for(const row of lines.slice(2).map(r=>r.split(','))){const f=Object.fromEntries(Object.entries(c).map(([k,i])=>[k,+row[i]])),s=await api('why?t='+f.t);if(s.spark||s.fuel)l.push({...s,f})}
    const sp=l.filter(x=>x.spark),fu=l.filter(x=>x.fuel&&!x.fuel.cut),odd=q=>q.filter(s=>s.rows.some(r=>r.k==='gap')),say=s=>(JSON.stringify(s)||'').slice(0,900)
    assert(sp.length>100&&fu.length>100,`${sp.length} ${fu.length}`)
    const ds=sp.map(x=>Math.abs(x.spark.rows.reduce((a,r)=>a+(r.d||0),0)-x.spark.value)),df=fu.map(x=>Math.abs(x.fuel.rows.reduce((a,r)=>typeof r.x==='number'?a*r.x:a+(r.ms||0),0)/x.fuel.value-1))
    assert(Math.max(...ds)<.01,'spark '+Math.max(...ds));assert(Math.max(...df)<.004,'injection '+Math.max(...df))
    // the end of the sum against what left the ECU: the spark of the bench, the time of the injectors
    const same=sp.filter(x=>Math.abs(x.f.t-x.t)<.05),es=same.map(x=>Math.abs(x.spark.value-x.f.ign)).sort((a,b)=>a-b),live=fu.filter(x=>!x.f.cut&&x.f.fuelWord>0&&Math.abs(x.f.t-x.t)<.05),ef=live.map(x=>Math.abs(x.fuel.value*1000/x.f.fuelWord-1)).sort((a,b)=>a-b)
    const gs=odd(sp.map(x=>x.spark)),gf=odd(fu.map(x=>x.fuel)),names=new Set(l.flatMap(s=>[...s.spark?.rows||[],...s.fuel?.rows||[]]).map(r=>r.k==='map'?title(r.id).split(' (')[0]:r.k))
    if(process.env.SAY){console.log(id,[...names].join(' | '));for(const s of[...gs.slice(0,2),...gf.slice(0,2)])console.log(say(s))}
    assert(es.length>30&&es[es.length>>1]<.8,'at the bench '+es[es.length>>1]);assert(ef.length>30&&ef[ef.length>>1]<.01,`at the injectors ${ef.length} ${ef[ef.length>>1]}`)
    for(const w of['Время открытия форсунок'])assert([...names].some(n=>n.startsWith(w)),w)
    assert(fu.some(x=>x.fuel.rows.some(r=>r.k==='map'&&/^Топливо: (холостой ход|обычная езда|полный газ)/.test(title(r.id)))),'a fuel map in the product')
    assert(sp.some(x=>x.spark.rows.some(r=>r.k==='map'&&/^Угол зажигания: (холостой ход|обычная езда|полный газ)/.test(title(r.id)))),'a spark map in the sum')
    const gap=q=>(q.length/Math.max(1,q===gs?sp.length:fu.length)*100).toFixed(1)
    console.log(`PASS ${id} from ${cold} °C: ${sp.length} sparks and ${fu.length} injections add up, at the bench ${es[es.length>>1].toFixed(2)}° and ${(ef[ef.length>>1]*100).toFixed(2)} %; not understood: spark ${gap(gs)} %, fuel ${gap(gf)} %`)
    return{id,gs:gs.length/sp.length,gf:gf.length/fu.length}
  }finally{srv.kill()}}
;(async()=>{if(!mine.length){console.log('SKIP no own files in BENCH17');return}let bad=0;const q=[...mine];await Promise.all([1,2].map(async()=>{for(let f;f=q.shift();)try{await one(f)}catch(e){bad++;console.error('FAIL',path.basename(f),e.message.slice(0,1500))}}));process.exit(bad?1:0)})()
