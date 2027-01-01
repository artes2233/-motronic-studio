// RAW inspector on the same File panel and loopback endpoint used by the desktop.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),path=require('path'),fs=require('fs'),assert=require('assert/strict'),crypto=require('crypto')
const sha=d=>crypto.createHash('sha256').update(d).digest('hex')
;(async()=>{
 const srv=require('./server.cjs')(),url=await new Promise((resolve,reject)=>{srv.stdout.once('data',d=>resolve(String(d).trim()));srv.once('error',reject);srv.once('exit',c=>reject(Error('server '+c)))})
 const b=await chromium.launch(),p=await b.newPage({viewport:{width:1440,height:900},acceptDownloads:true}),errors=[];p.on('pageerror',e=>errors.push(e.message))
 const stock=fs.readFileSync(path.join(__dirname,'../../../firmware/7951/7951.bin'))
 const open=async(name,d)=>{await p.setInputFiles('#rawFile',{name,mimeType:'application/octet-stream',buffer:d});await p.waitForFunction(s=>document.getElementById('rawInfo').textContent.includes(s),sha(d))}
 const report=()=>p.locator('#rawInfo').innerText()
 try{
  await p.goto(url);await p.waitForSelector('#grid td');const original=await p.evaluate(()=>api('state'))
  await p.click('[data-page=file]');await p.waitForSelector('#passport tr')
  const unknown=Buffer.alloc(513);for(let x=0;x<unknown.length;x++)unknown[x]=x&255
  await open('arbitrary.bin',unknown);let r=await report();assert(r.includes('513 Б')&&r.includes('UNKNOWN')&&r.includes('NOT_AVAILABLE')&&r.includes('UNAVAILABLE'),r)
  assert((await p.locator('#rawHex').textContent()).includes('00000000  00 01 02 03'))
  await p.click('#rawNext');assert((await p.locator('#rawHex').textContent()).startsWith('00000100'))
  const [dl]=await Promise.all([p.waitForEvent('download'),p.click('#rawExport')]);assert.deepEqual(fs.readFileSync(await dl.path()),unknown)
  const sized=Buffer.alloc(32768,0x6b);await open('same-size-unknown.bin',sized)
  await p.selectOption('#rawProfile','7951');await p.waitForFunction(()=>document.getElementById('rawInfo').textContent.includes('HYPOTHESIS_ONLY'))
  r=await report();assert(r.includes('UNKNOWN')&&r.includes('HYPOTHESIS_ONLY')&&r.includes('UNAVAILABLE'),r)
  await open('stock.bin',stock);r=await report();assert(r.includes('SUPPORTED_LAYOUT')&&r.includes('PASS')&&r.includes('EXACT_REFERENCE'),r)
  const bad=Buffer.from(stock);bad[0x799c]^=1;await open('bad-sum.bin',bad);r=await report();assert(r.includes('SUPPORTED_LAYOUT')&&r.includes('FAIL'),r)
  const reportDirect=await p.evaluate(()=>api('raw/inspect?profile=7951',new Uint8Array([1,2,3]),true))
  assert.equal(reportDirect.selection,'SIZE_MISMATCH');assert.equal(reportDirect.canExecute,false);assert.equal(reportDirect.canWrite,false);assert.equal(reportDirect.canTransport,false)
  assert.equal(reportDirect.readOnly,true)
  const current=await p.evaluate(()=>api('state'));assert.equal(current.file.name,original.file.name);assert.equal(current.file.block.id,original.file.block.id);assert.equal(current.file.revision,original.file.revision);assert.equal(current.live,original.live)
  await p.setViewportSize({width:1100,height:680});await p.waitForTimeout(300)
  await p.click('#rawClose');assert(await p.locator('#rawExport').isDisabled());assert.equal(await p.locator('#rawHex').textContent(),'')
  assert.deepEqual(errors,[]);console.log('PASS arbitrary bytes, typed candidate, known layout, invalid checksum, exact export, no project mutation/capability escalation')
 }finally{await b.close();srv.kill()}
})().catch(e=>{console.error(e);process.exit(1)})
