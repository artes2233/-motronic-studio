// Exact public LG23 example through normal file API, not an ECU/engine test.
const fs=require('node:fs'),assert=require('node:assert/strict'),crypto=require('node:crypto'),path=require('node:path')
const ID='ms45_4570lg23_ref',SHA='45fab3b0c6c2aa09ba783d2e6cd59be63c973f55d32f99f9d24e1e1e75fef653'
const romPath=process.argv[2]||process.env.MS45_LG23_ROM,file=fs.readFileSync(romPath)
// Independent expected cells and scales: exact pinned RR definitions and RAW.
const expected=new Map([[0x4619c,[20,16,8,x=>x*.375-35.625,'°',2]],[0x4605c,[20,16,8,x=>x*.375-35.625,'°',2]],[0x41a80,[1,1,16,x=>x/250,'мс',3]],[0x4094e,[6,1,8,x=>x*.0078125491,'коэффициент',2]],[0x48858,[16,16,16,null,null,0]]]);
const read=(m,i)=>m.bits===16?file.readUInt16BE(m.addr+i*2):file[m.addr+i];
const near=(a,b)=>assert(Math.abs(a-b)<1e-9,a+' != '+b);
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
  const cat=await api('catalog');assert.equal(cat.id,ID);assert(cat.referenceOnly);assert.equal(cat.sums.length,1);assert.equal(cat.maps.length,5)
  const cal=await api('cal');assert.equal(cal.start,0x40000);const data=Buffer.from(cal.data,'hex')
  let scaled=0,rawCells=0;
  for(const m of cat.maps){
   const [rows,cols,bits,f,unit,dec]=expected.get(m.addr);assert.deepEqual([m.rows,m.cols,m.bits],[rows,cols,bits]);assert.equal(m.scale?.unit??null,unit);assert.equal(m.scale?.dec??0,dec);if(bits===16)assert(m.be);
   for(let i=0;i<rows*cols;i++){const x=read(m,i);if(f){near(x*m.scale.k+m.scale.b,f(x));scaled++}else rawCells++}
   const len=m.rows*m.cols*m.bits/8;assert(data.subarray(m.addr-cal.start,m.addr-cal.start+len).equals(file.subarray(m.addr,m.addr+len)))
   for(const a of m.axes.filter(a=>a.at!==undefined)){assert.equal(a.raw.length,a.at===0x51A60?20:16);assert.deepEqual(a.raw,Array.from({length:a.raw.length},(_,i)=>file.readUInt16BE(a.at+i*2)))}
  }
  assert.deepEqual(cat.maps.map(m=>[m.addr,m.rows,m.cols]),[[0x4619c,20,16],[0x4605c,20,16],[0x41a80,1,1],[0x4094e,6,1],[0x48858,16,16]]);assert.deepEqual([scaled,rawCells],[647,256]);
  const correction=cat.maps.find(m=>m.addr===0x4094e),maf=cat.maps.find(m=>m.addr===0x48858);assert.deepEqual(correction.axes[0].raw,[1,5,3,6,2,4]);assert.deepEqual(Array.from({length:6},(_,i)=>read(correction,i)),Array(6).fill(128));
  assert.deepEqual(maf.axes.map(a=>a.raw),[Array.from({length:16},(_,i)=>i*16),Array.from({length:16},(_,i)=>i)]);const mafValues=Array.from({length:256},(_,i)=>read(maf,i));assert.deepEqual(mafValues.slice(0,3),[0,0,12]);assert.equal(mafValues.at(-1),65535);assert(mafValues.every((v,i)=>!i||v>=mafValues[i-1]));assert.match(maf.note,/x\/64.*x\/32/);assert.equal(maf.scale,null);
  const raw=await api('raw/inspect?profile='+ID,file,true);assert.equal(raw.recognition,'SUPPORTED_LAYOUT');assert.equal(raw.detected.id,ID);assert.equal(raw.selection,'MATCHES_LAYOUT');assert.equal(raw.integrity,'PARTIAL_CHECKSUM_EVIDENCE');assert.equal(raw.reference,'EXACT_REFERENCE');assert.equal(raw.validSums,1);assert.equal(raw.totalSums,1);assert.equal(raw.canExecute,false);assert.equal(raw.canWrite,false);assert.equal(raw.canTransport,false)
  const rawBad=await api('raw/inspect?profile='+ID,bad,true);assert.equal(rawBad.recognition,'UNKNOWN');assert.equal(rawBad.selection,'HYPOTHESIS_ONLY')
  await reject('open?name=mutated.bin',bad,true);await reject('open?name=partial.bin',file.subarray(0x40000,0x5d000),true)
  await reject('write',{addr:0x4619c,expected:file.subarray(0x4619c,0x4619d).toString('hex'),next:'00'})
  await reject('patch',[{addr:0x41a80,expected:'00fa',next:'00fb'}])
  await reject('patch',[{addr:0x4094e,expected:'80',next:'81'}]);await reject('patch',[{addr:0x48858,expected:'0000',next:'0001'}]);
  // Capabilities and RAW inspector explicitly forbid execution/transport.
  // Do not invoke a transport or worker startup endpoint in this file test.
  s=await api('state');assert.equal(s.file.block.id,ID);assert.equal(s.source,'none');assert.equal(s.file.undo,false)
  const other=await api('other?name=exact.bin',file,true);assert.equal(other.data,cal.data)
  const saved=await request('save');assert(saved.ok);assert(Buffer.from(await saved.arrayBuffer()).equals(file))
  console.log('PASS API: exact external 1 MiB, 5 entries, 647 scaled + 256 RAW, 1 qualified CRC, immutable export, partial/modified/write refused; no worker/transport')
  if(process.env.PLAYWRIGHT){
   const {chromium}=require(process.env.PLAYWRIGHT)
   const browser=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{executablePath:process.env.CHROMIUM_PATH||undefined}),p=await browser.newPage({viewport:{width:1440,height:860},acceptDownloads:true}),errors=[],forbidden=[]
   p.on('pageerror',e=>errors.push(e.message))
   p.on('request',r=>{if(r.method()!=='GET'&&/\/api\/(?:ecu\/start|bench|car\/start|diag\/start|job\/|write|patch)/.test(r.url()))forbidden.push(r.url())})
   try{
    const until=async(fn,arg)=>{const end=Date.now()+30000;while(Date.now()<end){if(await p.evaluate(fn,arg))return;await p.waitForTimeout(100)}throw Error('UI timeout '+fn)};
    await p.goto(url);await until(()=>document.body.dataset.block==='ms45_4570lg23_ref');
    await p.setInputFiles('#openFile',romPath);await until(name=>state.file?.name===name,path.basename(romPath));
    await p.click('[data-page=tune]');
    let checked=0;
    for(const m of cat.maps){
     await p.evaluate(id=>{toPane(0);openGroups.clear();pick(maps.find(m=>m.id===id));if($('raw').checked)$('raw').click()},m.id);
     const [, , ,f,,dec]=expected.get(m.addr),n=m.rows*m.cols;
     assert.equal(await p.locator('#grid td').count(),n);
     for(const rawView of f?[false,true]:[false]){
      await p.evaluate(on=>{if($('raw').checked!==on)$('raw').click()},rawView);
      const actual=(await p.locator('#grid td').allTextContents()).map(Number);
      const want=Array.from({length:n},(_,i)=>+(rawView||!f?read(m,i):f(read(m,i))).toFixed(rawView?0:dec));
      assert.deepEqual(actual,want,'address '+m.addr.toString(16)+' raw '+rawView);checked+=n;
      if(m.rows>1&&m.cols>1&&m.addr!==0x48858){
       const r=Array.from({length:20},(_,i)=>file.readUInt16BE(0x51a60+2*i)),c=Array.from({length:16},(_,i)=>file.readUInt16BE(0x518ec+2*i));
       assert.deepEqual((await p.locator('#grid th[scope=row]').allTextContents()).map(Number),r);
       assert.deepEqual((await p.locator('#grid th[scope=col]').allTextContents()).map(Number),c.map(v=>rawView?v:+(v*.0212).toFixed(1)));
      }
     }
     await p.evaluate(()=>{if($('raw').checked)$('raw').click()});
     await p.locator('#grid td').first().click();assert(await p.locator('#cellBar').isHidden());
     if(m.addr===0x4094e){assert.deepEqual((await p.locator('#grid th[scope=col]').allTextContents()).map(Number),[1,5,3,6,2,4]);assert.match(await p.locator('#axisX').innerText(),/коэффициент/)}
     if(m.addr===0x48858){assert.deepEqual((await p.locator('#grid th[scope=row]').allTextContents()).map(Number),Array.from({length:16},(_,i)=>i*16));assert.deepEqual((await p.locator('#grid th[scope=col]').allTextContents()).map(Number),Array.from({length:16},(_,i)=>i));assert.match(await p.locator('#mapNote').innerText(),/x\/64.*x\/32.*без кг\/ч или напряжения/);assert.match(await p.locator('#proof').innerText(),/RAW/);assert.match(await p.locator('#axisX').innerText(),/RAW/);if(process.env.SHOTS){await p.waitForTimeout(4400);await p.screenshot({path:path.join(process.env.SHOTS,'ms45-lg23-maf-raw.png')})}}
    }
    assert.equal(checked,1550);
    await p.locator('#grid td').first().click({button:'right'});assert.equal(await p.locator('#cellMenu [role=menuitem]').count(),1);await p.keyboard.press('Escape');
    await p.focus('#gridWrap');await p.keyboard.press('+');assert.match(await p.locator('#toast').innerText(),/только для просмотра/);
    await p.click('[data-page=file]');await until(()=>document.getElementById('passport').textContent.includes('MO3/RSA'))
    assert((await p.locator('#passport').innerText()).includes('заводское происхождение не доказано'))
    await p.click('[data-page=tune]')
    const [dl]=await Promise.all([p.waitForEvent('download'),p.click('#save')]);assert(fs.readFileSync(await dl.path()).equals(file))
    assert.equal(crypto.createHash('sha256').update(fs.readFileSync(romPath)).digest('hex'),SHA);assert.equal(await p.evaluate(()=>state.source),'none');assert.deepEqual(forbidden,[]);assert.deepEqual(errors,[]);console.log('PASS Chromium: all 903 cells, 1550 displayed physical/RAW values, static/physical axes exact, edit tools hidden, honest passport, byte-exact download')
   }finally{await browser.close()}
  }
 }finally{srv.kill()}
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
