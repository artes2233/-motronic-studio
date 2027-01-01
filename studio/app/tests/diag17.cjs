// The factory diagnostics of Motronic 1.3 and 1.7 on the bench, without a window. No firmware of these blocks is in the repository: a file made here has the marks of the program but no program,
// and has to be told apart from a silent ECU. With BENCH17=<own files, separated by ;> every one of them names itself, moves its outputs, reads its sensors, finds broken ones and forgets them.
const fs=require('fs'),path=require('path'),assert=require('assert/strict'),wait=t=>new Promise(r=>setTimeout(r,t))
const mine=(process.env.BENCH17||'').split(';').filter(Boolean),all=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/blocks.json'))),k=all.find(b=>b.id==='m17_276')
const toy=number=>{const d=Buffer.alloc(k.size,0x20);for(const x of[...k.sign,...k.shape])Buffer.from(x.hex,'hex').copy(d,x.at);for(const m of k.maps)for(const a of m.axes)if(a.at!==undefined)d.fill(5,a.at,a.at+a.raw.length)
  Buffer.from([...number].reverse().join('')).copy(d,k.sums[0].at-40);let v=k.sums[0].init;for(const[a,b]of k.sums[0].parts)for(let i=a;i<b;i++)v=v+d[i]&0xFFFF;d.writeUInt16BE(v,k.sums[0].at);return d}
