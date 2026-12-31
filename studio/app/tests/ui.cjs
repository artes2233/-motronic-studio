// End-to-end: the real UI, the real server and the real 7951 on the emulated CPU. No mocks.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),{spawn}=require('child_process'),assert=require('assert'),path=require('path'),fs=require('fs')
const shots=process.env.SHOTS
;(async()=>{
 const dll=path.join(__dirname,'../Headless/bin/Release/net8.0/MotronicApp.Headless.dll')
 const srv=require('./server.cjs')(process.platform==='win32'?{MOTRONIC_PORTS:'COM250'}:{});const url=await new Promise((ok,no)=>{srv.stdout.once('data',d=>ok(String(d).trim()));srv.stderr.once('data',d=>no(Error(d)))})
 const b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:860},acceptDownloads:true}),errors=[]
 p.on('pageerror',e=>errors.push(e.message));p.on('console',m=>m.type()==='error'&&errors.push(m.text()))
 const ok=n=>console.log('PASS',n),wait=ms=>p.waitForTimeout(ms),shot=n=>shots&&p.screenshot({path:path.join(shots,n+'.png')})
 const gauge=i=>p.locator('.g b').nth(i).textContent().then(Number)
 const slide=(id,v)=>p.evaluate(([i,v])=>{const e=document.getElementById(i);e.value=v;e.dispatchEvent(new Event('input'))},[id,v])
 const cell=(r,c)=>p.locator(`#grid td[data-r="${r}"][data-c="${c}"]`)
 try{
  await p.goto(url);await p.waitForSelector('#grid td')
  // security: no key, foreign origin
  assert.equal((await fetch(url+'/api/state')).status,403);ok('API refuses calls without the key')
  // offline edit, undo, redo
  const t0=await cell(3,4).textContent();await cell(3,4).click();await p.keyboard.press('+');await p.keyboard.press('+');await p.keyboard.press('+');await wait(250)
  const t1=await cell(3,4).textContent();assert.notEqual(t0,t1);await p.keyboard.press('Control+z');await p.keyboard.press('Control+z');await p.keyboard.press('Control+z');await wait(250);assert.equal(await cell(3,4).textContent(),t0);ok('edit and undo without an engine')
  // every table opens and matches its size
  const n=await p.evaluate(()=>{let n=0;for(const m of maps){pick(m);if(document.querySelectorAll('#grid td').length!==m.rows*m.cols)throw Error('size '+m.id);if([...document.querySelectorAll('#grid td')].some(t=>!t.textContent||t.textContent.includes('NaN')))throw Error('text '+m.id);n++}return n});assert.equal(n,383);ok('all 383 tables and constants open')
  // reference page: everything explained, one click opens the table; dwell converts per row
  await p.click('[data-page=ref]');assert.equal(await p.locator('#refBody .link').count(),383);const bad=await p.evaluate(()=>maps.filter(m=>m.axes.some(a=>ax(a).t.startsWith('Переменная'))||!m.title||!m.scale&&!m.note).map(m=>m.id));assert.deepEqual(bad,[]);await shot('reference');await p.fill('#refSearch','катуш');await p.locator('#refBody .link').first().click()
  const r8=await p.evaluate(()=>[...Array(12).keys()].map(r=>+show(map,rd(cal,map,r*7+4),r*7+4)));assert(r8.slice(6).every(x=>x>2.5&&x<3.5),'dwell '+r8);await cell(8,4).click();await p.fill('#setValue','4.0');await p.click('[data-op=set]');await wait(300);assert.equal(await cell(8,4).textContent(),'4.0');await p.click('#undo');await wait(300);ok('reference page; coil charge in ms edits correctly')
  // engine
  await p.evaluate(()=>pick(maps.find(m=>m.id===58)));await p.click('[data-src=bench]');await p.selectOption('#fwMode',process.env.FW||'0');await p.click('#start');await p.waitForFunction(()=>state.frame&&state.frame.rpm>600&&!state.frame.start,null,{timeout:15000});ok('7951 starts the engine')
  await wait(3000);const idle=await gauge(0);assert(idle>650&&idle<1000,'idle '+idle);ok('idle '+idle+' rpm')
  await slide('pedal',15);await slide('load',50);await wait(9000);const ign0=await gauge(3),rpm0=await gauge(0);await shot('ignition')
  assert.equal(await p.evaluate(()=>state.frame.ecuRpm>0&&Math.abs(state.frame.ecuRpm-state.frame.rpm)<80),true);ok('ECU and engine agree on speed')
  // sound: firing frequency of a straight six is rpm/20; silent when stopped or muted, muffled on fuel cut
  const snd=await p.evaluate(async()=>{const run=async(f,v=.5)=>{const c=new OfflineAudioContext(1,48000*2,48000),s=new EngineSound(c);s.update(f,v);const d=(await c.startRendering()).getChannelData(0).slice(48000);let e=0,pk=0;for(const x of d){e+=x*x;pk=Math.max(pk,Math.abs(x))}
     const amp=hz=>{let a=0,b=0;for(let i=0;i<d.length;i++){a+=d[i]*Math.cos(2*Math.PI*hz*i/48000);b+=d[i]*Math.sin(2*Math.PI*hz*i/48000)}return Math.hypot(a,b)};let best=0,bv=0;for(let h=90;h<=210;h++){const x=amp(h);if(x>bv){bv=x;best=h}}return{rms:Math.sqrt(e/d.length),pk,best}}
    const on={rpm:3000,tps:40,nm:150,cut:false,cranking:false};return{run:await run(on),cut:await run({...on,cut:true,nm:0}),off:await run(null),mute:await run(on,0),live:sound&&sound.on}})
  assert.equal(snd.run.best,150);assert(snd.run.pk<1&&snd.run.rms>.02);assert(snd.cut.rms<snd.run.rms*.7);assert(snd.off.rms<1e-4&&snd.mute.rms<1e-4);assert.equal(snd.live,true);ok(`sound: ${snd.run.best} Hz at 3000 rpm, quieter on fuel cut, silent when stopped`)
  // edit whole spark table by 4 units = 3 degrees, on the running ECU
  await p.focus('#gridWrap');await p.keyboard.press('Control+a');for(let i=0;i<4;i++)await p.keyboard.press('+');await wait(5000)
  const d=await gauge(3)-ign0;assert(Math.abs(d-3)<1.6,'spark moved '+d);ok(`spark table +3.0° moved the engine by ${d.toFixed(2)}° (${rpm0} -> ${await gauge(0)} rpm)`)
  await shot('edited');for(let i=0;i<4;i++)await p.click('#undo');await wait(600);assert.equal(await p.locator('#fileEdits').textContent(),'');ok('undo restores the ECU')
  // idle target table on the running ECU: only the firmware moves the valve
  // full pedal without a load runs into the limiter: the bar says so and does not blink, closing the throttle is named apart
  await slide('load',0);await slide('pedal',60);await p.waitForFunction(()=>state.frame.rpm>6300,null,{timeout:30000});await wait(1500);const words=await p.evaluate(async()=>{const s=new Set();for(let i=0;i<25;i++){s.add(ecuState.textContent);await new Promise(r=>setTimeout(r,60))}return[...s]});assert.deepEqual(words,['Отсечка']);await slide('pedal',0);await p.waitForFunction(()=>ecuState.textContent==='Сброс газа',null,{timeout:8000});ok('the limiter and the closed throttle have their own words')
  await slide('pedal',0);await slide('load',0);await wait(16000);const idle0=await gauge(0);await p.evaluate(()=>pick(maps.find(m=>m.id===91)));await p.focus('#gridWrap');await p.keyboard.press('Control+a');await p.fill('#setValue','950');await p.click('[data-op=set]');await wait(12000)
  const idle1=await gauge(0);assert(idle1>880&&idle1<1020&&idle0<850,`idle ${idle0} -> ${idle1}`);ok(`idle table set to 950: ${idle0} -> ${idle1} rpm`);await p.click('#undo')
  // AutoTune: injectors +20 %, no lambda. Suggest, apply, revert; then automatic with a limit.
  const set=(id,v)=>p.evaluate(([i,v])=>{const e=document.getElementById(i);e.value=v;e.dispatchEvent(new Event('input'));e.dispatchEvent(new Event('change'))},[id,v])
  await p.click('#hw summary');await set('injectors',120);await p.click('#lambda');await p.click('[data-page=auto]');await slide('pedal',15);await slide('load',50);await p.click('#aGo');await wait(9000)
  const rich=await p.evaluate(()=>state.frame.wide);assert(rich<13,'rich '+rich);await p.waitForFunction(()=>tuneState.ready>0,null,{timeout:20000});await shot('autotune');assert.equal(await p.locator('#fileEdits').textContent(),'')
  await p.click('#aApply');await wait(6000);const fixed=await p.evaluate(()=>state.frame.wide);assert(Math.abs(fixed-14.7)<.55,'fixed '+fixed);ok(`AutoTune suggest: AFR ${rich.toFixed(1)} -> ${fixed.toFixed(1)}`)
  await p.click('#aRevert');await wait(400);assert.equal(await p.locator('#fileEdits').textContent(),'');ok('AutoTune revert restores every byte')
  await p.check('[name=mode][value="1"]');await p.fill('#aLimit','8');await p.click('#aGo');await wait(16000);const lim=await p.evaluate(()=>{const o=tuneState.tables.find(t=>t.id===27),m=maps.find(x=>x.id===27);let x=0,n=0;o.was.forEach((w,i)=>{const v=rd(cal,m,i);if(v!==w)n++;x=Math.max(x,Math.abs(v/w-1)*100)});return{x,n}})
  assert(lim.n>0&&lim.x<=8.6,'limit '+JSON.stringify(lim));ok(`AutoTune automatic: ${lim.n} cells, at most ${lim.x.toFixed(1)}% with the limit of 8%`);await p.click('#aGo');await p.keyboard.press('Control+z');await wait(500);assert.equal(await p.locator('#fileEdits').textContent(),'');ok('one undo removes the whole automatic run')
  assert.equal(await p.evaluate(()=>state.frame.resets),0);ok('no firmware restarts while the engine runs')
  // unplugged MAF: the firmware itself stores its code 0x29
  await slide('pedal',0);await slide('load',0);await p.click('#hw summary');await p.click('#hwStock');await p.click('[data-page=diag]');await p.click('[data-panel=breaks]');await p.check('#brk-maf');await wait(6000);await p.click('[data-panel=faults]');await p.click('#check');await p.waitForFunction(()=>diagInfo.textContent==='Готово.',null,{timeout:90000});assert((await p.locator('#dtc').textContent()).includes('Расходомер воздуха'));await shot('fault');ok('unplugged MAF: 7951 reports its own fault code');await p.click('[data-panel=breaks]');await p.uncheck('#brk-maf');await wait(2000);if(await gauge(0)<400){await p.click('#crank');await p.waitForFunction(()=>state.frame.rpm>600&&!state.frame.start,null,{timeout:20000});await wait(3000)}await p.evaluate(()=>{diagInfo.textContent=''})
  // engine drawing: every part has a live value; an unplugged coolant sensor shows the ECU's own substitute
  await p.click('[data-page=engine]');await wait(400);assert.equal(await p.locator('#m50 .chip').count(),13);const chips=await p.locator('#m50 .chip .val').allTextContents();assert(chips.every(t=>t&&t!=='—'&&!t.includes('NaN')),chips.join('|'));await shot('engine')
  for(const k of await p.locator('.chip').evaluateAll(l=>l.map(e=>e.dataset.k))){await p.locator(`.chip[data-k=${k}]`).click();await wait(250);assert(await p.evaluate(()=>{const e=document.getElementById('part');return e.scrollWidth<=e.clientWidth}),`the card of ${k} is cut`)}
  await p.locator('.chip[data-k=ect]').click();await p.click('#partToggle');await wait(5000);const tp=(await p.locator('#partRows td:last-child').allTextContents()).map(parseFloat);assert(tp[0]>4.9&&Math.abs(tp[1]-tp[2])>20,'ect '+tp);await p.click('#partToggle');await wait(1500);const tb=(await p.locator('#partRows td:last-child').allTextContents()).map(parseFloat);assert(Math.abs(tb[1]-tb[2])<4,'ect back '+tb);ok(`engine page: without the sensor the ECU assumes ${tp[1]} °C instead of ${tp[2]} °C`)
  // log
  await p.click('[data-page=log]');await p.click('#rec');await wait(2500);await slide('pedal',60);await wait(2500);await slide('pedal',0);await slide('load',0);await wait(5000);await p.click('#rec');await wait(500);await shot('log')
  const [dl]=await Promise.all([p.waitForEvent('download'),p.click('#csv')]);const csv=fs.readFileSync(await dl.path(),'utf8').trim().split('\n');assert(csv.length>100);assert(csv[0].includes('VIRTUAL_12MHZ_7951'));ok('CSV with '+(csv.length-2)+' frames')
  // diagnostics on the same running ECU
  await p.waitForFunction(()=>state.frame.rpm<1500);await p.click('[data-page=diag]');await p.click('[data-panel=live]');await p.waitForFunction(()=>![...document.querySelectorAll('#live td:nth-child(2)')].some(x=>x.textContent==='—'),null,{timeout:60000})
  const rows=await p.locator('#live tr').allTextContents();assert.equal(rows.length,10);assert(rows.every(r=>!r.includes('нет ответа'))&&parseFloat(rows[0].replace('Обороты',''))>500,rows.join('|'));ok('diagnostics: '+rows.slice(0,4).join(', '));await shot('diag')
  // save: checksum
  const [bin]=await Promise.all([p.waitForEvent('download'),p.click('#save')]);const f=fs.readFileSync(await bin.path());let sum=0;for(let i=0x6A00;i<0x799C;i++)sum+=f[i];assert.equal(f.length,32768);assert.equal(f.readUInt16BE(0x799C),sum&0xffff);assert(f.equals(fs.readFileSync(path.join(__dirname,'../../../firmware/7951/7951.bin'))));ok('unchanged project saves the exact stock image')
  await p.click('[data-page=tune]');await p.click('#stop');await p.waitForFunction(()=>state.source==='none');assert.equal(await p.locator('.g b').first().textContent(),'—');ok('stop clears every reading')
  await p.setInputFiles('#openFile',{name:'bad.bin',mimeType:'application/octet-stream',buffer:Buffer.alloc(32768)});await wait(300);assert((await p.locator('#toast').textContent()).includes('пока не знает'));ok('foreign image is refused')
  // the real Windows serial code: the port list answers, a missing port is explained
  if(process.platform==='win32'){const l=await p.evaluate(()=>api('ports'));assert(Array.isArray(l));await p.evaluate(()=>api('car/start?port=COM250&baud=2400',{})).then(()=>assert.fail('opened'),e=>assert(String(e).includes('Порта COM250 нет'),String(e)));ok('Windows serial ports: '+JSON.stringify(l)+', a missing port is explained')}
  await p.click('#theme');await p.click('#looks [data-theme=light]');await p.keyboard.press('Escape');await wait(200);await shot('light');await p.setViewportSize({width:1100,height:680});await wait(300);assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth&&document.querySelector('header').scrollWidth<=innerWidth),'narrow window overflows');await shot('small')
  assert.deepEqual(errors.filter(e=>!e.includes('400')),[]);ok('no page errors')
 }finally{await b.close();srv.kill()}
process.exit(0)
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
