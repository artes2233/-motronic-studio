// Actual Headless app with its already qualified stock 7951 virtual worker.
// Only ignition, read-only identification, recording and stop/restart are used.
// Interceptions below are negative UI contract fixtures; no actuator request is forwarded.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),assert=require('node:assert/strict')
;(async()=>{
 const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise((ok,no)=>{srv.stdout.once('data',d=>ok(String(d).trim()));srv.once('exit',code=>no(Error('server exited '+code)))})
 const b=await chromium.launch(process.env.BROWSER_EXECUTABLE?{executablePath:process.env.BROWSER_EXECUTABLE,args:['--no-sandbox']}:process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{})
 const p=await b.newPage({viewport:{width:1440,height:860}}),errors=[]
 p.on('pageerror',e=>errors.push(e.message))
 const until=(f,a)=>p.waitForFunction(f,a,{timeout:25000}),backend=()=>p.evaluate(()=>api('state'))
 const ok=t=>console.log('PASS',t),pick=async id=>{await p.click('[data-page='+id+']')}
 const input=(text,name='owner-a.csv')=>({name,mimeType:'text/csv',buffer:Buffer.from(text)})
 try{
  await p.goto(url);await until(()=>state.file?.block.id==='7951'&&state.source==='none')
  assert.equal((await backend()).diagOwner,'')
  // A stale token is rejected by actual server even without any attached source.
  const rejected=await p.evaluate(()=>api('job/7?owner=previous-session',{}).then(()=>false,e=>e.message))
  assert.match(rejected,/Сеанс диагностики сменился/)
  await pick('diag');await p.click('#dgIgn');await until(()=>state.source==='virtual'&&state.frame&&state.diagOwner)
  const a=(await backend()).diagOwner;assert.match(a,/^[0-9a-f]{32}$/)
  const ident=await p.evaluate(owner=>api('job/1?owner='+owner,{}),a);assert.equal(ident.status,'OK');assert.equal(ident.owner,a);assert(ident.ident.join(' ').includes('0261200405'))
  const legacy=await p.evaluate(()=>api('job/6',{}));assert.equal(legacy.owner,a);assert.equal(legacy.status,'OK')
  ok('ordinary stock 7951 ignition, read-only identification and legacy client owner binding')
  // Record actual stock ignition frames, not synthetic data.
  await p.evaluate(()=>api('record?on=true',{}));await until(()=>state.logCount>=8)
  await p.evaluate(()=>api('record?on=false',{}))
  const csv=await p.evaluate(async()=>{const r=await fetch('/api/log.csv',{headers:{'X-Key':KEY}});if(!r.ok)throw Error('CSV unavailable');return r.text()})
  assert.match(csv,/^source=VIRTUAL_12MHZ_7951 .* run=[0-9a-f]+/);assert(csv.trim().split('\n').length>8)
  const rows=csv.trim().split(/\r?\n/),rpm=+rows[2].split(',')[1],firstTime=+rows[2].split(',')[0],lastTime=+rows.at(-1).split(',')[0];assert(lastTime>firstTime)
  await pick('log');await p.setInputFiles('#logFile',input(csv));await until(()=>journal.get().id==='file:owner-a.csv')
  await p.evaluate(()=>replay.seek(0));await until(()=>state.source==='replay')
  assert.equal(await p.evaluate(()=>state.frame.rpm),rpm)
  const ei=rows[1].split(',').indexOf('ECU_RPM');assert(ei>0);const native=rows[2].split(',')[ei];assert.equal(await p.evaluate(()=>state.frame.ecuRpm),native===''?null:+native)
  // Diagnostics must not address the underlying live 7951 during replay.
  let sent=0;await p.route('**/api/job/**',r=>{sent++;return r.fulfill({json:{id:7,status:'UNAVAILABLE',raw:'status=UNAVAILABLE reason=NEGATIVE_TEST_ONLY',ident:[],owner:a}})})
  await pick('diag');await until(()=>dock.gates.diag.textContent.includes('при воспроизведении'))
  await p.evaluate(()=>{document.querySelector('[data-panel=live]').click();document.querySelector('#dgIgn').click();document.querySelector('#dgEnd').click();document.querySelector('[data-panel=faults]').click();document.querySelector('#check').click()})
  await p.waitForTimeout(800);assert.equal(sent,0,'replay issued a diagnostic request');assert.equal((await backend()).diagOwner,a,'replay changed the underlying source')
  assert(await p.evaluate(()=>document.getElementById('diagPanel').inert));await p.unroute('**/api/job/**')
  ok('replay of actual stock recording is read-only even with the original virtual session still connected')
  // A visibly different CSV with the same name is a deliberate negative fixture
  // for imported-file identity, never evidence of ECU/engine performance.
  const fixture=rows.map((row,i)=>{if(i===0)return row.replace(/ run=[0-9a-f]+/,' run=feedbeef');if(i===1)return row;const v=row.split(',');v[0]=String(i-2);v[1]='2345';v[ei]='1234';return v.join(',')}).join('\n')+'\n'
  await pick('analyze');await p.setInputFiles('#anLog',input(fixture));await until(()=>journal.get().d[0][1]===2345)
  await until(()=>!replay.on());assert.equal(await p.evaluate(()=>replay.time()),0)
  await pick('log');await p.evaluate(()=>replay.seek(1));await until(()=>state.source==='replay'&&state.frame?.rpm===2345)
  assert.equal(await p.evaluate(()=>journal.data()[0][1]),2345)
  assert.deepEqual(await p.evaluate(()=>[state.run,state.frame.ecuRpm,state.diagOwner,state.diag]),['feedbeef',1234,'',false])
  const legacyCsv=fixture.trim().split(/\r?\n/).map((row,i)=>{if(i===0)return row.replace(/ run=[0-9a-f]+/,'');const v=row.split(',');v.splice(ei,1);return v.join(',')}).join('\n')+'\n'
  await pick('analyze');await p.setInputFiles('#anLog',input(legacyCsv,'legacy-negative.csv'));await until(()=>journal.get().id==='file:legacy-negative.csv'&&!replay.on());await pick('log');await p.evaluate(()=>replay.seek(1));await until(()=>state.source==='replay'&&state.frame.rpm===2345);assert.deepEqual(await p.evaluate(()=>[state.run,state.frame.ecuRpm]),['',null])
  ok('replacing a same-name CSV resets old replay cursor and takes rows exclusively from the new file')
  await p.evaluate(()=>{replay.stop();journal.toLive()});await until(owner=>state.source==='virtual'&&state.diagOwner===owner,a)
  await pick('diag');await p.click('[data-panel=faults]')
  let requested,release;const received=new Promise(r=>requested=r),held=new Promise(r=>release=r)
  await p.route('**/api/job/7*',async r=>{requested(new URL(r.request().url()).searchParams.get('owner'));await held;return r.fulfill({json:{id:7,status:'READ',raw:'status=READ payload=',ident:['STALE-FIXTURE-DO-NOT-SHOW'],owner:a}})})
  await p.click('#check');assert.equal(await received,a)
  // Stop/reopen the same actual stock image before the captured response returns.
  await p.evaluate(async()=>apply(await api('ecu/stop',{})));await until(()=>state.source==='none'&&!state.diagOwner);assert.equal((await backend()).diag,false)
  await p.evaluate(async()=>apply(await api('diag/start',{})));await until(()=>state.source==='virtual'&&state.diagOwner&&state.diagOwner!==undefined)
  const second=(await backend()).diagOwner;assert.match(second,/^[0-9a-f]{32}$/);assert.notEqual(second,a)
  // The stale HTTP request is also rejected at the server; the route is removed
  // after releasing its deliberately pending fixture.
  release();await p.waitForTimeout(500);await p.unroute('**/api/job/7*')
  assert(!/Ошибок нет:|STALE-FIXTURE/.test(await p.locator('#dtc').innerText()),'stale fault result shown in replacement owner')
  assert(!/payload=|STALE-FIXTURE/.test(await p.locator('#wire').textContent()),'stale wire visible')
  const denied=await p.evaluate(owner=>api('job/7?owner='+owner,{}).then(()=>false,e=>e.message),a);assert.match(denied,/Сеанс диагностики сменился/)
  const again=await p.evaluate(owner=>api('job/1?owner='+owner,{}),second);assert.equal(again.owner,second);assert.equal(again.status,'OK')
  ok('real same-profile stop/restart rotates owner, blocks old requests and discards delayed old response')
  await p.evaluate(async()=>apply(await api('ecu/stop',{})));await until(()=>state.source==='none'&&!state.diagOwner)
  // Actual different stock file is loaded only for file mode, never started.
  await p.setInputFiles('#openFile',require('node:path').join(__dirname,'../../../firmware/blocks/403.bin'));await until(()=>state.file.block.id==='403')
  assert.equal((await backend()).diagOwner,'');assert.equal(await p.evaluate(()=>state.source),'none')
  assert.deepEqual(errors,[]);ok('different stock file opens with no diagnostic owner or leftover session')
 }finally{await b.close();srv.kill()}
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
