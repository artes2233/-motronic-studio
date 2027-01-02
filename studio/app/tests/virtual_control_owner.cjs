// Actual stock 7951, the normal Headless API and Chromium. Only network delay
// is injected: no fake ECU frame, firmware edit, physical interface or write.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),assert=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs'),crypto=require('node:crypto')
;(async()=>{
 const image=path.join(__dirname,'../../../firmware/7951/7951.bin')
 assert.equal(crypto.createHash('sha256').update(fs.readFileSync(image)).digest('hex'),'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822')
 const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise((ok,no)=>{srv.stdout.once('data',d=>ok(String(d).trim()));srv.once('exit',n=>no(Error('server exited '+n)))})
 let b,release
 try{
 b=await chromium.launch(process.env.BROWSER_EXECUTABLE?{executablePath:process.env.BROWSER_EXECUTABLE,args:['--no-sandbox']}:process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{})
 const p=await b.newPage({viewport:{width:1440,height:860}}),errors=[]
 p.on('pageerror',e=>errors.push(e.message))
 const until=(f,a)=>p.waitForFunction(f,a,{timeout:90000}),backend=()=>p.evaluate(()=>api('state'))
 const call=(q,o)=>p.evaluate(async({q,o})=>{const s=await api(q,o);if(s.file)apply(s);return s},{q,o})
 const input=(id,v)=>p.evaluate(({id,v})=>{const e=document.getElementById(id);e.value=String(v);e.dispatchEvent(new Event('input'))},{id,v})
 const ok=t=>console.log('PASS',t)
  await p.goto(url);await until(()=>state.file?.block.id==='7951'&&state.source==='none')
  await p.setInputFiles('#openFile',image);await until(()=>state.file?.source==='7951.bin'&&state.source==='none')
  await p.click('[data-src=bench]');await p.selectOption('#fwMode','0');await p.click('#start')
  await until(()=>state.frame?.rpm>600&&!state.frame.start&&state.source==='virtual'&&state.diagOwner)
  const a=await backend();assert.match(a.run,/^[0-9a-f]{8}$/);assert.match(a.diagOwner,/^[0-9a-f]{32}$/)
  await p.click('[data-page=tune]');await call('record?on=true',{})
  // Same real source for >60 simulated seconds across idle, pedal and brake.
  const at=await backend(),start=at.frame.t
  await input('pedal',15);await input('load',35)
  await until(o=>state.run===o.run&&state.frame?.pedal===15&&Math.abs(state.frame.brake-35)<.1,a)
  await until(x=>state.frame?.t>=x,start+26)
  const loaded=await backend()
  assert.equal(loaded.run,a.run);assert.equal(loaded.diagOwner,a.diagOwner);assert(loaded.frame.rpm>300&&loaded.frame.ecuRpm>0);assert.equal(loaded.frame.resets,0)
  await input('pedal',0);await input('load',0)
  await until(()=>state.frame?.pedal===0&&state.frame.brake===0)
  await until(x=>state.frame?.t>=x,start+62)
  await until(()=>roll.length>3&&live&&maps.some(m=>using(m)))
  const live=await p.evaluate(()=>{const f=state.frame,m=maps.find(m=>using(m)&&!m.const&&m.rows*m.cols>1);if(m)pick(m);return {run:state.run,owner:state.diagOwner,t:f.t,rpm:f.rpm,ecu:f.ecuRpm,load:f.loadMs,roll:roll.length,point:livePoint(),map:map.id,gauge:document.querySelector('.g b').textContent}})
  assert.equal(live.run,a.run);assert.equal(live.owner,a.diagOwner);assert.equal(live.gauge,live.rpm.toFixed(0));assert(live.roll>3);assert(live.point&&Number.isFinite(live.point.r)&&Number.isFinite(live.point.c),'no working point on the real map')
  await call('record?on=false',{});const held=await p.evaluate(async()=>{const r=await fetch('/api/log.csv',{headers:{'X-Key':KEY}});if(!r.ok)throw Error(await r.text());return r.text()})
  const [head,fields,...data]=held.trim().split('\n'),cols=fields.split(','),rows=data.map(x=>x.split(','))
  const time=rows.map(r=>+r[0]);assert(head.endsWith('run='+a.run),head);assert(time.every((t,i)=>i===0||t>time[i-1]));assert(time.at(-1)-time[0]>=60)
  const pedal=cols.indexOf('Model_Pedal_pct'),brake=cols.indexOf('Model_Brake_Nm')
  assert(rows.some(r=>+r[pedal]===15&&+r[brake]===35));assert(rows.some(r=>+r[pedal]===0&&+r[brake]===0))
  ok('actual stock run '+a.run+' duration '+(time.at(-1)-time[0]).toFixed(2)+'s, '+rows.length+' rows; loaded model '+loaded.frame.rpm.toFixed(1)+' vs ECU '+loaded.frame.ecuRpm+' rpm; UI '+JSON.stringify(live))
  // Suspend old run's actual control request before delivery. A second slider
  // event is queued by the app. Disconnect and start a real new source, then
  // release the delayed request. Both old inputs must be ineffective.
  let seenOld,seen= new Promise(r=>seenOld=r),hold=new Promise(r=>release=r),requests=[],firstResponse
  await p.route('**/api/control',async route=>{
   const body=route.request().postDataJSON();if(body.what!=='pedal')return route.continue()
   requests.push(body)
   if(requests.length===1){seenOld();await hold;const rsp=await route.fetch();firstResponse={status:rsp.status(),body:await rsp.json()};await route.fulfill({response:rsp});return}
   await route.continue()
  })
  await input('pedal',43);await Promise.race([seen,new Promise((_,no)=>setTimeout(()=>no(Error('slider request not dispatched')),10000))]);await input('pedal',57)
  // Direct normal API calls to disconnect/restart, not simulated state.
  await call('ecu/stop',{});await until(()=>state.source==='none'&&!state.frame&&roll.length===0&&livePoint()===null)
  await call('ecu/start?coolant=82&baud=0',{});await until(r=>state.source==='virtual'&&state.run!==r&&state.frame?.rpm>600&&!state.frame.start,a.run)
  const n=await backend();assert.notEqual(n.diagOwner,a.diagOwner);assert.equal(n.frame.pedal,0)
  release();await until(()=>state.source==='virtual')
  for(let i=0;i<100&&!firstResponse;i++)await p.waitForTimeout(50)
  assert(firstResponse,'old actual request did not finish')
  assert.equal(firstResponse.status,400,'stale delayed request reached replacement ECU: '+JSON.stringify(firstResponse.body))
  assert.match(firstResponse.body.error,/сеанс/i)
  await p.waitForTimeout(400);assert.equal(requests.length,1,'queued old slider was sent after reconnect')
  assert.equal(requests[0].owner,a.diagOwner);ok('stale HTTP='+firstResponse.status+'; queued old requests sent='+requests.length+' (only delayed request), '+firstResponse.body.error)
  const post=await backend();assert.equal(post.run,n.run);assert.equal(post.frame.pedal,0);assert.equal(post.frame.brake,0)
  const rejected=await p.evaluate(async o=>api('control',{what:'load',value:65,owner:o}).then(()=>'',e=>e.message),a.diagOwner)
  assert.match(rejected,/сеанс/i);assert.equal((await backend()).frame.brake,0)
  await p.unroute('**/api/control')
  // The new owner's control is not disabled by the gate.
  await input('pedal',12);await input('load',24);await until(o=>state.run===o&&state.frame?.pedal===12&&Math.abs(state.frame.brake-24)<.1,n.run)
  await input('pedal',0);await input('load',0);await until(()=>state.frame?.pedal===0&&state.frame.brake===0)
  // Owner-less API clients used before this change remain compatible.
  const legacy=await p.evaluate(async()=>fetch('/api/control',{method:'POST',headers:{'X-Key':KEY,'Content-Type':'application/json'},body:JSON.stringify({what:'pedal',value:5})}).then(r=>r.status))
  assert.equal(legacy,200);await until(()=>state.frame?.pedal===5);await input('pedal',0);await until(()=>state.frame?.pedal===0)
  const again=await backend();assert.equal(again.diagOwner,n.diagOwner);assert.equal(again.frame.resets,0)
  const trace=await p.evaluate(()=>({t:state.frame.t,samples:roll.map(f=>f.t)}));assert(trace.samples.length>0&&trace.samples.every(t=>t<=trace.t)&&trace.samples.every((t,i)=>i===0||t>trace.samples[i-1]))
  await call('ecu/stop',{});await until(()=>state.source==='none'&&!state.frame&&!live&&roll.length===0)
  assert(await p.evaluate(()=>[...document.querySelectorAll('.g b')].every(x=>x.textContent==='—')))
  const recovered=await p.evaluate(async()=>{const r=await fetch('/api/log.csv',{headers:{'X-Key':KEY}});return r.text()})
  assert.equal(recovered,held,'replacement run changed previous acquisition')
  assert.deepEqual(errors,[])
  assert.equal(crypto.createHash('sha256').update(fs.readFileSync(image)).digest('hex'),'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822')
  ok('old request rejected, queued old input discarded, new owner '+n.run+' pedal/load apply normally, stop clears gauges/map/roll, prior CSV retained')
 }finally{release?.();await b?.close();srv.kill()}
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
