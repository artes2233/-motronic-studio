// Live corrections on the benches of the 413 family, the M3 and the V8, without a window: the factory program takes them, the engine answers by the promised amount, a hand-over to the
// diagnosis or an edit takes them back, and the file never changes. Usage: node trim_frame.cjs [block,...]
const fs=require('fs'),path=require('path'),assert=require('assert/strict'),wait=t=>new Promise(r=>setTimeout(r,t)),root=path.join(__dirname,'../../..')
async function one(id){
  const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1]
  const api=async(p,b,bin)=>{const r=await fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':bin?'application/octet-stream':'application/json'},body:b===undefined?undefined:bin?b:JSON.stringify(b)}),j=await r.json();if(!r.ok)throw Error(j.error);return j}
  const time=async()=>(await api('state')).frame.t,secs=async n=>{const t=await time();while(await time()<t+n)await wait(20)},no=p=>p.then(()=>assert.fail('was let through'),e=>e.message)
  /** The mean of two seconds of the engine. */
  const look=async(settle=1.5)=>{await secs(settle);const o={ign:0,fuel:0,rpm:0,afr:0},t=await time();let n=0,last=-1;for(;;){const f=(await api('state')).frame;if(f.t!==last){last=f.t;o.ign+=f.ign;o.fuel+=f.fuelWord;o.rpm+=f.rpm;o.afr+=f.afr;n++;assert.equal(f.resets,0)}if(f.t>t+4)break;await wait(5)}for(const k in o)o[k]/=n;return o}
  try{
    await api('open?name=x.bin',fs.readFileSync(path.join(root,`firmware/blocks/${id}.bin`)),true);const zero=(await api('state')).trimZero,stock=(await api('cal')).data
    if(id==='413_0800'){ // the 0800 file of the project has a Full Online inside, its line runs at 2400
      assert.equal(zero.length,0);assert.match(await no(api('trim',[30,128,128,128,0,0,0,0,0,0])),/не проверена/);return console.log(`PASS ${id}: does not take corrections, and the program says so`)}
    if(id.startsWith('ms40'))return await siemens(id,api,zero,stock,look,secs,no)
    assert.equal(zero.length,/^4[08]4/.test(id)?12:10);assert.match(await no(api('trim',zero)),/запустите двигатель/)
    await api('ecu/start?coolant=85&baud=0',{});for(const end=Date.now()+30000;;){await wait(60);const s=await api('state');if(s.error)throw Error(s.error);if(s.frame?.rpm>600&&!s.frame.start)break;assert(Date.now()<end,'the engine does not start')}
    const put=async v=>assert.deepEqual((await api('trim',v)).trim,v),but=(i,x)=>zero.map((z,k)=>k===i?x&255:z);assert.match(await no(api('trim',zero.slice(1))),/должно быть/)
    // at idle: the wanted speed, ten turns a step
    await secs(12);const a=await look();await put(but(3,148));let i=await look(5);for(let k=0;k<6&&Math.abs(i.rpm-a.rpm-200)>=70;k++)i=await look(4);assert(Math.abs(i.rpm-a.rpm-200)<70,`idle ${a.rpm} -> ${i.rpm}`);await put(zero);await look(4)
    // under way: spark three quarters of a degree a step, fuel 1/128
    await api('control',{what:'pedal',value:14});await secs(1);await api('control',{what:'load',value:45});let b=await look(6);for(let k=0,was;k<8;k++){was=b;b=await look(2);if(Math.abs(was.ign-b.ign)<.4)break}assert(b.rpm>1200,b.rpm)
    await put(but(0,zero[0]-8));const s=await look(3);await put(zero);const c=await look(3);assert(Math.abs(s.ign-(b.ign+c.ign)/2+6)<1.6,`spark ${b.ign} -> ${s.ign} -> ${c.ign}`)
    await put(but(1,144));const f=await look(3);await put(zero);const d=await look(3),r=f.fuel/((c.fuel+d.fuel)/2);assert(Math.abs(r-1.125)<.03,'fuel x'+r)
    let more=0;for(let k=0,was=await look(.3);k<16;k++){/* the spark of one cylinder in six moves the mean little, and the speed swings: many short looks */await put(but(zero.length-1,-8));const y=await look(.3);await put(zero);const e=await look(.3);more+=(y.ign-(was.ign+e.ign)/2)/16;was=e}assert(more>.1&&more<3,'one cylinder '+more)
    // the diagnosis needs the same line, and the corrections give way to it; afterwards they come back
    await put(but(0,zero[0]-8));await api('control',{what:'load',value:0});await api('control',{what:'pedal',value:0});await secs(5);const j=await api('job/7',{});assert(j.status==='READ',JSON.stringify(j).slice(0,200));let q=await api('state');assert.equal(q.trim,null);assert.equal(q.diag,true)
    assert.match(await no(api('trim',zero)),/диагностика/);await api('job/33',{});await secs(3);await put(but(0,zero[0]-4));await api('trim',[]);assert.equal((await api('state')).trim,null)
    assert.equal((await api('cal')).data,stock);await api('ecu/stop',{})
    console.log(`PASS ${id}: idle ${a.rpm.toFixed(0)} -> ${i.rpm.toFixed(0)} rpm, spark ${(s.ign-(b.ign+c.ign)/2).toFixed(1)}°, fuel x${r.toFixed(3)}, the last of ${zero.length-4} cylinders +${more.toFixed(1)}° in the mean; the diagnosis takes the line and gives it back, the file is untouched`)
  }finally{srv.kill()}}
