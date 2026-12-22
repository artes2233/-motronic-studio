import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {createServer} from 'node:http';
import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
const require=createRequire(import.meta.url),{chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const html=await readFile(resolve('studio/v2/Studio.html'),'utf8');
const server=createServer((req,res)=>{res.setHeader('Content-Type','text/html');res.end(html.replace('__MOTRONIC_LOCAL__','a'.repeat(32)))});
await new Promise(r=>server.listen(0,'127.0.0.1',r));
const browser=await chromium.launch({headless:true});let assertions=0;
const check=(ok,msg)=>{assert.ok(ok,msg);assertions++};
try{
 const page=await browser.newPage({viewport:{width:1440,height:1000},acceptDownloads:true});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(pathToFileURL(resolve('studio/v2/Studio.html')).href);
 async function open(p){await p.getByRole('button',{name:'Поправки по смеси',exact:true}).or(p.getByRole('button',{name:'← Карты',exact:true})).first().waitFor();if(await p.getByRole('button',{name:'← Карты',exact:true}).isVisible())await p.getByRole('button',{name:'← Карты',exact:true}).click();await p.getByRole('button',{name:'Поправки по смеси',exact:true}).click();await p.getByRole('button',{name:'AEM · live AutoTune',exact:true}).click();return p.getByRole('region',{name:'AEM live AutoTune'});}
 let panel=await open(page);
 check(await panel.getByRole('button',{name:'Подключить ШДК',exact:true}).isDisabled(),'offline real connect disabled');
 await panel.getByRole('button',{name:'Виртуальный стенд',exact:true}).click();
 await panel.getByText('МОДЕЛЬ · не измерение',{exact:true}).waitFor();
 const preview=panel.getByRole('button',{name:'Предпросмотр',exact:true}).filter({visible:true});
 await page.waitForFunction(()=>[...document.querySelectorAll('button')].some(b=>b.textContent==='Предпросмотр'&&!b.disabled),{timeout:15000});
 const available=panel.locator('button:not([disabled])').filter({hasText:'Предпросмотр'}).first();
 await available.click();await panel.getByText(/Виртуальный двигатель · ячейка/).waitFor();
 const download=page.waitForEvent('download');await panel.getByRole('button',{name:'Скачать лог + предложения JSON'}).click();
 const log=JSON.parse(await readFile(await (await download).path(),'utf8'));
 check(log.telemetrySource==='VIRTUAL_BENCH','synthetic provenance');check(log.report.applied===false,'not applied');check(log.report.cells.some(c=>c.correctionPct!==null),'proposal present');
 const {parse}=require(resolve('studio/v2/tools/datalogger/logger.js'));const archive=parse(JSON.stringify(log));check(archive.source==='MODEL_WIDEBAND','existing logger imports bench');check(archive.channels.some(c=>c.key==='widebandLambda'),'logger lambda channel');
 if(process.env.AEM_SCREENSHOT)await panel.screenshot({path:process.env.AEM_SCREENSHOT});
 await panel.getByRole('button',{name:'Остановить стенд',exact:true}).click();check(await panel.getByRole('button',{name:'Скачать лог + предложения JSON'}).isDisabled(),'stop clears accumulation');
 // Native path is entirely fake HTTP and fake telemetry; never a host/device process.
 let connected=false,connects=0,clock=1000,sequence=0,lambda=1.05,hang=false;
 await page.route('**/api/**',async route=>{
  const path=new URL(route.request().url()).pathname;clock++;
  let data={run:null};
  if(path.startsWith('/api/wideband/')){
   if(path.includes('/connect/')){connected=true;connects++;}
   if(path.endsWith('/disconnect'))connected=false;
   data={schema:'motronic.wideband.v1',status:connected?'CONNECTED':'DISCONNECTED',session:connected?'fake_sensor':'',port:'COM9',clockMs:clock,error:'',
    reading:connected?{source:'AEM_30_0300_SERIAL',quality:lambda===null?'STALE':'VALID',mode:'lambda',lambda,sequence:++sequence,receivedMs:lambda===null?clock-2000:clock,ageMs:lambda===null?2000:0,staleMs:1000}:null};
   if(path.endsWith('/ports'))data={ports:['COM9']};
  }
  if(hang&&path.endsWith('/state'))await new Promise(r=>setTimeout(r,2200));
  await route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
 });
 await page.goto('http://127.0.0.1:'+server.address().port+'/');panel=await open(page);
 await panel.getByRole('button',{name:'Список портов'}).click();await panel.getByText('COM9',{exact:true}).waitFor();check(connects===0,'listing/polling never opens');
 await panel.getByRole('textbox',{name:'COM ШДК'}).fill('COM9');await panel.getByRole('button',{name:'Подключить ШДК',exact:true}).click();await panel.getByText('CONNECTED',{exact:true}).waitFor();check(connects===1,'one explicit connect');
 for(let i=0;i<16;i++){
  clock=1000+i*200;
  await page.evaluate(timeMs=>window.dispatchEvent(new CustomEvent('studio:telemetry',{detail:{runId:'fake_ecu',source:'ZEROCAL_AA55',timeMs,rpm:2500,load:40,throttle:25,coolant:85,running:true,fuelCut:false,misfire:false,closedLoop:false,narrowbandVolts:null,o2Integrator:123}})),clock);
  await page.waitForTimeout(210);
 }
 check((await panel.innerText()).includes('O₂ integrator RAW16: 123'),'AA55 integrator separate');
 check(await panel.locator('button:not([disabled])').filter({hasText:'Предпросмотр'}).count()>0,'fake live proposal');
 hang=true;clock+=200;await page.waitForTimeout(1400);check((await panel.locator('.mixSummary').innerText()).includes('STALE'),'client hides lambda while request hangs');hang=false;await page.waitForTimeout(1100);
 lambda=null;clock+=200;await page.waitForTimeout(450);await panel.getByText('STALE',{exact:false}).first().waitFor();
 const summary=panel.locator('.mixSummary');check((await summary.innerText()).includes('STALE'),'stale state shown');
 const dl2=page.waitForEvent('download');await panel.getByRole('button',{name:'Скачать лог + предложения JSON'}).click();const native=JSON.parse(await readFile(await (await dl2).path(),'utf8'));
 check(native.frames.at(-1).narrowbandVolts===null&&native.frames.at(-1).o2Integrator===123,'no inferred NB voltage');
 const physical=parse(JSON.stringify(native));check(physical.source==='WIDEBAND_LIVE','existing logger imports fake physical provenance');check(physical.samples.at(-1).vals.widebandLambda===null,'stale lambda not held');
 // Integration with PR #6: exact KlineConnect AA55 detail (RAW only, unknown physics = null).
 lambda=1.02;
 for(let i=0;i<6;i++){
  clock+=200;
  await page.evaluate(timeMs=>window.dispatchEvent(new CustomEvent('studio:telemetry',{detail:{runId:'kline_raw',timeMs,clockMs:timeMs,source:'ZEROCAL_AA55',rpm:null,load:null,throttle:null,coolant:null,running:null,fuelCut:null,misfire:null,closedLoop:null,narrowbandVolts:null,o2Integrator:456,raw:Array.from({length:26},(_,j)=>j===16?200:j===17?1:0),quality:'AA55_SUM8_RAW_UNITS_UNQUALIFIED'}})),clock);
  await page.waitForTimeout(210);
 }
 check(!(await panel.innerText()).includes('telemetry numbers'),'raw AA55 frames accepted without contract error');
 check((await panel.innerText()).includes('O₂ integrator RAW16: 456'),'AA55 RAW16 integrator reaches AutoTune panel');
 check((await panel.innerText()).includes('run kline_raw'),'AA55 run starts its own AutoTune session');
 check(await panel.locator('button:not([disabled])').filter({hasText:'Предпросмотр'}).count()===0,'unqualified AA55 never yields a proposal');
 await panel.getByRole('button',{name:'Отключить',exact:true}).click();await panel.getByText('DISCONNECTED',{exact:true}).waitFor();check(connects===1,'no reconnect');
 check(errors.length===0,errors.join('\n'));
 console.log(`PASS AEM browser: ${assertions} assertions; real UI controls, virtual engine, fake HTTP + fake telemetry, 0 hardware`);
}finally{await browser.close();await new Promise(r=>server.close(r));}

