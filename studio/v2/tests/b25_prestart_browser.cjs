'use strict'
const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('node:fs'),http=require('node:http'),path=require('node:path')
const html=fs.readFileSync(path.join(__dirname,'../Studio.html'),'utf8'),key='b'.repeat(32);
const requests=[],runs=['a','b'].map(x=>x.repeat(32))
let active=null,firstWindowAllowed=false,swapBeforeReady=true,runCount=0
const api=http.createServer((req,res)=>{
 const json=(v,code)=>{res.writeHead(code||200,{'content-type':'application/json'});res.end(JSON.stringify(v))}
 if(req.url==='/')return res.end(html.replace('__MOTRONIC_LOCAL__',key))
 if(req.method!=='POST'||req.headers['x-studio']!==key)return json({},403)
 const op=req.url;requests.push(op)
 if(op==='/api/startprepared/46/12'||op==='/api/start'){
  assert.ok(!active||active.done)
  active={run:runs[runCount++],slot:-1,prepared:op.includes('prepared'),crank:false,done:false}
 }else if(op==='/api/crank/'+active?.run&&!active.done&&active.prepared&&firstWindowAllowed)active.crank=true
 else if(op==='/api/stop/'+active?.run)active.done=true
 else if(op!=='/api/state')return json({error:'out of scope in app fixture'},403)
 const done=!active||active.done,run=active?.run??null
 let prestart=null,frame=null
 if(active?.prepared){
  prestart={run,source:'HOST_MODEL_INPUTS',phase:done?'CLOSED':active.crank?'STARTER_SELECTED':'WAITING_FRAME',slot:null,requestedCoolantC:46,requestedIntakeC:12}
 }
 if(!done&&(!active.prepared||firstWindowAllowed)){
  const slot=++active.slot,rpm=!active.prepared?864:active.crank?255:0
  frame={slot,tick:(slot+1)*320000,rpm,ect:active.prepared?(swapBeforeReady?12:46):82,pedal:0,load:11,air:active.prepared?(swapBeforeReady?46:12):20,ram:[0,0,0,0,0,0,0,0],
   model:{mafV:1.90,tpsV:.5,battery:12.6,o2:.45,afr:14.7,spark:9,injector:0,dwell:2.9,torque:0,idle:28,brakeNm:0,holdRpm:0,fuelCut:false,fan:false,starter:active.crank,running:false}}
  if(prestart&&!active.crank){prestart.phase='APPLIED_AT_REST';prestart.slot=slot}
 }
 json({source:'B25_VM',state:done?'OFF':'FIXTURE',run,done,frame,prestart,hits:[],history:[],totals:[]})
})
;(async()=>{
 let browser
 try{
  await new Promise(ok=>api.listen(0,'127.0.0.1',ok))
  browser=await chromium.launch(process.env.STUDIO_BROWSER?{executablePath:process.env.STUDIO_BROWSER,headless:true,args:['--no-sandbox']}:{channel:'msedge',headless:true})
  const page=await browser.newPage({viewport:{width:1400,height:460}}),errors=[]
  page.on('pageerror',e=>errors.push(String(e)))
  await page.goto('http://127.0.0.1:'+api.address().port)
  const b=name=>page.getByRole('button',{name,exact:true}),engine=page.locator('.engineShell')
  const eb=name=>engine.getByRole('button',{name,exact:true})
  const starter=engine.getByRole('button',{name:/Стартер/})
  await b('Виртуальный стенд').click()
  const check=engine.getByLabel('Задать температуры до стартера')
  assert.equal(await check.isChecked(),false)
  await check.check()
  const ect=engine.getByLabel('Начальная ОЖ B25'),intake=engine.getByLabel('Начальный впуск B25')
  assert.equal(await ect.inputValue(),'82');assert.equal(await intake.inputValue(),'20')
  await ect.fill('101');assert.equal(await eb('Подготовить стенд').isDisabled(),true)
  await ect.fill('46');assert.equal(await intake.inputValue(),'20')
  await intake.fill('51');assert.equal(await eb('Подготовить стенд').isDisabled(),true)
  await intake.fill('12');assert.equal(await ect.inputValue(),'46')
  await eb('Подготовить стенд').click()
  await engine.getByText('Ожидание свежего окна без прокрутки.',{exact:true}).waitFor()
  assert.equal(await starter.isDisabled(),true);assert.equal(await ect.isDisabled(),true);assert.equal(await intake.isDisabled(),true)
  assert.ok(!requests.some(r=>r.startsWith('/api/crank')||r.startsWith('/api/inputs')))
  const readings=engine.locator('.metrics > div').filter({hasText:/^ОЖ и впуск/})
  firstWindowAllowed=true
  await readings.getByText('12.0 °C',{exact:true}).waitFor()
  assert.match(await readings.innerText(),/12\.0 °C\s*46 °C/,'fixture sends swapped sensor readings before valid window')
  assert.equal(await starter.isDisabled(),true,'swapped channels must not authorize start')
  assert.ok(!requests.some(r=>r.startsWith('/api/crank')))
  swapBeforeReady=false
  await engine.getByText('Принято окно при 0 об/мин. Теперь можно включить стартер.',{exact:true}).waitFor()
  assert.equal(await starter.isEnabled(),true)
  const prepared=engine.locator('[data-id=b25-prestart]')
  assert.match(await prepared.innerText(),/Начальные условия модели: ОЖ 46 °C, впуск 12 °C. Не ответ ЭБУ/);
  assert.match(await readings.innerText(),/46\.0 °C\s*12 °C/)
  await starter.click()
  await engine.getByText('Начальные условия были внесены до прокрутки.',{exact:true}).waitFor()
  await eb('Стоп').click()
  await page.waitForFunction(()=>!document.querySelector('input[aria-label="Начальная ОЖ B25"]')?.disabled)
  assert.equal(await intake.isEnabled(),true)
  assert.match(await readings.innerText(),/— °C\s*— °C/,'OFF clears prior live readings, not editable preference')
  await eb('← Карты').click()
  await b('▶  Пуск стенда').click();await b('■  Стоп стенда').waitFor();await b('Виртуальный стенд').click()
  await engine.getByText('864',{exact:false}).first().waitFor()
  assert.match(await readings.innerText(),/82\.0 °C\s*20 °C/)
  assert.ok(!await prepared.count())
  await eb('Стоп').click()
  assert.deepEqual(requests.filter(x=>x!=='/api/state'),[
   '/api/startprepared/46/12','/api/crank/'+runs[0],'/api/stop/'+runs[0],'/api/start','/api/stop/'+runs[1]])
  assert.deepEqual(errors,[])
  console.log('PASS Chromium '+browser.version()+': actual Studio UI, synthetic HTTP fixture only; editable separately, locked active, gated starter, OFF and unaffected regular start')
 }finally{if(browser)await browser.close();if(api.listening)await new Promise(ok=>api.close(ok))}
})().catch(e=>{console.error(e);process.exitCode=1})
