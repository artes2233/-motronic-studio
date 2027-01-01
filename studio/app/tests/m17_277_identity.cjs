// Exact 277 read-only qualification, through the ordinary open API/UI and RAW.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),fs=require('fs'),assert=require('assert/strict'),crypto=require('crypto')
const hash=d=>crypto.createHash('sha256').update(d).digest('hex')
const [earlyPath,latePath,controlPath,modern276Path]=process.argv.slice(2)
const early=fs.readFileSync(earlyPath),late=fs.readFileSync(latePath),control=fs.readFileSync(controlPath),modern276=fs.readFileSync(modern276Path)
const expected=['d13b0e7bcdae56a0f5c18e19eb80624a32958d0dd4d1de5ad80ea5acd634efd3','31b3e1ecc69f2d3bf84f34e9c116440b125f85a58c51a738f91896edb1c408d6','c02ae83ed77a1f896307edce297d445ae7ae023e96bc4a4da0a0036840e02193','72301f00ce698c4cada0cfe596b417c91c37dc6aff6c468c809a18ebe475c918']
assert.deepEqual([early,late,control,modern276].map(hash),expected)
;(async()=>{
 const srv=require('./server.cjs')(),url=await new Promise((resolve,reject)=>{srv.stdout.once('data',d=>resolve(String(d).trim()));srv.once('error',reject);srv.once('exit',c=>reject(Error('server '+c)))})
 const b=await chromium.launch(),p=await b.newPage({viewport:{width:1440,height:900},acceptDownloads:true}),errors=[];p.on('pageerror',e=>errors.push(e.message))
 const open=async(name,d,id)=>{await p.setInputFiles('#openFile',{name,mimeType:'application/octet-stream',buffer:d});await p.waitForFunction(n=>fileName.textContent===n,name);await p.waitForFunction(id=>document.body.dataset.block===id,id)}
 try{
  await p.goto(url);await p.waitForSelector('#grid td')
  for(const [name,d,id,sw,bmw] of [['early277.std',early,'m17_277_7982','1267357982','1247851'],['late277.bin',late,'m17_277b','1267358592',null]]){
   await open(name,d,id)
   const state=await p.evaluate(()=>api('state')), passport=await p.evaluate(()=>api('passport'))
   assert.equal(state.file.block.id,id);assert.equal(state.file.block.bench,id==='m17_277_7982');assert.equal(state.file.block.diag,false);assert.equal(state.file.block.tune,null);assert.deepEqual(state.file.block.carBauds,[])
   assert.equal(passport.hw,'0261203277');assert.equal(passport.sw,sw);if(bmw)assert.equal(passport.bmw,bmw);assert.equal(passport.sumsBad,0)
   await p.click('[data-page=file]');await p.waitForFunction(s=>document.getElementById('passport').textContent.includes(s),sw)
   const raw=await p.evaluate(d=>api('raw/inspect',Uint8Array.from(d),true),Array.from(d));assert.equal(raw.recognition,'SUPPORTED_LAYOUT');assert.equal(raw.detected.id,id);assert.equal(raw.reference,'EXACT_REFERENCE');assert.equal(raw.canExecute,false)
   const [dl]=await Promise.all([p.waitForEvent('download'),p.click('#save')]);assert.deepEqual(fs.readFileSync(await dl.path()),d)
  }
  await open('276control.bin',control,'m17_276');let state=await p.evaluate(()=>api('state'));assert.equal(state.file.block.bench,true)
  await open('2767981.std',modern276,'m17_276');state=await p.evaluate(()=>api('state'));assert.equal(state.file.block.bench,true)
  // Alter one ordinary calibration byte; do not correct the checksum, edit
  // security data, or execute. Header must not fall through to generic 276.
  const unsupported=Buffer.from(early);unsupported[22665]^=1
  const refusal=await p.evaluate(async d=>{try{await api('open?name=unqualified.bin',Uint8Array.from(d),true);return false}catch(e){return e.message.includes('277')}},Array.from(unsupported));assert(refusal)
  let current=await p.evaluate(()=>api('state'));assert.equal(current.file.block.id,'m17_276')
  const raw=await p.evaluate(d=>api('raw/inspect',Uint8Array.from(d),true),Array.from(unsupported))
  assert.equal(raw.recognition,'UNKNOWN');assert.equal(raw.detected,null);assert.equal(raw.headerHardware,'0261203277');assert.equal(raw.headerSoftware,'1267357982');assert.equal(raw.canExecute,false)
  await p.click('[data-page=file]');await p.setInputFiles('#rawFile',{name:'unqualified.bin',mimeType:'application/octet-stream',buffer:unsupported})
  await p.waitForFunction(s=>document.getElementById('rawInfo').textContent.includes(s),hash(unsupported))
  const shown=await p.locator('#rawInfo').innerText();assert(shown.includes('0261203277')&&shown.includes('1267357982')&&shown.includes('UNKNOWN'),shown)
  assert.deepEqual(errors,[]);console.log('PASS exact 277/SW7982 read-only bench and SW8592 read-only reference, exact download, 276/SW7914 and SW7981 retain bench; unknown 277 rejected without generic fallback, RAW header shown')
 }finally{await b.close();srv.kill()}
})().catch(e=>{console.error(e);process.exit(1)})
