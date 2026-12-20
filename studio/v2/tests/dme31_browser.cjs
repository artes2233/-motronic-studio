const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('node:fs'),http=require('node:http'),path=require('node:path'),url=require('node:url')
const html=fs.readFileSync('Studio.html','utf8')
async function run(){
 const browser=await chromium.launch(process.env.STUDIO_BROWSER?{executablePath:process.env.STUDIO_BROWSER,args:['--no-sandbox','--disable-dev-shm-usage'],headless:true}:{channel:'msedge',headless:true})
 const page=await browser.newPage({viewport:{width:1220,height:780}})
 const errs=[];page.on('pageerror',e=>errs.push(String(e)))
 const getButton=(x)=>page.getByRole('button',{name:x,exact:true})
 const assertSource=async s=>await page.locator('.dme31Status[data-source='+s+']').waitFor()
 let srv
 try{
  await page.goto(url.pathToFileURL(path.resolve('Studio.html')).href)
  await page.locator('.engineShell').getByRole('button',{name:'← Карты',exact:true}).click()
  await getButton('Диагностика DME31').click()
  await page.getByRole('article',{name:'Диагностика DME31'}).waitFor()
  assert.equal(await page.locator('[data-dme31-job]').count(),34)
  await page.getByRole('searchbox',{name:'Найти функцию DME31'}).fill('STEUERN_EV_1')
  const card=page.locator('[data-dme31-job=STEUERN_EV_1]')
  assert.equal(await page.locator('[data-dme31-job]').count(),1)
  await card.getByRole('button').click()
  assert.match(await page.locator('.dme31Detail').innerText(),/PRG_STATIC_DESCRIPTION_NOT_A_VM_REPLY[\s\S]+Не выполняется/)
  await page.getByRole('searchbox',{name:'Найти функцию DME31'}).fill('STATUS_GESCHWINDIGKEIT')
  await page.locator('[data-dme31-job=STATUS_GESCHWINDIGKEIT]').getByRole('button').click()
  assert.match(await page.locator('.dme31Detail').innerText(),/RAW 19[\s\S]+не км\/ч/)
  await getButton('Ответы ЭБУ').click();await assertSource('NONE')
  assert.match(await page.locator('.dme31Status').innerText(),/Офлайн/)
  assert.equal(await page.getByRole('table',{name:'Диагностические значения'}).count(),0)
  await getButton('Архив DME31').click();await assertSource('ARCHIVE')
  await page.getByLabel('Канал архива').selectOption('STATUS_LMM_VOLT')
  await page.getByRole('table',{name:'Диагностические значения'}).waitFor()
  assert.match(await page.getByRole('table',{name:'Диагностические значения'}).innerText(),/STATUS_LMM_VOLT[\s\S]+ В/)
  await getButton('Закрыть ×').click()
  // Synthetic host only: loopback HTTP with a marked test fixture; no worker or physical input.
  const run='a'.repeat(32)
  let status='unavailable',slot=0,requests=[]
  srv=http.createServer((req,res)=>{
   if(req.url==='/'){res.setHeader('content-type','text/html; charset=utf-8');res.end(html.replace('__MOTRONIC_LOCAL__','b'.repeat(32)));return}
   if(req.url!=='/api/state'){requests.push(req.url);res.statusCode=404;return res.end()}
   const f={slot,tick:(slot+1)*320000,rpm:877,ect:82,pedal:0,load:11,air:20,ram:Array(8).fill(0),
    model:{mafV:2.25,tpsV:0,battery:13.8,o2:.4,afr:14.7,spark:22,injector:2.21,brakeNm:0,holdRpm:0,torque:48,idle:34,dwell:2.7,fuelCut:false,fan:false,starter:false,running:true}}
   slot++
   let diagnostics={status:'UNAVAILABLE',reason:'BLOCKED_NATIVE_PROFILE',kind:'NONE',run,samples:[]}
   if(status==='fixture'||status==='foreign')diagnostics={status:'READY',reason:'',kind:'FIXTURE',run:status==='foreign'?'e'.repeat(32):run,samples:[{
    job:'STATUS_MOTORDREHZAHL',epoch:1,slot:f.slot,requestTick:f.tick-2000,responseTick:f.tick-1000,raw:21,display:'840',unit:'1/min',wireLine:8}]}
   res.setHeader('content-type','application/json');res.end(JSON.stringify({source:'B25_VM',run,done:status==='off',frame:status==='off'?null:f,hits:[],history:[],totals:[],state:'TEST_FIXTURE',diagnostics}))
  })
  await new Promise(resolve=>srv.listen(0,'127.0.0.1',resolve))
  await page.goto('http://127.0.0.1:'+srv.address().port)
  await getButton('Диагностика DME31').click()
  await getButton('Ответы ЭБУ').click();await assertSource('NONE')
  assert.match(await page.locator('.dme31Status').innerText(),/не предоставляет именованные ответы/)
  await getButton('Модель').click();await assertSource('MODEL')
  assert.match(await page.getByRole('table',{name:'Показания модели'}).innerText(),/877 об\/мин/)
  status='fixture'
  await getButton('Ответы ЭБУ').click();await assertSource('FIXTURE')
  assert.match(await page.locator('.dme31Status').innerText(),/не данные ЭБУ/)
  assert.match(await page.getByRole('table',{name:'Диагностические значения'}).innerText(),/840 об\/мин/)
  status='foreign';await assertSource('NONE')
  assert.equal(await page.getByRole('table',{name:'Диагностические значения'}).count(),0)
  status='fixture';await assertSource('FIXTURE')
  status='off';await assertSource('NONE')
  assert.equal(await page.getByRole('table',{name:'Диагностические значения'}).count(),0)
  assert.deepEqual(requests,[])
  assert.deepEqual(errs,[])
  console.log('PASS Studio click, 34 DIS-style catalog rows, service denial, archive/model/fixture provenance, foreign/stop clears, no new commands')
 }finally{if(srv)await new Promise(resolve=>srv.close(resolve));await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
