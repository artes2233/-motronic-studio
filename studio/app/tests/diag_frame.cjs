// The factory diagnostics of 413, the M3 and the V8 on the bench, without a window: names, faults of broken sensors, erasing, readings against the model, outputs. Usage: node diag_frame.cjs [block,...]
const fs=require('fs'),path=require('path'),assert=require('assert/strict'),wait=t=>new Promise(r=>setTimeout(r,t)),root=path.join(__dirname,'../../..')
const NAME={413:'0261200413','413_0800':'0261200413','413_609':'0261200413','413_177':'0261200413','413m3':'0261203506',404:'0261200404','404ews':'0261200404',484:'0261203484'}
async function bosch(id){
  const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1],v8=id==='484'||id.startsWith('404')
  const api=async(p,b,bin)=>{const r=await fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':bin?'application/octet-stream':'application/json'},body:b===undefined?undefined:bin?b:JSON.stringify(b)}),j=await r.json();if(!r.ok)throw Error(j.error);return j}
  const job=(n,q='')=>api('job/'+n+q,{}),num=async(n,q)=>{const r=await job(n,q);assert.equal(r.status,'READ',n+' '+r.raw);return+r.raw.match(/scaled=(\S+)/)[1]},bench=(what,value)=>api('bench',{what,value}),state=()=>api('state')
  const faults=async()=>{const r=await job(7);assert.equal(r.status,'READ',r.raw);return(r.raw.match(/payload=(\w*)/)[1].match(/.{10}/g)||[]).map(x=>Buffer.from(x,'hex')).filter(b=>b[0]!==26)} // 26: the supply was off, true at every switching on
  const until=async(f,t=20000)=>{for(const end=Date.now()+t;;){const x=await f();if(x)return x;if(Date.now()>end)throw Error('waited in vain: '+f);await wait(150)}}
  try{
    await api('open?name=x.bin',fs.readFileSync(path.join(root,`firmware/blocks/${id}.bin`)),true);const up=()=>until(async()=>{const f=(await state()).frame;return f?.rpm>600&&!f.start&&!f.cranking});await api('diag/start',{});await wait(600)
    let r=await job(6);assert.equal(r.ident[0],NAME[id],r.ident.join());assert.match(r.ident[1],/^12673\d{5}$/);assert.deepEqual((await faults()).map(b=>b[0]),[],'a sound engine has no faults')
    // engine stopped: outputs, one by one
    for(const[n,k]of[[15,1],[17,2]]){assert.equal((await job(n)).status,'ACK');const seen=new Set;for(let i=0;i<60&&seen.size<2;i++){seen.add((await state()).frame.out[k]);await wait(40)}assert.equal(seen.size,2,'output '+n)}
    assert.equal((await job(16)).status,'ACK');{let lo=100,hi=0;for(let i=0;i<60&&hi-lo<60;i++){const o=(await state()).frame.out[0];lo=Math.min(lo,o);hi=Math.max(hi,o);await wait(40)}assert(hi-lo>=60,`idle valve ${lo}..${hi}`)}
    const was=(await state()).frame.out[3],masks=[];for(const n of[9,10,11,12,13,14,...v8?[35,36]:[]]){assert.equal((await job(n)).status,'ACK');await until(async()=>(await state()).frame.out[3]===was+masks.length+1,4000);masks.push(255-(await state()).frame.out[4])}
    assert.deepEqual(masks.map(m=>Math.log2(m)),v8?[0,7,5,2,1,4,6,3]:[0,4,2,5,1,3],'each injector is another one, in the firing order: '+masks);if(!v8)await assert.rejects(job(35),/цилиндра/);await job(33)
    // running: readings against the model, and an output test is refused
    await api('control',{what:'start',value:0});await up();
    // after the injectors were clicked the program of the V8 restarts itself once at the first turn of the crankshaft (RST at A605 in 484) and may note 200 for it
    const again=(await state()).frame.resets;assert(again<=(v8?1:0),'restarts '+again);await wait(1500);const near=(a,b,d,t)=>assert(Math.abs(a-b)<=d,`${t}: the ECU says ${a}, the model ${b}`)
    const f=(await state()).frame;near(await num(22),f.rpm,200,'rpm');near(await num(23),f.ect,3,'coolant');near(await num(24),f.iat,3,'air');near(await num(25),f.vbat,.3,'supply');near(await num(34),f.loadMs,.35,'load');near(await num(20),f.ign,8,'spark');assert(await num(18)<2.5);if(!v8)assert.equal(await num(26),0);else await assert.rejects(job(26),/не найдено/)
    r=await job(27);assert.match(r.raw,/S_LL=1 S_VL=0/);assert.equal((await job(15)).status,'NAK_0x0A');r=await job(4,'?a=65470&n=10');assert.equal(Buffer.from(r.raw.match(/data=(\w+)/)[1],'hex').equals(fs.readFileSync(path.join(root,`firmware/blocks/${id}.bin`)).subarray(65470,65480)),true)
    // broken sensors: the program itself names them
    const want={maf:41,tps:73,ect:78,cam:17};for(const k in want)await bench(k,1);const got=await until(async()=>{const l=await faults();return Object.values(want).every(c=>l.some(b=>b[0]===c))&&l},40000);assert(got.every(b=>b[1]&0x40),'present');for(const k in want)await bench(k,0)
    assert.deepEqual(got.map(b=>b[0]).filter(c=>!Object.values(want).includes(c)&&!(again&&c===200)),[],'nothing else is named');await until(async()=>(await faults()).some(b=>b[1]&0x80),40000);assert.equal((await job(8)).status,'OK');const left=(await faults()).map(b=>b[0]);assert(left.length<got.length,left.join())
    await assert.rejects(job(32),/нет/);await assert.rejects(job(3,'?a=8192&n=4'),/ОЗУ/);assert.equal((await state()).frame.resets,again);console.log(`PASS ${id}: ${r.ident.slice(0,3).join(' ')}; outputs ${masks.length+3}; faults ${got.map(b=>b[0]+':'+b[1].toString(16)).join(' ')}, erased`)
  }finally{srv.kill()}}
