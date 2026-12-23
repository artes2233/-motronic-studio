'use strict'
// Actual Studio HTML, synthetic loopback. No native or physical worker is run.
const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('node:fs'),http=require('node:http')
const html=fs.readFileSync('Studio.html','utf8'),key='f'.repeat(32),runs=['a'.repeat(32),'b'.repeat(32)]
const channels=[
 ['STATUS_LMM_VOLT',430,'2.1','V','RAW10'],['STATUS_DKP_VOLT',102,'0.5','V','RAW10'],
 ['STATUS_ZUENDWINKEL',130,'10','Grad KW','RAW8'],['STATUS_L_SONDE',128,'0.6','V','RAW10'],
 ['STATUS_MOTORDREHZAHL',21,'840','1/min','RAW8'],['STATUS_MOTORTEMPERATUR',200,'82','Grad C','RAW10'],
 ['STATUS_AN_LUFTTEMPERATUR',465,'20','Grad C','RAW10'],['STATUS_UBATT',480,'13.2','V','RAW10']
]
const modelJobs=['FS_LOESCHEN',...Array.from({length:6},(_,i)=>'STEUERN_EV_'+(i+1)),'STEUERN_TEV','STEUERN_LL_STELLER','STEUERN_LSH']
const blocked=['RAM_LESEN','ROM_LESEN','ADC_LESEN','STATUS_GESCHWINDIGKEIT','STATUS_DIGITAL','STATUS_LAST','UPROG_EIN','UPROG_AUS','CO_ABGLEICH_LESEN','CO_ABGLEICH_VERSTELLEN','CO_ABGLEICH_PROGRAMMIEREN']
const paths=[]
let runIndex=-1,epoch=1,tick=1000,freeze=false,dmode='READ',wrongRun=false,ending=false
const srv=http.createServer((req,res)=>{
 const json=o=>{res.setHeader('content-type','application/json');res.end(JSON.stringify(o))}
 if(req.url==='/'){res.setHeader('content-type','text/html; charset=utf-8');return res.end(html.replace('__MOTRONIC_LOCAL__',key))}
 if(req.url==='/api/state')return json({source:'NONE',state:'fixture',run:null,done:true,frame:null,hits:[],history:[],totals:[]})
 if(req.method!=='POST'||req.headers['x-studio']!==key){res.statusCode=403;return res.end()}
 paths.push(req.url)
 if(req.url==='/api/diag/start'){runIndex++;epoch=1;dmode='READ';return json({run:runs[runIndex],source:'STOCK_B25_DME31_WINDOWS',kind:'DME31_VM',status:'OPENING',samples:[]})}
 const run=runs[runIndex],base={run,source:'STOCK_B25_DME31_WINDOWS',kind:'DME31_VM',status:'LIVE',identity:{value:'DME 405 TEST FIXTURE '+runIndex,modelTick:100,wireLine:1},capabilities:{readDtc:true}}
 if(req.url==='/api/diag/end/'+run){ending=true;return json({...base,status:'CLOSING',samples:[],identity:null})}
 if(req.url!=='/api/diag/state/'+run){res.statusCode=404;return res.end()}
 if(ending){ending=false;return json({...base,status:'CLOSED',samples:[],identity:null,nativeCloseTick:tick+500})}
 if(!freeze)tick+=200
 const samples=channels.map(([job,raw,display,unit,encoding],i)=>({job,run,slot:tick,epoch,appliedTick:tick+i-80,requestTick:tick+i-40,
  responseTick:tick+i,wireLine:7+i,raw,display,unit,encoding,fresh:true}))
 const records=dmode==='READ'?[{code:41,raw:'29 01 02 03 04'}]:[]
 return json({...base,run:wrongRun?runs[0]:run,samples,dtc:{status:dmode,records,run,epoch,readId:run+':'+epoch,responseTick:200+epoch,reason:dmode==='UNAVAILABLE'?'NO_FIXTURE_REPLY':undefined}})
})
async function check(){
 let browser
 try{
  await new Promise(r=>srv.listen(0,'127.0.0.1',r))
  browser=await chromium.launch(process.env.STUDIO_BROWSER?{executablePath:process.env.STUDIO_BROWSER,headless:true}:{channel:'msedge',headless:true})
  const p=await browser.newPage({viewport:{width:1240,height:900}})
  const errors=[];p.on('pageerror',e=>errors.push(String(e)))
  const button=name=>p.getByRole('button',{name,exact:true})
  const result=(name,status)=>p.locator('[data-job-result="'+name+'"]'+
   (status==='READ'&&name.startsWith('STATUS_')?':is([data-dis-status="READ"],[data-dis-status="OK"])':'[data-dis-status="'+status+'"]'))
  const act=async(id,status)=>{
   await button(id).click()
   const r=result(id,status)
   await r.waitFor()
   return r
  }
  await p.goto('http://127.0.0.1:'+srv.address().port)
  await button('Диагностика DME31').click()
  await p.getByText('Операции DME31 · 34',{exact:true}).click()
  assert.equal(await p.locator('[data-dis-job]').count(),34)
  assert.equal(await button('INITIALISIERUNG').isEnabled(),false)
  assert.equal(await (await act('INFO','OK')).getAttribute('data-dis-kind'),'METADATA')
  for(const name of blocked)assert.equal(await button(name).isEnabled(),false,name)
  await button('Учебный стенд').click()
  assert.equal(await button('Короткий тест DME 405').isEnabled(),false)
  assert.equal(await (await act('FS_LOESCHEN','OK')).getAttribute('data-dis-kind'),'SIMULATED')
  assert.match(await result('FS_LOESCHEN','OK').innerText(),/Учебных записей до\s+1[\s\S]*Учебных записей после\s+0/)
  assert.match(await (await act('FS_LOESCHEN','OK')).innerText(),/Учебных записей до\s+0/)
  for(const name of modelJobs.slice(1)){
   const r=await act(name,'OK')
   assert.equal(await r.getAttribute('data-dis-kind'),'SIMULATED')
   assert.match(await r.innerText(),/0 → 1 → 0/)
   assert.doesNotMatch(await r.innerText(),/Сеанс [0-9a-f]{32}/)
  }
  assert.deepEqual(paths,[])
  await button('Выйти из учебного стенда').click()
  await p.getByLabel('Блок диагностики').selectOption('405')
  const initialized=await act('INITIALISIERUNG','OK')
  assert.match(await initialized.innerText(),new RegExp(runs[0]))
  assert.equal(await button('Учебный стенд').isEnabled(),false)
  for(const name of modelJobs)assert.equal(await button(name).isEnabled(),false,name)
  assert.match(await (await act('IDENT','READ')).innerText(),/DME 405 TEST FIXTURE 0/)
  for(const [name,raw,display] of channels){
   const r=await act(name,'READ')
   assert.equal(await r.getAttribute('data-dis-kind'),'NATIVE_VM')
   const s=await r.innerText()
   assert.ok(s.includes(display)&&s.includes(runs[0])&&s.includes('эпоха 1'),name)
  }
  const saved=p.locator('[data-job-result="STATUS_UBATT"][data-dis-status="OK"]')
  await saved.getByText(/Снимок подтверждённого ответа.*уже не свежий/).waitFor()
  assert.match(await saved.innerText(),/13\.2 В/)
  assert.match(await (await act('FS_LESEN','READ')).innerText(),/Код 29/)
  dmode='VERIFIED_EMPTY';epoch=2
  assert.match(await (await act('FS_LESEN','VERIFIED_EMPTY')).innerText(),/эпоха 2/)
  dmode='UNAVAILABLE';epoch=3
  assert.match(await (await act('FS_LESEN','UNAVAILABLE')).innerText(),/NO_FIXTURE_REPLY/)
  freeze=true
  await p.waitForTimeout(500) // ensure the final unrepeated tick is already the baseline
  await act('STATUS_MOTORDREHZAHL','UNAVAILABLE')
  freeze=false
  assert.match(await (await act('DIAGNOSE_ENDE','OK')).innerText(),/Такт завершения/)
  await act('INITIALISIERUNG','OK')
  wrongRun=true
  const rejected=await act('STATUS_MOTORDREHZAHL','UNAVAILABLE')
  assert.doesNotMatch(await rejected.innerText(),/840/)
  wrongRun=false
  assert.match(await (await act('STATUS_MOTORDREHZAHL','READ')).innerText(),new RegExp(runs[1]))
  await act('DIAGNOSE_ENDE','OK')
  assert.ok(paths.every(s=>s==='/api/diag/start'||runs.some(r=>s==='/api/diag/state/'+r||s==='/api/diag/end/'+r)),paths.join(','))
  assert.equal(paths.filter(s=>s==='/api/diag/start').length,2)
  assert.equal(paths.filter(s=>s.startsWith('/api/diag/end/')).length,2)
  assert.deepEqual(errors,[])
  console.log('PASS browser: 34 catalog positions; 13 native/lifecycle/metadata routes, 10 local exercises, 11 disabled routes; two runs, DTC READ/VERIFIED_EMPTY/UNAVAILABLE, replay and foreign run rejected; existing loopback endpoints only.')
 }finally{if(browser)await browser.close();await new Promise(r=>srv.close(r))}
}
check().catch(e=>{console.error(e);process.exitCode=1})
