'use strict';
// Interactive Studio smoke with explicit synthetic localhost fixtures. Does not run host, VM, hardware or native diagnostics.
const assert=require('node:assert/strict');
const fs=require('node:fs'), http=require('node:http'), path=require('node:path');
const {chromium}=require('playwright-core');
const HTML=path.resolve(process.argv[2]||'Studio.html');
const html=fs.readFileSync(HTML,'utf8'),key='5'.repeat(32), run='a'.repeat(32),calls=[];
let active=false,stopped=false,pedal=0,previous=0,appliedAt=null,selected=null,slot=24;
const dialogRoute='/api/diag/start',closeRoute='/api/stop/'+run;
const api=http.createServer((req,res)=>{
 const json=(value,status=200)=>{res.writeHead(status,{'Content-Type':'application/json'});return res.end(JSON.stringify(value))};
 if(req.url==='/'){res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'});return res.end(html.replace('__MOTRONIC_LOCAL__',key));}
 if(req.url==='/favicon.ico')return res.writeHead(204).end();
 if(req.method!=='POST'||req.headers['x-studio']!==key)return json({error:'outside fixture'},403);
 const u=req.url;
 if(u!=='/api/state')calls.push(u);
 if(u===dialogRoute){
  if(active)return json({error:'Сначала завершите сеанс карт'},400); // Same guard as actual Studio.Dispatch, no diagnostics provider.
  return json({error:'В этой фикстуре нет сеанса DME31'},403);
 }
 if(u==='/api/start'){assert.equal(active,false);active=true;}
 else if(u===closeRoute){assert.equal(active,true);active=false;stopped=true;}
 else if(u.startsWith('/api/inputs/')){
  const input=u.split('/').slice(3);
  assert.ok(active&&input[0]===run,'input must belong to active run');
  const p=Number(input[1]);
  assert.deepEqual(input.slice(2).map(Number),[11,20,0]);
  assert.equal(p,25);
  previous=pedal;pedal=p;appliedAt=slot+1;
 }else if(u!=='/api/state')return json({error:'outside fixture'},403);
 const v={source:'B25_VM',run:active||stopped?run:null,done:!active,state:stopped?'Питание выключено':'Готов',frame:null,hits:[],history:[],totals:Array(100).fill(0)};
 if(active&&selected){
  const s=++slot, nativeEnd=(s+1)*480000, nativeStart=nativeEnd-480000,t=(s+1)*320000;
  const moved=pedal>0&&appliedAt!==null&&s>=appliedAt;
  const cd=moved?25+Math.min(7,s-appliedAt)*5:20,d2=moved?40+Math.min(7,s-appliedAt)*11:0;
  const hit={map:selected.id,count:2,nativeTick:nativeStart+300,pc:10,address:selected.dataAddr+32768+1,raw:selected.bytes[1]};
  const starter=s<28;
  v.frame={slot:s,tick:t,nativeTick:nativeEnd,pedal:moved?pedal:previous,load:11,air:20,rpm:starter?245:(moved?880+Math.min(7,s-appliedAt)*40:840),ect:82,ram:[cd,d2,0,82,0xdc,0x06,0,0],
   rpmEvidence:{schema:'studio-v2-b25-cd/v1',source:'STOCK_B25_VM_RAM',run,slot:s,nativeTick:nativeEnd,nativeHz:12000000,address:0xcd,raw:cd},
   model:{tpsV:.5+4.30*(moved?pedal:previous)/100,mafV:2,battery:13.8,o2:.45,afr:14.7,spark:10,injector:2,torque:28,idle:25,dwell:2,brakeNm:0,holdRpm:0,fuelCut:false,fan:false,starter,running:!starter}};
  const hist=[hit.map,hit.nativeTick/3*2,hit.pc,hit.address,hit.raw,hit.count];
  v.hits=[[...hist.slice(0,5),0,1,2,2]];
  v.history=[hist];
  v.mapEvidence={schema:'studio-v2-map-evidence/v1',kind:'window',semantics:'last-read-per-map-per-slot',run,epoch:1,slot:s,nativeHz:12000000,nativeStart,nativeEnd,hits:[hit]};
 }else if(stopped)v.mapEvidence={schema:'studio-v2-map-evidence/v1',kind:'off',run,epoch:1,nativeHz:12000000,nextSlot:slot+1,nativeTick:(slot+1)*480000};
 return json(v);
});
(async()=>{
 let browser;
 try{
  await new Promise(r=>api.listen(0,'127.0.0.1',r));const origin='http://127.0.0.1:'+api.address().port;
  browser=await chromium.launch(process.env.CHROMIUM_PATH?{headless:true,executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox','--disable-dev-shm-usage']}:{headless:true,channel:'msedge'});
  const page=await browser.newPage({viewport:{width:1440,height:960}}),errors=[],foreign=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(!r.url().startsWith(origin+'/')&&!r.url().startsWith('data:')&&!r.url().startsWith('blob:'))foreign.push(r.url());});
  page.setDefaultTimeout(15000);
  await page.goto(origin+'/',{waitUntil:'domcontentloaded'});
  const button=name=>page.getByRole('button',{name,exact:true});
  selected=await page.evaluate(()=>{
   const {maps,bin}=window.MO, bytes=atob(bin);
   const i=maps.findIndex(m=>m.tag==='F0FC'),m=maps[i];
   return {id:i+1,dataAddr:m.dataAddr,bytes:[bytes.charCodeAt(m.dataAddr),bytes.charCodeAt(m.dataAddr+1)]};
  });
  assert.ok(selected.id>0);
  await page.locator('.tree button').filter({has:page.getByText('F0FC',{exact:true})}).click();
  await page.locator('button.run').click();
  await page.locator('.cell.lit').waitFor();
  await button('Виртуальный стенд').click();
  const eng=page.locator('.engineShell'),gas=eng.locator('[data-id="gasActual"]');
  await eng.getByText('840',{exact:false}).first().waitFor();
  assert.equal(await gas.innerText(),'0 %');
  await eng.getByRole('button',{name:'25%',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('[data-id="gasActual"]')?.textContent==='25 %');
  assert.ok(appliedAt!==null);
  await eng.getByRole('button',{name:'← Карты',exact:true}).click();
  await page.getByTestId('map-operating-head').waitFor();
  await page.waitForFunction(()=>Array.from(document.querySelectorAll('[data-testid=map-operating-segment]')).some(l=>
   l.getAttribute('x1')!==l.getAttribute('x2')&&l.getAttribute('y1')!==l.getAttribute('y2')));
  assert.equal(await page.locator('.cell.lit').count(),1,'diagonal working point is not a new byte read');
  await button('Диагностика DME31').click();
  const dis=page.getByRole('article',{name:'Диагностика DME31'});
  await dis.getByRole('button',{name:'Модель (справка)',exact:true}).click();
  await dis.locator('[data-source="MODEL"]').waitFor();
  assert.match(await dis.locator('[data-source="MODEL"]').innerText(),/не диагностика ЭБУ/);
  await dis.getByRole('button',{name:'Функции',exact:true}).click();
  await dis.getByRole('table',{name:'Функции DME31'}).waitFor();assert.equal(await dis.locator('tr[data-dme31-job]').count(),34);
  await dis.getByRole('button',{name:'Диагностический сеанс',exact:true}).click();
  await dis.getByLabel('Блок диагностики').selectOption('405');
  const short=dis.getByRole('button',{name:'Короткий тест DME 405',exact:true});
  assert.equal(await short.isDisabled(),true,'browser must not ask for a diagnostic worker while map VM is active');
  assert.equal(await dis.locator('[data-source="DME31_VM"]').count(),0);
  await page.getByRole('dialog',{name:'Диагностика DME31'}).getByRole('button',{name:'Свернуть',exact:true}).click();
  await page.locator('button.stop').click();
  await page.locator('main footer [data-source-status=OFF]').waitFor();
  assert.equal(await page.getByTestId('map-operating-head').count(),0);
  assert.equal(await page.locator('.cell.lit').count(),0);
  assert.equal(await page.locator('[data-id=ecu-rpm-sidebar] code').innerText(),'—');
  await button('Диагностика DME31').click();
  await page.getByRole('article',{name:'Диагностика DME31'}).getByRole('button',{name:'Модель (справка)',exact:true}).click();
  await page.getByRole('article',{name:'Диагностика DME31'}).getByText(/Нет текущего кадра модели/).waitFor();
  assert.deepEqual(calls,['/api/start','/api/inputs/'+run+'/25/11/20/0',closeRoute]);
  assert.deepEqual(errors,[]);assert.deepEqual(foreign,[]);
  console.log(JSON.stringify({result:'PASS_BROWSER_FIXTURE_ONLY',browser:browser.version(),candidate:process.env.CANDIDATE_SHA??null,
   steps:['stock start UI','25% confirmed in same fixture run','diagonal fractional trail distinct from byte read','DIS model only / 34 catalog / conflict guard','OFF clears current sources'],
   native_windows_reason:'not run; no ECU, worker or runtime provider',outsideRequests:foreign.length,applicationErrors:errors.length,analysedWindowCount:slot-24}));
 }finally{if(browser)await browser.close();if(api.listening)await new Promise(r=>api.close(r));}
})().catch(e=>{console.error(e);process.exitCode=1});
