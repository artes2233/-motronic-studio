// Full product controls against a numeric-loopback fake backend, NEVER StudioHost COM.
const fs=require('node:fs'),http=require('node:http'),assert=require('node:assert/strict'),path=require('node:path')
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright')
const run='a'.repeat(32),key='b'.repeat(32),root=path.resolve(__dirname,'..'),out=process.env.KW71_SCREENSHOT_DIR||'/tmp/kw71-media'
fs.mkdirSync(out,{recursive:true})
const sample=(sequence,timeMs,name,raw,value,unit,payloadHex)=>({source:'STOCK_KW71',provenance:'DME31.prg',quality:'DME31_PRG_DISPLAY_UNCALIBRATED',key:name,sequence,timeMs,raw,value,unit,payloadHex})
let current={state:'READ_ONLY',error:'',runId:run,clockMs:1000,identity:'5040021620',baud:10000,hardware:'UNVERIFIED_ON_HARDWARE',samples:[sample(3,1000,'rpm',21,840,'1/min','1507')],faults:[],faultsComplete:null,requests:1},calls=[],mode='before'
const server=http.createServer((req,res)=>{
 if(req.url==='/'){res.setHeader('Content-Type','text/html; charset=utf-8');return res.end(fs.readFileSync(mode==='before'?process.env.KW71_BEFORE_HTML:path.join(root,'Studio.html'),'utf8').replaceAll('__MOTRONIC_LOCAL__',key))}
 if(req.url.startsWith('/api/kw71/')){
  const op=req.url.slice('/api/kw71/'.length);calls.push(op)
  if(op.startsWith('connect/')){assert.equal(op,'connect/com3/0/echo/idle')}
  else if(op.startsWith('state/')){current={...current,clockMs:1100,samples:[current.samples[0],sample(5,1100,'narrowbandVolts',360,.45,'V','0168')],requests:2}}
  else if(op.startsWith('end/'))current={...current,state:'DISCONNECTED'}
  else if(op.startsWith('faults/'))current={...current,faults:['0102030405'],faultsComplete:true}
  else if(op.startsWith('log/')){res.setHeader('Content-Type','application/json');return res.end(JSON.stringify({schema:'studio-stock-kw71/v1',source:'STOCK_KW71',run,clock:'host monotonic ms',hardware:'UNVERIFIED_ON_HARDWARE',samples:current.samples}))}
  else throw Error('Unexpected KW71 op '+op)
  res.setHeader('Content-Type','application/json');return res.end(JSON.stringify(current))
 }
 res.setHeader('Content-Type','application/json');res.end(JSON.stringify({run:null,source:'',state:'OFF',done:true,frame:null,hits:[],history:[],totals:[]}))
})
;(async()=>{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));const url='http://127.0.0.1:'+server.address().port
 const browser=await chromium.launch({headless:true,args:['--no-sandbox']})
 try{
  const page=await browser.newPage({viewport:{width:1440,height:1050},deviceScaleFactor:2}),errors=[]
  page.on('pageerror',e=>errors.push(e.message));await page.addInitScript(()=>{window.kw71Events=[];addEventListener('studio:telemetry',e=>window.kw71Events.push(e.detail))})
  await page.goto(url);await page.getByRole('button',{name:'Экспорт BIN',exact:true}).waitFor();await page.screenshot({path:path.join(out,'before.png')});assert.equal(await page.getByRole('button',{name:'Стоковая прошивка · KW71',exact:true}).count(),0)
  mode='after';await page.reload();await page.getByRole('button',{name:'Стоковая прошивка · KW71',exact:true}).click();const dialog=page.getByRole('dialog',{name:'Подключение STOCK KW71'})
  await dialog.waitFor();assert.equal(await dialog.getByLabel('Источник KW71').inputValue(),'stock')
  const connect=dialog.getByRole('button',{name:'Подключить KW71 · только чтение',exact:true});assert.equal(await connect.isEnabled(),false)
  await page.screenshot({path:path.join(out,'after.png')})
  await dialog.getByRole('checkbox',{name:/Подтверждаю сейчас/}).check();await connect.click()
  await page.waitForFunction(()=>window.kw71Events.length===2)
  const events=await page.evaluate(()=>window.kw71Events)
  assert.equal(events[0].rpm,840);assert.equal(events[0].narrowbandVolts,null);assert.equal(events[1].rpm,null);assert.equal(events[1].narrowbandVolts,.45)
  for(const e of events){assert.equal(e.source,'STOCK_KW71');assert.equal(e.provenance,'DME31.prg');assert.equal(e.load,null);assert.equal(e.throttle,null);assert.equal(e.running,null);assert.equal(e.fuelCut,null);assert.equal(e.closedLoop,null);assert.equal(e.hardware,'UNVERIFIED_ON_HARDWARE')}
  await dialog.getByRole('button',{name:'Прочитать память ошибок · RAW',exact:true}).click();await dialog.getByText(/0102030405/).waitFor()
  const downloadPromise=page.waitForEvent('download');await dialog.getByRole('button',{name:'Сохранить журнал KW71',exact:true}).click();const download=await downloadPromise,downloadPath=path.join(out,'STOCK_KW71.json');await download.saveAs(downloadPath)
  await dialog.getByRole('button',{name:'Отключить KW71',exact:true}).click();await page.waitForFunction(()=>document.querySelector('dialog.kw71Dialog').textContent.includes('DISCONNECTED'))
  await dialog.getByRole('combobox').nth(1).selectOption('ads');assert.equal(await connect.isEnabled(),false);await dialog.getByText(/распиновка RTS\/DTR/i).waitFor()
  await dialog.getByRole('button',{name:'Закрыть',exact:true}).click()
  await page.getByRole('button',{name:'Журнал · архив',exact:true}).click();await page.getByLabel('Файл заезда A',{exact:true}).setInputFiles(downloadPath);await page.locator('[data-log-meta="A"]').filter({hasText:'STOCK_KW71'}).waitFor();await page.screenshot({path:path.join(out,'archive.png')})
  assert.deepEqual(errors,[]);assert.ok(calls.some(x=>x.startsWith('end/')));assert.ok(!calls.some(x=>/write|clear|actuator/.test(x)))
  console.log('PASS KW71 browser: real product controls, consent guard, 2 sparse telemetry events, fault read, download/import existing logger, disconnect, ADS guard; FAKE_BACKEND_ONLY')
 }finally{await browser.close();server.close()}
})().catch(e=>{console.error(e);server.close();process.exitCode=1})
