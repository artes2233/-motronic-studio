'use strict'
// Actual Studio HTML, synthetic/rehearsal sample format only, not native evidence.
const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('node:fs'),http=require('node:http')
const html=fs.readFileSync('Studio.html','utf8'),key='9'.repeat(32)
const runs=['a'.repeat(32),'b'.repeat(32)],load='STATUS_LAST',rp='STATUS_MOTORDREHZAHL'
let nth=-1,seq=1,epoch=1,caps=false,variant='GOOD',n=0
const visits=[]
const server=http.createServer((req,res)=>{
 const json=o=>{res.setHeader('content-type','application/json');res.end(JSON.stringify(o))}
 if(req.url==='/'){res.setHeader('content-type','text/html; charset=utf-8');return res.end(html.replace('__MOTRONIC_LOCAL__',key))}
 if(req.url==='/api/state')return json({source:'NONE',state:'fixture',run:null,done:true,frame:null,hits:[],history:[],totals:[]})
 visits.push(req.url)
 if(req.method!=='POST'||req.headers['x-studio']!==key){res.statusCode=403;return res.end()}
 const base={source:'STOCK_B25_DME31_WINDOWS',kind:'DME31_VM'}
 if(req.url==='/api/diag/start'){nth++;seq=1;epoch=1;return json({...base,run:runs[nth],status:'OPENING',samples:[]})}
 const run=runs[nth]
 if(req.url==='/api/diag/end/'+run)return json({...base,run,status:'CLOSED',nativeCloseTick:99999})
 if(req.url!=='/api/diag/state/'+run){res.statusCode=404;return res.end()}
 n++
 const point=(job,t,line)=>({job,run,slot:seq,epoch,appliedTick:t-50,requestTick:t-25,responseTick:t,wireLine:line,fresh:true})
 const tick=1000+seq*100
 const f={...point(load,tick+5,4+seq*2),raw:143,display:'7.15',unit:'ms',encoding:'RAW8',complete:true}
 if(variant==='INCOMPLETE')f.complete=false
 if(variant==='FOREIGN')f.run=runs[1]
 return json({...base,run,status:'LIVE',identity:{value:'405 SYNTHETIC TEST '+nth,modelTick:100,wireLine:1},
  capabilities:caps?{readDiagnosticLoad:true}:{},samples:[{...point(rp,tick,3+seq*2),raw:21,display:'840',unit:'1/min',encoding:'RAW8'},
   ...(caps?[f]:[])]})
})
async function test(){
 let browser
 try{
  await new Promise(r=>server.listen(0,'127.0.0.1',r))
  browser=await chromium.launch({executablePath:process.env.STUDIO_BROWSER,headless:true,args:['--no-sandbox','--disable-dev-shm-usage']})
  const p=await browser.newPage({viewport:{width:1330,height:980}})
  const errors=[];p.on('pageerror',e=>errors.push(String(e)))
  const btn=name=>p.getByRole('button',{name,exact:true})
  const desk=p.getByRole('region',{name:'Рабочее место диагностики'})
  const row=desk.locator('[data-dis-job=STATUS_LAST]')
  const execute=desk.locator('.disCard .disRun')
  const receipt=desk.locator('[data-job-result=STATUS_LAST]')
  const choose=async()=>{await desk.getByLabel('Поиск по всем функциям').fill(load);await row.click()}
  async function poll(k=1){const target=n+k;while(n<target)await p.waitForTimeout(25);await p.waitForTimeout(50)}
  await p.goto('http://127.0.0.1:'+server.address().port)
  const maps=p.locator('.engineShell').getByRole('button',{name:'← Карты',exact:true});if(await maps.isVisible())await maps.click()
  await btn('Диагностика DME31').click();await choose()
  await p.getByLabel('Блок диагностики').selectOption('405');await btn('Короткий тест DME 405').click()
  await p.getByText('405 SYNTHETIC TEST 0',{exact:true}).first().waitFor()
  assert.equal(await row.getAttribute('data-dis-kind'),'BLOCKED')
  assert.equal(await execute.isEnabled(),false)
  assert.match(await desk.getByLabel('Сведения и результат функции').innerText(),/не подтвердил штатное чтение STATUS_LAST/)
  assert.equal(await receipt.count(),0)
  caps=true;await poll()
  assert.equal(await row.getAttribute('data-dis-kind'),'NATIVE_VM')
  assert.equal(await execute.isEnabled(),true)
  await execute.click();await poll(3) // replay of one complete sample never qualifies
  assert.equal(await receipt.count(),0)
  variant='INCOMPLETE';seq=2;await poll()
  assert.equal(await receipt.count(),0)
  variant='FOREIGN';seq=3;await poll()
  assert.equal(await receipt.count(),0)
  variant='GOOD';seq=4
  const read=desk.locator('[data-job-result=STATUS_LAST][data-dis-status=READ][data-dis-kind=NATIVE_VM]')
  await read.waitFor()
  const result=await read.innerText()
  assert.match(result,/7\.15 мс/);assert.match(result,/не длительность импульса форсунки/)
  assert.ok(result.includes(runs[0]))
  assert.doesNotMatch(await desk.getByRole('region',{name:'Отдельно: нагрузка модели'}).innerText(),/7\.15/)
  const unavailable=desk.locator('[data-job-result=STATUS_LAST][data-dis-status=UNAVAILABLE]')
  await unavailable.waitFor()
  assert.doesNotMatch(await unavailable.innerText(),/7\.15|Ответ виртуального ЭБУ/)
  await execute.click();await poll()
  epoch=2;seq=5
  await unavailable.getByText(/эпоха сменилась/).waitFor()
  assert.doesNotMatch(await unavailable.innerText(),/7\.15/)
  await btn('Отключиться').click();await p.getByText('Сеанс закрыт',{exact:true}).waitFor()
  assert.equal(await receipt.count(),0)
  caps=false
  await btn('Короткий тест DME 405').click();await p.getByText('405 SYNTHETIC TEST 1',{exact:true}).first().waitFor()
  assert.equal(await row.getAttribute('data-dis-kind'),'BLOCKED')
  assert.equal(await execute.isEnabled(),false)
  await btn('Отключиться').click();await p.getByText('Сеанс закрыт',{exact:true}).waitFor()
  assert.equal(visits.filter(x=>x==='/api/diag/start').length,2)
  assert.equal(visits.filter(x=>x.startsWith('/api/diag/end/')).length,2)
  assert.ok(visits.every(x=>x==='/api/diag/start'||runs.some(run=>x==='/api/diag/state/'+run||x==='/api/diag/end/'+run)),visits)
  assert.deepEqual(errors,[])
  console.log('PASS Chromium '+browser.version()+': disabled stock gate, optional read-only UI result, replay/incomplete/foreign/epoch rejection, no result after expiry or close, existing API only (fixture).')
 }finally{if(browser)await browser.close();await new Promise(r=>server.close(r))}
}
test().catch(e=>{console.error(e);process.exitCode=1})
