// AutoTune of Siemens MS41 and MS41.3 on the bench, without a window: other injectors, another air meter and wrong cells are found, corrected in one step and measured again; the recording of
// the same drive gives the same answer with the engine off. The programs do not lie in this repository: MS41_FILE and MS41_3_FILE are the owner's own full files of 256 KB, without them nothing is run.
// Usage: node tune41.cjs [ms41:injectors,ms41_3:maf,...]
const fs=require('fs'),assert=require('assert/strict'),ok=t=>console.log('PASS',t),wait=t=>new Promise(r=>setTimeout(r,t)),FILE={ms41:process.env.MS41_FILE,ms41_3:process.env.MS41_3_FILE}
async function open(id){
  const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1]
  const raw=(p,b,bin)=>fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':bin?'application/octet-stream':'application/json'},body:b===undefined?undefined:bin?b:JSON.stringify(b)}),api=async(p,b,bin)=>{const r=await raw(p,b,bin),j=await r.json();if(!r.ok)throw Error(j.error);return j}
  await api('open?name=x.bin',fs.readFileSync(FILE[id]),true);assert.equal((await api('state')).file.block.id,id)
  const start=async()=>{await api('ecu/start?coolant=85&baud=0',{});for(let i=0;;i++){if(i>400)throw Error('the engine does not start');await wait(100);const s=await api('state');if(s.error)throw Error(s.error);if(s.frame?.rpm>600&&!s.frame.start)break}await wait(400)}
  const stop=async()=>{await api('ecu/stop',{});while((await api('state')).source!=='none')await wait(50)}
  const loop=async()=>{await api('control',{what:'pedal',value:12});for(let i=0;!(await api('state')).frame.listens;i++){if(i>600)throw Error('the ECU does not listen to its sensors');await wait(100)}await api('control',{what:'pedal',value:0});await wait(300)} // 1429861 heeds them only after it has been driven a little
  const drive=async(value=1)=>{await api('control',{what:'drive',value});do await wait(150);while((await api('state')).bench.drive);const s=await api('state');assert.equal(s.frame.resets,0);return api('tune')}
  const go=(o={})=>api('tune/start',{idle:14.7,part:14.7,wot:12.8,auto:false,step:5,limit:40,...o}),bench=async h=>{for(const[what,value]of Object.entries(h))await api('bench',{what,value})}
  return{api,raw,start,stop,loop,drive,go,bench,srv}}
