// Browser regression for independent qualified read-only observations. Exact archive
// image opens in ordinary Headless; no worker is needed or executed in this test.
// Explicit response fixtures below exercise presentation only, never firmware behavior.
const fs=require('fs'),path=require('path'),assert=require('assert/strict'),crypto=require('crypto')
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),server=require('./server.cjs')
const file=process.argv[2]
;(async()=>{
 const d=fs.readFileSync(file),sha=crypto.createHash('sha256').update(d).digest('hex')
 assert.equal(sha,'50e30e78bf4af8ec78658d3a1c46cc979d68e56ee9a05e4c622abf59d5f0f530')
 const srv=server();let browser,releaseState=()=>{}
 try{
  const url=await new Promise((y,n)=>{srv.stdout.once('data',b=>y(String(b).trim()));srv.once('error',n);srv.once('exit',c=>n(Error('Headless exit '+c)))})
  browser=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{})
  const p=await browser.newPage({viewport:{width:1440,height:940}}),errors=[]
  p.on('pageerror',e=>errors.push(e.message))
  const until=async(fn,arg)=>{const end=Date.now()+60000;do{if(await p.evaluate(fn,arg))return;await new Promise(r=>setTimeout(r,40))}while(Date.now()<end);throw Error('Browser condition timed out: '+String(fn))}
  // The first asynchronous state poll can follow the completed file-open
  // response. Reproduce that ordering deterministically without altering any
  // response or letting the wait dereference an unpublished file.
  const gate=new Promise(resolve=>{releaseState=resolve})
  await p.route('**/api/state',async route=>{await gate;await route.continue()})
  await p.goto(url);await p.waitForSelector('#grid td')
  const opened=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/open')
  await p.setInputFiles('#openFile',file);assert.equal((await opened).status(),200)
  assert.equal(await p.evaluate(()=>state.file),undefined,'reproduce the initial unpublished state')
  const ready=name=>state.file?.block?.id==='m17_660'&&state.file.source===name&&state.source==='none'&&state.frame===null&&block.id==='m17_660'&&document.body.dataset.block==='m17_660'&&fileSource===name
  await Promise.all([until(ready,path.basename(file)),new Promise(resolve=>setTimeout(()=>{releaseState();resolve()},200))])
  await p.unroute('**/api/state')
  console.log('PASS completed exact file and catalogue wait with first real state response delayed')
  // Real HTTP status when no worker is present: cannot mint any data.
  const real=await p.evaluate(()=>api('m173/cpu',{}))
  assert.equal(real.status,'UNAVAILABLE');assert.equal(real.reason,'WORKER_UNAVAILABLE')
  await p.click('[data-page=tune]');await p.click('#m173Addr summary')
  await p.click('#m173Probe');await until(()=>!document.querySelector('#m173Probe').disabled)
  assert.match(await p.locator('#m173Coverage').innerText(),/WORKER_UNAVAILABLE/)
  assert.equal(await p.locator('#m173Coverage').getAttribute('data-run'),null)
  const cal=await p.evaluate(()=>api('cal')),run='0'.repeat(32),pin={edges:0,completeLow:0,zeroWidth:0,openLow:false}
  assert.equal(cal.m173Sha256,sha)
  const report={status:'OBSERVED',source:'CPU_ONLY',engine:'NOT_RUN',sha256:sha,revision:cal.revision,runId:run,instructions:12,cycles:18,stop:'EXTERNAL_OUTPUT_UNMODELED',
   mapReads:{runId:run,source:'CPU_MOVC_COVERAGE',scope:'RESET_TO_STATUS',cells:[]},
   portReads:{runId:run,source:'CPU_PIN_LATCH',scope:'RESET_TO_STATUS',s500:'UNAVAILABLE',physicalSpark:'UNAVAILABLE',p12:pin,p13:pin,p15:pin}}
  await p.evaluate(()=>{const net=window.fetch.bind(window);window.fetch=(input,...args)=>
    String(input)==='/api/m173/cpu'?Promise.resolve(new Response(JSON.stringify(window.partialM173Fixture),{headers:{'Content-Type':'application/json'}})):net(input,...args)})
  const render=async fixture=>{
   await p.evaluate(v=>{window.partialM173Fixture=v},fixture)
   await p.click('#m173Probe');await until(()=>!document.querySelector('#m173Probe').disabled)
   return p.locator('#m173Coverage').innerText()
  }
  const noMap=/Чтения ячеек CPU: нет измерения/,noPin=/Логические выходы CPU: нет измерения/,zeroMap=/Прочитано ячеек: 0/,zeroPin=/P1.2 — 0, P1.3 — 0, P1.5 — 0 полных LOW/
  let t=await render(report);assert.match(t,zeroMap);assert.match(t,zeroPin);assert.match(t,/Причина остановки: .*EXTERNAL_OUTPUT_UNMODELED/);assert.match(t,/Двигатель не запускался/)
  t=await render({...report,mapReads:null});assert.match(t,noMap);assert.match(t,zeroPin);assert.doesNotMatch(t,zeroMap)
  t=await render({...report,portReads:null});assert.match(t,zeroMap);assert.match(t,noPin);assert.doesNotMatch(t,zeroPin)
  t=await render({...report,mapReads:{...report.mapReads,runId:'1'.repeat(32)},portReads:{...report.portReads,p12:{...pin,edges:1}}});assert.match(t,noMap);assert.match(t,noPin)
  t=await render({...report,mapReads:{...report.mapReads,cells:[{body:1,index:0}]}});assert.match(t,noMap);assert.match(t,zeroPin);assert.equal(await p.locator('#m173Coverage button').count(),0)
  for(const bad of [{...report,sha256:'1'.repeat(64)},{...report,revision:cal.revision+1},{...report,stop:'UNKNOWN'},{...report,cycles:-1}]){
   t=await render(bad);assert.match(t,/Нет измерения CPU/);assert.doesNotMatch(t,zeroMap);assert.doesNotMatch(t,zeroPin);assert.equal(await p.locator('#m173Coverage').getAttribute('data-run'),null)
  }
  assert.deepEqual(await p.evaluate(()=>[state.source,state.frame,livePoint()]),['none',null,null])
  assert.deepEqual(errors,[])
  console.log('PASS real no-worker API; independent MOVC/P1 fixtures, measured zero versus unavailable, stop reason, malformed/foreign data rejected, no live frame')
 }finally{releaseState();if(browser)await browser.close();srv.kill()}
})().catch(e=>{console.error(e);process.exitCode=1})
