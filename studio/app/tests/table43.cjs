// Siemens MS42 and MS43 on the table: the factory program runs on the C167 of tools/worker12/ms43.inc with its ignition on and no engine, and answers the workshop functions over
// DS2 (Core/Workshop43.cs). No program of these blocks is in the repository: BENCH43=<own whole files of 512 KB, separated by ;>, without them nothing is run. Usage: node table43.cjs
const fs=require('fs'),path=require('path'),assert=require('assert/strict'),wait=t=>new Promise(r=>setTimeout(r,t)),mine=(process.env.BENCH43||'').split(';').filter(Boolean)
async function one(file){
  const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1]
  const api=async(p,b,bin)=>{const r=await fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':bin?'application/octet-stream':'application/json'},body:b===undefined?undefined:bin?b:JSON.stringify(b)}),j=await r.json();if(!r.ok)throw Error(j.error);return j}
  try{
    const d=fs.readFileSync(file);await api('open?name=x.bin',d,true);let s=await api('state');const b=s.file.block
    assert.deepEqual([b.bench,b.diag,b.table,b.carBauds.length],[true,true,true,0],b.id)
    await api('ecu/start?coolant=80&baud=0',{});await wait(1500);s=await api('state');assert.equal(s.frame?.rpm,0,'no engine')
    // MS43: ignition on, the program reads the coolant and the pedal it is given (from its own status block), and its throttle check at switch-on passes
    if(b.id.startsWith('ms43')){await api('control',{what:'pedal',value:40});let f;for(let i=0;i<60;i++){await wait(500);f=(await api('state')).frame;if(Math.abs(f.pedal-40)<1)break}
      assert(Math.abs(f.ect-80)<2&&Math.abs(f.pedal-40)<1&&f.tps>2&&f.tps<8,JSON.stringify(f));assert.equal(f.resets,0,'the monitor plays along')}
    const id=await api('job/1',{});assert.equal(id.status,'OK');const part=d.toString('latin1').includes(id.ident[0]);assert(/^\d{7}$/.test(id.ident[0])&&part,'BMW number '+id.ident[0])
    const f=await api('job/7',{});assert(f.status==='READ'||/reason=UNKNOWN/.test(f.raw),f.raw.slice(0,200));const e=await api('job/8',{});assert.equal(e.status,'OK')
    await assert.rejects(api('job/9',{}),/только опознание/)
    console.log(`PASS ${b.id}: runs on the table${b.id.startsWith('ms43')?' with ignition on (coolant, pedal, throttle)':''}, answers as ${id.ident[0]}, faults ${f.status==='READ'?(f.raw.match(/payload=(\w*)/)[1].length/20)+' read':'not understood yet'}, erased`)
  }finally{srv.kill()}}
;(async()=>{if(!mine.length){console.log('SKIP no own files in BENCH43');return}let bad=0;for(const f of mine)try{await one(f)}catch(e){bad++;console.error('FAIL',path.basename(f),e.message.slice(0,800))}process.exit(bad?1:0)})()
