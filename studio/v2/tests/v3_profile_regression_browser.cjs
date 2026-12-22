'use strict';
// Built Studio UI/API contract only. Fixed synthetic provenance, not hardware, calibration, or an engine run.
const assert=require('node:assert/strict'),fs=require('node:fs'),http=require('node:http'),path=require('node:path');
const {chromium}=require('playwright-core');
const html=fs.readFileSync(path.join(__dirname,'../Studio.html'),'utf8'),KEY='f'.repeat(32),WINDOW=480000;
const strict='MODEL_ONLY_V3_AIR_FILM',experimental='MODEL_ONLY_V3_WITH_LG1_ACTUATION';
const strictRoute='startcoupledv3',experimentRoute='startcoupledv3experiment',calFor={ [strictRoute]:strict,[experimentRoute]:experimental };
const starts=[],calls=[],pedalInputs=[];
let origin,v,foreign=false,frozen=false,noCd=false,next=0;
const defaults={mafV:2.50,tpsV:.5,battery:13.3,o2:.45,afr:14.3,spark:18,injector:2,dwell:2.9,torque:25,idle:55,brakeNm:6,holdRpm:0,fuelCut:false,fan:false,starter:false,running:true};
function state(){
 const run=v?.run??null,done=!v||v.done;
 const base={run,done,source:run?'B25_VM':'NONE',state:done?'Тест · выключен':'Тестовые данные',frame:null,hits:[],history:[],totals:[]};
 if(done)return base;
 if(!frozen)++v.slot;
 const slot=v.slot,nativeStart=slot*WINDOW,nativeEnd=nativeStart+WINDOW,w={run,slot,nativeStart,nativeEnd,nativeHz:12000000};
 const cal=calFor[v.op],controlled=v.op===experimentRoute,modelRun=foreign?'9'.repeat(32):run;
 const coupling=cal?{
  ...w,run:modelRun,schema:'studio-v2-engine-coupling/v1',source:'PARAMETERIZED_B25_VIRTUAL_PLANT',calibration:cal,
  consumedSlot:slot-1,nativeInputTick:nativeStart,nativeSourceStart:nativeStart-WINDOW,acceptedNativeTick:nativeStart-120,rawFuel:1000,anchorRaw:1100,angleRaw:80,
  state:controlled?'ACTIVE_HYPOTHESIS':'CALIBRATION_REQUIRED',assumedFuelGs:controlled?.34:null,assumedAngleDeg:controlled?18:null,modelRpmMilli:controlled?860000:235000,
  modelAdc:[189,100,100,100,100,100],grossAfrHypothesis:controlled?2.1:null,manifoldKPa:61,cylinderAirGs:2.1,
 }:null;
 const v3AirFilm=cal?{
  source:cal,fuelCalibration:controlled?'LG1_HYPOTHESIS_NOT_CALIBRATION':'UNAVAILABLE',combustionAuthorized:controlled,
  pressureKPa:61,throttleGs:2.1,iacGs:1.1,airInGs:3.2,mafFilteredGs:3.2,cylinderGs:2.1,
  thermal:controlled?{source:'MODEL_THERMAL_3NODE_V1',meaning:'PARAMETERIZED_MODEL_NOT_ECU',coolantC:82,iatC:20,outsideC:15,residualJ:0}:null,
  filmStoredG:controlled?.008:0,cylinderFuelGs:controlled?.19:0,modelDeliveredFuelGs:controlled?.20:0,filmMassResidualG:0,airMassResidualG:0,
 }:null;
 const logicalIoEvidence={...w,schema:'studio-v2-b25-logical-io/v1',source:'STOCK_B25_VM_IO',hso0:{rise:1,fall:1},
  fuel6040:{accepted:1,lastRaw:1000,lastNativeTick:nativeStart+100},ignition6041:{writes:1}};
 return {...base,frame:{slot,tick:(slot+1)*320000,nativeTick:nativeEnd,rpm:cal&&!controlled?235:860,ect:82,pedal:v.pedal??0,load:v.load??11,air:20,
  ram:[21,0,0,80,0,0,0,0],rpmEvidence:noCd?null:{schema:'studio-v2-b25-cd/v1',source:'STOCK_B25_VM_RAM',run,slot,nativeTick:nativeEnd,nativeHz:12000000,address:0xcd,raw:21},
  model:{...defaults,starter:!!v.crank,tpsV:.5+4.3*(v.pedal??0)/100,torque:cal&&!controlled?0:25,running:!cal||controlled,coupling,v3AirFilm}},logicalIoEvidence,
  mapEvidence:{...w,schema:'studio-v2-map-evidence/v1',semantics:'last-read-per-map-per-slot',epoch:1,kind:'window',hits:[]}};
}
const api=http.createServer((req,res)=>{
 if(req.url==='/'){res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'});return res.end(html.replace('__MOTRONIC_LOCAL__',KEY));}
 if(req.method!=='POST'||req.headers['x-studio']!==KEY||req.headers.origin!==origin)return res.writeHead(403).end();
 const op=req.url.slice('/api/'.length);
 if(op!=='state')calls.push(op);
 if([strictRoute,experimentRoute,'start'].includes(op)){
  assert.ok(!v||v.done);
  starts.push(op);v={run:(++next).toString(16).repeat(32),op,slot:1,done:false};
 }else if(v&&!v.done&&op.startsWith('inputs/'+v.run+'/')){
  const [pedal,load,intake,hold]=op.split('/').slice(2).map(Number);
  assert.ok(Number.isInteger(pedal)&&pedal>=0&&pedal<=100);assert.ok(load>=0&&load<=60);assert.deepEqual([intake,hold],[20,0]);v.pedal=pedal;v.load=load;pedalInputs.push(pedal);
 }else if(v&&!v.done&&op==='crank/'+v.run)v.crank=true;
 else if(v&&op==='stop/'+v.run)v.done=true;
 else if(op!=='state')return res.writeHead(403).end();
 res.writeHead(200,{'Content-Type':'application/json'});
 res.end(JSON.stringify(state()));
});
(async()=>{
 let browser;
 try{
  await new Promise(r=>api.listen(0,'127.0.0.1',r));origin='http://127.0.0.1:'+api.address().port;
  browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH,chromiumSandbox:true,args:['--disable-dev-shm-usage']}:{channel:'msedge'})});
  const page=await browser.newPage({viewport:{width:1440,height:960}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(10000);
  await page.goto(origin+'/',{waitUntil:'domcontentloaded'});
  const b=name=>page.getByRole('button',{name,exact:true});
  await b('Стенд M50B25 ↗').click();
  const engine=page.locator('.engineShell'),profile=engine.getByLabel('Профиль виртуального двигателя'),tile=engine.locator('[data-id="v3-air-film"]');
  const active=cal=>engine.locator('[data-id="v3-air-film"][data-source="'+cal+'"]');
  const cd=engine.locator('[data-id="ecu-rpm"] b');
  const display=engine.locator('.engineAfr');
  const csvHeader=async()=>{
   const saved=page.waitForEvent('download');
   await engine.getByRole('button',{name:'↓ CSV',exact:true}).click();
   const download=await saved,stream=await download.createReadStream();
   let raw='';
   for await(const chunk of stream)raw+=chunk.toString();
   await download.delete();
   return raw.split(/\r?\n/)[0];
  };
  const stop=async()=>{
   await engine.getByRole('button',{name:'Стоп',exact:true}).click();
   await page.waitForFunction(()=>!document.querySelector('.engineShell select[aria-label="Профиль виртуального двигателя"]')?.disabled);
   await tile.waitFor({state:'hidden'});
   assert.equal(await cd.innerText(),'—');
  };
  assert.equal(await profile.inputValue(),'start');
  assert.equal(await tile.count(),0);
  await profile.selectOption(strictRoute);
  assert.equal(await tile.count(),0,'saved selection is not active proof');
  assert.deepEqual(calls,[]);
  foreign=true;
  await b('Пуск стенда').click();
  await engine.getByText('235',{exact:false}).first().waitFor();
  assert.equal(await active(strict).count(),0,'foreign coupling cannot enable V3 evidence');
  foreign=false;
  await active(strict).waitFor();
  assert.doesNotMatch(await tile.innerText(),/Прогрев · модель, не датчик ЭБУ/);
  assert.match(await tile.innerText(),/горение запрещено без калибровки · 0 Н·м от сгорания/i);
  assert.doesNotMatch(await display.innerText(),/14[.,]30/,'strict must not advertise calibrated-looking AFR');
  assert.match(await csvHeader(),/(?:^|,)v3_model_source(?:,|$)/);
  await b('↻ Стартер').click();
  assert.equal(await b('↻ Стартер активен').getAttribute('aria-pressed'),'true');
  await stop();
  await profile.selectOption(experimentRoute);
  await b('Пуск стенда').click();
  await active(experimental).waitFor();
  assert.match(await tile.innerText(),/гипотезы LG1, не измерения/i);
  assert.match(await tile.innerText(),/Прогрев · модель, не датчик ЭБУ/);
  assert.doesNotMatch(await display.innerText(),/2[.,]1|14[.,]30/,'admitted hypothesis is not measured AFR');
  assert.match(await display.innerText(),/не откалиброван/i);
  assert.match(await csvHeader(),/(?:^|,)v3_model_source(?:,|$)/);
  const overview=engine.getByRole('region',{name:'Основные показатели стенда'}),pedal=engine.getByRole('slider',{name:'Педаль газа',exact:true});
  for(const width of [1440,390]){
   if(width===1440)await engine.getByRole('button',{name:'Сменить тему',exact:true}).click();
   await page.setViewportSize({width,height:width>600?900:844});
   assert.match(await overview.innerText(),/V3 × LG1 · эксперимент/);
   assert.match(await overview.locator('[data-id="rpm"]').innerText(),/860/);
   assert.equal(await cd.innerText(),'840 об/мин');
   assert.match(await overview.locator('.standTemp').first().innerText(),/82\.0/);
   assert.match(await overview.locator('.standTemp').last().innerText(),/20/);
   assert.ok(await engine.evaluate(el=>el.scrollWidth<=el.clientWidth+1),'horizontal overflow at '+width);
   const shot=process.env.STAND_SCREENSHOT_DIR;
   if(shot)await page.screenshot({path:path.join(shot,'stand-'+width+'.png')});
  }
  await pedal.focus();await page.keyboard.down('Space');
  await page.waitForFunction(()=>Number(document.querySelector('.standA6 [aria-label="Педаль газа"]')?.getAttribute('aria-valuenow'))>=30);
  await page.keyboard.up('Space');
  await page.waitForFunction(()=>document.querySelector('.standA6 [data-id="gasActual"]')?.textContent==='0 %');
  assert.ok(pedalInputs.some(n=>n>0));assert.equal(pedalInputs.at(-1),0);
  await pedal.focus();await page.keyboard.down('Space');
  await page.waitForFunction(()=>Number(document.querySelector('.standA6 [data-id="gasActual"]')?.textContent?.split(' ')[0])>20);
  await page.evaluate(()=>window.dispatchEvent(new Event('blur')));await page.keyboard.up('Space');
  await page.waitForFunction(()=>document.querySelector('.standA6 [data-id="gasActual"]')?.textContent==='0 %');
  const chart=engine.getByRole('region',{name:'История стенда'}),plot=chart.getByRole('img',{name:/^График/});
  assert.notEqual(await chart.locator('[data-series="rpm"]').getAttribute('d'),'');
  assert.notEqual(await chart.locator('[data-series="cd"]').getAttribute('d'),'');
  await chart.getByRole('button',{name:'5 с',exact:true}).click();
  await chart.getByRole('button',{name:'Температуры',exact:true}).click();
  assert.equal(await chart.locator('[data-value="tCoolant"]').innerText(),'82.0');
  assert.equal(await chart.locator('[data-value="tAir"]').innerText(),'20.0');
  await chart.getByRole('button',{name:'15 с',exact:true}).click();
  await chart.getByRole('button',{name:'Управление',exact:true}).click();
  await chart.getByRole('button',{name:'Пауза графика',exact:true}).click();
  const fixedTime=await chart.locator('[data-id="stand-chart-tick"]').innerText();
  await pedal.scrollIntoViewIfNeeded();
  const bounds=await pedal.boundingBox();assert.ok(bounds);
  await page.mouse.move(bounds.x+bounds.width*.5,bounds.y+bounds.height*.22);await page.mouse.down();
  await page.waitForFunction(()=>Number(document.querySelector('.standA6 [data-id="gasActual"]')?.textContent?.split(' ')[0])>20);
  assert.equal(await chart.locator('[data-id="stand-chart-tick"]').innerText(),fixedTime,'pause chart must not halt the applied pedal');
  await page.mouse.up();
  await page.waitForFunction(()=>document.querySelector('.standA6 [data-id="gasActual"]')?.textContent==='0 %');
  const cdp=await page.context().newCDPSession(page);
  await cdp.send('Emulation.setTouchEmulationEnabled',{enabled:true,maxTouchPoints:1});
  await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:bounds.x+bounds.width*.5,y:bounds.y+bounds.height*.22}]});
  await page.waitForFunction(()=>Number(document.querySelector('.standA6 [data-id="gasActual"]')?.textContent?.split(' ')[0])>20);
  await cdp.send('Input.dispatchTouchEvent',{type:'touchCancel',touchPoints:[]});
  await page.waitForFunction(()=>document.querySelector('.standA6 [data-id="gasActual"]')?.textContent==='0 %');
  await cdp.send('Emulation.setTouchEmulationEnabled',{enabled:false});
  await engine.getByRole('slider',{name:'Нагрузка стенда',exact:true}).press('ArrowRight');
  await engine.getByText('Нагрузка применена: 12 %',{exact:true}).waitFor();

  await chart.getByRole('button',{name:'Продолжить график',exact:true}).click();
  assert.notEqual(await chart.locator('[data-id="stand-chart-tick"]').innerText(),fixedTime);
  await chart.getByRole('button',{name:'Обороты',exact:true}).click();
  await plot.press('ArrowLeft');
  await chart.getByText(/с сеанса · курсор/).waitFor();
  noCd=true;await page.waitForFunction(()=>document.querySelector('.standA6 [data-id="ecu-rpm"] b')?.textContent==='—');
  await plot.press('End');
  assert.equal(await chart.locator('[data-value="cd"]').innerText(),'—');
  assert.equal(await chart.locator('[data-value="rpm"]').innerText(),'860');
  noCd=false;await page.waitForFunction(()=>document.querySelector('.standA6 [data-id="ecu-rpm"] b')?.textContent==='840 об/мин');
  await chart.getByRole('button',{name:'Пауза графика',exact:true}).click();
  await engine.getByRole('button',{name:'Сменить тему',exact:true}).click();
  await page.setViewportSize({width:1440,height:960});
  frozen=true;
  await active(experimental).waitFor({state:'hidden'});
  if(await tile.count())assert.doesNotMatch(await tile.innerText(),/0[.,]008|61[.,][0-9]/,'no stale air/film data');
  await chart.getByText('Нет свежего кадра',{exact:true}).waitFor();
  assert.equal(await chart.locator('[data-series="cd"]').getAttribute('d'),'');
  assert.equal(await chart.locator('[data-series="rpm"]').getAttribute('d'),'');

  frozen=false;
  await active(experimental).waitFor();
  await stop();
  await chart.getByText('Стенд выключен',{exact:true}).waitFor();
  assert.equal(await chart.locator('[data-series="cd"]').getAttribute('d'),'');
  await engine.getByRole('button',{name:'← Карты',exact:true}).click();
  await page.locator('button.run').click();await page.locator('button.stop').waitFor();
  await b('Стенд M50B25 ↗').click();await engine.getByText('860',{exact:false}).first().waitFor();
  assert.equal(await profile.inputValue(),experimentRoute);
  assert.equal(await tile.count(),0,'saved V3 cannot relabel later stock run');
  assert.equal(await cd.innerText(),'840 об/мин');
  assert.doesNotMatch(await csvHeader(),/(?:^|,)v3_model_source(?:,|$)/,'stock export has unchanged columns');
  await stop();
  assert.deepEqual(starts,[strictRoute,experimentRoute,'start']);
  assert.equal(calls.filter(op=>!op.startsWith('inputs/')).length,7);
  assert.equal(errors.length,0,errors.join('\n'));
  await page.close();
  console.log('PASS Chromium interactive stand (5/10/15 s, keyboard cursor, separate model/CD sources, chart-only pause, starter, mouse/touch/Space and stale/OFF). V3 fixture: strict vs LG1 model admission, fresh/foreign/stale, separate CD and model RPM, OFF, stock transition; fixture only');
 }finally{if(browser)await browser.close();if(api.listening)await new Promise(r=>api.close(r))}
})().catch(e=>{console.error(e);process.exitCode=1});
