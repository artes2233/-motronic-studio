// Another air meter on MS40, without a window: the addition in the program of the ECU (Core/Ms40Air.cs) goes in, the bench runs it, a sensor that reads 20 % low
// with the table at 1.25 makes the engine run as on the stock sensor, and undo takes it out byte for byte. Usage: node air40.cjs [block,...]
const fs=require('fs'),path=require('path'),vm=require('vm'),blocks=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/blocks.json'))),assert=require('assert/strict'),wait=t=>new Promise(r=>setTimeout(r,t)),root=path.join(__dirname,'../../..')
/** The analysis part of the page with nothing drawn. */
function page(block,cal,start,want){
  const none=()=>new Proxy(function(){},{get:(t,k)=>k==='children'?[]:k===Symbol.toPrimitive?()=>'':k===Symbol.iterator?function*(){}:none(),set:()=>true,apply:()=>none(),construct:()=>none()})
  const c={maps:block.maps,cal,calStart:start,orig:cal,stockCal:cal,state:{file:{block:{full:!block.proto,family:block.proto?.tele??'m31',id:block.id}}},store:{get:(k,d)=>k==='warmWant'?JSON.stringify(want):d,set(){}},ms41:()=>block.proto?.tele==='ms41',mass:()=>['ms40','ms41'].includes(block.proto?.tele),window:{},document:none(),$:none,el:none,fit:none(),journal:none(),dock:none(),act:f=>f,requestAnimationFrame(){},
    rd:(src,m,i)=>{const o=m.addr-start+i*(m.bits/8);return m.bits===16?src[o]|src[o+1]<<8:src[o]},cells:m=>m.rows*m.cols};vm.createContext(c)
  try{vm.runInContext(fs.readFileSync(path.join(__dirname,'../ui/analyze.js'),'utf8'),c)}catch(e){if(!c.window.analyse)throw e}return c.window.analyse}
