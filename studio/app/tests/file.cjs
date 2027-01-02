// Firmware page: passport, breakpoints read from the opened file, comparison by tables, taking a table from another file.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),{spawn}=require('child_process'),path=require('path'),fs=require('fs'),assert=require('assert/strict'),shots=process.env.SHOTS,ok=t=>console.log('PASS',t)
;(async()=>{
 const srv=require('./server.cjs')(),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim())))
 const b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:860}}),errors=[];p.on('pageerror',e=>errors.push(e.message))
 const stock=fs.readFileSync(path.join(__dirname,'../../../firmware/7951/7951.bin')),file=(name,f)=>{const d=Buffer.from(stock);f(d);return{name,mimeType:'application/octet-stream',buffer:d}},table=()=>p.locator('#cmpTable').innerText(),pass=()=>p.locator('#passport').innerText()
 try{
  await p.goto(url);await p.waitForSelector('#grid td');await p.click('[data-page=file]');await p.waitForSelector('#passport tr')
  let t=await pass();for(const x of['0261200405','1267357951','1740352','1427750','1738293','1427751','0FFE41A153D','не вписан','12345','CF78, сходится','стоковый 7951'])assert(t.includes(x),x+'\n'+t);assert((await p.locator('#cmpSum').textContent()).includes('такие же'));ok('passport of the stock file')
  // a tuned file: speed axis of table 27 moved (1720 -> 1800), spark +3 degrees in one row of table 58, rev limit constant, a made-up VIN
  const tuned=file('tuned.bin',d=>{d[0x70FE+2]+=2;d[0x70FE+3]-=2;for(let i=0;i<12;i++)d[0x7445+12*5+i]+=4;Buffer.from('202ca74e71d000000000000001','hex').copy(d,0x7EBA);d.writeUInt16LE(7000*4,0x6A18)})
  await p.setInputFiles('#cmpFile',tuned);await p.waitForSelector('#cmpTable tr');t=await table();assert(t.includes('Угол зажигания: обычная езда')&&t.includes('-3.0 °')&&t.includes('Отличаются только точки осей'),t);if(shots)await p.screenshot({path:`${shots}/file_cmp.png`});ok('comparison: '+(await p.locator('#cmpSum').textContent()))
  await p.locator('#cmpTable tr',{hasText:'Угол зажигания: обычная езда'}).locator('button',{hasText:'Взять'}).click();await p.waitForFunction(()=>fileEdits.textContent.includes('12'));assert(!(await table()).includes('Угол зажигания: обычная езда'));await p.click('[data-page=tune]');await p.click('#undo');await p.waitForFunction(()=>fileEdits.textContent==='');ok('one table taken from the other file and undone')
  await p.click('[data-page=file]');const [download]=await Promise.all([p.waitForEvent('download'),p.click('#originalGo')]);assert(fs.readFileSync(await download.path()).equals(stock));ok('original image download from the file panel')

  await p.setInputFiles('#openFile',tuned);await p.waitForFunction(()=>fileName.textContent==='tuned.bin');await p.evaluate(()=>pick(maps.find(m=>m.id===27)));const ax=await p.locator('#grid tr th:first-child').allTextContents();assert.deepEqual(ax.slice(1,6),['800','1000','1320','1800','2200'],ax.join());ok('breakpoints come from the opened file: '+ax.slice(1,6))
  await p.click('[data-page=file]');await p.waitForFunction(()=>passport.innerText.includes('WBATEST0000000001'));t=await pass();assert(t.includes('При сохранении программа её исправит'),t);await p.selectOption('#cmpWith','stock');t=await table();assert(t.includes('Топливо: обычная езда')&&t.includes('7000'),t);if(shots)await p.screenshot({path:`${shots}/file_pass.png`});ok('VIN decoded, wrong checksum reported, differences from stock listed')
  await p.setInputFiles('#openFile',file('broken.bin',d=>{d[0x70FE+2]=0xF0}));await p.waitForFunction(()=>document.getElementById('toast').textContent.includes('испорчена ось'));await p.setInputFiles('#openFile',file('size.bin',d=>{d[0x70FD]=15}));await p.waitForFunction(()=>document.getElementById('toast').textContent.includes('другого размера'));assert.equal(await p.locator('#fileName').textContent(),'tuned.bin');ok('damaged axes and other sizes are refused')
  await p.setViewportSize({width:1100,height:680});await p.waitForTimeout(300);assert(await p.evaluate(()=>document.querySelector('header').scrollWidth<=innerWidth));if(shots)await p.screenshot({path:`${shots}/file_small.png`});assert.deepEqual(errors,[]);ok('no page errors')
 }finally{await b.close();srv.kill()}
 process.exit(0)
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
