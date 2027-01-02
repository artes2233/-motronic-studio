'use strict';
// Read-only normal API and browser check for the exact public MS41.0 ID59 image.
// Independent values below come from the pinned RR XML, not the generated JSON.
// No worker start, transport, authorization, or firmware modification.
const fs=require('node:fs'),crypto=require('node:crypto'),assert=require('node:assert/strict'),path=require('node:path');
const ID='ms41_1429373_0659',SHA='ee1f0e61762e3db62bac47535990a1f4ca636852f8fe30d9b044ea5a4bf3c606';
const romPath=process.argv[2]||process.env.MS41_0659_ROM,rom=fs.readFileSync(romPath);
const hash=b=>crypto.createHash('sha256').update(b).digest('hex');
assert.equal(rom.length,262144);assert.equal(hash(rom),SHA);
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
]);
const AX=new Map([
 [0x14768,[2,16,x=>x,0]],[0x1474e,[2,12,x=>x*1389/65535,0]],
 [0x144b4,[2,8,x=>x*100/65535,1]],[0x144a9,[1,8,x=>x*.10196,1]],
 [0x158d4,[2,3,x=>x,0]],[0x158db,[1,8,x=>x*.75-48,0]],
 [0x15278,[1,11,x=>x*32,0]],[0x15296,[1,5,x=>x*.75-48,0]],
 [0x15284,[1,11,x=>x*32,0]],[0x1529c,[1,5,x=>x*.75-48,0]]
]);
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
  const passport=await api('passport');assert.equal(passport.bmw,'1429373');assert.equal(passport.sw,'0659');assert.equal(passport.sums,15);assert.equal(passport.sumsBad,0);
  cat=await api('catalog');assert.equal(cat.id,ID);assert(cat.referenceOnly);assert.equal(cat.maps.length,10);assert.equal(cat.maps.filter(m=>m.scale).length,8);assert.equal(cat.sums.length,15);
  const cal=await api('cal');calData=cal.data;const data=Buffer.from(cal.data,'hex');let values=0,rawValues=0,axisValues=0;
  for(const m of cat.maps){
   const [r,c,w,f,unit,dec]=EXPECT.get(m.addr);assert.deepEqual([m.rows,m.cols,m.bits,m.be??false],[r,c,w*8,false]);assert.equal(m.scale?.unit??null,unit);assert.equal(m.scale?.dec??0,dec);
   assert(data.subarray(m.addr-cal.start,m.addr-cal.start+r*c*w).equals(rom.subarray(m.addr,m.addr+r*c*w)));
   for(const v of read(m.addr,w,r*c)){if(f){approx(v*m.scale.k+m.scale.b,f(v));values++}else rawValues++}
   for(const a of m.axes){const [aw,n,g,precision]=AX.get(a.at);assert.equal(a.raw.length,n);assert.equal(a.enc,aw===2?'word':'byte');assert.equal(a.be??false,false);assert.equal(a.dec,precision);assert.deepEqual(a.raw,read(a.at,aw,n));for(const v of a.raw){approx(v*a.k+a.b,g(v));axisValues++}}
  }
  assert.deepEqual([values,rawValues,axisValues],[550,384,187]);
  await reject('open?name=partial.bin',rom.subarray(0x14000,0x1a000),true);
  const edited=Buffer.from(rom);edited[0x149ca]^=1;await reject('open?name=changed.bin',edited,true);
  await reject('write',{addr:0x149ca,expected:rom.subarray(0x149ca,0x149cb).toString('hex'),next:edited.subarray(0x149ca,0x149cb).toString('hex')});
  await reject('patch',[{addr:0x149ca,expected:rom.subarray(0x149ca,0x149cb).toString('hex'),next:edited.subarray(0x149ca,0x149cb).toString('hex')}]);
  state=await api('state');assert.equal(state.source,'none');assert.equal(state.file.block.id,ID);
  assert.equal((await api('cal')).data,calData);assert.equal((await api('other?name=exact.bin',rom,true)).data,calData);
  const saved=await request('save');assert(saved.ok);assert(Buffer.from(await saved.arrayBuffer()).equals(rom));
  console.log('PASS actual API: 550 scaled and 384 RAW cells, 187 axis points, 15 CRCs, exact unchanged export, altered/partial/write/patch rejected; no ECU/transport');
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
    if(m.addr===0x149ca){assert.match(await p.locator('#liveNow').innerText(),/только просмотр/);assert.match(await p.locator('#ecuState').innerText(),/Просмотр файла/);if(process.env.SHOTS){await p.waitForTimeout(4400);await p.screenshot({path:path.join(process.env.SHOTS,'ms41-0659-readable-fuel.png')})}}
   }
   await p.locator('#grid td').first().click({button:'right'});assert.equal(await p.locator('#cellMenu [role=menuitem]').count(),1);assert.match(await p.locator('#cellMenu').innerText(),/Скопировать/);await p.keyboard.press('Escape');
   await p.locator('#grid td').first().click();await p.focus('#gridWrap');await p.keyboard.press('+');assert.match(await p.locator('#toast').innerText(),/только для просмотра/);
   const [dl]=await Promise.all([p.waitForEvent('download'),p.click('#save')]);assert(fs.readFileSync(await dl.path()).equals(rom));
   assert.equal(await p.evaluate(()=>state.source),'none');assert.deepEqual(forbidden,[]);assert.deepEqual(errors,[]);
   assert.equal(n,1868);console.log('PASS Chromium: 934 displayed cells both physical/RAW views, all axes, read-only tools and exact save');
  }finally{if(browser)await browser.close();srv.kill()}
 }
 assert.equal(hash(fs.readFileSync(romPath)),SHA);
})().catch(e=>{console.error(e);process.exitCode=1});
