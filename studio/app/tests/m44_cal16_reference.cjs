// Two real published standalone 16 KiB reads. Nothing is joined to, executed from, or saved over a full image.
const fs=require('fs'),path=require('path'),assert=require('assert/strict'),crypto=require('crypto')
const root=path.resolve(process.argv[2]||'.'),sha=d=>crypto.createHash('sha256').update(d).digest('hex')
const cases=[
 ['34','7548921b1a714ce4eacc2c290f49807a07504daa3590755fd972d66fce3dfb1f','08773f8b02de440e06a3cb911855eb1faa1350176bc847f40ca81119bec2bfb2','0111660034008134','4FC7','72CE'],
 ['40','19b41b242d06b37c02afe789bd33407da08c86150bceac993c3e254ffdcbad69','54dd5a1da947a9850155beadc05b864024f8ec84ef5eb63afa572766bef2a82b','0111660040008106','AE6E','8A83']
].map(c=>({...{c},full:fs.readFileSync(path.join(root,'m52_'+c[0]+'.bin')),part:fs.readFileSync(path.join(root,'m52_'+c[0]+'_partial.bin'))}))
const rom23=fs.readFileSync(path.join(root,'m52_23.bin'))
assert.equal(sha(rom23),'20698906f7e56833e95459c43a99c2f9c6e92f61335a099b19549ece74fcc672')
for(const {c,full,part} of cases){assert.equal(sha(full),c[1]);assert.equal(sha(part),c[2]);assert.equal(part.length,16384);assert(full.subarray(0x8000,0xc000).equals(part))}
const ms43path=path.join(root,'ms43-cal64.bin'),ms43=fs.existsSync(ms43path)?fs.readFileSync(ms43path):null
if(ms43)assert.equal(sha(ms43),'fe0c55e36d3bea3547df84a6c6346384ffa532aa70abfb5be0daf15fdacf5541')
const descriptor=require('../data/blocks.json')
function baseline(sw,part){
 const m=structuredClone(descriptor.find(x=>x.id==='m52_'+sw).maps)
 if(part)for(const x of m){x.addr-=0x8000;for(const a of x.axes)if(a.at!==undefined)a.at-=0x8000}
 return m
}
;(async()=>{const srv=require('./server.cjs')({MOTRONIC_PORTS:'none'});try{
 const url=await new Promise((ok,no)=>{srv.stdout.once('data',d=>ok(String(d).trim()));srv.once('exit',n=>no(Error('Headless exit '+n)))}),key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1]
 const request=(p,b,bin=false)=>fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':bin?'application/octet-stream':'application/json'},body:b===undefined?undefined:bin?b:JSON.stringify(b)})
 const api=async(p,b,bin)=>{const r=await request(p,b,bin),j=await r.json();if(!r.ok)throw Error(j.error);return j},save=async()=>{const r=await request('save');assert(r.ok);return Buffer.from(await r.arrayBuffer())}
 async function verifyPartial({c,part}){
  const [sw,,hash,program,sum1,sum2]=c,id='m52_'+sw+'_cal16'
  const cal=await api('open?name=untrusted-name.bin',part,true),cat=await api('catalog'),p=await api('passport'),s=await api('state'),raw=await api('raw/inspect',part,true)
  assert.equal(cal.block,id);assert.equal(cat.id,id);assert.equal(cat.base,0x8000);assert.equal(cat.size,16384);assert.equal(cat.start,0);assert.equal(cat.end,16384);assert(cat.referenceOnly&&cat.calibrationOnly&&!cat.part)
  assert.deepEqual(cat.maps,baseline(sw,true));assert.equal(cat.maps.length,232);assert.equal(cat.shape.length,272)
  for(const t of cat.shape){const h=Buffer.from(t.hex,'hex');assert(part.subarray(t.at,t.at+h.length).equals(h))}
  for(const m of cat.maps){assert(m.addr>=0&&m.addr+m.rows*m.cols*m.bits/8<=part.length);for(const a of m.axes)if(a.at!==undefined)assert(a.at>=2&&a.at+a.raw.length<=part.length)}
  assert.equal(p.program,program);assert.equal(p.hw,'0261203667');assert(!p.sw&&!p.bmw);assert.equal(p.imageBytes,16384);assert(p.calibrationOnly&&p.file&&!p.codeKnown);assert.equal(p.code,null);assert.equal(p.part,0);assert.equal(p.sums,2);assert.equal(p.sumsBad,0)
  assert.deepEqual([cat.sums.map(t=>part.subarray(t.at,t.at+2).toString('hex').toUpperCase())],[[sum1,Buffer.from(sum2,'hex').reverse().toString('hex').toUpperCase()]])
  assert.equal(s.source,'none');assert.equal(s.frame,null);assert.equal(s.file.block.id,id);assert(!s.file.codeIsStock&&!s.file.block.bench&&!s.file.block.diag&&!s.file.block.full&&!s.file.block.carBauds.length&&!s.file.block.benchBauds.length)
  assert.equal(raw.detected.id,id);assert.equal(raw.reference,'EXACT_REFERENCE');assert.equal(raw.integrity,'PASS');assert.equal(raw.totalSums,2);assert.equal(raw.validSums,2);assert(raw.readOnly&&!raw.canWrite&&!raw.canTransport&&!raw.canExecute)
  assert(Buffer.from(cal.data,'hex').equals(part));assert.equal(cal.original,cal.data);assert.equal(cal.stock,cal.data)
  const a=cat.maps[0].addr,m={addr:a,expected:part.subarray(a,a+1).toString('hex'),next:Buffer.from([part[a]^1]).toString('hex')}
  await assert.rejects(api('write',m),/только для просмотра/);await assert.rejects(api('patch',[m]),/только для просмотра/)
  assert((await save()).equals(part));assert.equal(sha(fs.readFileSync(path.join(root,'m52_'+sw+'_partial.bin'))),hash)
  console.log('PASS standalone',id,'232 maps / 272 shapes, 2/2 CRC, no program, exact export and denied edit')
 }
 for(const test of cases){
  await verifyPartial(test) // cold app / no full of same program first
  const {c,full,part}=test,sw=c[0]
  const fullCal=await api('open?name=full.bin',full,true),fullCat=await api('catalog'),p=await api('passport')
  assert.equal(fullCal.block,'m52_'+sw);assert.deepEqual(fullCat.maps,baseline(sw,false));assert(!p.calibrationOnly&&p.imageBytes===131072);assert((await save()).equals(full))
  // Negative copies only in memory. Full cache must not turn an unknown partial into a full image.
  const altered=Buffer.from(part);altered[1234]^=1
  const swapped=Buffer.from(part);swapped.swap16()
  for(const fixture of [altered,swapped,rom23.subarray(0x8000,0xc000),Buffer.alloc(16384)]){
   const r=await request('open?name=claimed-exact.bin',fixture,true);assert.equal(r.status,400)
   assert.equal((await api('raw/inspect',fixture,true)).recognition,'UNKNOWN')
   assert.equal((await api('state')).file.block.id,'m52_'+sw);assert((await save()).equals(full))
  }
  console.log('PASS unsupported alternate, corrupted, swapped and blank 16 KiB refused with full cache populated')
  await verifyPartial(test)
 }
 if(ms43){
  const c=await api('open?name=ms43-cal64.bin',ms43,true),p=await api('passport');assert.equal(c.block,'ms43_430064_cal64');assert(p.calibrationOnly&&p.imageBytes===65536&&p.sums===2&&!p.sumsBad);assert((await save()).equals(ms43));console.log('PASS existing MS43 64 KiB standalone unchanged')
 }
 if(process.env.CHROMIUM_PATH||process.env.BROWSER_CHANNEL){
  const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),b=await chromium.launch({...process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{channel:process.env.BROWSER_CHANNEL},args:['--no-sandbox']})
  try{
   const page=await b.newPage({viewport:{width:1440,height:860},acceptDownloads:true}),errors=[];page.on('pageerror',e=>errors.push(e.message))
   await page.goto(url);await page.waitForSelector('#grid td')
   async function open(name,d,id){
    await page.setInputFiles('#openFile',{name,mimeType:'application/octet-stream',buffer:d})
    let ok=false;for(let i=0;i<150;i++){if(await page.evaluate(([n,id])=>document.getElementById('fileName').textContent===n&&document.body.dataset.block===id&&state.file?.block.id===id,[name,id])){ok=true;break}await new Promise(r=>setTimeout(r,100))}assert(ok,'ordinary browser file open '+name)
   }
   async function passport(kb){
    // open the file panel with user-facing nav, then poll without eval-based waitForFunction.
    await page.click('[data-page=file]')
    let ok=false;for(let i=0;i<100;i++){if((await page.locator('#passport').textContent()).includes('это только '+kb+' КБ калибровок')){ok=true;break}await new Promise(r=>setTimeout(r,100))}assert(ok,'wrong partial size in passport')
    assert(!(await page.locator('#partSave').isVisible()));assert(!(await page.locator('#zcSave').isVisible()))
   }
   for(const {c,full,part} of cases){
    const sw=c[0],id='m52_'+sw
    await open(id+'-full.bin',full,id)
    const view=()=>page.evaluate(()=>{let out=[];for(const m of maps.filter(m=>m.main).slice(0,6)){pick(m);out.push([m.id,m.axes.map(a=>a.raw),[...document.querySelectorAll('#grid td')].map(td=>td.textContent)])}return out})
    const before=await view()
    await open(id+'-partial.bin',part,id+'_cal16');assert.equal(await page.evaluate(()=>maps.length),232)
    assert.deepEqual(await view(),before,'UI values/axes differ full vs original partial')
    // actual map interaction shows readonly controls; no real write/transport.
    await page.evaluate(()=>{go('tune');pick(maps[0])});await page.locator('#grid td').first().click();assert(!(await page.locator('#cellBar').isVisible()));assert((await page.locator('#hint').textContent()).includes('Только просмотр'))
    const original=await page.evaluate(()=>api('cal'));await page.keyboard.press('=');const after=await page.evaluate(()=>api('cal'));assert.equal(after.data,original.data)
    await passport(16)
    const [download]=await Promise.all([page.waitForEvent('download'),page.click('#save')]);assert(fs.readFileSync(await download.path()).equals(part))
    console.log('PASS Chromium',sw,'same rendered axes/cells, locked, 16 KiB passport, byte-identical download')
   }
   if(ms43){await open('ui-ms43-cal64.bin',ms43,'ms43_430064_cal64');await passport(64);const [download]=await Promise.all([page.waitForEvent('download'),page.click('#save')]);assert(fs.readFileSync(await download.path()).equals(ms43));console.log('PASS Chromium existing 64 KiB passport/download')}
   assert.deepEqual(errors,[]);console.log('PASS no page errors')
  }finally{await b.close()}
 }
}finally{srv.kill()}})().catch(e=>{console.error('FAIL',e);process.exit(1)})
