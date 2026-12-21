'use strict'
// Actual Studio UI against a synthetic positive-control source; no VM, ADS or hardware.
// Fixture intentionally supplies only the supported named RPM, never a synthetic STATUS_LAST.
const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('node:fs'),http=require('node:http')
const html=fs.readFileSync(process.env.STUDIO_HTML||'Studio.html','utf8')
const run='c'.repeat(32),key='b'.repeat(32),job='STATUS_MOTORDREHZAHL'
const paths=[]
let tick=2000,step=0
const srv=http.createServer((req,res)=>{
 const json=v=>{res.setHeader('content-type','application/json');res.end(JSON.stringify(v))}
 if(req.url==='/'){res.setHeader('content-type','text/html; charset=utf-8');return res.end(html.replace('__MOTRONIC_LOCAL__',key))}
 if(req.url==='/api/state')return json({source:'NONE',state:'fixture',run:null,done:true,frame:null,hits:[],history:[],totals:[]})
 if(!req.url?.startsWith('/api/')){res.statusCode=404;return res.end()}
 paths.push(req.url)
 if(req.method!=='POST'||req.headers['x-studio']!==key){res.statusCode=403;return res.end()}
 const base={run,source:'STOCK_B25_DME31_WINDOWS',kind:'DME31_VM',dtc:{status:'UNAVAILABLE',reason:'FIXTURE_NO_DTC',records:[]}}
 if(req.url==='/api/diag/start')return json({...base,status:'OPENING',identity:null,samples:[]})
 if(req.url==='/api/diag/end/'+run)return json({...base,status:'CLOSED',nativeCloseTick:tick+300,identity:null,samples:[]})
 if(req.url!=='/api/diag/state/'+run){res.statusCode=404;return res.end()}
 tick+=100;step++
 return json({...base,status:'LIVE',identity:{value:'405 B25 CONTRACT FIXTURE',modelTick:100,wireLine:1},samples:[{
  job,run,slot:step,epoch:1,appliedTick:tick-60,requestTick:tick-30,responseTick:tick,wireLine:4+step,
  raw:21,encoding:'RAW8',unit:'1/min',display:'840',fresh:true}]})
})
async function smoke(){
 let browser
 try{
  await new Promise(r=>srv.listen(0,'127.0.0.1',r))
  browser=await chromium.launch(process.env.STUDIO_BROWSER?{executablePath:process.env.STUDIO_BROWSER,headless:true}:{channel:'msedge',headless:true})
  const p=await browser.newPage({viewport:{width:1270,height:910}})
  const errs=[];p.on('pageerror',e=>errs.push(String(e)))
  await p.goto('http://127.0.0.1:'+srv.address().port)
  await p.getByRole('button',{name:'Диагностика DME31',exact:true}).click()
  await p.getByLabel('Блок диагностики').selectOption('405')
  await p.getByRole('button',{name:'Короткий тест DME 405',exact:true}).click()
  await p.getByText('405 B25 CONTRACT FIXTURE',{exact:true}).waitFor()
  const desk=p.getByRole('region',{name:'Рабочее место диагностики'})
  const action=desk.locator('.disCard button.disRun')
  const search=desk.getByLabel('Поиск по всем функциям')
  const choose=async id=>{await search.fill(id);const row=desk.locator('[data-dis-job="'+id+'"]');await row.click();return row}
  const named=await choose(job)
  assert.equal(await named.getAttribute('data-dis-kind'),'NATIVE_VM')
  await action.click()
  const r=desk.locator('[data-job-result="'+job+'"][data-dis-kind="NATIVE_VM"]:is([data-dis-status="READ"],[data-dis-status="OK"])')
  await r.waitFor()
  const known=await r.innerText()
  assert.ok(known.includes(run)&&known.includes('840'),known)
  console.log('CONTROL PASS: current-run RPM through existing named VM interface.')
  const last=await choose('STATUS_LAST')
  assert.equal(await last.getAttribute('data-dis-kind'),'MODEL')
  assert.equal(await action.isEnabled(),false)
  assert.match(await desk.getByLabel('Сведения и результат функции').innerText(),/Нет свежего кадра модели двигателя; штатный канал не подтверждён/)
  assert.equal(await desk.locator('[data-job-result="STATUS_LAST"]').count(),0)
  await p.getByRole('button',{name:'Отключиться',exact:true}).click()
  await p.getByText('Сеанс закрыт',{exact:true}).waitFor()
  assert.ok(paths.includes('/api/diag/state/'+run))
  assert.equal(paths.filter(x=>x==='/api/diag/start').length,1)
  assert.equal(paths.filter(x=>x==='/api/diag/end/'+run).length,1)
  assert.ok(paths.every(x=>x==='/api/diag/start'||x==='/api/diag/state/'+run||x==='/api/diag/end/'+run),paths.join(', '))
  assert.deepEqual(errs,[])
  console.log('BOUNDARY PASS: no native STATUS_LAST path in Studio; no extra request or fallback, same fixture run closed.')
 }finally{if(browser)await browser.close();await new Promise(r=>srv.close(r))}
}
smoke().catch(e=>{console.error(e);process.exitCode=1})