/** MS40: the 17 adjustments of the file, written into RAM over the second table of commands of the line. Spark .375° a step, fuel 1/256 of a factor 128 = one, idle air in steps of its own. */
async function siemens(id,api,zero,stock,look,secs,no){
  const at=id==='ms40_0'?0xDDEC:0xCDC2,file=Buffer.from(stock,'hex'),start=(await api('cal')).start;assert.equal(zero.length,17);assert.deepEqual(zero,[...file.subarray(at-start,at-start+17)])
  assert.match(await no(api('trim',zero)),/запустите двигатель/)
  await api('ecu/start?coolant=85&baud=0',{});for(const end=Date.now()+30000;;){await new Promise(r=>setTimeout(r,60));const s=await api('state');if(s.error)throw Error(s.error);if(s.frame?.rpm>600&&!s.frame.start)break;assert(Date.now()<end,'the engine does not start')}
  const put=async v=>assert.deepEqual((await api('trim',v)).trim,v),with_=(o)=>zero.map((z,k)=>k in o?o[k]&255:z),six=(from,d)=>Object.fromEntries([0,1,2,3,4,5].map(k=>[from+k,zero[from+k]+d]))
  assert.match(await no(api('trim',zero.slice(1))),/должно быть/)
  // at idle: more air through the valve. The ECU holds its idle speed and learns against it; taken back it must not stall the engine (it goes in steps)
  await secs(10);const a=await look();await put(with_({2:16}));await put(zero);const i=await look(4);assert(Math.abs(i.rpm-a.rpm)<60,`idle ${a.rpm} -> ${i.rpm}`)
  // under way: the spark of all six cylinders 8 steps later, 3 degrees (earlier can meet the top limit of the map at this load); then the fuel of all six 32 steps more, 1.125 (the lambda control of MS40.0 starts pulling it back within the three seconds)
  await api('control',{what:'pedal',value:14});await secs(1);await api('control',{what:'load',value:45});let b=await look(6);for(let k=0,was;k<8;k++){was=b;b=await look(2);if(Math.abs(was.ign-b.ign)<.4)break}assert(b.rpm>1200,b.rpm)
  await put(with_(six(11,-8)));const s=await look(3);assert.equal((await api('state')).frame.liveSpark,-3,'the journal does not know the shift');await put(zero);const c=await look(3),spark=s.ign-(b.ign+c.ign)/2;assert(Math.abs(spark+3)<1.2,`spark ${b.ign} -> ${s.ign} -> ${c.ign}`)
  await put(with_(six(5,32)));const f=await look(3);assert(Math.abs((await api('state')).frame.liveFuel-12.5)<3,'the journal does not know the fuel');await put(zero);const d=await look(3),r=(c.afr+d.afr)/2/f.afr;assert(Math.abs(r-1.125)<.065,`fuel x${r}: AFR ${c.afr} -> ${f.afr} -> ${d.afr}`)
  // the diagnosis needs the same line: the corrections go back to the file and give way to it
  await put(with_(six(11,8)));await api('control',{what:'load',value:0});await api('control',{what:'pedal',value:0});await secs(5);const j=await api('job/7',{});assert(j.status==='READ',JSON.stringify(j).slice(0,200));let q=await api('state');assert.equal(q.trim,null);assert.equal(q.diag,true)
  assert.match(await no(api('trim',zero)),/диагностика/);await api('job/33',{});await secs(3)
  // written into the file: the neutral of the window is the file again, and what runs in the ECU stays as it was
  const keep=with_(six(11,4));await put(keep);assert.equal((await api('cal')).data,stock)
  const c2=await api('patch',[{addr:at,expected:file.subarray(at-start,at-start+17).toString('hex'),next:Buffer.from(keep).toString('hex')}]);q=await api('state');assert.deepEqual(q.trimZero,keep);assert.deepEqual(q.trim,keep)
  await api('trim',[]);assert.equal((await api('state')).trim,null);const now=Buffer.from((await api('cal')).data,'hex');assert.deepEqual([...now.subarray(at-start,at-start+17)],keep);await api('ecu/stop',{})
  console.log(`PASS ${id}: idle air +16 steps and back, still ${i.rpm.toFixed(0)} rpm, spark of all six ${spark.toFixed(1)}°, fuel of all six x${r.toFixed(3)}; the diagnosis takes the line, writing into the file keeps the engine as it runs`)
}
// MS40 runs on its own (CI: trim_frame.cjs ms40_0,ms40_1): its sessions are long, and next to them the one-cylinder steps of the V8 came out too small on a busy machine
;(async()=>{const q=(process.argv[2]||'413,413_0800,413_609,413_177,413m3,404,404ews,484').split(',');let bad=0;await Promise.all([1,2,3].map(async()=>{for(let id;id=q.shift();)try{await one(id)}catch(e){bad++;console.error('FAIL',id,e.message.slice(0,900),e.stack.split('\n').find(l=>/trim_frame/.test(l)))}}));process.exit(bad?1:0)})()
