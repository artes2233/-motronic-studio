'use strict';
// Read-only normal API and browser check for exact public MS41.0 ID59 full and independent segmented calibration reads.
// Independent values below come from the pinned RR XML, not the generated JSON.
// No worker start, transport, authorization, or firmware modification.
const fs=require('node:fs'),crypto=require('node:crypto'),assert=require('node:assert/strict'),path=require('node:path');
const FULL_ID='ms41_1429373_0659',FULL_SHA='ee1f0e61762e3db62bac47535990a1f4ca636852f8fe30d9b044ea5a4bf3c606',PART_SHA='b9abaa97baf9b8d69728396024399deca98500b875cf7d2f41f06efaed168332';
const fullPath=process.argv[2]||process.env.MS41_0659_ROM,full=fs.readFileSync(fullPath);
const partialPath=process.argv[3],partial=partialPath?fs.readFileSync(partialPath):null;
const romPath=partialPath||fullPath,rom=partial||full,ID=FULL_ID+(partial?'_cal24':''),SHA=partial?PART_SHA:FULL_SHA,OFFSET=partial?0x14000:0;
const hash=b=>crypto.createHash('sha256').update(b).digest('hex');
assert.equal(full.length,262144);assert.equal(hash(full),FULL_SHA);
if(partial){assert.equal(partial.length,24576);assert.equal(hash(partial),PART_SHA);assert(partial.subarray(0,0x4000).equals(full.subarray(0x14000,0x18000)));assert(partial.subarray(0x4000).equals(full.subarray(0x10000,0x12000)));assert(!partial.equals(full.subarray(0x14000,0x1a000)));}
assert.equal(hash(rom),SHA);
// Address: rows, cols, bytes, display expression, unit, precision.
const EXPECT=new Map([
 [0x149ca,[16,12,2,x=>x*.0053,'мс',2]],
 [0x14d34,[16,12,1,x=>x*.375-23.6,'° до ВМТ',2]],
 [0x1505e,[16,12,1,null,null,0]],
 [0x14d20,[16,1,1,x=>x*.392,'%',1]],
 [0x14b9e,[16,12,2,null,null,0]],
 [0x14538,[8,1,2,x=>x*100/65535,'%',1]],
 [0x1454a,[8,1,1,x=>(x-128)*200/255,'%',0]],
 [0x15916,[3,8,1,x=>x*100/255,'%',0]],
 [0x153f0,[11,5,1,x=>x*1389/255,'мг/ход',0]],
 [0x1543a,[11,5,1,x=>x*1389/255,'мг/ход',0]]
].map(([a,v])=>[a-OFFSET,v]));
const AX=new Map([
 [0x14768,[2,16,x=>x,0]],[0x1474e,[2,12,x=>x*1389/65535,0]],
 [0x144b4,[2,8,x=>x*100/65535,1]],[0x144a9,[1,8,x=>x*.10196,1]],
 [0x158d4,[2,3,x=>x,0]],[0x158db,[1,8,x=>x*.75-48,0]],
 [0x15278,[1,11,x=>x*32,0]],[0x15296,[1,5,x=>x*.75-48,0]],
 [0x15284,[1,11,x=>x*32,0]],[0x1529c,[1,5,x=>x*.75-48,0]]
].map(([a,v])=>[a-OFFSET,v]));
const read=(offset,w,n)=>Array.from({length:n},(_,i)=>w===2?rom.readUInt16LE(offset+2*i):rom[offset+i]);
function approx(a,b){assert(Math.abs(a-b)<1e-9,[a,b].join(' != '))}
const start=async()=>{const srv=require('./server.cjs')();try{const url=await new Promise((r,j)=>{srv.stdout.once('data',d=>r(String(d).trim()));srv.once('error',j);srv.once('exit',c=>j(Error('server '+c)))});return {srv,url}}catch(e){srv.kill();throw e}};
(async()=>{
 let cat,calData;
 const {srv,url}=await start();
 try{
  const html=await(await fetch(url)).text(),key=html.match(/studio-key" content="([^"]+)/)[1];
  const request=(p,b,bin=false)=>fetch(new URL('/api/'+p,url),{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':bin?'application/octet-stream':'application/json'},body:b===undefined?undefined:bin?b:JSON.stringify(b)});
  const api=async(...a)=>{const r=await request(...a);assert(r.ok,await r.clone().text());return r.json()};
  const reject=async(...a)=>assert((await request(...a)).status>=400,a[0]);
  await api('open?name=MS41_0659.bin',rom,true);
  let state=await api('state');assert.equal(state.file.block.id,ID);assert.equal(state.source,'none');
  const block=state.file.block;assert(!block.bench&&!block.diag);assert.deepEqual(block.benchBauds,[]);assert.deepEqual(block.carBauds,[]);
  const passport=await api('passport');assert.equal(passport.bmw,partial?'':'1429373');assert.equal(passport.sw,'0659');assert.equal(passport.sums,15);assert.equal(passport.sumsBad,0);
  assert.equal(passport.calibrationOnly,!!partial);assert.equal(passport.imageBytes,rom.length);
  if(partial){assert(!passport.hw&&!passport.codeKnown&&!state.file.codeIsStock);assert.equal(passport.code,null);assert.equal(passport.part,0);assert.equal(state.file.engine,0);assert.equal(state.frame,null);const raw=await api('raw/inspect',rom,true);assert.equal(raw.detected.id,ID);assert.equal(raw.reference,'EXACT_REFERENCE');assert.equal(raw.integrity,'PASS');assert.equal(raw.totalSums,15);assert.equal(raw.validSums,15);assert(raw.readOnly&&!raw.canWrite&&!raw.canTransport&&!raw.canExecute)}
  cat=await api('catalog');assert.equal(cat.id,ID);assert(cat.referenceOnly);assert.equal(cat.maps.length,10);assert.equal(cat.maps.filter(m=>m.scale).length,8);assert.equal(cat.sums.length,15);
  if(partial){assert(cat.calibrationOnly&&!cat.program&&!cat.part);assert.deepEqual([cat.size,cat.base,cat.start],[24576,0x14000,0]);assert(cat.end<=0x4000)}
  // Independently recompute each native calibration CRC from the actual bytes.
  let a=0,seen=0;const seed=rom.readUInt16BE(0x1400e-OFFSET);
  function crc16(start,end){let x=seed;for(let i=start;i<end;i++){x^=rom[i];for(let j=0;j<8;j++)x=(x>>>1)^((x&1)?0xa001:0)}return x;}
  while(true){const z=rom.readUInt16LE(0x14000-OFFSET+a);if(z===0xffff)break;assert(z>a&&z<0x3ffe&&seen<15);const base=0x14000-OFFSET;assert.equal(crc16(base+a,base+z),rom.readUInt16LE(base+z));assert.deepEqual([cat.sums[seen].a,cat.sums[seen].b,cat.sums[seen].at,cat.sums[seen].seed],[base+a,base+z,base+z,base+0xe]);seen++;a=z+2}assert.equal(seen,15);
  for(const shape of cat.shape){const raw=Buffer.from(shape.hex,'hex');assert(rom.subarray(shape.at,shape.at+raw.length).equals(raw));}
  const cal=await api('cal');calData=cal.data;const data=Buffer.from(cal.data,'hex');let values=0,rawValues=0,axisValues=0;
  for(const m of cat.maps){
   const [r,c,w,f,unit,dec]=EXPECT.get(m.addr);assert.deepEqual([m.rows,m.cols,m.bits,m.be??false],[r,c,w*8,false]);assert.equal(m.scale?.unit??null,unit);assert.equal(m.scale?.dec??0,dec);
   assert(data.subarray(m.addr-cal.start,m.addr-cal.start+r*c*w).equals(rom.subarray(m.addr,m.addr+r*c*w)));
   for(const v of read(m.addr,w,r*c)){if(f){approx(v*m.scale.k+m.scale.b,f(v));values++}else rawValues++}
   for(const a of m.axes){const [aw,n,g,precision]=AX.get(a.at);assert.equal(a.raw.length,n);assert.equal(a.enc,aw===2?'word':'byte');assert.equal(a.be??false,false);assert.equal(a.dec,precision);assert.deepEqual(a.raw,read(a.at,aw,n));for(const v of a.raw){approx(v*a.k+a.b,g(v));axisValues++}}
  }
  assert.deepEqual([values,rawValues,axisValues],[550,384,187]);
  await reject('open?name=wrong-contiguous.bin',full.subarray(0x14000,0x1a000),true);
  const addr=0x149ca-OFFSET,edited=Buffer.from(rom);edited[addr]^=1;await reject('open?name=changed.bin',edited,true);
  await reject('write',{addr,expected:rom.subarray(addr,addr+1).toString('hex'),next:edited.subarray(addr,addr+1).toString('hex')});
  await reject('patch',[{addr,expected:rom.subarray(addr,addr+1).toString('hex'),next:edited.subarray(addr,addr+1).toString('hex')}]);
  state=await api('state');assert.equal(state.source,'none');assert.equal(state.file.block.id,ID);
  assert.equal((await api('cal')).data,calData);assert.equal((await api('other?name=exact.bin',rom,true)).data,calData);
  const saved=await request('save');assert(saved.ok);assert(Buffer.from(await saved.arrayBuffer()).equals(rom));
  if(partial){
   await api('open?name=full-original.bin',full,true);
   assert.equal((await api('state')).file.block.id,FULL_ID);
   await reject('other?name=wrong-layout-partial.bin',rom,true);
   const tailChanged=Buffer.from(rom);tailChanged[0x5e00]^=1;
   const swap=Buffer.from(rom).swap16();
   for(const f of [edited,tailChanged,swap,full.subarray(0x14000,0x1a000),rom.subarray(0,0x4000),Buffer.alloc(0x6000)]){
    await reject('open?name=claimed-exact.bin',f,true);
    assert.equal((await api('state')).file.block.id,FULL_ID);
    assert(Buffer.from(await(await request('save')).arrayBuffer()).equals(full));
   }
   await api('open?name=partial-after-full.bin',rom,true);assert.equal((await api('state')).file.block.id,ID);assert.equal((await api('cal')).data,calData);assert(Buffer.from(await(await request('save')).arrayBuffer()).equals(rom));
   await reject('other?name=wrong-layout-full.bin',full,true);
   console.log('PASS exact independent calibration: prior full open does not join; six negative files rejected without changing full state');
  }
  console.log('PASS actual API '+ID+': 550 scaled and 384 RAW cells, 187 axis points, 15 CRCs, exact unchanged export; no ECU/transport');
 }finally{srv.kill()}
 if(process.env.PLAYWRIGHT){
  const {srv,url}=await start();let browser;
  try{
   const {chromium}=require(process.env.PLAYWRIGHT);
   browser=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{executablePath:process.env.CHROMIUM_PATH||undefined});
   const p=await browser.newPage({viewport:{width:1440,height:900},acceptDownloads:true}),errors=[],forbidden=[];
   p.on('pageerror',e=>errors.push(e.message));
   p.on('request',r=>{if(r.method()!=='GET'&&/\/api\/(?:bench|car\/start|diag\/start|job\/|write|patch)/.test(r.url()))forbidden.push(r.url())});
   const until=async(fn,arg)=>{const end=Date.now()+30000;while(Date.now()<end){if(await p.evaluate(fn,arg))return;await p.waitForTimeout(100)}throw Error('UI timeout '+fn)};
   await p.goto(url);await until(()=>document.querySelectorAll('#grid td').length>0);
   await p.setInputFiles('#openFile',romPath);await until(id=>document.body.dataset.block===id,ID);
   await p.click('[data-page=tune]');let n=0;
   const rawMode=async on=>p.evaluate(on=>{if($('raw').checked!==on)$('raw').click()},on);
   for(const m of cat.maps){
    await p.evaluate(id=>{toPane(0);pick(maps.find(m=>m.id===id))},m.id);
    const [r,c,w,f,,dec]=EXPECT.get(m.addr),raw=read(m.addr,w,r*c);
    for(const rawView of [false,true]){
     await rawMode(rawView);
     const actual=(await p.locator('#grid td').allTextContents()).map(Number);
     const expected=raw.map(v=>+(rawView||!f?v:f(v)).toFixed(rawView?0:dec));
     assert.deepEqual(actual,expected,'address '+m.addr.toString(16)+' RAW '+rawView);n+=actual.length;
     const axes=m.axes.map(a=>{const [aw,count,g,prec]=AX.get(a.at);return read(a.at,aw,count).map(v=>+(rawView?v:g(v)).toFixed(rawView?0:prec))});
     const cols=(await p.locator('#grid th[scope=col]').allTextContents()).map(Number);
     assert.deepEqual(cols,axes[c>1?1:0]);if(c>1)assert.deepEqual((await p.locator('#grid th[scope=row]').allTextContents()).map(Number),axes[0]);
    }
    await rawMode(false);await p.locator('#grid td').first().click();assert(await p.locator('#cellBar').isHidden());
    if(m.addr===0x149ca-OFFSET){assert.match(await p.locator('#liveNow').innerText(),/только просмотр/i);assert.match(await p.locator('#ecuState').innerText(),/Просмотр файла/);if(process.env.SHOTS){await p.waitForTimeout(4400);await p.screenshot({path:path.join(process.env.SHOTS,partial?'ms41-0659-cal24-readable-fuel.png':'ms41-0659-readable-fuel.png')})}}
   }
   await p.locator('#grid td').first().click({button:'right'});assert.equal(await p.locator('#cellMenu [role=menuitem]').count(),1);assert.match(await p.locator('#cellMenu').innerText(),/Скопировать/);await p.keyboard.press('Escape');
   await p.locator('#grid td').first().click();await p.focus('#gridWrap');await p.keyboard.press('+');assert.match(await p.locator('#toast').innerText(),/только для просмотра/);
   if(partial){await p.click('[data-page=file]');await until(()=>document.querySelector('#passport').textContent.includes('это только 24 КБ калибровок'));assert.match(await p.locator('#passport').textContent(),/все 15 сходятся.*только калибровки/);assert(!(await p.locator('#partSave').isVisible()));assert(!(await p.locator('#zcSave').isVisible()));}
   const [dl]=await Promise.all([p.waitForEvent('download'),p.click('#save')]);assert(fs.readFileSync(await dl.path()).equals(rom));
   assert.equal(await p.evaluate(()=>state.source),'none');assert.deepEqual(forbidden,[]);assert.deepEqual(errors,[]);
   assert.equal(n,1868);console.log('PASS Chromium: 934 displayed cells both physical/RAW views, all axes, read-only tools and exact save');
  }finally{if(browser)await browser.close();srv.kill()}
 }
 assert.equal(hash(fs.readFileSync(romPath)),SHA);assert.equal(hash(fs.readFileSync(fullPath)),FULL_SHA);
})().catch(e=>{console.error(e);process.exitCode=1});