/** A row of the journal, as ui/log.js reads it from the file. */
const rows0=csv=>{const l=csv.trim().split('\n'),h=l[1].split(','),I=n=>h.indexOf(n),num=(c,i)=>c[i]?+c[i]:null;return l.slice(2).map(r=>{const c=r.split(','),x=c.slice(0,9).map(v=>v===''?null:+v);if(x[3]>=25)x[3]=null;x.push(0,num(c,I('Air_kgh')),null,num(c,I('VANOS')),c[I('FuelCut')]==='1'?0:num(c,I('FuelWord'))/(l[0].includes('_ms40')?1000:500)||null,null,num(c,I('Lambda_trim_pct')),num(c,I('ECU_flags')),null);return x})}
/** And the correction of the frame programs, as ui/log.js reads it. */
const rows=(csv)=>{const l=csv.trim().split('\n'),h=l[1].split(','),c=h.indexOf('Fuel_corr_pct');return rows0(csv).map((x,i)=>{const v=l[i+2].split(',')[c];return[...x,v!==''&&Number.isFinite(+v)?+v:null]})}
async function one(id){
  const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1]
  const api=async(p,b,bin)=>{const r=await fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':bin?'application/octet-stream':'application/json'},body:b===undefined?undefined:bin?b:JSON.stringify(b)}),j=await r.json();if(!r.ok)throw Error(j.error);return j}
  const time=async()=>(await api('state')).frame?.t??0,secs=async n=>{const t=await time();while(await time()<t+n)await wait(40)},knob=(what,value)=>api('control',{what,value})
  // a warm engine at one steady point: speed, the air the engine draws and the injection, the second half of 40 s
  const run=async maf=>{await api('bench',{what:'maf-scale',value:maf});await knob('speed',0);await api('ecu/start?coolant=85&baud=0',{});await secs(25);await knob('pedal',14);await knob('load',50);await secs(20);const l=[];for(const end=(await time())+20;await time()<end;){const f=(await api('state')).frame;l.push([f.rpm,f.airGs*3.6,f.fuelWord,f.loadMs/(f.airGs/f.rpm)]);await wait(150)}
    await knob('pedal',0);await knob('load',0);await api('ecu/stop',{});while((await api('state')).source!=='none')await wait(50);const m=k=>l.reduce((s,x)=>s+x[k],0)/l.length;return{rpm:m(0),air:m(1),word:m(2),seen:m(3)}} // seen: the load the ECU works out against the air the engine really draws in a turn
  // what the program writes in its fault memory after a minute: a check of its own bytes would show up there
  const job=async n=>api('job/'+n,{}),faults=async()=>{await api('diag/start',{});await wait(600);await api('control',{what:'start',value:0});await secs(60);const r=await job(7);await job(33);await api('ecu/stop',{});while((await api('state')).source!=='none')await wait(50);return(r.raw.match(/payload=(\w*)/)?.[1].match(/.{10}/g)||[]).map(x=>x.slice(0,2)).sort().join()}
  try{
    const save=async()=>Buffer.from(await(await fetch(url+'/api/save',{headers:{'X-Key':key}})).arrayBuffer());await api('open?name=x.bin',fs.readFileSync(path.join(root,`firmware/blocks/${id}.bin`)),true);const file=await save();let c=await api('cal');assert.deepEqual(c.air40,{on:false,free:true})
    const a=await run(1),b=await run(.8)
    c=await api('air40',{k:Array(17).fill(1.25)});assert(c.air40.on&&c.air40.k.every(k=>k===1.25),JSON.stringify(c.air40));c=await api('air40',{k:null});assert.equal(c.air40.on,false)
    await api('ecu/start?coolant=85&baud=0',{});await assert.rejects(api('air40',{k:Array(17).fill(1)}),/Остановите стенд/);await api('ecu/stop',{});while((await api('state')).source!=='none')await wait(50)
    // the page's own proposal from a recording, the addition on 1.00, a warm engine at four loads: with the stock sensor and with one that reads 10 % low.
    // The bench's maps are not exactly right for its engine: MS40.0 runs rich, its loop near the limit of −25 % with the stock sensor, so the answer comes out up to twice as big.
    // What counts is that the second answer stands above the first, by about what was done to the sensor.
    c=await api('air40',{k:Array(17).fill(1)});const plan=async maf=>{await api('bench',{what:'maf-scale',value:maf});await knob('speed',0);await api('ecu/start?coolant=85&baud=0',{});await secs(25);await api('record?on=true',{})
      for(const[g,l]of[[0,0],[10,25],[14,50],[18,70]]){await knob('pedal',g);await knob('load',l);await secs(25)}await knob('load',0);for(const g of[8,4,0]){await knob('pedal',g);await secs(2)}
      const csv=await(await fetch(url+'/api/log.csv',{headers:{'X-Key':key}})).text();await api('record?on=false',{});await api('ecu/stop',{});while((await api('state')).source!=='none')await wait(50)
      if(process.env.KEEP)fs.writeFileSync(path.join(process.env.KEEP,`air_${id}_${maf}.csv`),csv)
      return page(blocks.find(b=>b.id===id),Buffer.from(c.data,'hex'),c.start,[]).airPlan(rows(csv),c.air40.k)}
    const k0=await plan(1),k9=await plan(.9),seen=k9.map((v,i)=>v!==null&&k0[i]!==null?v/k0[i]:null).filter(v=>v!==null);assert(seen.length>=2&&seen.every(v=>v>1.05&&v<1.3),JSON.stringify([k0,k9]))
    c=await api('air40',{k:Array(17).fill(1.25)})
    const p=await run(.8),off=(x,y)=>Math.abs(x/y-1)*100
    await api('bench',{what:'maf-scale',value:1});const fp=await faults();await api('air40',{k:null});const fs0=await faults();await api('undo',{});assert.equal(fp,fs0,'the same faults with the addition and without')
    assert((b.rpm<300||off(b.seen,a.seen)>15)&&off(p.seen,a.seen)<2&&off(p.air,a.air)<2,JSON.stringify({a,b,p}))
    const on=await save();if(process.env.KEEP)fs.writeFileSync(path.join(process.env.KEEP,'air40_'+id+'.bin'),on)
    c=await api('undo',{});assert(c.air40.on&&c.air40.k.every(k=>k===1),JSON.stringify(c.air40));c=await api('undo',{});assert.equal(c.air40.on,false);assert(on.compare(file)!==0&&(await save()).equals(file),'undo leaves the file as it was')
    console.log(`PASS ${id}: sensor 20 % low: ${b.rpm<300?'the engine stops':`the ECU's load ${off(b.seen,a.seen).toFixed(1)} % off the stock sensor`}, with the addition at 1.25 ${off(p.seen,a.seen).toFixed(1)} %, injection ${off(p.word,a.word).toFixed(1)} %, air ${off(p.air,a.air).toFixed(1)} %; the same fault memory (${fs0||'empty'}); from recordings with a sensor 10 % low the page proposed ${seen.map(v=>'×'+v.toFixed(2)).join(', ')} over the stock one (1.11 is true); undo takes it out`)
  }finally{srv.kill()}}
// One block after the other: the recordings are made at the highest speed of the bench, and two benches at once on a slow machine make the steps of the pedal land at other moments.
;(async()=>{let bad=0;for(const id of(process.argv[2]||'ms40_0,ms40_1').split(','))await one(id).catch(e=>{bad++;console.error('FAIL',id,e.message.slice(0,900),e.stack.split('\n').find(l=>/air40/.test(l)))});process.exit(bad?1:0)})()