const pc=x=>(100*(x-1)).toFixed(1)+' %',good=t=>t.maf.error.filter((e,i)=>t.maf.data[i]>=1),near=(a,b,d,t)=>assert(Math.abs(a-b)<d,`${t}: ${a}, expected ${b}`),mean=a=>a.reduce((p,q)=>p+q,0)/a.length
const has=x=>x.data.filter(d=>d>=1).length,left=t=>t.tables.map(x=>mean(x.error.filter((e,i)=>x.data[i]>=1).map(Math.abs)))
const JOBS={
  // the whole of both tables by one factor, measured against the same drive with the stock parts: BMW's own map is not at 14.7 everywhere
  async injectors(id){const a=await open(id);try{
    await a.bench({lambda:1});await a.start();await a.go({goal:'injectors'});const own=(await a.drive()).overall.factor;await a.stop();await a.bench({injectors:1.25});await a.start();await a.go({goal:'injectors'})
    const one=await a.drive();near(one.overall.factor*1.25/own,1,.05,'factor');near(one.fuel.next,one.overall.factor,.01,'the number written');await a.api('tune/apply',{});await wait(300);const two=await a.drive();near(two.overall.factor,1,.03,'after')
    const n=await a.api('tune/notes');assert(n.length===1&&n[0].goal==='injectors'&&['good','planned','better'].includes(n[0].check?.verdict),JSON.stringify(n[0]));await a.api('tune/revert',{});assert.equal((await a.api('tune')).changed,false)
    ok(`${id}: injectors +25 %: asks for ${pc(one.overall.factor)} (stock parts ${pc(own)}), after one step ${pc(two.overall.factor)}, taken back in one step`)}finally{a.srv.kill()}},
  async maf(id){const a=await open(id);try{
    await a.bench({'maf-shape':.15,lambda:1});await a.start();await a.go({goal:'maf'});const one=await a.drive(),w=Math.max(...good(one).map(Math.abs));assert(good(one).length>=5&&w>8,JSON.stringify(one.maf.error))
    await a.api('tune/apply',{});await wait(300);const two=await a.drive(),v=Math.max(...good(two).map(Math.abs));assert(v<w*.5&&mean(good(two).map(Math.abs))<3,JSON.stringify(two.maf.error));ok(`${id}: a meter with another curve: the worst point ${w} % -> ${v} %`)}finally{a.srv.kill()}},
  // the tables cell by cell, the same from the recording, and the correction that is measured again
  async cells(id){const a=await open(id);try{
    const set=(await a.api('state')).file.block;assert.deepEqual([set.tune.length,set.goals.join()],[3,'tables,maf,injectors']);await a.bench({injectors:.9,lambda:1});await a.start();await a.api('record?on=true',{});await a.go();await a.drive();const one=await a.drive(2),csv=await(await a.raw('log.csv')).text();await a.api('record?on=false',{})
    // how much of the part load falls on the early camshaft is the file's own choice: a tuned MS41.3 keeps it for full throttle
    assert(has(one.tables[0])>=6&&has(one.tables[0])+has(one.tables[1])>=16&&has(one.tables[2])>=3,one.tables.map(has).join());assert(one.ready>15);await a.api('tune/apply',{});await wait(300);await a.go();await a.drive();const two=await a.drive(2),L=left(two),O=left(one);assert(L.every((x,i)=>x<3.2&&x<O[i]*.6),JSON.stringify([O,L]))
    await a.api('undo',{});await a.stop();const h=csv.split('\n')[1].split(',');for(const c of['Load_mg','Fuel_net_us','VANOS','ECU_mode'])assert(csv.split('\n').slice(2,60).some(r=>r.split(',')[h.indexOf(c)]!==''),c)
    const x=await a.api('tune/log',{csv,name:'a',from:0,to:1e9,options:{idle:14.7,part:14.7,wot:12.8,auto:false,step:5,limit:40,goal:'tables',sensor:'wide',lag:1,need:10,sure:50}}),d=[];x.tables.forEach((t,k)=>t.error.forEach((e,i)=>{if(t.data[i]>=1&&one.tables[k].data[i]>=1)d.push(Math.abs(e-one.tables[k].error[i]))}));assert(d.length>15&&Math.max(...d)<5,[d.length,Math.max(...d)].join())
    ok(`${id}: ${one.tables.map(t=>`${t.name} ${has(t)}`).join(', ')} cells: ${O.map(v=>v.toFixed(1)).join(', ')} % off, ${L.map(v=>v.toFixed(1)).join(', ')} % after one correction; from the recording the same within ${Math.max(...d).toFixed(1)} %`)}finally{a.srv.kill()}},
  // the program writes by itself in small steps while the engine runs, all of it is one step to take back
  async auto(id){const a=await open(id);try{
    await a.bench({injectors:.9,lambda:1});await a.start();await a.go();const one=left(await a.drive());await a.go({auto:true,step:5});await a.drive();const m=await a.drive();assert(m.changed);await a.go();const two=left(await a.drive()),n=two.length
    assert(two[0]<one[0]*.6||two[0]<2.5,JSON.stringify([one,two]));const c=await a.api('undo',{}),l=await a.api('cal');assert.equal(l.data,l.original);ok(`${id}: by itself, 5 % at a time: ${one.map(v=>v.toFixed(1)).join(', ')} % off -> ${two.map(v=>v.toFixed(1)).join(', ')} %, taken back in one step`)}finally{a.srv.kill()}},
  // the stock oxygen sensors alone: the ECU keeps 14.7 by itself, its own correction tells what the maps lack
  async narrow(id){const a=await open(id);try{
    await a.start();await a.loop();await a.go({goal:'injectors',sensor:'narrow'});const own=(await a.drive()).overall.factor;await a.stop();await a.bench({injectors:.9});await a.start();await a.loop();await a.go({goal:'injectors',sensor:'narrow'});const one=await a.drive();near(one.overall.factor*.9/own,1,.03,'factor');await a.api('tune/apply',{});await wait(300);const two=await a.drive();near(two.overall.factor,1,.025,'after')
    ok(`${id}: injectors -10 %, stock sensors only: ${pc(own)} before, ${pc(one.overall.factor)} with them, ${pc(two.overall.factor)} after`)}finally{a.srv.kill()}}}
;(async()=>{
  const all=(process.argv[2]?process.argv[2].split(',').map(x=>x.split(':')):['injectors','maf','cells','auto','narrow'].flatMap(j=>[['ms41',j],['ms41_3',j]])).filter(([id])=>FILE[id]||console.log('SKIP',id,'no file')),q=[...all];let bad=0
  await Promise.all([...Array(+process.env.JOBS||4)].map(async()=>{for(let j;j=q.shift();)try{await JOBS[j[1]](j[0])}catch(e){if(e.code==='ERR_ASSERTION'&&!j.again){j.again=1;q.push(j);console.log('AGAIN',j.join(':'),e.message)}else{bad++;console.error('FAIL',j.join(':'),e.message)}}}));process.exit(bad?1:0)
})()
