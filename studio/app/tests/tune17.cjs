// AutoTune of Motronic 1.3 and 1.7 on the bench, without a window. The working set of tables is the one the bench sees the program read; the stock oxygen sensor must be off,
// because what the program adds by it is not reported. Other injectors are found cell by cell, corrected in one step and measured again. No program of these blocks is in the repository:
// BENCH17=<own files, separated by ;>, without them only the refusals are checked on a made-up file. Usage: node tune17.cjs
const fs=require('fs'),path=require('path'),assert=require('assert/strict'),ok=t=>console.log('PASS',t),wait=t=>new Promise(r=>setTimeout(r,t))
const mine=(process.env.BENCH17||'').split(';').filter(Boolean),all=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/blocks.json'))),k=all.find(b=>b.id==='m17_276')
const toy=()=>{const d=Buffer.alloc(k.size,0x20);for(const x of[...k.sign,...k.shape])Buffer.from(x.hex,'hex').copy(d,x.at);for(const m of k.maps)for(const a of m.axes)if(a.at!==undefined)d.fill(5,a.at,a.at+a.raw.length)
  Buffer.from('7189572621').copy(d,k.sums[0].at-40);let v=k.sums[0].init;for(const[a,b]of k.sums[0].parts)for(let i=a;i<b;i++)v=v+d[i]&0xFFFF;d.writeUInt16BE(v,k.sums[0].at);return d}
async function open(image){
  const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1]
  const api=async(p,b,bin)=>{const r=await fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':bin?'application/octet-stream':'application/json'},body:b===undefined?undefined:bin?b:JSON.stringify(b)}),j=await r.json();if(!r.ok)throw Error(j.error);return j}
  await api('open?name=x.bin',image,true)
  const start=async()=>{await api('ecu/start?coolant=85&baud=0',{});for(let i=0;;i++){if(i>400)throw Error('the engine does not start');await wait(100);const s=await api('state');if(s.error)throw Error(s.error);if(s.frame?.rpm>600&&!s.frame.start)break}await wait(400)}
  const drive=async(value=1)=>{await api('control',{what:'drive',value});do await wait(150);while((await api('state')).bench.drive);const s=await api('state');assert.equal(s.frame.resets,0);return api('tune')}
  const go=(o={})=>api('tune/start',{idle:14.7,part:14.7,wot:12.8,auto:false,step:5,limit:40,...o}),bench=async h=>{for(const[what,value]of Object.entries(h))await api('bench',{what,value})}
  return{api,start,drive,go,bench,srv}}
const mean=a=>a.reduce((p,q)=>p+q,0)/a.length,has=x=>x.data.filter(d=>d>=1).length,left=t=>t.tables.filter(x=>has(x)>0).map(x=>[x.name,mean(x.error.filter((e,i)=>x.data[i]>=1).map(Math.abs))])
async function refusals(){const a=await open(toy());try{
  const s=(await a.api('state')).file.block;assert.deepEqual(s.goals,['tables']);assert(s.tune.length>=6&&s.tune.every(t=>/^(холостой ход|обычная езда|полный газ)/.test(t.name)),JSON.stringify(s.tune))
  ok('the working set comes from the bench: '+s.tune.length+' fuel tables to choose from, only the tables')}finally{a.srv.kill()}}
async function cells(file){const a=await open(fs.readFileSync(file));try{
  const id=(await a.api('state')).file.block.id,kind=all.find(b=>b.id===id).bench17.kind
  // with its sensor the program keeps 14.7 by itself and hides by how much: nothing is taken. The variant with a CO screw has no sensor at all.
  await a.bench({injectors:1.1});await a.start();await assert.rejects(a.go({sensor:'narrow'}),/широкополосн/);await assert.rejects(a.go({goal:'maf'}),/только карты топлива/)
  if(!kind.includes('c')){await a.go();let t;for(let i=0;i<60;i++){await wait(150);t=await a.api('tune');if(/зонд/.test(t.status))break}assert.match(t.status,/зонд/);assert.equal(t.accepted,0,'taken with the sensor on')}
  await a.api('ecu/stop',{});while((await a.api('state')).source!=='none')await wait(50)
  await a.bench({lambda:1});await a.start();await a.go();await a.drive();const one=await a.drive(2),O=left(one);assert(O.length>=2&&O.some(([,e])=>e>4),JSON.stringify(O))
  await a.api('tune/apply',{});await wait(300);await a.go();await a.drive();const two=await a.drive(2),L=left(two);
  for(const[n,e]of L){const b=O.find(x=>x[0]===n),full=/^полный газ/.test(n);if(b&&b[1]>3)assert(e<b[1]*(full?.75:.6)||e<(full?3:2.5),JSON.stringify([O,L]))} // full throttle is leaned out the less boldly
  await a.api('undo',{});const c=await a.api('cal');assert.equal(c.data,c.original)
  ok(`${id}: injectors +10 %: ${O.map(([n,e])=>`${n} ${e.toFixed(1)} %`).join(', ')} off, after one correction ${L.map(([n,e])=>`${n} ${e.toFixed(1)} %`).join(', ')}, taken back in one step`)}finally{a.srv.kill()}}
;(async()=>{let bad=0;const jobs=[()=>refusals(),...mine.map(f=>()=>cells(f))];await Promise.all([...Array(+process.env.JOBS||3)].map(async()=>{for(let j;j=jobs.shift();)try{await j()}catch(e){bad++;console.error('FAIL',e.message.slice(0,1500))}}));if(!mine.length)console.log('SKIP the bench: no BENCH17 files');process.exit(bad?1:0)})()
