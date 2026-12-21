const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('node:fs'),http=require('node:http'),path=require('node:path'),url=require('node:url')
const html=fs.readFileSync('Studio.html','utf8')
async function run(){
 const browser=await chromium.launch(process.env.STUDIO_BROWSER?{executablePath:process.env.STUDIO_BROWSER,headless:true}:process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH,headless:true}:{channel:'msedge',headless:true})
 const page=await browser.newPage({viewport:{width:1220,height:780},acceptDownloads:true})
 const errs=[];page.on('pageerror',e=>errs.push(String(e)))
 const getButton=(x)=>page.getByRole('button',{name:x,exact:true})
 const assertSource=async s=>await page.locator('.dme31Status[data-source='+s+']').waitFor()
 let srv
 try{
  await page.goto(url.pathToFileURL(path.resolve('Studio.html')).href)
  await page.locator('.engineShell').getByRole('button',{name:'← Карты',exact:true}).click()
  await getButton('Диагностика DME31').click()
  await page.getByRole('article',{name:'Диагностика DME31'}).waitFor()
  if(await page.locator('[data-dme31-job]').count())throw Error('Catalog must not be the landing view')
  await getButton('Функции').click()
  assert.equal(await page.locator('[data-dme31-job]').count(),34)
  for(const [label,n] of [['Проверено в VM',13],['Не подтверждено',6],['Недоступно / отключено',15],['Все',34]]){await getButton(label+' · '+n).click();assert.equal(await page.locator('[data-dme31-job]').count(),n)}
  const catalogTable=page.getByRole('table',{name:'Функции DME31'})
  assert.equal(await catalogTable.getByText('Проверено в общей виртуальной сессии · не текущий ответ.',{exact:true}).count(),10)
  assert.equal(await catalogTable.getByText('Проверено отдельно в VM · не текущий ответ.',{exact:true}).count(),3)
  assert.equal(await catalogTable.getByText('Отключено: меняет состояние · не текущий ответ.',{exact:true}).count(),14)
  const coRow=catalogTable.getByRole('row').filter({hasText:'30 ·'})
  assert.match(await coRow.innerText(),/Недоступно для этой прошивки · не текущий ответ/)
  await coRow.getByRole('button').click()
  assert.match(await page.getByLabel('Карточка функции').innerText(),/Недоступно для этой прошивки · не текущий ответ/)

  await getButton('Диагностический сеанс').click()
  assert.equal(await getButton('Короткий тест DME 405').isEnabled(),false)
  assert.equal(await page.locator('.diagSummary button').count(),3)
  await page.getByText('Не прочитана',{exact:true}).waitFor()
  // Loopback fixture only. Nothing sent to an ECU or to a native worker.
  const run='a'.repeat(32)
  let mode='blocked', slot=0, reqs=[]
  srv=http.createServer((req,res)=>{
   const reply=v=>{res.setHeader('content-type','application/json');res.end(JSON.stringify(v))}
   if(req.url==='/'){res.setHeader('content-type','text/html; charset=utf-8');return res.end(html.replace('__MOTRONIC_LOCAL__','b'.repeat(32)))}
   if(req.url==='/api/state')return reply({source:'NONE',state:'fixture',run:null,done:true,frame:null,hits:[],history:[],totals:[]})
   reqs.push(req.url)
   if(req.method!=='POST'||req.headers['x-studio']!=='b'.repeat(32)){res.statusCode=403;return res.end()}
   if(mode==='blocked')return reply({status:'UNAVAILABLE',run:null,source:'NONE',kind:'NONE',reason:'BLOCKED_NATIVE_PROFILE'})
   const isEnd=req.url==='/api/diag/end/'+run
   const isStart=req.url==='/api/diag/start'
   const base={source:'STOCK_B25_DME31_WINDOWS',kind:'DME31_VM',run,status:isEnd?'CLOSED':isStart?'OPENING':'LIVE',nativeCloseTick:isEnd?99999:null,identity:isStart||isEnd?null:{value:'405 TEST FIXTURE',modelTick:100,wireLine:4},dtc:{status:'UNAVAILABLE',reason:'FIXTURE_DTC_NOT_READ',records:[]},samples:[]}
   if(mode==='foreign'&&!isStart&&!isEnd)base.run='e'.repeat(32)
   if(mode==='empty'&&!isStart&&!isEnd){base.capabilities={readDtc:true};base.dtc={status:'VERIFIED_EMPTY',records:[],run,epoch:1,readId:run+':1',responseTick:101}}
   if(!isStart&&!isEnd){if(mode!=='frozen')++slot;const tick=2000+slot*1000;base.samples=[{job:'STATUS_MOTORDREHZAHL',run,slot,epoch:1,appliedTick:tick-50,requestTick:tick-30,responseTick:tick,wireLine:7,raw:21,display:'840',unit:'1/min',encoding:'RAW8',fresh:true}]}
   return reply(base)
  })
  await new Promise(resolve=>srv.listen(0,'127.0.0.1',resolve))
  await page.goto('http://127.0.0.1:'+srv.address().port)
  await getButton('Диагностика DME31').click()
  assert.equal(await getButton('Короткий тест DME 405').isEnabled(),false)
  await page.getByLabel('Блок диагностики').selectOption('405');await getButton('Короткий тест DME 405').click()
  await page.getByText('BLOCKED_NATIVE_PROFILE',{exact:true}).waitFor()
  await page.locator('.dme31Status[data-freshness=NONE]').waitFor()
  assert.equal(await getButton('Отключиться').isEnabled(),false)
  mode='withFixture';await getButton('Короткий тест DME 405').click()
  await page.getByText('405 TEST FIXTURE',{exact:true}).waitFor()
  await page.getByText(/Частичный: связь и параметры есть/).waitFor()
  await getButton('Текущие значения').click()
  await page.getByRole('img',{name:'График свежих ответов одного сеанса по тактам'}).waitFor()
  assert.match(await page.getByRole('table',{name:'Свежие ответы DME31'}).innerText(),/840 об\/мин/)
  await page.screenshot({path:process.env.DIS_SCREENSHOT||'DIS.png'})
  await getButton('Ошибки').click()
  assert.equal(await getButton('Прочитать память ошибок').isEnabled(),false)
  assert.match(await page.locator('.dme31').innerText(),/Не прочитано.*FIXTURE_DTC_NOT_READ/)
  const save=getButton('Сохранить короткий тест (JSON)');
  async function capture(){
   const dl=page.waitForEvent('download');await save.click();
   const file=await dl;assert.equal(file.suggestedFilename(),'DME31-short-test-'+run+'.json');
   return JSON.parse(fs.readFileSync(await file.path(),'utf8'));
  }
  const partial=await capture();
  assert.equal(partial.scope,'STOCK_B25_VIRTUAL_ONLY');
  assert.equal(partial.run,run);assert.equal(partial.epoch,1);assert.equal(partial.samples[0].raw,21);
  assert.equal(partial.fault.records,null);assert.equal(partial.fault.status,'UNAVAILABLE');
  mode='empty';
  await page.getByText(/Память ошибок пуста по полному ответу/).waitFor();
  const complete=await capture();
  assert.equal(complete.fault.status,'VERIFIED_EMPTY');assert.deepEqual(complete.fault.records,[]);assert.equal(complete.fault.responseTick,101);
  mode='frozen';
  await page.waitForFunction(()=>[...document.querySelectorAll('button')].some(b=>b.textContent==='Сохранить короткий тест (JSON)'&&b.disabled));
  await page.locator('.dme31Status[data-freshness=STALE]').waitFor()
  await getButton('Текущие значения').click()
  assert.equal(await page.getByRole('table',{name:'Свежие ответы DME31'}).count(),0)
  await page.getByText('Данные устарели: новых ответов нет. Архив и модель сюда не подставляются.',{exact:true}).waitFor()
  mode='withFixture';
  await page.locator('.dme31Status[data-freshness=FRESH]').waitFor()
  await getButton('Тест-план').click()
  await page.getByLabel('Неустойчивый холостой ход').check()
  await getButton('Сформировать план проверок').click()
  assert.match(await page.getByRole('region',{name:'План по симптомам'}).innerText(),/Обороты: 840[\s\S]+ДМРВ: нет свежего ответа/)
  await getButton('Функции').click()
  assert.equal(await page.locator('[data-dme31-job]').count(),34)
  await getButton('Диагностический сеанс').click()
  mode='foreign'
  await page.getByText(/Чужой сеанс/).waitFor()
  assert.equal(await save.isEnabled(),false)
  await getButton('Текущие значения').click()
  assert.equal(await page.getByRole('table',{name:'Свежие ответы DME31'}).count(),0)
  mode='withFixture'
  await getButton('Отключиться').click()
  await page.getByText('Сеанс закрыт',{exact:true}).waitFor()
  assert.equal(await save.isEnabled(),false)
  assert.equal(await page.getByRole('table',{name:'Свежие ответы DME31'}).count(),0)
  assert.ok(reqs.every(s=>s==='/api/diag/start'||s==='/api/diag/state/'+run||s==='/api/diag/end/'+run))
  assert.deepEqual(errs,[])
  console.log('PASS browser fixture: explicit 405 handshake, pinned session, graph, faults not read, test plan, foreign-run clear and close')
 }finally{if(srv)await new Promise(resolve=>srv.close(resolve));await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
