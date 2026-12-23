'use strict'
// Actual Studio interface, an explicit synthetic HTTP application fixture; no worker/ROM.
const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('node:fs'),http=require('node:http'),path=require('node:path')
const html=fs.readFileSync(path.join(__dirname,'../Studio.html'),'utf8'),key='b'.repeat(32),calls=[],ids=['a','b','c','d'].map(c=>c.repeat(32))
let stage='waiting',run=null,opened=0
const api=http.createServer((req,res)=>{
 function json(v,code=200){res.writeHead(code,{'content-type':'application/json'});res.end(JSON.stringify(v))}
 if(req.url==='/')return res.end(html.replace('__MOTRONIC_LOCAL__',key))
 if(req.method!=='POST'||req.headers['x-studio']!==key)return json({},403)
 const op=req.url;calls.push(op)
 if(op==='/api/startfrost'||op==='/api/startfrostwarmintake'||op==='/api/start'){
  assert.ok(!run||run.done)
  run={id:ids[opened++],frost:op.startsWith('/api/startfrost'),iat:op.includes('warmintake')?20:-20,done:false,crank:false,slot:-1}
 }else if(op==='/api/crank/'+run?.id&&!run.done&&run.frost&&stage==='own')run.crank=true
 else if(op==='/api/stop/'+run?.id)run.done=true
 else if(op!=='/api/state')return json({error:'not permitted by UI fixture'},403)
 const done=!run||run.done;let frame=null,prestart=null
 if(run?.frost)prestart={source:'HOST_MODEL_INPUTS',preset:'FROST_LAB',run:stage==='foreign'?ids[3]:run.id,
  requestedCoolantC:-20,requestedIntakeC:run.iat,phase:done?'CLOSED':run.crank?'STARTER_SELECTED':'WAITING_FRAME',slot:null}
 if(!done&&(!run.frost||stage!=='waiting')){
  const slot=++run.slot,rpm=run.frost?(run.crank?180:0):870
  frame={slot,tick:(slot+1)*320000,rpm,ect:run.frost?(run.crank&&run.iat===20?-19.995240:-20):82,air:run.frost?run.iat:20,pedal:0,load:11,ram:Array(8).fill(0),
   model:{mafV:1.90,tpsV:.5,battery:12.6,o2:.45,afr:14.7,spark:9,injector:0,dwell:2.9,torque:0,idle:28,brakeNm:0,holdRpm:0,
    fuelCut:false,fan:false,starter:run.crank,running:!run.frost}}
  if(prestart&&!run.crank){prestart.phase='APPLIED_AT_REST';prestart.slot=slot}
 }
 json({source:'B25_VM',state:done?'OFF':'FIXTURE',done,run:run?.id??null,prestart,frame,hits:[],history:[],totals:[]})
});
(async()=>{
 let browser
 try{
  await new Promise(ok=>api.listen(0,'127.0.0.1',ok))
  browser=await chromium.launch(process.env.STUDIO_BROWSER?{executablePath:process.env.STUDIO_BROWSER,headless:true,args:['--no-sandbox']}:{channel:'msedge',headless:true})
  const page=await browser.newPage({viewport:{width:1400,height:980}}),errors=[]
  page.on('pageerror',e=>errors.push(String(e)))
  await page.goto('http://127.0.0.1:'+api.address().port)
  const b=n=>page.getByRole('button',{name:n,exact:true}),box=page.locator('.engineShell')
  const eb=n=>box.getByRole('button',{name:n,exact:true}),starter=box.getByRole('button',{name:/Стартер/})
  const lab=box.getByLabel('Мороз (лаборатория)',{exact:true}),warm=box.getByLabel('Задать температуры до стартера')
  await b('Виртуальный стенд').click()
  await warm.check()
  const ct=box.getByLabel('Начальная ОЖ B25'),iat=box.getByLabel('Начальный впуск B25')
  assert.equal(await ct.inputValue(),'82');assert.equal(await iat.inputValue(),'20')
  await ct.fill('-20');assert.equal(await eb('Подготовить стенд').isDisabled(),true)
  await lab.check();await ct.waitFor({state:'hidden'});assert.equal(await warm.isChecked(),false)
  await eb('Подготовить мороз').click()
  await box.getByText('Ожидание свежего окна без прокрутки.',{exact:true}).waitFor()
  assert.equal(await starter.isDisabled(),true);assert.equal(await lab.isDisabled(),true)
  stage='foreign';await box.getByText('Неполный кадр VM',{exact:true}).waitFor()
  assert.equal(await starter.isDisabled(),true)
  stage='own';await box.getByText('Принято окно при 0 об/мин. Теперь можно включить стартер.',{exact:true}).waitFor()
  assert.equal(await box.getByLabel('Воздух на впуске').inputValue(),'-20')
  assert.equal(await box.getByLabel('Температура ОЖ').inputValue(),'-20')
  await starter.click();await box.getByText('Начальные условия были внесены до прокрутки.',{exact:true}).waitFor()
  assert.equal(await lab.isDisabled(),true)
  assert.equal(await box.getByLabel('Воздух на впуске').isDisabled(),true)
  assert.equal(await box.getByLabel('Нагрузка стенда').isDisabled(),true)
  await eb('Стоп').click();await page.waitForFunction(()=>!document.querySelector('.engineShell fieldset')?.disabled)
  assert.equal(await lab.isEnabled(),true)
  stage='waiting';await box.getByLabel('Впуск в лаборатории').selectOption('20')
  await eb('Подготовить мороз').click()
  await box.getByText('Ожидание свежего окна без прокрутки.',{exact:true}).waitFor()
  stage='own';await box.getByText('Принято окно при 0 об/мин. Теперь можно включить стартер.',{exact:true}).waitFor()
  assert.equal(await box.getByLabel('Воздух на впуске').inputValue(),'20')
  assert.equal(await box.getByLabel('Температура ОЖ').inputValue(),'-20')
  await starter.click();await box.getByText('Начальные условия были внесены до прокрутки.',{exact:true}).waitFor()
  assert.match(await box.locator('[data-id=b25-prestart]').innerText(),/ОЖ -20 °C, впуск 20 °C/)
  await eb('Стоп').click();await page.waitForFunction(()=>!document.querySelector('.engineShell fieldset')?.disabled)
  await eb('← Карты').click();await b('▶  Пуск стенда').click();await b('■  Стоп стенда').waitFor()
  await b('Виртуальный стенд').click();assert.equal(await box.locator('[data-id=b25-prestart]').count(),0)
  await eb('Стоп').click()
  assert.deepEqual(calls.filter(x=>x!=='/api/state'),['/api/startfrost','/api/crank/'+ids[0],'/api/stop/'+ids[0],'/api/startfrostwarmintake','/api/crank/'+ids[1],'/api/stop/'+ids[1],'/api/start','/api/stop/'+ids[2]])
  assert.deepEqual(errors,[])
  console.log('PASS Chromium '+browser.version()+': fixed frost selection, deny foreign run, own passive windows at −20/−20 and −20/+20, manual crank, frozen IAT, OFF, then normal run; synthetic HTTP only')
 }finally{if(browser)await browser.close();if(api.listening)await new Promise(ok=>api.close(ok))}
})().catch(e=>{console.error(e);process.exitCode=1})
