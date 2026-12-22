// Actual Studio shell with an offline entry and a controlled local data-source fixture.
const fs=require('node:fs'),http=require('node:http'),path=require('node:path'),assert=require('node:assert/strict')
const {chromium}=require('playwright-core')
const file=path.join(__dirname,'../Studio.html'),html=fs.readFileSync(file,'utf8'), key='b'.repeat(32),run='a'.repeat(32)
let mode='WAIT',slot=30,pollCount=0;const requests=[]
const server=http.createServer((req,res)=>{
 if(req.url==='/'){res.writeHead(200,{'content-type':'text/html;charset=utf-8'});return res.end(html.replace('__MOTRONIC_LOCAL__',key))}
 if(req.url==='/favicon.ico'){res.writeHead(204);return res.end()}
 if(req.method!=='POST'||req.headers['x-studio']!==key){res.writeHead(403);return res.end()}
 requests.push(req.url)
 if(req.url!=='/api/state'){res.writeHead(404);return res.end()}
 pollCount++
 const live=mode!=='OFF',n=(++slot+1)*480000,frame=['MODEL','LIVE','FOREIGN','PAIR'].includes(mode)?{
  slot,tick:n/3*2,nativeTick:n,rpm:840,pedal:0,load:11,air:20,ect:82,ram:[21,0,0,82,0xdc,6,0,0],model:{
   tpsV:.50,mafV:2,battery:13.8,o2:.45,afr:14.7,spark:10,injector:2,torque:28,idle:25,dwell:2,brakeNm:0,holdRpm:0,
   fuelCut:false,fan:false,starter:false,running:true
  }
 }:null
 if(mode==='LIVE'||mode==='FOREIGN'||mode==='PAIR')frame.rpmEvidence={schema:'studio-v2-b25-cd/v1',source:'STOCK_B25_VM_RAM',
  run:mode==='FOREIGN'?'c'.repeat(32):run,slot,nativeTick:n,nativeHz:12000000,address:0xcd,raw:21}
 const view={source:'B25_VM',run,state:live?'Контролируемый пример':'Питание выключено',done:!live,frame,hits:[],history:[],totals:[],
  pair:mode==='PAIR'?{run,slots:20,complete:false}:null}
 res.writeHead(200,{'content-type':'application/json'});res.end(JSON.stringify(view))
})
;(async()=>{await new Promise(r=>server.listen(0,'127.0.0.1',r));let b
 try{
  b=await chromium.launch({headless:true,...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{}),args:['--no-sandbox','--disable-dev-shm-usage']})
  const page=await b.newPage({viewport:{width:1440,height:930}}),errors=[]
  page.setDefaultTimeout(25000);page.setDefaultNavigationTimeout(120000);page.on('pageerror',e=>errors.push(e.message))
  await page.goto(require('node:url').pathToFileURL(file).href,{waitUntil:'domcontentloaded'})
  const engine=page.locator('.engineShell'),main=page.locator('main.studioMain'),nav=main.locator('header .studioAreaNav')
  const status=main.locator('footer .studioStatus'),btn=(d,name)=>d.getByRole('button',{name,exact:true})
  const wait=mode=>main.locator('footer [data-source-status="'+mode+'"]').waitFor()
  const selected=region=>region.locator('[aria-current=page]').getAttribute('data-studio-area')
  await engine.locator('[data-source-status=MODEL]').waitFor()
  if(process.env.SHELL_SCREENSHOT_DIR)await engine.screenshot({path:path.join(process.env.SHELL_SCREENSHOT_DIR,'motronic-studio-modern-engine.png')})
  assert.equal(await selected(engine.locator('.studioAreaNav')),'engine')
  const engineMaps=btn(engine,'← Карты');await engineMaps.focus();await engineMaps.press('Enter')
  await wait('OFF');assert.equal(await selected(nav),'maps');await main.locator('.matrix').waitFor()
  if(process.env.SHELL_SCREENSHOT_DIR)await main.screenshot({path:path.join(process.env.SHELL_SCREENSHOT_DIR,'motronic-studio-modern-maps.png')})
  const map=btn(nav,'Карты')
  const focused=()=>page.evaluate(()=>document.activeElement.getAttribute('data-studio-area'))
  await map.focus();await map.press('ArrowRight');assert.equal(await focused(),'live')
  assert.equal(await selected(nav),'maps')
  await page.keyboard.press('End');assert.equal(await focused(),'expert')
  await page.keyboard.press('ArrowLeft');await page.keyboard.press('ArrowLeft');assert.equal(await focused(),'logs')
  await page.keyboard.press('Enter');await wait('ARCHIVE');assert.equal(await selected(nav),'logs')
  await btn(nav,'Журнал · архив').press('Home');assert.equal(await focused(),'dash')
  await page.keyboard.press('ArrowRight');assert.equal(await focused(),'maps');await page.keyboard.press('Enter');await wait('OFF')
  assert.equal(await selected(nav),'maps')
  await btn(nav,'ECU Explorer').click();assert.equal(await selected(nav),'expert')
  for(const [label,dialog] of [['Калибровки A/B','.calibrationWindow'],['Паспорт ЭБУ','.ecuExplorerDialog'],['Карта → мотор','.fuelWindow'],['Лаборатория карты','.mapImpactDialog']]){
   await btn(main,label).click()
   await main.locator(dialog).waitFor()
   await btn(main.locator(dialog),'Закрыть ×').click()
  }
  await btn(nav,'Карты').click();assert.equal(await selected(nav),'maps')
  await btn(nav,'Виртуальный стенд').click();await engine.locator('[data-source-status=MODEL]').waitFor()
  await btn(engine,'Диагностика DME31').click()
  const dis=main.getByRole('dialog',{name:'Диагностика DME31'});await dis.waitFor()
  assert.equal(await selected(nav),'diagnostics')
  await dis.getByRole('region',{name:'Рабочее место диагностики'}).waitFor()
  if(process.env.SHELL_SCREENSHOT_DIR)await page.screenshot({path:path.join(process.env.SHELL_SCREENSHOT_DIR,'motronic-studio-modern-dis.png')})
  await page.keyboard.press('Escape');await dis.waitFor({state:'hidden'})
  assert.equal(await selected(nav),'maps')
  await nav.locator('[data-studio-area=diagnostics]:focus').waitFor()
  assert.deepEqual(requests,[])
  await page.goto('http://127.0.0.1:'+server.address().port,{waitUntil:'domcontentloaded'})
  await wait('WAIT');assert.match(await status.innerText(),/ОЖИДАНИЕ/)
  mode='MODEL';await wait('MODEL');assert.match(await status.innerText(),/нет свежего наблюдения/)
  mode='LIVE';await wait('LIVE');assert.match(await status.innerText(),/не DIS/)
  await btn(nav,'Журнал · архив').click();await wait('ARCHIVE');assert.equal(await main.locator('footer [data-source-status=LIVE]').count(),0)
  await btn(nav,'Карты').click();await wait('LIVE')
  mode='FOREIGN';await wait('MODEL')
  mode='PAIR';await wait('WAIT');assert.match(await status.innerText(),/ЭКСПЕРИМЕНТ/)
  mode='OFF';await wait('OFF');assert.equal(await status.locator('.studioStatusRun').count(),0)
  assert(pollCount>0&&requests.every(s=>s==='/api/state'))
  assert.deepEqual(errors,[])
  console.log('PASS Chromium '+b.version()+': maps/engine/DIS/archive; arrows, Home/End, Enter, Escape; A/B/passport/F0FC/lab; OFF/wait/model/native-proof/foreign/archive/pair. Controlled loopback only.')
 }finally{if(b)await b.close();await new Promise(r=>server.close(r))}
})().catch(e=>{console.error(e);process.exitCode=1})