async function one(name,image){
  const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1]
  const api=async(p,b,bin)=>{const r=await fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':bin?'application/octet-stream':'application/json'},body:b===undefined?undefined:bin?b:JSON.stringify(b)}),j=await r.json();if(!r.ok)throw Error(j.error);return j}
  const job=(n,q='')=>api('job/'+n+q,{}),num=async n=>{const r=await job(n);assert.equal(r.status,'READ',n+' '+r.raw);return+r.raw.match(/scaled=(\S+)/)[1]},bench=(what,value)=>api('bench',{what,value}),state=()=>api('state'),out=async()=>(await state()).frame.out
  const faults=async()=>{const r=await job(7);assert.equal(r.status,'READ',r.raw);return(r.raw.match(/payload=(\w*)/)[1].match(/.{10}/g)||[]).map(x=>Buffer.from(x,'hex'))}
  const until=async(f,t=25000)=>{for(const end=Date.now()+t;;){const x=await f();if(x)return x;if(Date.now()>end)throw Error('waited in vain: '+f);await wait(100)}}
  const both=async(i,t)=>{const seen=new Set;await until(async()=>{seen.add((await out())[i]);return seen.size>1},8000).catch(()=>assert.fail(t+' does not move'))}
  try{
    await api('open?name=x.bin',image,true);const id=(await state()).file.block.id,b=all.find(x=>x.id===id),kind=b.bench17.kind,old=kind.startsWith('13'),screw=kind.includes('c');await api('diag/start',{});await wait(500)
    if(!mine.length){const r=await job(7);assert.equal(r.status,'UNAVAILABLE',r.raw);console.log('PASS a program that does not answer is not "no faults": '+r.raw);return}
    let r=await job(6);assert.match(r.ident[0],/^026120\d{4}$/,r.ident.join());assert(r.ident.some(x=>/^126[67]\d{6}$/.test(x)),r.ident.join());assert.deepEqual((await faults()).map(f=>f[0]),[],'a sound engine has no faults')
    // engine stopped: both pairs of injectors, then the valves and relays one by one
    for(const[n,mask]of[[9,5],[10,10]]){const was=(await out())[3];assert.equal((await job(n)).status,'ACK');await until(async()=>(await out())[3]>was+2,6000);assert.equal(255-(await out())[4],mask,'injectors of job '+n)}
    assert.equal((await job(16)).status,'ACK');{let lo=100,hi=0;await until(async()=>{const o=(await out())[0];lo=Math.min(lo,o);hi=Math.max(hi,o);return hi-lo>20},8000)}
    for(const[n,i,t]of[[15,1,'purge valve'],[17,2,'heater'],old?[50,5,'kickdown valve']:[38,7,'compressor relay']]){assert.equal((await job(n)).status,'ACK',t);await both(i,t)}
    for(const n of[11,37,old?38:50])await assert.rejects(job(n),/нет/,'job '+n)
    if(!old){await bench('pedal',100).catch(()=>api('control',{what:'pedal',value:100}));await wait(600);assert.match((await job(27)).raw,/S_VL=1/);await api('control',{what:'pedal',value:0})}
    await job(33);await api('control',{what:'start',value:0});await until(async()=>{const f=(await state()).frame;return f?.rpm>600&&!f.start&&!f.cranking});await wait(1500)
    // running: readings against the model, and an output test is refused
    const near=(a,b,d,t)=>assert(Math.abs(a-b)<=d,`${t}: the ECU says ${a}, the model ${b}`),f=(await state()).frame;near(await num(22),f.rpm,250,'rpm');{const c=await num(23);near(c,(await state()).frame.ect,3,'coolant')}near(await num(24),f.iat,3,'air');near(await num(25),f.vbat,.3,'supply');near(await num(34),f.loadMs,15,'load');near(await num(20),f.ign,15,'spark')
    assert(await num(18)<4);if(!old)assert(await num(19)<1.2);else await assert.rejects(job(19),/нет/);if(!screw)assert(await num(21)<1.1);else await assert.rejects(job(21),/нет/)
    assert.match((await job(27)).raw,/S_LL=1 S_VL=0 S_AC=0 S_ZWE=0/);assert.equal((await job(15)).status,'NAK_0x0A')
    r=await job(4,`?a=${b.start}&n=12`);assert.equal(r.raw.match(/data=(\w+)/)[1],image.subarray(b.start,b.start+12).toString('hex'));r=await job(4,'?a=32768&n=8');assert.equal(r.raw.match(/data=(\w+)/)[1],image.subarray(0,8).toString('hex'));assert.equal((await job(3,'?a=512&n=8')).status,'READ')
    await assert.rejects(job(3,'?a=256&n=4'),/ОЗУ/);await assert.rejects(job(4,'?a=40958&n=4'),/ПЗУ/);await assert.rejects(job(4,'?a=32768&n=13'),/больше 12/)
    // a broken coolant sensor: the program names it, forgets it when told to, and keeps the past apart from the present
    const code=old?45:78 // At idle some engines of this bench stall when the sensor goes, so they are started again
    const list=async()=>{if((await state()).frame.rpm<300){await wait(300);if((await state()).frame.rpm<300){await api('control',{what:'start',value:0});await until(async()=>(await state()).frame.rpm>600,4000).catch(()=>{})}}return faults().catch(()=>[])/* no session while the starter turns */}
    await bench('ect',1);const got=await until(async()=>(await list()).find(x=>x[0]===code&&x[1]&0x20))/* until this bit the fault is only suspected, and forgotten when the sensor comes back */;assert(got[1]&0x40,'present');assert.equal(got[1]&15,1,'a broken wire reads high');await bench('ect',0);await until(async()=>{const x=(await list()).find(x=>x[0]===code);return x&&!(x[1]&0x40)},40000)
    await until(async()=>{await list();return(await job(8)).status==='OK'});assert(!(await faults()).some(x=>x[0]===code),'erased');assert.equal((await state()).frame.resets,0);console.log(`PASS ${name}: ${b.id} ${(await job(6)).ident.slice(0,3).join(' ')}`)
  }finally{srv.kill()}}
;(async()=>{const q=mine.length?mine.map(f=>[path.basename(f),fs.readFileSync(f)]):[['toy',toy('0261203276')]];let bad=0;await Promise.all([1,2,3].map(async()=>{for(let x;x=q.shift();)try{await one(...x)}catch(e){bad++;console.error('FAIL',x[0],e.message.slice(0,500),e.stack.split('\n').find(l=>/diag17/.test(l)))}}));process.exit(bad?1:0)})()
