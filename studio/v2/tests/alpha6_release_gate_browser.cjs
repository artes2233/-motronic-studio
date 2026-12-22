// Integration gate for rendered production Studio entry. No HIL, guest, stock replies or firmware writes.
// Requires independently built Studio.html and playwright-core. All HTTP responses below are synthetic.
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),http=require('node:http'),path=require('node:path'),crypto=require('node:crypto');
const {chromium}=require('playwright-core');
const html=fs.readFileSync(path.resolve(process.argv[2]||'Studio.html'),'utf8'),token='9'.repeat(32),
 runs=['a'.repeat(32),'b'.repeat(32)],history=[],seen=[],unexpected=[];
let active=false,which=-1,slot=35,mode='good',pending=null,holdNext=false,seq=0;
const controls={freeze:false};
let dtcMode='none';
function state(){
 const run=runs[which]||null,view={source:'B25_VM',run,done:!active,state:active?'Окно теста':'Питание выключено',frame:null,hits:[],history:[],totals:[]};
 if(!active||mode==='missing')return view;
 if(!controls.freeze)++slot;
 const tick=(slot+1)*320000,nativeTick=(slot+1)*480000;
 const raw=which===0?20:25, owner=mode==='foreign'?runs[1-which]:run;
 view.frame={slot,tick,nativeTick,pedal:0,load:11,air:20,ect:82,rpm:1173,ram:[raw,0,0,82,0xdc,6,0,0],
 rpmEvidence:{schema:'studio-v2-b25-cd/v1',source:'STOCK_B25_VM_RAM',run:owner,slot,nativeTick,nativeHz:12000000,address:205,raw},
 model:{tpsV:.5,mafV:2,battery:13.8,o2:.45,afr:14.7,spark:10,injector:2,torque:28,idle:25,dwell:2,brakeNm:0,holdRpm:0,fuelCut:false,fan:false,starter:false,running:true}};
 if(dtcMode!=='none'){
  view.frame.diagnosticEpoch=1;
  view.diagnostics={schema:'studio-v2-engine-dtc/v1',kind:'FIXTURE',source:'SYNTHETIC_DTC_FIXTURE',status:'READY',
    sameEngineReadDtc:true,run,epoch:1,dtc:{complete:true,run:dtcMode==='foreign'?runs[1-which]:run,epoch:1,slot,
      readId:run+':1',clockHz:12e6,requestTick:nativeTick-120000,responseTick:nativeTick-60000,status:dtcMode==='empty'?'VERIFIED_EMPTY':'READ',
      records:dtcMode==='empty'?[]:[{code:41,raw:'29 00 00 00 00'}]}};
 }
 return view;
}
const server=http.createServer((req,res)=>{
 const respond=(code,data)=>{res.writeHead(code,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end(JSON.stringify(data));};
 if(req.url==='/'&&req.method==='GET'){res.writeHead(200,{'Content-Type':'text/html;charset=utf-8'});return res.end(html.replace('__MOTRONIC_LOCAL__',token));}
 if(req.url==='/favicon.ico'){res.writeHead(204);return res.end();}
 if(req.method!=='POST'||req.headers['x-studio']!==token){unexpected.push(req.url);return respond(400,{error:'fixture route unavailable'});}
 if(req.url==='/api/state'){
  seq++;const snapshot=state();
  if(holdNext){holdNext=false;pending=()=>{pending=null;respond(200,snapshot);};return;}
  return respond(200,snapshot);
 }
 history.push(req.url);
 if(req.url==='/api/start'&&!active&&which<1){which++;slot=35;active=true;return respond(200,state());}
 if(active&&req.url==='/api/stop/'+runs[which]){active=false;return respond(200,state());}
 unexpected.push(req.url);return respond(409,{error:'not available in this fixture'});
});
(async()=>{let browser;
try{
 await new Promise(ok=>server.listen(0,'127.0.0.1',ok));
 const origin='http://127.0.0.1:'+server.address().port;
 browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{}),args:['--disable-dev-shm-usage']});
 const page=await browser.newPage({viewport:{width:1440,height:960}});page.setDefaultTimeout(8000);
 const err=[],external=[];page.on('pageerror',e=>err.push(e.message));page.on('request',r=>{if(!r.url().startsWith(origin+'/')&&!/^(data|blob):/.test(r.url()))external.push(r.url());});
 await page.goto(origin,{waitUntil:'domcontentloaded'});
 const main=page.locator('main.studioMain'), nav=main.locator('.studioAreaNav'), status=s=>main.locator('footer [data-source-status='+s+']');
 const click=(el,name)=>el.getByRole('button',{name,exact:true}).click();
 const cd=text=>page.waitForFunction(expected=>document.querySelector('[data-id=ecu-rpm-sidebar] code')?.textContent===expected,text);
 await main.locator('button.run').click();await status('LIVE').waitFor();await cd('800 об/мин');seen.push('A: fresh RAM');
 await click(nav,'Виртуальный стенд');const engine=page.locator('.engineShell');await engine.locator('[data-source-status=LIVE]').waitFor();
 const card=engine.locator('[data-id="engine-dtc-window"]');
 await card.getByText(/не прочитана/).waitFor();
 dtcMode='read';await card.getByText('0x29 · 29 00 00 00 00').waitFor();assert.equal(await card.getAttribute('data-origin'),'FIXTURE');
 assert.match(await card.innerText(),/800 об\/мин.*ОЖ модели 82.*впуск модели 20/s);
 dtcMode='foreign';await card.getByText(/той же диагностической эпохи/).waitFor();assert.equal(await card.locator('code').count(),0);
 dtcMode='empty';await card.getByText(/Подтверждён пустой ответ/).waitFor();
 dtcMode='none';await card.getByText(/не прочитана/).waitFor();seen.push('same-window DTC: unavailable, fixture read, foreign rejected, verified empty, cleared');
 mode='foreign';await engine.locator('[data-source-status=MODEL]').waitFor();
 await click(engine,'← Карты');await cd('—');await status('MODEL').waitFor();seen.push('foreign evidence: model only on Engine and Maps');
 await click(nav,'Журнал · архив');await status('ARCHIVE').waitFor();mode='good';
 await click(nav,'Карты');await cd('800 об/мин');await status('LIVE').waitFor();
 await click(nav,'Диагностика DME31');const dis=page.getByRole('dialog',{name:'Диагностика DME31'});
 await dis.getByLabel('Блок диагностики').selectOption('405');
 assert(await dis.getByRole('button',{name:'Короткий тест DME 405',exact:true}).isDisabled());
 await click(dis,'Модель (справка)');await dis.getByRole('table',{name:'Показания модели'}).getByText('1173 об/мин',{exact:true}).waitFor();
 assert.equal(await dis.locator('[data-source=DME31_VM]').count(),0);
 mode='missing';await dis.getByText(/Нет текущего кадра модели/).waitFor();assert.equal(await dis.getByRole('table',{name:'Показания модели'}).count(),0);
 await click(dis,'Свернуть');await status('WAIT').waitFor();await cd('—');seen.push('archive and DIS provenance; one worker; absent frame');
 mode='good';await cd('800 об/мин');controls.freeze=true;await status('WAIT').waitFor();await cd('—');
 controls.freeze=false;await status('LIVE').waitFor();await cd('800 об/мин');seen.push('repeated slot expires, next slot restores');
 holdNext=true;const deadline=Date.now()+2500;while(!pending&&Date.now()<deadline)await new Promise(ok=>setTimeout(ok,10));
 assert(pending,'an in-flight pre-OFF poll must exist');
 await main.locator('button.stop').click();await status('OFF').waitFor();
 await page.evaluate(()=>{
  const footer=document.querySelector('main footer'),node=footer.querySelector('[data-source-status]');
  window.gateUnexpectedModes=[];
  window.gateObserver=new MutationObserver(records=>{
   for(const r of records){
    if(r.type==='attributes'&&r.attributeName==='data-source-status'&&r.oldValue!=='OFF')window.gateUnexpectedModes.push(r.oldValue);
   }
   const now=footer.querySelector('[data-source-status]')?.dataset.sourceStatus;
   if(now!=='OFF')window.gateUnexpectedModes.push(now||'MISSING');
  });
  if(node?.dataset.sourceStatus!=='OFF')throw new Error('OFF observer admission failed');
  window.gateObserver.observe(footer,{attributes:true,attributeFilter:['data-source-status'],attributeOldValue:true,subtree:true,childList:true});
 });
 const late=page.waitForResponse(r=>r.url()===origin+'/api/state'&&r.ok());
 pending();await late;
 // Observe several new OFF polls after delivery; a single immediate query can race the response handler.
 const q=seq;await page.waitForFunction(()=>document.querySelector('main footer [data-source-status=OFF]')!==null);
 const max=Date.now()+2300;while(seq<q+3&&Date.now()<max)await new Promise(ok=>setTimeout(ok,15));
 assert(seq>=q+3);assert.deepEqual(await page.evaluate(()=>{window.gateObserver.disconnect();return window.gateUnexpectedModes}),[]);await cd('—');assert.equal(await status('LIVE').count(),0);seen.push('pre-OFF reply delivered after OFF, not revived');
 mode='foreign';await main.locator('button.run').click();await status('MODEL').waitFor();await cd('—');
 mode='good';await status('LIVE').waitFor();await cd('1000 об/мин');assert.match(await status('LIVE').innerText(),/bbbbbbbb/);
 await main.locator('button.stop').click();await status('OFF').waitFor();await cd('—');seen.push('B rejects A receipt then accepts its own');
 assert.deepEqual(history,['/api/start','/api/stop/'+runs[0],'/api/start','/api/stop/'+runs[1]]);
 assert.deepEqual(unexpected,[]);assert.deepEqual(external,[]);assert.deepEqual(err,[]);
 console.log(JSON.stringify({result:'PASS_RENDERED_BROWSER_FIXTURE_ONLY',browser:browser.version(),
  htmlSha256:crypto.createHash('sha256').update(html).digest('hex'),seen,unexpectedRequests:0,pageErrors:0,
  nativeWorker:false,hardware:false},null,2));
}finally{if(pending)pending();if(browser)await browser.close();if(server.listening)await new Promise(ok=>server.close(ok));}
})().catch(e=>{console.error(e);process.exitCode=1});
