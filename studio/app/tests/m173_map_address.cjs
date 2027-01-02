// Full stock files are supplied by CI from a pinned archive, not fixtures or EWS variants.
const fs=require('fs'),path=require('path'),assert=require('assert/strict'),crypto=require('crypto')
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),server=require('./server.cjs')
const files=process.argv.slice(2),shas=['92307b09c3573b0b95fc925ecdabf13f4f28b5baa5565bf2eaed80a31c417daf','50e30e78bf4af8ec78658d3a1c46cc979d68e56ee9a05e4c622abf59d5f0f530','119440ac26873b94d871f5131676266c38193dd12895bccf5498c859e8df7a8c']
;(async()=>{
 assert.equal(files.length,3);const srv=server();let browser
 try{
  const url=await new Promise((y,n)=>{srv.stdout.once('data',b=>y(String(b).trim()));srv.once('error',n)})
  browser=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{})
  const p=await browser.newPage({viewport:{width:1440,height:940}}),errs=[];p.on('pageerror',e=>errs.push(e.message));await p.goto(url);await p.waitForSelector('#grid td')
  assert.equal(await p.locator('#m173Addr').isVisible(),false)
  // Poll via the browser's evaluation API, which needs no page-side eval under strict CSP.
  const until=async(fn,arg)=>{const end=Date.now()+60000;do{if(await p.evaluate(fn,arg))return;await new Promise(r=>setTimeout(r,40))}while(Date.now()<end);throw Error('Browser condition timed out: '+String(fn))}
  const put=async(file,alias=null)=>{
   const name=alias??path.basename(file),opened=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/open');
   await p.setInputFiles('#openFile',alias?{name,mimeType:'application/octet-stream',buffer:fs.readFileSync(file)}:file);
   const http=await opened;assert.equal(http.status(),200);const result=await http.json();
   await until(([title,source])=>fileName.textContent===title&&state.file?.source===source,[result.name,name]);
  }
  const search=async(a)=>{await p.fill('#m173Hex',a);await p.click('#m173Find');return p.locator('#m173Result').innerText()}
  const runs=new Set()
  for(const file of files){
   const d=fs.readFileSync(file);assert(shas.includes(crypto.createHash('sha256').update(d).digest('hex')))
   await put(file);await p.click('[data-page=tune]');assert(!(await p.locator('#m173Addr').evaluate(e=>e.open)));assert.equal(await p.locator('#m173Result').innerText(),'')
   await p.click('#m173Addr summary');assert.equal(await p.locator('#m173Coverage').innerText(),'')
   await p.click('#m173Probe');await until(()=>!!document.querySelector('#m173Coverage').dataset.run)
   const summary=await p.locator('#m173Coverage').innerText(),tag=await p.locator('#m173Coverage').evaluate(e=>({...e.dataset}))
   assert.match(summary,/Прочитано ячеек: 0/);assert.match(summary,/12 инструкций, 18 циклов/);assert.match(summary,/Двигатель не запускался/)
   assert.match(summary,/P1.2 — 0, P1.3 — 0, P1.5 — 0 полных LOW/);assert.match(summary,/S500 \/ физическая искра: нет наблюдения/);
   assert.equal(tag.sha,crypto.createHash('sha256').update(d).digest('hex'));assert.match(tag.run,/^[0-9a-f]{32}$/);assert(!runs.has(tag.run));runs.add(tag.run)
   assert.deepEqual(await p.evaluate(()=>[state.source,state.frame,livePoint()]),['none',null,null])
   await p.click('#m173Extra')
   const cells=await p.locator('#m173Result td').allTextContents();assert.deepEqual(cells,Array.from(d.subarray(0x5324,0x5329),String))
   assert.match(await search('0x5328'),/ячейка 5 из 5/);assert.match(await search('531F'),/Ось 0x38, точка 1/);assert.match(await search('531D'),/Заголовок оси/)
   assert.match(await search('5329'),/не входит|не тело|не ячейка/);assert.match(await search('GG'),/Введите адрес/)
   // Pick a genuine multi-dimensional map, find an interior byte, select it; repeat after swapping axes.
   const m=await p.evaluate(()=>maps.find(m=>m.rows>3&&m.cols>3&&m.bits===8)),i=m.cols+2,a=m.addr+i
   for(let round=0;round<2;round++){
     const t=await search(a.toString(16));assert(t.includes(m.title)&&t.includes('RAW '+d[a]))
     await p.locator('#m173Result button').first().click()
     assert.deepEqual(await p.evaluate(()=>[map.id,V.idx(sel.r1,sel.c1),livePoint(),!!document.querySelector('#mapList .live')]),[m.id,i,null,false])
     if(round===0){await p.click('#mapMore summary');await p.click('#swap');await p.locator('#mapMore').evaluate(e=>{e.open=false})}
   }
   // Regression: a previous run's foreign source/axis data must not mint a live cell here.
   assert.deepEqual(await p.evaluate(()=>{track({source:'replay',seq:7733,run:'different',frame:{rpm:3500,uses:'FFFF'}});return [livePoint(),!!document.querySelector('#mapList .live')] }),[null,false])
   const snapshot=await p.evaluate(async()=>{const f=await fetch('/api/save?k='+KEY);return Array.from(new Uint8Array(await f.arrayBuffer()))})
   assert.deepEqual(Buffer.from(snapshot),d)
   console.log('PASS '+path.basename(file)+': ROM lookup, body/axis, transpose, five real RAW bytes, no live cursor; byte-exact export')
  }
  // An in-flight response for B cannot paint A, even if B is opened again.
  // Gate delivery of the real, fully received backend reply in the page,
  // without intercepting Chromium routing or blocking unrelated requests.
  await p.evaluate(()=>{const net=window.fetch.bind(window);window.fetch=async(...args)=>{
   const response=await net(...args);if(!String(args[0]).endsWith('/api/m173/cpu'))return response
   await response.clone().arrayBuffer();await new Promise(ok=>{window.releaseM173Test=ok});return response
  }})
  await p.click('#m173Probe');await until(()=>typeof window.releaseM173Test==='function')
  await put(files[0],'reopened-A.bin');await put(files[2],'reopened-B.bin')
  await p.evaluate(async()=>{window.releaseM173Test();await new Promise(a=>requestAnimationFrame(()=>requestAnimationFrame(a)))})
  await until(()=>!document.querySelector('#m173Probe').disabled)
  await p.click('#m173Addr summary');assert.equal(await p.locator('#m173Coverage').innerText(),'')
  assert.equal(await p.locator('#m173Coverage').getAttribute('data-run'),null)
  console.log('PASS 3 distinct CPU-only run IDs; 3 measured zeros, 0 engine frames; delayed foreign response discarded')
  assert.deepEqual(errs,[])
 } finally {if(browser)await browser.close();srv.kill()}
})().catch(e=>{console.error(e);process.exitCode=1})
