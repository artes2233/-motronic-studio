// Ordinary file-only GUI acceptance. Actual public stock images and real HTTP responses;
// delaying delivery tests ownership, not fake ECU measurements. No worker, transport, or writes.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path')
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),server=require('./server.cjs')
const images={
 '7951':fs.readFileSync(path.join(__dirname,'../../../firmware/7951/7951.bin')),
 '413':fs.readFileSync(path.join(__dirname,'../../../firmware/blocks/413.bin'))
}
;(async()=>{
 const srv=server();let browser
 try{
  const url=await new Promise((ok,no)=>{srv.stdout.once('data',b=>ok(String(b).trim()));srv.once('exit',code=>no(Error('server exited '+code)))})
  browser=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{})
  const p=await browser.newPage({viewport:{width:1440,height:900},acceptDownloads:true}),errors=[],forbidden=[]
  p.on('pageerror',e=>errors.push(e.message))
  p.on('request',r=>{if(r.method()!=='GET'&&/\/api\/(?:ecu\/|car\/|diag\/|bench\/|write|patch)/.test(r.url()))forbidden.push(r.url())})
  const until=async(fn,arg)=>{const end=Date.now()+30000;do{if(await p.evaluate(fn,arg))return;await new Promise(r=>setTimeout(r,40))}while(Date.now()<end);throw Error('Browser condition timed out: '+String(fn))}
  const blob=(block,name)=>({name,mimeType:'application/octet-stream',buffer:images[block]})
  const open=async(block,name)=>{
   const response=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/open')
   await p.setInputFiles('#openFile',blob(block,name));assert.equal((await response).status(),200)
   await until(([id,n])=>document.body.dataset.block===id&&state.file?.source===n,[block,name])
   await p.click('[data-page=file]')
  }
  const compare=async(block,name)=>{const r=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/other');await p.setInputFiles('#cmpFile',blob(block,name));assert.equal((await r).status(),200)}
  const chosen=()=>p.locator('#cmpWith').inputValue(),option=()=>p.locator('#cmpWith option[value=other]').count(),
        label=()=>p.locator('#cmpWith option[value=other]').textContent()
  const hold=async(pathname)=>p.evaluate(pathname=>{
   window.holdTarget=pathname;window.holdReady=false;window.releaseHeld=null
   if(!window.origFileFetch){
    window.origFileFetch=window.fetch.bind(window)
    window.fetch=async(...args)=>{const target=typeof args[0]==='string'?new URL(args[0],location.href).pathname:'',matches=target===window.holdTarget
     if(matches)window.holdTarget=null
     const rsp=await window.origFileFetch(...args)
     if(matches){await rsp.clone().arrayBuffer();await new Promise(resolve=>{window.releaseHeld=resolve;window.holdReady=true})}
     return rsp
    }
   }
  },pathname)
  const delivered=()=>until(()=>window.holdReady)
  const release=async()=>p.evaluate(async()=>{window.releaseHeld();await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))})
  const none=async()=>{assert.equal(await chosen(),'orig');assert.equal(await option(),0)}
  const original=async(block)=>{const data=await p.evaluate(async()=>Array.from(new Uint8Array(await(await fetch('/api/save/original?k='+KEY)).arrayBuffer())));assert.deepEqual(Buffer.from(data),images[block]);assert.deepEqual(await p.evaluate(()=>[state.source,state.frame]),['none',null])}

  await p.goto(url);await until(()=>state.file?.block?.id)
  await open('7951','file-a.bin')
  // A real response from A arrives after opening B of different layout.
  await hold('/api/other');await compare('7951','late-from-a.bin');await delivered()
  await open('413','file-b.bin');await release();await none();await original('413')
  console.log('PASS foreign profile late compare ignored')
  // Exact same layout/bytes but a different opened project; name must not be attached to new one.
  await hold('/api/other');await compare('413','late-same-profile.bin');await delivered()
  await open('413','file-b-second-project.bin');await release();await none();await original('413')
  console.log('PASS same-profile late compare ignored after project switch')
  // Later user selection wins even when earlier response is released last.
  await hold('/api/other');await compare('413','older-selection.bin');await delivered()
  await compare('413','newer-selection.bin');await until(()=>document.querySelector('#cmpWith option[value=other]')?.textContent.includes('newer-selection'))
  await release();assert.equal(await chosen(),'other');assert((await label()).includes('newer-selection'))
  console.log('PASS most recent comparison selection wins')
  await hold('/api/other');await compare('413','cancelled-selection.bin');await delivered()
  await p.selectOption('#cmpWith','orig');await release();assert.equal(await chosen(),'orig')
  assert((await label()).includes('newer-selection'))
  console.log('PASS explicit original choice cancels pending comparison')

  // Current comparison cannot silently survive even an identical layout in a new project.
  await open('413','file-b-third-project.bin');await none()
  // The original history point belongs to the original project; delayed response must not become another project's A/B target.
  await p.evaluate(()=>api('history/add?text=acceptance-only-point',{}))
  await p.click('[data-page=file]');await until(()=>[...document.querySelectorAll('#history li button')].some(b=>b.textContent==='Сравнить'))
  await hold('/api/history/cal')
  const response=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/history/cal')
  await p.locator('#history button',{hasText:'Сравнить'}).first().click();assert.equal((await response).status(),200);await delivered()
  await open('7951','file-a-second-project.bin');await release();await none();await original('7951')
  console.log('PASS history comparison cannot cross project owner')
  // Hold a passport response from A, let the real B response finish, then deliver A last.
  await hold('/api/passport');await p.click('[data-page=tune]');await p.click('[data-page=file]');await delivered()
  await open('413','file-b-passport.bin')
  await until(()=>document.querySelector('#passport').textContent.includes('0261200413'))
  await release();assert((await p.locator('#passport').innerText()).includes('0261200413'));assert((await p.locator('#passport').innerText()).includes('file-b-passport.bin'))
  console.log('PASS delayed passport cannot overwrite new profile')

  // Actual wall-clock duration, multiple successful open/compare/export cycles with no native source.
  const start=Date.now();let rounds=0
  do{
   const block=rounds%2?'413':'7951'
   await open(block,'long-session-'+block+'.bin');await none()
   await compare(block,'reference-'+block+'.bin');await until(n=>document.querySelector('#cmpWith option[value=other]')?.textContent.includes(n),'reference-'+block)
   assert.equal(await chosen(),'other');await original(block)
   rounds++
   if(Date.now()-start<60000)await p.waitForTimeout(1000)
  }while(Date.now()-start<60000||rounds<6)
  assert(rounds>=6&&Date.now()-start>=60000)
  assert.deepEqual(forbidden,[]);assert.deepEqual(errors,[])
  console.log('PASS '+rounds+' actual file/compare/export round trips over '+((Date.now()-start)/1000).toFixed(1)+' s; no source/worker/transport')
 }finally{if(browser)await browser.close();srv.kill()}
})().catch(e=>{console.error('FAIL',e);process.exitCode=1})
