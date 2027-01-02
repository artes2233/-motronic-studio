// Exact archived 64 KiB calibration images, normal application entry point. No full ROM is reconstructed.
// Usage: node ms43_430064_partial.cjs <directory with the three archived files>
const fs=require('fs'),path=require('path'),assert=require('assert/strict'),crypto=require('crypto')
const root=process.argv[2];assert(root,'archive directory needed')
const names=['c464650r_Ca430064_Stok_Cal.bin','c464850f_Ca430064_Stok.bin','c464x53j_Ca430064_Stok_Cal.bin']
const hashes=['fe0c55e36d3bea3547df84a6c6346384ffa532aa70abfb5be0daf15fdacf5541','1809b75c5d580e0397b66c383c7a63900e76c4ee0f05586af2ff8a7f5a3fc6fd','415a26a18cd7e18bb7fdaff4176681aa982aab3bf5e57ef75bc3badbebc70102']
const sha=d=>crypto.createHash('sha256').update(d).digest('hex'),images=names.map(n=>fs.readFileSync(path.join(root,n)))
const id='ms43_430064_cal64'
;(async()=>{const srv=require('./server.cjs')({MOTRONIC_PORTS:'none'});try{
  const url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1]
  const request=(p,b,bin=false)=>fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':bin?'application/octet-stream':'application/json'},body:b===undefined?undefined:bin?b:JSON.stringify(b)})
  const api=async(p,b,bin)=>{const r=await request(p,b,bin),j=await r.json();if(!r.ok)throw Error(j.error);return j},save=async()=>{const r=await request('save');assert(r.ok);return Buffer.from(await r.arrayBuffer())}
  if(process.argv[3]){const full=fs.readFileSync(process.argv[3]);assert.equal(full.length,524288);assert.equal(sha(full),'4abc66f85c152df7209b552120a6f29dbf79cd9cfb903fa6778c4f6062915666');assert.equal((await api('open?name=stock430066.bin',full,true)).block,'ms43_430066');assert((await save()).equals(full));console.log('PASS genuine 512 KiB MS43 430066 opened before 64 KiB calibration; no binary substitution')}
  for(let i=0;i<images.length;i++){
    const d=images[i],hash=hashes[i],name=names[i];assert.equal(d.length,65536);assert.equal(sha(d),hash)
    const c=await api('open?name='+encodeURIComponent(name),d,true),s=await api('state'),p=await api('passport'),raw=await api('raw/inspect',d,true),catalog=await api('catalog')
    assert.equal(c.block,id);assert.equal(c.start,0);assert.equal(catalog.base,0x70000);assert.equal(catalog.size,65536);assert.equal(catalog.maps.length,2430);assert.equal(catalog.shape.length,594);assert(catalog.calibrationOnly&&catalog.referenceOnly&&!catalog.part)
    assert.equal(s.source,'none');assert.equal(s.file.block.id,id);assert(!s.file.codeIsStock&&!s.file.block.bench&&!s.file.block.diag);assert.deepEqual(s.file.block.carBauds,[]);assert.deepEqual(s.file.block.benchBauds,[])
    assert.equal(p.program,'430064');assert.equal(p.imageBytes,65536);assert(p.file&&p.calibrationOnly&&!p.codeKnown);assert.equal(p.code,null);assert.equal(p.part,0);assert.equal(p.sums,2);assert.equal(p.sumsBad,0)
    assert.equal(raw.detected.id,id);assert(raw.candidates.some(x=>x.id===id&&x.size===65536),'missing standalone RAW candidate');assert.equal(raw.reference,'EXACT_REFERENCE');assert.equal(raw.integrity,'PASS');assert.equal(raw.totalSums,2);assert.equal(raw.validSums,2);assert(raw.readOnly&&!raw.canWrite&&!raw.canTransport&&!raw.canExecute)
    const cal=Buffer.from(c.data,'hex');assert(cal.equals(d.subarray(0,catalog.end)));assert.equal(c.original,c.data);assert.equal(c.stock,c.data)
    for(const x of catalog.shape){const b=Buffer.from(x.hex,'hex');assert(d.subarray(x.at,x.at+b.length).equals(b),`shape ${x.at}`)}
    for(const m of catalog.maps){const n=m.rows*m.cols*m.bits/8;assert(m.addr>=0&&m.addr+n<=cal.length,`map ${m.id}`);assert(cal.subarray(m.addr,m.addr+n).equals(d.subarray(m.addr,m.addr+n)));for(const ax of m.axes)if(ax.at!==undefined){const len=ax.raw.length*(ax.enc==='word'?2:1);assert(ax.at>=0&&ax.at+len<=cal.length);assert(cal.subarray(ax.at,ax.at+len).equals(d.subarray(ax.at,ax.at+len)))}}
    const j=(i+1)%images.length,compare=await api('other?name='+encodeURIComponent(names[j]),images[j],true);assert.equal(compare.passport.imageBytes,65536);assert(compare.passport.calibrationOnly);assert(Buffer.from(compare.data,'hex').equals(images[j].subarray(0,catalog.end)))
    const a=catalog.maps[0].addr,m={addr:a,expected:d.subarray(a,a+1).toString('hex'),next:Buffer.from([d[a]^1]).toString('hex')};await assert.rejects(api('write',m),/только для просмотра/);await assert.rejects(api('patch',[m]),/только для просмотра/)
    await assert.rejects(api('ecu/start?coolant=85&baud=0',{}),/стенда ещё нет/);await assert.rejects(api('car/start?port=NO_TRANSPORT&baud=0',{}),/связи с машиной ещё нет/);await assert.rejects(api('zerocal?baud=31250'),/не поддерживает/)
    assert((await save()).equals(d));assert.equal(sha(fs.readFileSync(path.join(root,name))),hash)
    // A changed byte is a negative fixture only, never written to disk and never run.
    const changed=Buffer.from(d);changed[a]^=1;await assert.rejects(api('open?name=unknown.bin',changed,true),/только настройки|не подтверждён/);const r=await api('raw/inspect',changed,true);assert.equal(r.recognition,'UNKNOWN');assert((await save()).equals(d));assert.equal((await api('state')).file.block.id,id)
    console.log(`PASS ${name}: 64 KiB standalone, 2430 maps, 594 shapes, 2/2 sums, exact export and comparison, no full image/program/exec/write/transport, foreign hash refused`)
  }
  if(process.env.CHROMIUM_PATH){const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),b=await chromium.launch({executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']});try{
    const page=await b.newPage({viewport:{width:1440,height:860},acceptDownloads:true}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.goto(url);await page.waitForSelector('#grid td');await page.setInputFiles('#openFile',{name:names[0],mimeType:'application/octet-stream',buffer:images[0]});await page.waitForFunction(id=>document.body.dataset.block===id&&state.file?.block.id===id,id)
    assert.equal(await page.evaluate(()=>maps.length),2430);const cells=await page.evaluate(()=>{pick(maps[0]);return map.rows*map.cols});assert.equal(await page.locator('#grid td').count(),cells);await page.locator('#grid td').first().click();assert(!(await page.locator('#cellBar').isVisible()));assert((await page.locator('#hint').textContent()).includes('Только просмотр'))
    await page.keyboard.press('=');await page.waitForFunction(()=>document.getElementById('toast').textContent.includes('только для просмотра'));assert.equal(await page.locator('#fileEdits').textContent(),'')
    await page.click('[data-page=file]');await page.waitForFunction(()=>document.getElementById('passport').textContent.includes('это только 64 КБ калибровок'));assert((await page.locator('#passport').textContent()).includes('только калибровки'));assert(!(await page.locator('#partSave').isVisible()));assert(!(await page.locator('#zcSave').isVisible()))
    const [download]=await Promise.all([page.waitForEvent('download'),page.click('#save')]);assert(fs.readFileSync(await download.path()).equals(images[0]));assert.deepEqual(errors,[]);console.log('PASS Chromium: ordinary file picker, rendered map, readonly controls and keyboard, honest passport, identical 64 KiB download')
  }finally{await b.close()}}
}finally{srv.kill()}})().catch(e=>{console.error('FAIL',e);process.exit(1)})
