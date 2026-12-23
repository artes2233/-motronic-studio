// Real browser -> exact StudioHost HTTP routes -> PR #4 model. No COM fallback.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright')
const {spawn}=require('node:child_process')
const {once}=require('node:events')
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const root=path.resolve(__dirname,'..'),out=process.env.KLINE_SCREENSHOTS||'/tmp/kline-proof'
let count=0
function pass(name){count++;console.log('PASS '+name)}
async function fixture(){
 const host=spawn('mono',[path.join(root,'KlineWebFixture.exe'),path.resolve(root,'../../firmware/7951')],{stdio:['pipe','pipe','pipe']})
 host.stderr.on('data',b=>process.stderr.write(b))
 let text=''
 const url=await new Promise((resolve,reject)=>{
  host.stdout.on('data',b=>{text+=b;if(text.includes('\n'))resolve(text.trim())})
  host.once('exit',code=>reject(Error('fixture exited '+code)))
 })
 return {host,url,close:async()=>{const ended=once(host,'exit');host.stdin.end('\n');await ended}}
}
;(async()=>{
 fs.mkdirSync(out,{recursive:true})
 const browser=await chromium.launch({headless:true,args:['--no-sandbox']})
 const context=await browser.newContext({viewport:{width:1440,height:1000},deviceScaleFactor:2})
 const page=await context.newPage(),errors=[]
 page.on('pageerror',e=>errors.push(String(e)))
 const htmlPath=path.join(root,'Studio.html'),headHtml=fs.readFileSync(htmlPath)
 let app
 try {
  if(process.env.KLINE_BEFORE_HTML){
   fs.copyFileSync(process.env.KLINE_BEFORE_HTML,htmlPath)
   app=await fixture();await page.goto(app.url);await page.getByRole('navigation',{name:'Рабочие зоны Studio'}).waitFor()
   await page.screenshot({path:path.join(out,'before.png')})
   await app.close();app=null;fs.writeFileSync(htmlPath,headHtml)
  }
  app=await fixture()
  const requests=[]
  page.on('request',r=>{if(r.url().includes('/api/kline/connect/'))requests.push(r.url())})
  await page.goto(app.url)
  await page.evaluate(()=>{window.__klineEvents=[];window.addEventListener('studio:telemetry',e=>window.__klineEvents.push(e.detail))})
  await page.getByRole('button',{name:/^Подключение ·/}).click()
  const dialog=page.getByRole('dialog',{name:'Подключение · Bosch 405 / Zero Cal'})
  await dialog.waitFor();await page.waitForTimeout(350)
  assert.equal(requests.length,0);pass('opening Connect does not connect')
  await page.screenshot({path:path.join(out,'after.png')})
  assert.equal(await dialog.getByRole('button',{name:'Подключиться',exact:true}).isDisabled(),true)
  pass('ECU connect requires explicit port selection')
  await dialog.getByLabel('Источник',{exact:true}).selectOption('bench')
  await dialog.getByRole('button',{name:'Подключиться',exact:true}).click()
  await dialog.getByText('МОДЕЛЬ · READ_ONLY',{exact:true}).waitFor()
  assert.equal(await dialog.getByRole('button',{name:'Записать → прочитать → сравнить'}).isDisabled(),true)
  pass('bench read-only disallows write controls')
  let heldResolve;const held=new Promise(resolve=>heldResolve=resolve);let delayOnce=true
  await page.route('**/api/kline/state',async route=>{
   if(delayOnce){delayOnce=false;heldResolve();await new Promise(resolve=>setTimeout(resolve,350))}
   await route.continue()
  })
  await held
  await dialog.getByRole('button',{name:'Читать карту в редактор'}).click()
  await dialog.getByText('Тело карты считано в редактор',{exact:true}).waitFor()
  pass('map read populates existing editor through host route')
  pass('user command waits for in-flight state poll, never dropped')
  await dialog.getByRole('button',{name:'Отключиться',exact:true}).click()
  await dialog.getByText('DISCONNECTED',{exact:true}).waitFor()
  await dialog.getByLabel('Режим',{exact:true}).selectOption('online')
  await dialog.getByRole('button',{name:'Подключиться',exact:true}).click()
  await dialog.getByText('МОДЕЛЬ · ONLINE',{exact:true}).waitFor()
  page.on('dialog',d=>d.accept())
  await dialog.getByRole('button',{name:'Записать → прочитать → сравнить'}).click()
  await page.waitForFunction(()=>!document.querySelector('.klineDialog button')?.disabled)
  await page.waitForTimeout(350)
  await dialog.getByRole('button',{name:'Rollback последней карты'}).click()
  await page.waitForTimeout(350)
  assert.equal(await dialog.getByRole('button',{name:'Rollback последней карты'}).isDisabled(),true)
  pass('write/readback then rollback via UI')
  for(const name of ['Сохранить RAM diff','Экспорт BIN','Журнал AA55 · RAW']){
   const event=page.waitForEvent('download')
   await dialog.getByRole('button',{name,exact:true}).click()
   const download=await event
   await download.saveAs(path.join(out,download.suggestedFilename()))
  }
  const project=JSON.parse(fs.readFileSync(path.join(out,'7951_RAM.studio.json'),'utf8'))
  assert.equal(project.format,'Studio2/B25/1');assert.equal(project.patch.length,0)
  assert.equal(fs.statSync(path.join(out,'7951_RAM_offline.bin')).size,32768)
  pass('RAM diff / 32K offline BIN / RAW log downloads')
  const events=await page.evaluate(()=>window.__klineEvents)
  assert.ok(events.length>=2)
  assert.ok(events.every(e=>e.source==='VIRTUAL_MODEL'&&e.rpm===null&&e.closedLoop===null&&e.narrowbandVolts===null&&e.timeMs<=e.clockMs&&e.raw.length===23))
  pass('telemetry source + host clock + unknown scales remain null')
  assert.ok(requests.every(r=>r.includes('/connect/bench/')));pass('all browser connects use MODEL, never serial')
  await page.screenshot({path:path.join(out,'online-model.png')})
  await dialog.getByRole('button',{name:'Отключиться',exact:true}).click()
  await dialog.getByText('DISCONNECTED',{exact:true}).waitFor()
  await dialog.getByRole('button',{name:'Свернуть',exact:true}).click()
  await page.getByRole('button',{name:/^Подключение ·/}).waitFor({state:'visible'})
  pass('clean disconnect and dialog close')
  await page.setViewportSize({width:600,height:900})
  await page.getByRole('button',{name:/^Подключение ·/}).click()
  await dialog.waitFor()
  await page.screenshot({path:path.join(out,'mobile.png')})
  assert.equal(await dialog.evaluate(n=>n.scrollWidth<=n.clientWidth+2),true)
  pass('narrow viewport dialog has no horizontal overflow')
  assert.deepEqual(errors,[]);pass('no uncaught browser errors')
  console.log(`PASS kline_browser: ${count} checks; exact host/model only; 0 physical devices`)
 } finally {
  fs.writeFileSync(htmlPath,headHtml)
  if(app)await app.close()
  await browser.close()
 }
})().catch(e=>{console.error(e);process.exitCode=1})
