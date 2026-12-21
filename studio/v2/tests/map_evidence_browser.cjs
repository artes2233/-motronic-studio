const assert=require('node:assert/strict'), fs=require('node:fs'), http=require('node:http');
const {chromium}=require('playwright-core');
(async()=>{
 const key='5'.repeat(32), run='a'.repeat(32);
 const html=fs.readFileSync('Studio.html','utf8').replace('__MOTRONIC_LOCAL__',key);
 let stage='A', active=false, stopped=false, requests=[], selected;
 let slot=24;
 const base=()=>({source:'B25_VM',run:active||stopped?run:null,done:!active,state:stopped?'Питание выключено':'Готов',frame:null,hits:[],history:[],totals:Array(100).fill(0)});
 const server=http.createServer((req,res)=>{
  if(req.url==='/'){res.setHeader('Content-Type','text/html; charset=utf-8');return res.end(html);}
  if(req.url==='/favicon.ico'){res.writeHead(204);return res.end();}
  if(req.method!=='POST'||req.headers['x-studio']!==key){res.writeHead(403);return res.end();}
  requests.push(req.url);
  if(req.url==='/api/start')active=true;
  if(req.url==='/api/stop/'+run){stopped=true;active=false;}
  const v=base();
  if(active&&selected){
   slot++;
   const t=(slot+1)*320000,n=(slot+1)*480000;
   const hit=(m,offset,lookback=0)=>({map:m.id,count:2,nativeTick:n-(lookback+1)*480000+300,pc:10,address:m.dataAddr+32768+offset,raw:m.bytes[offset]});
   const a=hit(selected.a,1), prev=hit(selected.a,0,1), b=hit(selected.b,0);
   const hist=h=>[h.map,h.nativeTick/3*2,h.pc,h.address,h.raw,h.count];
   v.history=[hist(a),hist(prev)].filter(h=>h[1]>=8000000);
   v.frame={slot,tick:t,nativeTick:n,pedal:0,load:11,air:20,rpm:840,ect:82,ram:[20,0,0,82,0xdc,0x06,0,0],model:{tpsV:.50,mafV:2,battery:13.8,o2:.45,afr:14.7,spark:10,injector:2,torque:28,idle:25,dwell:2,brakeNm:0,holdRpm:0,fuelCut:false,fan:false,starter:false,running:true}};
   // A valid-looking observation exercises UI handling; this entire HTTP fixture is synthetic.
   if(stage==='B')v.frame.rpmEvidence={schema:'studio-v2-b25-cd/v1',source:'STOCK_B25_VM_RAM',
    run,slot,nativeTick:n,nativeHz:12000000,address:0xcd,raw:20};
   if(stage!=='A')v.frame.ioEvidence={schema:'studio-v2-b25-io/v1',source:'STOCK_B25_VM_RAM',
    run:stage==='foreign'?'b'.repeat(32):run,slot,nativeTick:n,nativeHz:12000000,fuelAddress:0x44d8,fuelRaw:1756,angleAddress:0xae,angleRaw:82};
   v.hits=[[a.map,a.nativeTick/3*2,a.pc,a.address,a.raw,0,1,2,2]];
   v.mapEvidence={schema:'studio-v2-map-evidence/v1',kind:'window',semantics:'last-read-per-map-per-slot',run:stage==='foreign'?'b'.repeat(32):run,epoch:1,slot,nativeHz:12000000,nativeStart:n-480000,nativeEnd:n,hits:stage==='B'?[b]:[a]};
   if(['B','outputForeign','outputZero'].includes(stage)){
    const scope={run:stage==='outputForeign'?'b'.repeat(32):run,slot,nativeStart:n-480000,nativeEnd:n,nativeHz:12000000};
    v.iacEvidence={...scope,schema:'studio-v2-b25-iac/v1',source:'STOCK_B25_VM_IOS0',
     hso2:{initial:0,final:0,highTicks:120000,camRise:1,camFall:1,directRise:0,directFall:0},
     hso3:{initial:1,final:1,highTicks:360000,camRise:0,camFall:0,directRise:1,directFall:1}};
    v.logicalIoEvidence={...scope,schema:'studio-v2-b25-logical-io/v1',source:'STOCK_B25_VM_IO',
     hso0:{rise:1,fall:1},ignition6041:{writes:3},
     fuel6040:stage==='outputZero'?{accepted:0,lastRaw:null,lastNativeTick:null}:{accepted:2,lastRaw:0,lastNativeTick:n}};
   }
  }
  if(stopped)v.mapEvidence={schema:'studio-v2-map-evidence/v1',kind:'off',run,epoch:1,nativeHz:12000000,nextSlot:slot+1,nativeTick:(slot+1)*480000};
  res.setHeader('Content-Type','application/json');res.end(JSON.stringify(v));
 });
 await new Promise(ok=>server.listen(0,'127.0.0.1',ok));
 let browser;
 try{
  browser=await chromium.launch(process.env.CHROMIUM_PATH?{headless:true,executablePath:process.env.CHROMIUM_PATH}:{headless:true,channel:'msedge'});
  const p=await browser.newPage({viewport:{width:Number(process.env.TEST_WIDTH||1440),height:Number(process.env.TEST_HEIGHT||900)}}), errors=[];
  p.on('pageerror',e=>errors.push(e.message));
  p.setDefaultTimeout(18000);
  await p.goto('http://127.0.0.1:'+server.address().port);
  await p.locator('.matrix').waitFor();
  selected=await p.evaluate(()=>{
   const {maps,bin}=window.MO, bytes=atob(bin);
   const ix=maps.findIndex(m=>m.tag==='F0FC');
   const another=maps.findIndex(m=>m.tag==='F425');
   const row=i=>({id:i+1,tag:maps[i].tag,dataAddr:maps[i].dataAddr,bytes:[bytes.charCodeAt(maps[i].dataAddr),bytes.charCodeAt(maps[i].dataAddr+1)]});
   return {a:row(ix),b:row(another)};
  });
  const open=async m=>p.locator('.tree button').filter({has:p.getByText(m.tag,{exact:true})}).click();
  const grid=(cell,cls)=>p.locator('[data-i="'+cell+'"].'+cls);
  const assertTrace=async()=>{
   await grid(0,'trailCell').waitFor()
   assert.equal(await p.locator('.traceMatrix line').count(),0)
   assert.ok(await grid(0,'trailCell').evaluate(e=>parseFloat(getComputedStyle(e).getPropertyValue('--heat'))>0))
   if(active){
    assert.equal(await grid(1,'lit').evaluate(e=>getComputedStyle(e).backgroundColor),'rgb(221, 255, 56)')
    assert.equal(await p.locator('.hotAxis').count(),2)
   }
  };
  const ecuDisplayed=p.locator('[data-id=ecu-rpm-sidebar] code');
  const fuelDisplayed=p.locator('[data-id=ecu-fuel-sidebar] code'),angleDisplayed=p.locator('[data-id=ecu-angle-sidebar] code');
  const noIo=async()=>{assert.equal(await fuelDisplayed.innerText(),'—');assert.equal(await angleDisplayed.innerText(),'—');};
  await open(selected.b);
  await p.keyboard.press('/');
  const search=p.getByRole('searchbox',{name:'Найти карту или поле'});
  assert.equal(await search.evaluate(e=>document.activeElement===e),true);
  await search.fill('F0FC');
  await search.press('Enter');
  const gridFocus=p.locator('.grid');
  await p.waitForFunction(()=>document.activeElement?.getAttribute('aria-label')?.includes('F0FC'));
  await gridFocus.press('ArrowRight');
  assert.equal(await p.locator('[data-i="1"].chosen').count(),1);
  const display=p.getByLabel('Шкала карты');
  await display.focus();
  await p.keyboard.press('ArrowDown');
  assert.equal(await p.locator('[data-i="1"].chosen').count(),1);
  await search.focus();
  await search.press('Escape');
  assert.equal(await search.inputValue(),'');
  const layout=await p.evaluate(()=>{
   const desk=document.querySelector('.desk'),grid=document.querySelector('.grid'),plot=document.querySelector('.chart'),article=desk?.querySelector('article');
   const r=x=>x.getBoundingClientRect().toJSON();
   return {doc:document.documentElement.scrollWidth,width:innerWidth,grid:r(grid),plot:r(plot),article:r(article)};
  });
  assert.ok(layout.doc<=layout.width+1,'viewport expanded beyond window');
  assert.ok(layout.grid.width>0&&layout.plot.width>0&&layout.grid.height>80&&layout.plot.height>80,'missing card layout');
  assert.ok(layout.plot.right<=layout.article.right+1,'chart extends outside editor');
  await p.locator('button.run').click();
  await grid(1,'lit').waitFor();
  assert.equal(await ecuDisplayed.innerText(),'—');
  await noIo();
  await grid(0,'trailCell').waitFor();
  await assertTrace();
  const graph=async(live,trail,source)=>{
   await p.waitForFunction(([l,t,s])=>{
    const g=document.querySelector('.chart');
    return g?.getAttribute('data-stock-graph-live')===String(l)&&Number(g?.getAttribute('data-stock-graph-trail'))===t&&
      document.querySelector('.trackingBar')?.getAttribute('data-map-source')===s;
   },[live,trail,source]);
  };
  await graph(true,1,'stock-equal');
  const stock=Buffer.from(await p.evaluate(()=>window.MO.bin),'base64'), draft=Buffer.from(stock);
  draft[selected.a.dataAddr]=(draft[selected.a.dataAddr]+1)&255;
  const importBin=(name,buffer)=>p.locator('input[type=file]').setInputFiles({name,mimeType:'application/octet-stream',buffer});
  await importBin('edited-f0fc.bin',draft);
  await graph(false,0,'local-draft');
  await assertTrace();
  await p.locator('.trackLiveBadge').filter({hasText:/Сток 7951.*RAW/}).waitFor();
  await p.getByText('График черновика без следа стока',{exact:true}).waitFor();
  await p.getByRole('button',{name:'2D',exact:true}).click();
  await graph(false,0,'local-draft');
  await p.getByRole('button',{name:'Вместе',exact:true}).click();
  await importBin('original-b25.bin',stock);
  await graph(true,1,'stock-equal');
  await assertTrace();
  await p.screenshot({path:process.env.MAP_SCREENSHOT||'Tracking.png'})
  stage='foreign';
  await grid(1,'lit').waitFor({state:'detached'});
  await grid(1,'trailCell').waitFor();
  await noIo();
  stage='B';
  await open(selected.b);
  await grid(0,'lit').waitFor();
  await p.waitForFunction(()=>document.querySelector('[data-id=ecu-rpm-sidebar] code')?.textContent==='800 об/мин');
  await p.waitForFunction(()=>document.querySelector('[data-id=ecu-fuel-sidebar] code')?.textContent==='1756 RAW');
  assert.equal(await angleDisplayed.innerText(),'16.50°');
  await p.getByRole('button',{name:'Стенд M50B25 ↗',exact:true}).click();
  const engine=p.locator('.engineShell');
  await engine.waitFor();
  const hero=engine.getByRole('region',{name:'Источники оборотов'});
  assert.match(await hero.innerText(),/Модель M50B25[\s\S]*ЭБУ · VM RAM/);
  await p.waitForFunction(()=>document.querySelector('.cockVM b')?.textContent==='800 об/мин');
  const timeline=engine.getByRole('button',{name:'Телеметрия',exact:true});
  const consoleMode=engine.getByRole('button',{name:'Консоль',exact:true});
  await timeline.click();
  await engine.getByRole('region',{name:'Переходные процессы, последние 12 секунд'}).waitFor();
  assert.equal(await engine.locator('.engCut').isVisible(),false);
  await consoleMode.click();
  assert.equal(await engine.locator('.engCut').isVisible(),true);
  if(process.env.ENG_SCREENSHOT)await p.screenshot({path:process.env.ENG_SCREENSHOT});
  await p.waitForFunction(()=>document.querySelector('[data-id=iac-model-opening]')?.textContent==='25.0 %');
  const windings=engine.locator('[data-id=iac-vm-windings]');
  const outputs=engine.locator('[data-id=logical-vm-outputs]');
  await windings.locator('strong').filter({hasText:'HSO2: 25.0 % HIGH · 2 фронтов'}).waitFor();
  assert.match(await windings.innerText(),/HSO3: 75\.0 % HIGH · 2 фронтов/);
  await outputs.locator('strong').filter({hasText:'6040: принято 2 · 0 RAW'}).waitFor();
  assert.match(await outputs.innerText(),/HSO0: 2 фронтов CAM · 6041: 3 записей/);
  stage='outputForeign';
  await engine.locator('[data-id=iac-vm-windings][data-status=UNOBSERVED]').waitFor();
  await engine.locator('[data-id=logical-vm-outputs][data-status=UNOBSERVED]').waitFor();
  stage='outputZero';
  await outputs.locator('strong').filter({hasText:'6040: принято 0 · —'}).waitFor();
  await engine.getByRole('button',{name:'← Карты',exact:true}).click();
  await p.locator('button.stop').click();
  await p.waitForFunction(()=>document.body.textContent.includes('Питание выключено'));
  assert.equal(await p.locator('.cell.lit').count(),0);
  await open(selected.a);
  await assertTrace();
  assert.equal(await p.locator('.cell.lit').count(),0);
  assert.equal(await ecuDisplayed.innerText(),'—');
  await noIo();
  assert.ok(requests.includes('/api/start')&&requests.includes('/api/stop/'+run));
  assert.deepEqual(errors,[]);
  console.log('PASS editor HTML + localhost synthetic API: live cell, trail, foreign window, map switch, separately admitted CD RPM, stop and archived trail; no native VM');
 }finally{if(browser)await browser.close();await new Promise(ok=>server.close(ok));}
})().catch(e=>{console.error(e);process.exitCode=1;});
