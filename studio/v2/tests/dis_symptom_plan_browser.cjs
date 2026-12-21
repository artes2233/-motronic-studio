// DIS symptom plan through bundled Studio and the existing controller; loopback fixtures only.
'use strict'
const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('node:fs'),http=require('node:http'),path=require('node:path')
const html=fs.readFileSync(path.join(__dirname,'../Studio.html'),'utf8'),run='a'.repeat(32),foreign='c'.repeat(32),key='b'.repeat(32)
const calls=[];let sampleSlot=0,mafEnabled=false,freezeMaf=false,mafSample=null,badRun=false,dtcMode='none'
const make=(job,raw,display,unit,slot,responseTick,runId,encoding='RAW10')=>({job,run:runId,slot,epoch:3,appliedTick:responseTick-50,requestTick:responseTick-25,responseTick,wireLine:slot+10,raw,display,unit,encoding,fresh:true})
const server=http.createServer((req,res)=>{
 const json=x=>{res.writeHead(200,{'content-type':'application/json'});res.end(JSON.stringify(x))}
 if(req.url==='/'){res.writeHead(200,{'content-type':'text/html;charset=utf-8'});return res.end(html.replace('__MOTRONIC_LOCAL__',key))}
 if(req.url==='/api/state')return json({source:'NONE',state:'fixture',run:null,done:true,frame:null,hits:[],history:[],totals:[]})
 if(req.method!=='POST'||req.headers['x-studio']!==key||!['/api/diag/start','/api/diag/state/'+run,'/api/diag/end/'+run].includes(req.url)){res.statusCode=403;return res.end()}
 calls.push(req.url);const opening=req.url.endsWith('/start'),closed=req.url.includes('/end/'),runId=badRun&&!opening&&!closed?foreign:run
 const slot=++sampleSlot,tick=3000+slot*1000
 if(mafEnabled&&!freezeMaf)mafSample=make('STATUS_LMM_VOLT',400,'2.31','V',slot,tick-5,runId)
 const samples=[make('STATUS_MOTORDREHZAHL',21,'840','1/min',slot,tick,runId,'RAW8'),make('STATUS_DKP_VOLT',105,'0.51','V',slot,tick-10,runId),make('STATUS_MOTORTEMPERATUR',565,'70','Grad C',slot,tick-15,runId)]
 if(mafEnabled&&mafSample)samples.push(mafSample)
 return json({source:'STOCK_B25_DME31_WINDOWS',kind:'DME31_VM',run:runId,status:opening?'OPENING':closed?'CLOSED':'LIVE',nativeCloseTick:closed?100000:null,
  identity:opening||closed?null:{value:'405 CONTROLLED FIXTURE',modelTick:100,wireLine:4},capabilities:{readDtc:true},
  dtc:dtcMode==='none'?{status:'UNAVAILABLE',reason:'FIXTURE_DTC_NOT_READ',records:[]}:{
   status:'READ',run:runId,epoch:3,readId:dtcMode==='qualified'?runId+':3':'unrelated-read',responseTick:tick-60,records:[{code:41,raw:'2901000000'}]
  },samples:opening||closed?[]:samples})
})
;(async()=>{await new Promise(r=>server.listen(0,'127.0.0.1',r));let b
 try{
  b=await chromium.launch({headless:true,...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{}),args:['--disable-dev-shm-usage','--no-sandbox']})
  const page=await b.newPage({viewport:{width:1350,height:960}})
  page.setDefaultTimeout(15000);page.setDefaultNavigationTimeout(120000)
  const errs=[];page.on('pageerror',e=>errs.push(e.message))
  const button=name=>page.getByRole('button',{name,exact:true})
  await page.goto('http://127.0.0.1:'+server.address().port,{waitUntil:'domcontentloaded'})
  const maps=page.locator('.engineShell').getByRole('button',{name:'← Карты',exact:true})
  if(await maps.isVisible())await maps.click()
  await button('Диагностика DME31').click()
  const station=page.getByRole('region',{name:'Рабочее место диагностики'});await station.getByRole('button',{name:/План проверок/}).click()
  const plan=station.getByRole('region',{name:'Рабочий план DIS'}),row=id=>plan.locator('[data-plan-job="'+id+'"]')
  const maf=row('STATUS_LMM_VOLT'),tps=row('STATUS_DKP_VOLT'),rpm=row('STATUS_MOTORDREHZAHL'),lambda=row('STATUS_L_SONDE')
  await plan.getByLabel('Неустойчивый холостой ход').check()
  await plan.getByRole('button',{name:'Сформировать план проверок'}).click()
  const order=()=>plan.locator('[data-plan-job]').evaluateAll(nodes=>nodes.map(x=>x.getAttribute('data-plan-job')))
  assert.deepEqual(await order(),['STATUS_MOTORDREHZAHL','STATUS_DKP_VOLT','STATUS_LMM_VOLT','STATUS_MOTORTEMPERATUR','STATUS_L_SONDE'])
  assert.equal(calls.length,0)
  assert(await maf.getByRole('button',{name:'Запросить показание'}).isDisabled())
  assert(await maf.getByRole('button',{name:'К графику канала'}).isDisabled())
  await page.getByLabel('Блок диагностики').selectOption('405');await button('Короткий тест DME 405').click()
  await rpm.getByText('840 об/мин',{exact:true}).waitFor()
  await tps.getByText('0.51 В',{exact:true}).waitFor()
  assert.equal(await maf.getAttribute('data-next'),'true')
  assert.match(await plan.innerText(),/Память ошибок: не прочитана/)
  assert.equal(await plan.getByText(/^Код /).count(),0)
  dtcMode='wrong'
  const nextPoll=page.waitForResponse(r=>r.url().endsWith('/api/diag/state/'+run))
  const dtcReply=await (await nextPoll).json()
  await rpm.getByText(new RegExp('такт '+dtcReply.samples[0].responseTick+'(?:\\s|$)')).waitFor()
  assert.equal(await plan.getByText(/^Код /).count(),0)
  dtcMode='qualified'
  await plan.getByText(/Код 29 из ответа блока/).waitFor()
  await maf.getByRole('button',{name:'Запросить показание'}).click()
  await maf.getByText('ДМРВ: ожидание штатного ответа',{exact:true}).waitFor()
  mafEnabled=true
  await maf.getByText('2.31 В',{exact:true}).waitFor()
  await maf.getByRole('button',{name:'К графику канала'}).click()
  await page.getByRole('table',{name:'Свежие ответы DME31'}).waitFor()
  assert.equal(await page.locator('.disWork .disBody select').inputValue(),'STATUS_LMM_VOLT')
  freezeMaf=true
  await maf.getByText('ДМРВ: показание устарело; нужно повторное чтение',{exact:true}).waitFor()
  assert.equal(await maf.getByText('2.31 В',{exact:true}).count(),0)
  assert(await rpm.getByText('840 об/мин',{exact:true}).isVisible())
  assert.match(await lambda.innerText(),/нет свежего ответа|нет подтверждённых/)
  await plan.getByLabel('Неустойчивый холостой ход').uncheck()
  await plan.getByLabel('Нестабильная смесь после прогрева').check()
  await plan.getByRole('button',{name:'Сформировать план проверок'}).click()
  assert.deepEqual(await order(),['STATUS_MOTORTEMPERATUR','STATUS_L_SONDE','STATUS_DKP_VOLT','STATUS_LMM_VOLT','STATUS_MOTORDREHZAHL'])
  badRun=true
  await plan.getByText(/Нет подтверждённых данных текущего виртуального сеанса/).waitFor()
  assert.equal(await plan.getByText('840 об/мин',{exact:true}).count(),0)
  badRun=false;await button('Отключиться').click()
  await page.getByText('Сеанс закрыт',{exact:true}).waitFor()
  assert.equal(await plan.getByText('2.31 В',{exact:true}).count(),0)
  assert.equal(calls.filter(x=>x==='/api/diag/start').length,1)
  assert.equal(calls.filter(x=>x==='/api/diag/end/'+run).length,1)
  assert(calls.every(x=>['/api/diag/start','/api/diag/state/'+run,'/api/diag/end/'+run].includes(x)))
  assert.deepEqual(errs,[])
  console.log('PASS Studio DIS symptom plan: sequence changes by symptom, current named readings, graph jump, stale per channel, foreign and closed session cleared; loopback only, Chromium '+b.version())
 }finally{if(b)await b.close();await new Promise(r=>server.close(r))}
})().catch(e=>{console.error(e);process.exitCode=1})
