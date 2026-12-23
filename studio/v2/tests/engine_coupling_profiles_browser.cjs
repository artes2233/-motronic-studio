'use strict'
// Actual Studio.html + explicit synthetic localhost HTTP fixture. No worker, native runtime or ECU.
const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('node:fs'),http=require('node:http'),path=require('node:path');
const html=fs.readFileSync(path.join(__dirname,'../Studio.html'),'utf8'),key='b'.repeat(32);
const requests=[],runs=['a','b','c'].map(x=>x.repeat(32));
let current=null,runIndex=0,evidence='foreign',frozen=false;
const model={mafV:2.5,tpsV:.5,battery:13.6,o2:.5,afr:14.7,spark:10,injector:2,dwell:3,torque:30,idle:60,brakeNm:0,holdRpm:0,fuelCut:false,fan:false,starter:false,running:true};
const api=http.createServer((req,res)=>{
 function json(v){res.setHeader('content-type','application/json');res.end(JSON.stringify(v));}
 if(req.url==='/'){res.setHeader('content-type','text/html; charset=utf-8');return res.end(html.replace('__MOTRONIC_LOCAL__',key));}
 if(req.headers['x-studio']!==key||req.method!=='POST'){res.writeHead(403).end();return;}
 requests.push(req.url);
 if(req.url==='/api/start'||req.url==='/api/startcoupled'){
  const run=runs[runIndex++];assert(run,'Unexpected extra start');
  current={run,coupled:req.url.endsWith('startcoupled'),done:false,slot:0};
 }else if(current&&!current.done&&req.url==='/api/stop/'+current.run){
  current.done=true;
 }else if(req.url!=='/api/state'){res.writeHead(403).end();return;}
 const run=current?.run||null,done=!current||current.done,source=run?'B25_VM':'NONE';
 const base={source,run,done,frame:null,state:done?'OFF':'FIXTURE',hits:[],history:[],totals:[]};
 if(done)return json(base);
 if(!frozen)current.slot++;
 const slot=current.slot,start=slot*480000,end=start+480000;
 const window={run,slot,nativeStart:start,nativeEnd:end,nativeHz:12000000};
 const receipt={schema:'studio-v2-engine-coupling/v1',source:'PARAMETERIZED_B25_VIRTUAL_PLANT',
  run:evidence==='foreign'?runs[0]:run,slot,consumedSlot:slot-1,nativeInputTick:start,nativeSourceStart:start-480000,acceptedNativeTick:start-160,
  rawFuel:1000,anchorRaw:1020,angleRaw:80,state:'ACTIVE_HYPOTHESIS',assumedFuelGs:.34,assumedAngleDeg:18,modelRpmMilli:860000,
  modelAdc:[189,100,100,100,100,100]};
 const mapEvidence={...window,schema:'studio-v2-map-evidence/v1',kind:'window',epoch:1,semantics:'last-read-per-map-per-slot',hits:[]};
 const logicalIoEvidence={...window,schema:'studio-v2-b25-logical-io/v1',source:'STOCK_B25_VM_IO',
  hso0:{rise:1,fall:1},fuel6040:{accepted:1,lastRaw:1000,lastNativeTick:start+100},ignition6041:{writes:1}};
 const frame={slot,tick:(slot+1)*320000,nativeTick:end,rpm:860,ect:82,pedal:0,load:11,air:20,
  model:{...model,coupling:current.coupled?receipt:null},ram:[21,0,0,80,0,0,0,0]};
 return json({...base,frame,mapEvidence,logicalIoEvidence});
});
(async()=>{
 let browser;
 try{
  await new Promise(ok=>api.listen(0,'127.0.0.1',ok));
  browser=await chromium.launch(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH,headless:true,args:['--no-sandbox','--disable-dev-shm-usage']}:{channel:'msedge',headless:true});
  const page=await browser.newPage({viewport:{width:1440,height:960}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(25000);
  await page.goto('http://127.0.0.1:'+api.address().port,{waitUntil:'domcontentloaded'});
  const button=(name)=>page.getByRole('button',{name,exact:true});
  const engine=page.locator('.engineShell'),profile=engine.getByLabel('Профиль виртуального двигателя');
  const panel=engine.locator('[data-id=m50-engine-coupling]');
  const open=()=>button('Виртуальный стенд').click(),maps=()=>engine.getByRole('button',{name:'← Карты',exact:true}).click();
  const stop=async()=>{await engine.getByRole('button',{name:'Стоп',exact:true}).click();await panel.waitFor({state:'hidden'});await page.waitForFunction(()=>document.querySelector('[aria-label="Профиль виртуального двигателя"]')?.disabled===false);};
  await open();assert.equal(await profile.inputValue(),'start');
  await profile.selectOption('startcoupled');assert.equal(await panel.count(),0);
  assert.ok(requests.every(x=>x==='/api/state'));
  await maps();await button('▶  Пуск стенда').click();await button('■  Стоп стенда').waitFor();await open();
  await engine.getByText('860',{exact:false}).first().waitFor();
  assert.equal(await profile.inputValue(),'startcoupled','local choice deliberately persists');
  assert.equal(await panel.count(),0,'stock run must not become the old selected profile');
  assert.equal(await engine.locator('.badge.inj b').innerText(),'2.00 мс');
  await stop();
  await engine.getByRole('button',{name:'Пуск стенда',exact:true}).click();
  await engine.getByText('860',{exact:false}).first().waitFor();
  assert.equal(await panel.count(),0,'foreign run evidence must not activate the profile');
  evidence='valid';
  await panel.getByText(/модель применена/).waitFor();
  assert.equal(await panel.getAttribute('data-status'),'ACTIVE_HYPOTHESIS');
  assert.match(await panel.innerText(),/0\.340 г\/с \(модель\)/iu);
  assert.equal(await engine.locator('.badge.inj b').innerText(),'мс не измерены');
  frozen=true;
  await panel.getByText('Нет свежего подтверждения окна',{exact:true}).waitFor();
  assert.equal(await panel.getAttribute('data-status'),'UNAVAILABLE');
  assert.doesNotMatch(await panel.innerText(),/0\.340 г\/с/iu);
  frozen=false;
  await panel.getByText(/модель применена/).waitFor();
  await stop();
  await maps();await button('▶  Пуск стенда').click();await button('■  Стоп стенда').waitFor();await open();
  await engine.getByText('860',{exact:false}).first().waitFor();assert.equal(await panel.count(),0);
  assert.equal(await engine.locator('.badge.inj b').innerText(),'2.00 мс');
  await stop();
  assert.deepEqual(requests.filter(x=>x!=='/api/state'),[
   '/api/start','/api/stop/'+runs[0],'/api/startcoupled','/api/stop/'+runs[1],'/api/start','/api/stop/'+runs[2]]);
  assert.deepEqual(errors,[]);
  console.log('PASS Chromium profile selection: stock after saved choice, reject foreign run, confirmed optional frame, stale unavailable without old values, OFF, new stock run; mocked API only.');
 }finally{
  if(browser)await browser.close();
  if(api.listening)await new Promise(ok=>api.close(ok));
 }
})().catch(e=>{console.error(e);process.exitCode=1});