/** MS40: the same questions, its own outputs (command 25) and faults. MS40.1 names its meter only by the other processor, so not here. */
async function siemens(id){
  const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1],late=id==='ms40_1'
  const api=async(p,b,bin)=>{const r=await fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':bin?'application/octet-stream':'application/json'},body:b===undefined?undefined:bin?b:JSON.stringify(b)}),j=await r.json();if(!r.ok)throw Error(j.error);return j}
  const job=(n,q='')=>api('job/'+n+q,{}),num=async(n,q)=>{const r=await job(n,q);assert.equal(r.status,'READ',n+' '+r.raw);return+r.raw.match(/scaled=(\S+)/)[1]},bench=(what,value)=>api('bench',{what,value}),state=()=>api('state')
  const faults=async()=>{const r=await job(7);assert.equal(r.status,'READ',r.raw);return(r.raw.match(/payload=(\w*)/)[1].match(/.{10}/g)||[]).map(x=>Buffer.from(x,'hex'))}
  const until=async(f,t=20000)=>{for(const end=Date.now()+t;;){const x=await f();if(x)return x;if(Date.now()>end)throw Error('waited in vain: '+f);await wait(150)}},out=async()=>(await state()).frame.out
  try{
    const image=fs.readFileSync(path.join(root,`firmware/blocks/${id}.bin`));await api('open?name=x.bin',image,true);await api('diag/start',{});await wait(600)
    let r=await job(6);assert.equal(r.ident[2],late?'000020MS40':'000010MS40',r.ident.join());assert.match(r.ident[5],/^1738\d{3}$/);assert.deepEqual((await faults()).map(b=>b[0]),[],'a sound engine has no faults')
    const was=(await out())[3],masks=[];for(const n of[9,10,11,12,13,14]){assert.equal((await job(n)).status,'ACK');await until(async()=>(await out())[3]===was+masks.length+1,4000);masks.push(255-(await out())[4])}
    assert.deepEqual(masks.map(m=>Math.log2(m)),[0,4,2,5,1,3],'each injector is another one, in the firing order: '+masks)
    assert.equal((await job(16)).status,'ACK');{let lo=100,hi=0;for(let i=0;i<80&&hi-lo<60;i++){const o=(await out())[0];lo=Math.min(lo,o);hi=Math.max(hi,o);await wait(40)}assert(hi-lo>=60,`idle valve ${lo}..${hi}`)}
    assert.equal((await job(15)).status,'ACK');await until(async()=>(await out())[1]===128,4000);assert.equal((await job(37)).status,'ACK');await until(async()=>(await out())[6]===1,4000);const fitted=await job(38).then(r=>r.status,e=>e.message);assert(/ACK|комплектацией/.test(fitted),fitted);if(fitted==='ACK')await until(async()=>(await out())[7]===1,4000)
    await assert.rejects(job(17),/нет/);await job(33);await until(async()=>(await out())[6]===0,4000);await api('control',{what:'start',value:0});await until(async()=>{const f=(await state()).frame;return f?.rpm>600&&!f.start&&!f.cranking});await wait(1500)
    const near=(a,b,d,t)=>assert(Math.abs(a-b)<=d,`${t}: the ECU says ${a}, the model ${b}`),f=(await state()).frame;near(await num(22),f.rpm,150,'rpm');near(await num(23),f.ect,3,'coolant');near(await num(24),f.iat,3,'air');near(await num(25),f.vbat,.3,'supply');near(await num(34),f.loadMs,f.loadMs*.2,'load');near(await num(40),f.airGs*3.6,4,'flow');near(await num(20),f.ign,8,'spark');assert(await num(19)<1.5);assert.equal(await num(26),0)
    r=await job(27);assert.match(r.raw,/S_LL=1 S_VL=0/);assert.equal((await job(15)).status,'NAK_0x0A');if(late){assert.equal((await job(39)).status,'ACK');await until(async()=>(await out())[5]===1,4000);await job(33);await until(async()=>(await out())[5]===0,4000)}else await assert.rejects(job(39),/VANOS/)
    r=await job(4,'?a=64867&n=7');assert.equal(Buffer.from(r.raw.match(/data=(\w+)/)[1],'hex').equals(image.subarray(64867,64874)),true)
    const want=late?{tps:77,ect:81,iat:85}:{maf:68,tps:77,ect:81,iat:85};for(const k in want)await bench(k,1);const got=await until(async()=>{const l=await faults();return Object.values(want).every(c=>l.some(b=>b[0]===c))&&l},60000);assert(got.every(b=>b[1]&0x40),'present');for(const k in want)await bench(k,0)
    assert.deepEqual(got.map(b=>b[0]).filter(c=>!Object.values(want).includes(c)&&!(again&&c===200)),[],'nothing else is named');await until(async()=>(await faults()).some(b=>b[1]&0x80),40000);assert.equal((await job(8)).status,'OK');const left=(await faults()).map(b=>b[0]);assert(left.length<got.length,left.join())
    assert.equal((await state()).frame.resets,0);console.log(`PASS ${id}: ${r.ident[5]}; outputs ${masks.length+3}, compressor ${fitted}; faults ${got.map(b=>b[0]+':'+b[1].toString(16)).join(' ')}, erased`)
  }finally{srv.kill()}}
const one=id=>id.startsWith('ms40')?siemens(id):bosch(id)
;(async()=>{const q=(process.argv[2]||'413,413_609,413_177,413_0800,413m3,404,404ews,484,ms40_0,ms40_1').split(',');let bad=0;await Promise.all([1,2,3,4].map(async()=>{for(let id;id=q.shift();)try{await one(id)}catch(e){bad++;console.error('FAIL',id,e.message.slice(0,600),e.stack.split('\n').find(l=>/diag_frame/.test(l)))}}));process.exit(bad?1:0)})()
