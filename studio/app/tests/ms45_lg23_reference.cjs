// Exact public LG23 example through normal file API, not an ECU/engine test.
const fs=require('node:fs'),assert=require('node:assert/strict'),crypto=require('node:crypto')
const ID='ms45_4570lg23_ref',SHA='45fab3b0c6c2aa09ba783d2e6cd59be63c973f55d32f99f9d24e1e1e75fef653'
const file=fs.readFileSync(process.argv[2]||process.env.MS45_LG23_ROM)
assert.equal(file.length,1048576); assert.equal(crypto.createHash('sha256').update(file).digest('hex'),SHA)
const head='ms45_lg23.bin',bad=Buffer.from(file);bad[0]^=1
const start=async()=>{const srv=require('./server.cjs')();const url=await new Promise((r,j)=>{srv.stdout.once('data',d=>r(String(d).trim()));srv.once('error',j);srv.once('exit',c=>j(Error('server '+c)))});return{srv,url}}
;(async()=>{
 const {srv,url}=await start()
 try{
  const html=await(await fetch(url)).text(),key=html.match(/studio-key" content="([^"]+)/)[1]
  const request=(path,body,bin=false)=>fetch(url+'/api/'+path,{method:body===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':bin?'application/octet-stream':'application/json'},body:body===undefined?undefined:bin?body:JSON.stringify(body)})
  const api=async(...a)=>{const r=await request(...a);assert.equal(r.ok,true,JSON.stringify(await r.clone().json()));return r.json()}
  const reject=async(...a)=>assert((await request(...a)).status>=400,a[0])
  await api('open?name='+head,file,true);let s=await api('state')
  assert.equal(s.file.block.id,ID);assert.equal(s.source,'none');assert.equal(s.file.codeIsStock,false)
  const b=s.file.block;assert.equal(b.bench,false);assert.equal(b.diag,false);assert.deepEqual(b.carBauds,[]);assert.deepEqual(b.benchBauds,[])
  const passport=await api('passport');assert.equal(passport.program,'4570LG23S0OI6M');assert.equal(passport.codeKnown,false);assert.equal(passport.code,null);assert.equal(passport.referenceExact,true);assert.equal(passport.checksumEvidence,'PARTIAL_CHECKSUM_EVIDENCE');assert.equal(passport.sums,1);assert.equal(passport.sumsBad,0);assert.equal(passport.sumStored,'987D2455')
  const cat=await api('catalog');assert.equal(cat.id,ID);assert(cat.referenceOnly);assert.equal(cat.sums.length,1);assert.equal(cat.maps.length,3)
  const cal=await api('cal');assert.equal(cal.start,0x40000);const data=Buffer.from(cal.data,'hex')
  for(const m of cat.maps){
   const len=m.rows*m.cols*m.bits/8;assert(data.subarray(m.addr-cal.start,m.addr-cal.start+len).equals(file.subarray(m.addr,m.addr+len)))
   for(const a of m.axes.filter(a=>a.at!==undefined)){assert.equal(a.raw.length,a.at===0x51A60?20:16);assert.deepEqual(a.raw,Array.from({length:a.raw.length},(_,i)=>file.readUInt16BE(a.at+i*2)))}
  }
  assert.deepEqual(cat.maps.map(m=>[m.addr,m.rows,m.cols]),[[0x4619c,20,16],[0x4605c,20,16],[0x41a80,1,1]])
  const raw=await api('raw/inspect?profile='+ID,file,true);assert.equal(raw.recognition,'SUPPORTED_LAYOUT');assert.equal(raw.detected.id,ID);assert.equal(raw.selection,'MATCHES_LAYOUT');assert.equal(raw.integrity,'PARTIAL_CHECKSUM_EVIDENCE');assert.equal(raw.reference,'EXACT_REFERENCE');assert.equal(raw.validSums,1);assert.equal(raw.totalSums,1);assert.equal(raw.canExecute,false);assert.equal(raw.canWrite,false);assert.equal(raw.canTransport,false)
  const rawBad=await api('raw/inspect?profile='+ID,bad,true);assert.equal(rawBad.recognition,'UNKNOWN');assert.equal(rawBad.selection,'HYPOTHESIS_ONLY')
  await reject('open?name=mutated.bin',bad,true);await reject('open?name=partial.bin',file.subarray(0x40000,0x5d000),true)
  await reject('write',{addr:0x4619c,expected:file.subarray(0x4619c,0x4619d).toString('hex'),next:'00'})
  await reject('patch',[{addr:0x41a80,expected:'00fa',next:'00fb'}])
  await reject('ecu/start?coolant=80&baud=0',{});await reject('car/start?port=COM1&baud=0',{});await reject('zerocal?baud=31250')
  s=await api('state');assert.equal(s.file.block.id,ID);assert.equal(s.source,'none');assert.equal(s.file.undo,false)
  const other=await api('other?name=exact.bin',file,true);assert.equal(other.data,cal.data)
  const saved=await request('save');assert(saved.ok);assert(Buffer.from(await saved.arrayBuffer()).equals(file))
  console.log('PASS API: exact external 1 MiB, 3 entries, 1 qualified CRC, immutable export, partial/modified/write/start/transport refused')
  if(process.env.PLAYWRIGHT){
   const {chromium}=require(process.env.PLAYWRIGHT)
   const browser=await chromium.launch(),p=await browser.newPage({viewport:{width:1440,height:860},acceptDownloads:true}),errors=[]
   p.on('pageerror',e=>errors.push(e.message))
   try{
    await p.goto(url);await p.waitForFunction(()=>document.body.dataset.block==='ms45_4570lg23_ref')
    for(const m of cat.maps){
     await p.evaluate(id=>{openGroups.clear();pick(maps.find(m=>m.id===id))},m.id)
     assert.equal(await p.locator('#grid td').count(),m.rows*m.cols)
     const actual=await p.locator('#grid td').allTextContents()
     assert(actual.every(x=>x!==''&&Number.isFinite(+x)),JSON.stringify(actual.slice(0,10)))
     const want=Array.from({length:m.rows*m.cols},(_,i)=>+(m.bits===16?file.readUInt16BE(m.addr+i*2)*m.scale.k+m.scale.b:file[m.addr+i]*m.scale.k+m.scale.b).toFixed(m.scale.dec))
     assert.deepEqual(actual.map(Number),want)
     await p.locator('#grid td').first().click();assert(await p.locator('#cellBar').isHidden())
    }
    await p.click('[data-page=file]');await p.waitForFunction(()=>document.getElementById('passport').textContent.includes('MO3/RSA'))
    assert((await p.locator('#passport').innerText()).includes('заводское происхождение не доказано'))
    await p.click('[data-page=tune]')
    const [dl]=await Promise.all([p.waitForEvent('download'),p.click('#save')]);assert(fs.readFileSync(await dl.path()).equals(file))
    assert.deepEqual(errors,[]);console.log('PASS Chromium: all 641 rendered values exact, edit tools hidden, honest passport, byte-exact download')
   }finally{await browser.close()}
  }
 }finally{srv.kill()}
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
