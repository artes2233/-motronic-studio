// Actual public archive files, through the ordinary opener. No worker runs.
// The old main Workshop17 experiment must not confer a diagnostic capability.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto')
const [archive]=process.argv.slice(2)
assert(archive,'archive directory required')
const inputs=[
 ['0261200172/BMW E30 320i 129HP 0261200172 355518.bin','m13_6c_172_5518','02f3832d89e780c97d0e58de98da9500c5f545738dd262e4de8f78f39c9bb51f',false],
 ['0261203282/0261203282_1267357626_5A44_BMW_318i.bin','m17_590','f257ee9b16264f5564029df5796e33318e33902066f9e40261eee9a72529cf11',true],
 ['Прочее/старый дамп без ID/277check.BIN','m17_277b','31b3e1ecc69f2d3bf84f34e9c116440b125f85a58c51a738f91896edb1c408d6',false],
 ['M5.2 661/KAT.BIN','m17_660','92307b09c3573b0b95fc925ecdabf13f4f28b5baa5565bf2eaed80a31c417daf',false],
].map(([f,id,sha,bench])=>{const data=fs.readFileSync(path.join(archive,f));assert.equal(crypto.createHash('sha256').update(data).digest('hex'),sha);return{f,id,data,bench}})
;(async()=>{
 const srv=require('./server.cjs')(),url=await new Promise((resolve,reject)=>{srv.stdout.once('data',d=>resolve(String(d).trim()));srv.once('exit',c=>reject(Error('server '+c)))})
 const b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:900},acceptDownloads:true}),errors=[];p.on('pageerror',e=>errors.push(e.message))
 const until=async(fn,arg)=>{const end=Date.now()+20000;do{if(await p.evaluate(fn,arg))return;await new Promise(r=>setTimeout(r,40))}while(Date.now()<end);throw Error('Browser condition timed out: '+String(fn))}
 try{
  await p.goto(url);await p.waitForSelector('#grid td')
  for(const {f,id,data,bench} of inputs){
   const name=path.basename(f)
   await p.setInputFiles('#openFile',{name,mimeType:'application/octet-stream',buffer:data})
   await until(([n,i])=>state.file?.source===n&&state.file.block.id===i&&block.id===i,[name,id])
   const before=await p.evaluate(()=>api('state'))
   assert.equal(before.file.block.diag,false);assert.equal(before.file.block.bench,bench)
   assert.equal(before.source,'none');assert.equal(before.diagOwner,'');assert.equal(before.frame,null)
   // Call only the ordinary named diagnostic start and identity function. They
   // must fail by profile before any worker is initialized, even for a bench-capable file.
   const result=await p.evaluate(async()=>{
    const tryApi=async n=>{try{await api(n,{});return 'UNEXPECTED SUCCESS'}catch(e){return e.message}}
    return {start:await tryApi('diag/start'),ident:await tryApi('job/6'),state:await api('state')}
   })
   assert.match(result.start,/Диагностика для .* ещё не сделана/,JSON.stringify({id,error:result.start}))
   assert.match(result.ident,/Диагностика для .* ещё не сделана/)
   assert.equal(result.state.source,'none');assert.equal(result.state.diagOwner,'');assert.equal(result.state.frame,null);assert.equal(result.state.seq,before.seq)
   // Even a stale/hidden UI control must not issue a diagnostic request for this profile.
   if(id==='m17_590'){await p.click('[data-page=engine]');assert((await p.evaluate(()=>gateOf('engine').join(' '))).includes('M42 B18'));assert(!(await p.evaluate(()=>gateOf('engine').join(' '))).includes('рядной шестёрки'))}
   await p.click('[data-page=diag]');await until(()=>!!gateOf('diag'))
   let sent=0;await p.route('**/api/diag/start',r=>{sent++;return r.abort()})
   await p.route('**/api/job/**',r=>{sent++;return r.abort()})
   await p.evaluate(()=>{document.querySelector('#dgIgn').click();document.querySelector('[data-panel=faults]').click();document.querySelector('#check').click()})
   await p.waitForTimeout(250);assert.equal(sent,0)
   await p.unroute('**/api/diag/start');await p.unroute('**/api/job/**')
   assert(await p.evaluate(()=>document.querySelector('#diagPanel').inert&&document.querySelector('#dgIgn').hidden))
   assert.equal(await p.evaluate(()=>document.querySelector('#dgLink').textContent),'Диагностика недоступна')
   const [dl]=await Promise.all([p.waitForEvent('download'),p.click('#save')]);assert.deepEqual(fs.readFileSync(await dl.path()),data)
   console.log('PASS actual '+id+': diagnostics unavailable, no worker, explicit UI/backend rejection, exact export')
  }
  // Existing qualified stock profile continues to offer the ignition/read panel.
  const stock=fs.readFileSync(path.join(__dirname,'../../../firmware/7951/7951.bin'))
  await p.setInputFiles('#openFile',{name:'7951-stock.bin',mimeType:'application/octet-stream',buffer:stock})
  await until(()=>state.file?.source==='7951-stock.bin'&&state.file.block.id==='7951'&&block.id==='7951')
  await p.click('[data-page=diag]');await until(()=>state.file.block.diag&&!gateOf('diag')&&!document.querySelector('#dgIgn').hidden)
  assert.equal((await p.evaluate(()=>api('state'))).source,'none')
  assert.deepEqual(errors,[])
  console.log('PASS qualified 7951 diagnostic entry restored, no start in this file-only test')
 }finally{await b.close();srv.kill()}
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
