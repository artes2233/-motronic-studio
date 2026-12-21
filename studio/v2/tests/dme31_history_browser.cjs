'use strict'
// Drive the built editor; all responses here are fabricated by Playwright, not a live guest.
const {chromium}=require('playwright-core'),fs=require('node:fs'),a=require('node:assert/strict')
const html=fs.readFileSync('Studio.html','utf8'),key='f'.repeat(32),A='a'.repeat(32),B='b'.repeat(32)
async function main(){
 const browser=await chromium.launch(process.env.STUDIO_BROWSER?{executablePath:process.env.STUDIO_BROWSER,headless:true}:{channel:'msedge',headless:true})
 try{
  const page=await browser.newPage();page.setDefaultTimeout(9000)
  let active=A,mode='read',slot=0;const routes=[],errors=[];page.on('pageerror',err=>errors.push(String(err)))
  await page.route('http://127.0.0.1:45893/**',async route=>{
   const req=route.request(),u=new URL(req.url()).pathname
   if(u==='/')return route.fulfill({contentType:'text/html; charset=utf-8',body:html.replace('__MOTRONIC_LOCAL__',key)})
   const reply=x=>route.fulfill({json:x})
   if(u==='/api/state')return reply({source:'NONE',state:'fixture',run:null,done:true,frame:null,hits:[],history:[],totals:[]})
   if(!u.startsWith('/api/diag/'))return route.fulfill({status:404,body:''})
   routes.push(u);a.equal(req.method(),'POST');a.equal(req.headers()['x-studio'],key)
   const open=u==='/api/diag/start',end=u==='/api/diag/end/'+active
   a.ok(open||end||u==='/api/diag/state/'+active)
   let run=(!open&&!end&&mode==='foreign')?A:active
   const tick=(++slot)*100+1000, epoch=1, status=end?'CLOSED':open?'OPENING':'LIVE'
   let dtc=mode==='read'?{status:'READ',records:[{code:'29',raw:'29 01 00 00 00'}]}:mode==='empty'?{status:'VERIFIED_EMPTY',records:[]}:{status:'UNAVAILABLE',reason:'NO_FULL_RECEIPT',records:[]}
   return reply({run,status,source:'STOCK_B25_DME31_WINDOWS',kind:'DME31_VM',nativeCloseTick:end?tick:null,identity:open||end?null:{value:'405 FIXTURE',modelTick:50,wireLine:2},capabilities:{readDtc:true},dtc:{...dtc,run,epoch,readId:run+':1',responseTick:100},samples:open||end?[]:[{run,epoch,slot,job:'STATUS_MOTORDREHZAHL',appliedTick:tick-20,requestTick:tick-10,responseTick:tick,wireLine:5,raw:21,encoding:'RAW8',unit:'1/min',display:'840',fresh:true}]})
  })
  const b=name=>page.getByRole('button',{name,exact:true})
  await page.goto('http://127.0.0.1:45893/');await b('Диагностика DME31').click()
  await page.getByLabel('Блок диагностики').selectOption('405');await b('Короткий тест DME 405').click()
  await b('Ошибки').click();const log=page.getByRole('region',{name:'История чтений памяти ошибок'})
  const now=log.locator('[aria-label="Текущий сеанс"]'),prev=log.locator('[aria-label="Предыдущий сеанс"]')
  await now.locator('[data-fault-history-state="READ"]').waitFor();a.match(await now.innerText(),/29 01 00 00 00/);a.match(await log.innerText(),/не текущий ответ ЭБУ и не штатные стоп-кадры/)
  await b('Отключиться').click();await prev.getByText(/закрыт подтверждённо/).waitFor();a.equal(await now.locator('li').count(),0)
  active=B;mode='unavailable';await b('Короткий тест DME 405').click();await b('Ошибки').click()
  await now.locator('[data-fault-history-state="UNAVAILABLE"]').waitFor();a.equal(await now.locator('[data-fault-history-state="VERIFIED_EMPTY"]').count(),0);a.match(await prev.innerText(),new RegExp(A))
  mode='empty';await now.locator('[data-fault-history-state="VERIFIED_EMPTY"]').waitFor();a.match(await now.innerText(),new RegExp(B))
  mode='foreign';await page.getByText(/Чужой сеанс/).waitFor();a.equal(await now.locator('[data-fault-history-state="READ"]').count(),0)
  a.deepEqual(errors,[]);console.log('PASS editor fixture: two runs separated, READ / UNAVAILABLE / VERIFIED_EMPTY, foreign reply ignored; no real ECU or Windows guest.')
 }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})

