// A project name is not a diagnostic owner. Actual stock 7951 ignition and
// read-only identification; only UI project metadata changes, no calibration or COM.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),assert=require('node:assert/strict')
;(async()=>{
 const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise((ok,no)=>{srv.stdout.once('data',d=>ok(String(d).trim()));srv.once('exit',code=>no(Error('server exited '+code)))})
 const b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:860}}),errors=[]
 p.on('pageerror',e=>errors.push(e.message))
 const until=(f,a)=>p.waitForFunction(f,a,{timeout:20000})
 let release
 try{
  await p.goto(url);await until(()=>state.file?.block.id==='7951'&&state.source==='none')
  assert.equal(await p.evaluate(()=>state.file.project),null)
  await p.click('[data-page=diag]');await p.click('#dgIgn');await until(()=>state.source==='virtual'&&state.diagOwner&&state.frame)
  const owner=await p.evaluate(()=>state.diagOwner)
  await p.click('[data-panel=ident]')
  let seen,held=new Promise(r=>release=r),got=new Promise(r=>seen=r)
  await p.route('**/api/job/1?*',async r=>{const response=await r.fetch(),j=await response.json();seen(j);await held;await r.fulfill({response,json:j})})
  await p.locator('#diagPanel button.primary').click()
  const actual=await got;assert.equal(actual.status,'OK');assert.equal(actual.owner,owner)
  // Real project rename automatically creates a saved project. The stock ECU
  // stays connected and the previously requested reply remains its own.
  await p.evaluate(()=>{prName.value='Диагностика: имя проекта';prName.dispatchEvent(new Event('change'))})
  await until(()=>!!state.file.project)
  assert.equal(await p.evaluate(()=>state.diagOwner),owner)
  release();await p.waitForTimeout(1000);await p.unroute('**/api/job/1?*')
  const info=await p.locator('#diagInfo').textContent(),ident=await p.locator('#identTable').innerText()
  assert(ident.includes('0261200405')&&ident.includes('1267357951'),JSON.stringify({info,ident}))
  assert.equal(info,'Готово.')
  assert.deepEqual(errors,[])
  console.log('PASS actual same-owner response survives initial project creation and metadata update')
 }finally{release?.();await b.close();srv.kill()}
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
