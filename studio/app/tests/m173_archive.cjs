// Normal Studio file UI. Public pinned archive BIN only; fabricated small MOVC parser fixture
// is explicitly not an ECU measurement. Never invoke m173/cpu, worker or ECU transport.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto')
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),server=require('./server.cjs')
;(async()=>{
 const file=process.argv[2],bytes=fs.readFileSync(file),sha=crypto.createHash('sha256').update(bytes).digest('hex'),run='2'.repeat(32)
 assert.equal(sha,'92307b09c3573b0b95fc925ecdabf13f4f28b5baa5565bf2eaed80a31c417daf')
 const srv=server();let browser
 try{
  const url=await new Promise((ok,no)=>{srv.stdout.once('data',b=>ok(String(b).trim()));srv.once('exit',code=>no(Error('server exited '+code)))})
  browser=await chromium.launch(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']}:{})
  const p=await browser.newPage({viewport:{width:1440,height:940},acceptDownloads:true}),errors=[],forbidden=[]
  p.on('pageerror',e=>errors.push(e.message))
  p.on('request',r=>{if(r.method()!=='GET'&&/\/api\/(?:m173|ecu\/|car\/|diag\/|bench\/|write|patch)/.test(r.url()))forbidden.push(r.url())})
  const until=async(fn,arg)=>{const end=Date.now()+30000;do{if(await p.evaluate(fn,arg))return;await new Promise(r=>setTimeout(r,50))}while(Date.now()<end);throw Error('Browser condition timed out: '+String(fn))}
  await p.goto(url);await until(()=>state.file?.block?.id)
  assert.equal(await p.locator('#m173ArcPanel').isVisible(),false)
  const open=async(f,block)=>{const response=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/open');await p.setInputFiles('#openFile',f);assert.equal((await response).status(),200);await until(b=>state.file?.block.id===b&&document.body.dataset.block===b,block)}
  await open(file,'m17_660');await p.click('[data-page=tune]');await p.click('#m173Addr summary')
  await p.click('#m173ArcPanel summary');await until(()=>!document.getElementById('m173ArcOpen').disabled)
  const m=await p.evaluate(()=>maps.find(m=>m.rows>3&&m.cols>3)),i=m.cols+2,a=m.addr+i
  const input=(opts={})=>({name:'parser-fixture.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify({format:'motronic-movc-archive-v1',source:'CPU_MOVC_ARCHIVE',block:'m17_660',tickUnit:'cpu-cycle-index',sha256:sha,run,trace:'MOVC1 2000001 3\n0 10 '+a+'\n40000 10 '+(a+1)+'\n1999999 11 21284',...opts}))})
  await p.setInputFiles('#m173ArcFile',input());await until(()=>document.querySelector('#m173ArcStatus').textContent.includes('не проверен'))
  assert.equal(await p.evaluate(()=>[map.id,...[...document.querySelectorAll('#grid td.archive173')].map(t=>V.idx(+t.dataset.r,+t.dataset.c))].join(',')),m.id+','+i)
  await p.click('#mapMore summary');await p.click('#swap');await p.locator('#mapMore').evaluate(e=>e.open=false)
  assert.deepEqual(await p.evaluate(()=>[...document.querySelectorAll('#grid td.archive173')].map(t=>V.idx(+t.dataset.r,+t.dataset.c))),[i])
  await p.locator('#m173ArcWindow').evaluate(e=>{e.value=1;e.dispatchEvent(new Event('input'))})
  assert.deepEqual(await p.evaluate(()=>[...document.querySelectorAll('#grid td.archive173')].map(t=>V.idx(+t.dataset.r,+t.dataset.c))),[i+1])
  assert.match(await p.locator('#m173ArcTime').innerText(),/40000–79999 индексов циклов CPU/)
  await p.selectOption('#m173ArcMaps','extra-5324');assert.match(await p.locator('#m173ArcDetail').innerText(),/0x5324 × 1/)
  assert.equal(await p.locator('#grid td.archive173').count(),0)
  await p.locator('#m173ArcDetail button').first().click();assert.match(await p.locator('#m173Result').innerText(),/ячейка 1 из 5/)
  const dl=p.waitForEvent('download');await p.click('#m173ArcCSV');const d=await dl
  assert.match(fs.readFileSync(await d.path(),'utf8'),/CPU_MOVC_ARCHIVE,USER_IMPORTED_UNVERIFIED/);assert.equal(d.suggestedFilename(),'MOVC_archive_'+run+'.csv')
  for(const x of [{sha256:'a'.repeat(64)},{source:'LIVE'},{tickUnit:'ms'},{trace:'MOVC1 2000001 2\n0 10 '+a}]){
   await p.setInputFiles('#m173ArcFile',input(x));await until(()=>/не относится|Неверный/.test(document.querySelector('#m173ArcStatus').textContent))
   assert.equal(await p.locator('#m173ArcInspect').isVisible(),false);assert.equal(await p.locator('#grid td.archive173').count(),0)
  }
  await p.setInputFiles('#m173ArcFile',input());await until(()=>!document.querySelector('#m173ArcInspect').hidden)
  assert.deepEqual(await p.evaluate(()=>[state.source,state.frame,livePoint(),!!document.querySelector('#mapList .live')]),['none',null,null,false])
  const exported=await p.evaluate(async()=>Array.from(new Uint8Array(await(await fetch('/api/save/original?k='+KEY)).arrayBuffer())))
  assert.deepEqual(Buffer.from(exported),bytes)
  await open(path.join(__dirname,'../../../firmware/7951/7951.bin'),'7951')
  assert.equal(await p.locator('#m173ArcPanel').isVisible(),false);assert.equal(await p.locator('#grid td.archive173').count(),0)
  assert.deepEqual(forbidden,[]);assert.deepEqual(errors,[])
  console.log('PASS normal Studio offline M173: pinned BIN, 219th reference, actual cell marks after transpose, windows, CSV download, malformed/foreign/source rejection, reload clears, original unchanged, 0 worker/transport requests')
 }finally{if(browser)await browser.close();srv.kill()}
})().catch(e=>{console.error(e);process.exitCode=1})
