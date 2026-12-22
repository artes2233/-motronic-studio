'use strict';
// Chromium UI only. This fixture does not start an ECU, a worker or StudioHost.
const {chromium}=require('playwright-core'),a=require('node:assert/strict'),fs=require('node:fs'),http=require('node:http'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../Studio.html'),'utf8'),k='f'.repeat(32),S=480000;
const requests=[],modes=[];let origin,state=null,frozen=false;
const m={mafV:2.5,tpsV:.5,battery:13.3,o2:.45,afr:14.3,spark:18,injector:2,dwell:2.9,torque:25,idle:55,brakeNm:6,holdRpm:0,fuelCut:false,fan:false,starter:false,running:true};
const api=http.createServer((q,p)=>{
 function json(result){p.setHeader('Content-Type','application/json');p.end(JSON.stringify(result));}
 if(q.url==='/'){p.setHeader('Content-Type','text/html; charset=utf-8');p.end(source.replace('__MOTRONIC_LOCAL__',k));return;}
 if(q.method!=='POST'||q.headers['x-studio']!==k||q.headers.origin!==origin){p.writeHead(403).end();return;}
 const op=q.url.slice(5);
 if(op!=='state')requests.push(op);
 if(['start','startcoupled','startcoupledgeo'].includes(op)){modes.push(op);state={run:['a','b','c','d'][modes.length-1].repeat(32),op,slot:1,done:false};}
 else if(state&&op==='stop/'+state.run){state.done=true;}
 else if(op!=='state'){p.writeHead(403).end();return;}
 const x=state,run=x?.run??null,done=!x||x.done;
 const base={run,done,source:run?'B25_VM':'NONE',state:done?'FIXTURE_OFF':'FIXTURE_ON',frame:null,hits:[],history:[],totals:[]};
 if(done)return json(base);
 if(!frozen)x.slot++;
 const slot=x.slot,nativeStart=S*slot,nativeEnd=nativeStart+S,w={run,slot,nativeStart,nativeEnd,nativeHz:12000000};
 const lg=x.op==='startcoupledgeo',coupling=x.op==='start'?null:{
  ...w,schema:'studio-v2-engine-coupling/v1',source:'PARAMETERIZED_B25_VIRTUAL_PLANT',calibration:lg?'LAB_GEOMETRIC_START_LG1':'UNVERIFIED_RELATIVE_FLOW',
  consumedSlot:slot-1,nativeInputTick:nativeStart,nativeSourceStart:nativeStart-S,acceptedNativeTick:nativeStart-120,rawFuel:1000,anchorRaw:1100,angleRaw:80,
  state:'ACTIVE_HYPOTHESIS',assumedFuelGs:.34,assumedAngleDeg:18,modelRpmMilli:860000,modelAdc:[189,100,100,100,100,100],
  grossAfrHypothesis:lg?2.1:null,manifoldKPa:lg?61:null,cylinderAirGs:lg?2.3:null};
 const logicalIoEvidence={...w,schema:'studio-v2-b25-logical-io/v1',source:'STOCK_B25_VM_IO',hso0:{rise:1,fall:1},
  fuel6040:{accepted:1,lastRaw:1000,lastNativeTick:nativeStart+100},ignition6041:{writes:1}};
 return json({...base,frame:{slot,tick:(slot+1)*320000,nativeTick:nativeEnd,rpm:860,ect:82,pedal:0,load:11,air:20,ram:[21,0,0,80,0,0,0,0],rpmEvidence:{schema:'studio-v2-b25-cd/v1',source:'STOCK_B25_VM_RAM',run,slot,nativeTick:nativeEnd,nativeHz:12000000,address:0xcd,raw:21},model:{...m,coupling}},
  logicalIoEvidence,mapEvidence:{...w,schema:'studio-v2-map-evidence/v1',semantics:'last-read-per-map-per-slot',epoch:1,kind:'window',hits:[]}});
});
(async()=>{
 let browser;
 try{
  await new Promise(r=>api.listen(0,'127.0.0.1',r));origin='http://127.0.0.1:'+api.address().port;
  browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{channel:'msedge'})});
  const page=await browser.newPage({viewport:{width:1440,height:960}}),errs=[];
  page.on('pageerror',e=>errs.push(e.message));page.setDefaultTimeout(25000);
  await page.goto(origin+'/',{waitUntil:'domcontentloaded'});
  const b=name=>page.getByRole('button',{name,exact:true}),engine=page.locator('.engineShell');
  await b('Стенд M50B25 ↗').click();
  const pick=engine.getByLabel('Профиль виртуального двигателя'),panel=engine.locator('[data-id="m50-engine-coupling"]'),afr=engine.locator('.engineAfr b');
  const logical=engine.locator('[data-id="logical-vm-outputs"]'),cd=engine.locator('[data-id="ecu-rpm"]');
 const sources=async(expectOn)=>{
  a.equal(await logical.getAttribute('data-status'),expectOn?'OBSERVED':'UNOBSERVED');
  a.match(await logical.getAttribute('title'),/не сигнал форсунки.*не искра/);
  a.match(await cd.getAttribute('title'),/CD × 40.*Не штатный ответ диагностики/);
  a.equal(await cd.locator('b').innerText(),expectOn?'840 об/мин':'—');
  if(expectOn)a.match(await logical.innerText(),/Логические события VM.*6040/s);
  else a.doesNotMatch(await logical.innerText(),/1000 RAW/);
 };
 const stop=async()=>{
  await engine.getByRole('button',{name:'Стоп',exact:true}).click();
  await page.waitForFunction(()=>!document.querySelector('.engineShell select[aria-label="Профиль виртуального двигателя"]')?.disabled);
  await panel.waitFor({state:'hidden'});
  await sources(false);
 };
  a.equal(await pick.inputValue(),'start');
  await b('Пуск стенда').click();await engine.getByText('860',{exact:false}).first().waitFor();a.equal(await panel.count(),0);a.match(await afr.innerText(),/14\.30/);await sources(true);await stop();
  await engine.getByRole('checkbox',{name:'Задать температуры до стартера'}).check();
  await pick.selectOption('startcoupled');await b('Пуск стенда').click();await panel.locator('xpath=self::*[@data-status="ACTIVE_HYPOTHESIS"]').waitFor();
  a.match(await afr.innerText(),/14\.30/);a.match(await panel.innerText(),/Топливо 0\.340 г\/с \(модель\)/iu);await sources(true);await stop();
  await pick.selectOption('startcoupledgeo');await b('Пуск стенда').click();await panel.locator('xpath=self::*[@data-status="ACTIVE_HYPOTHESIS"]').waitFor();
  await sources(true);a.match(await panel.innerText(),/геометрическая модель впуска/);a.doesNotMatch(await panel.innerText(),/заводская калибровка/i);a.equal(await afr.innerText(),'Не откалиброван');a.doesNotMatch(await engine.locator('.engineAfr').innerText(),/2[.,]1/);
  frozen=true;await panel.locator('xpath=self::*[@data-status="UNAVAILABLE"]').waitFor();
  a.equal(await afr.innerText(),'Не откалиброван','mark stale LG1 by confirmed run, not by selection');
  frozen=false;await stop();
  await engine.getByRole('button',{name:'← Карты',exact:true}).click();
  await page.locator('button.run').click();await page.locator('button.stop').waitFor();
  await b('Стенд M50B25 ↗').click();await engine.getByText('860',{exact:false}).first().waitFor();
  a.equal(await pick.inputValue(),'startcoupledgeo','saved choice deliberately persists');
  a.equal(await panel.count(),0);a.match(await afr.innerText(),/14\.30/);await sources(true);
  await stop();
  a.deepEqual(modes,['start','startcoupled','startcoupledgeo','start']);
  a.equal(requests.length,8);a.equal(requests.filter(x=>x.startsWith('stop/')).length,4);a.deepEqual(errs,[]);
  console.log('PASS Chromium fixture: default, existing relative-flow and opt-in LG1 distinct; calibrated-looking AFR never shown for LG1 or its stale state; saved choice cannot relabel stock.');
 }finally{if(browser)await browser.close();api.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
