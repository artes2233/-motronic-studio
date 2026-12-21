'use strict';
// Run from this directory with playwright-core resolvable and a local chromium available.
const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),http=require('node:http'),
 path=require('node:path'),fs=require('node:fs'),{pathToFileURL}=require('node:url'),{vm,pair}=require('./logger.test.cjs');
const home=__dirname, studio=process.env.STUDIO_HTML||path.resolve(home,'../../Studio.html');
(async()=>{
 const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{channel:'msedge'})});
 const p=await browser.newPage({acceptDownloads:true}),errors=[];
 p.setDefaultTimeout(20000);
 p.on('pageerror',e=>errors.push(e.message));
 const b=name=>p.getByRole('button',{name,exact:true});
 let poll=0;
 const key='4'.repeat(32), vmRun='f'.repeat(32);
 const server=http.createServer((req,res)=>{
   if(req.url==='/Studio.html'){res.setHeader('Content-Type','text/html; charset=utf-8');return res.end(fs.readFileSync(studio,'utf8').replace('__MOTRONIC_LOCAL__',key));}
   if(req.method==='POST'&&req.url==='/api/state'&&req.headers['x-studio']===key){
    const slot=[20,21,29][Math.min(poll++,2)],tick=(slot+1)*320000;
    const frame={slot,tick,nativeTick:(slot+1)*480000,rpm:840,ect:82,air:20,pedal:0,load:11,ram:[20,22,24,26,28,30,32,34],model:{tpsV:.5,mafV:2,battery:13.8,o2:.45,afr:14.7,spark:10,injector:2,torque:28,idle:25,dwell:2,brakeNm:0,holdRpm:0,fuelCut:false,fan:false,starter:false,running:true}};
    res.setHeader('Content-Type','application/json');return res.end(JSON.stringify({source:'B25_VM',run:vmRun,state:'SYNTHETIC',done:false,frame,hits:[],history:[],totals:Array(100).fill(0)}));
   }
   const files={'/':'index.html','/logger.js':'logger.js','/ui.js':'ui.js'};
   if(!Object.hasOwn(files,req.url)||req.method!=='GET'){res.writeHead(404);return res.end();}
   res.setHeader('Content-Type',(req.url==='/'?'text/html':'application/javascript')+'; charset=utf-8');
   res.end(fs.readFileSync(path.join(home,files[req.url])));
 });
 try{
  await p.goto(pathToFileURL(studio).href,{waitUntil:'domcontentloaded'});
  if(await b('← Карты').isVisible())await b('← Карты').click();
  await b('Карта → мотор').click();
  const exports=[];
  for(const ext of ['CSV','JSON']){
   await b('Проверить модель').click();
   const [dl]=await Promise.all([p.waitForEvent('download'),p.locator('.fuelLab').getByRole('button',{name:'↓ '+ext,exact:true}).click()]);
   exports.push({name:dl.suggestedFilename(),mimeType:ext==='CSV'?'text/csv':'application/json',buffer:fs.readFileSync(await dl.path())});
  }
  assert.notEqual(exports[0].name.slice(-36,-4),JSON.parse(exports[1].buffer).run); // independent user runs

  const js={name:'F0FC_fixture.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(pair()))};
  await p.keyboard.press('Escape');
  await b('Логи · архив').click();
  const panel=p.getByRole('region',{name:'Логи · архив'});
  await panel.getByLabel('Файл заезда A',{exact:true}).setInputFiles(exports[0]);
  await panel.getByLabel('Файл заезда B',{exact:true}).setInputFiles(exports[1]);
  await panel.locator('[data-log-meta=A]').getByText(/MODEL.*350 окон/).waitFor();
  await panel.locator('[data-log-meta=B]').getByText(/MODEL.*350 окон/).waitFor();
  assert.equal(await panel.locator('polyline[data-capture]').count(),2);
  await panel.getByLabel('Курсор двух заездов').press('End');
  assert.match(await panel.locator('[data-log-value=A]').innerText(),/окно 349/);
  await panel.getByLabel('Файл заезда A',{exact:true}).setInputFiles({name:'bad.csv',mimeType:'text/csv',buffer:Buffer.from('bad,columns\n1,2')});
  await panel.locator('[data-log-meta=A].archiveError').waitFor();
  assert.match(await panel.locator('[data-log-value=A]').innerText(),/файл не выбран/);

  await new Promise(ok=>server.listen(0,'127.0.0.1',ok));
  await p.goto('http://127.0.0.1:'+server.address().port+'/Studio.html',{waitUntil:'domcontentloaded'});
  if(await b('← Карты').isVisible())await b('← Карты').click();
  await p.locator('.timeline').getByText('Поток VM',{exact:true}).waitFor();
  // Mocked read-only frame stream. Capture actual monitor export; never contact a VM or car.
  let last;for(let i=0;i<8;i++){
   const [dl]=await Promise.all([p.waitForEvent('download'),p.locator('.timeline').getByRole('button',{name:'↓ CSV',exact:true}).click()]);
   const bytes=fs.readFileSync(await dl.path());
   if(bytes.toString().includes(',29,')){last={name:dl.suggestedFilename(),mimeType:'text/csv',buffer:bytes};break;}
  }
  assert.ok(last,'third mock frame not exported');
  for(const start of [pathToFileURL(path.join(home,'index.html')).href,'http://127.0.0.1:'+server.address().port+'/']){
   await p.goto(start);
   const file=id=>p.locator('#file'+id);
   for(const [i,id] of ['A','B'].entries()){
    await file(id).setInputFiles(exports[i]);
    await p.locator('#meta'+id).getByText(/MODEL.*350 окон/).waitFor();
   }
   assert.equal(await p.locator('#comparison-note').innerText(),'');
   assert.equal(await p.locator('#chart polyline').count(),2);
   await p.locator('#chart polyline').first().evaluate(el=>el.dataset.cacheMarker='yes');
   await p.locator('#cursor').evaluate(el=>{el.value='12.000';el.dispatchEvent(new Event('input',{bubbles:true}));});
   assert.match(await p.locator('#valueA').innerText(),/окно 300/);
   assert.match(await p.locator('#valueB').innerText(),/окно 300/);
   assert.equal(await p.locator('[data-cache-marker="yes"]').count(),1);
   await b('Пуск').click();await b('Пауза').click();
   assert.match(await p.locator('#histograms').innerText(),/Недоступно/);
   await file('A').setInputFiles(last);await p.locator('#metaA').getByText(/8 МГц UI.*3 окон/).waitFor();
   await file('B').setInputFiles(js);await p.locator('#metaB').getByText(/VM_PAIR.*350 окон/).waitFor();
   assert.equal(await p.locator('.visits').count(),2);
   assert.equal(await p.locator('.visits[data-side=control] span').count(),192);
   assert.equal(await p.locator('.visits[data-side=control] [data-address=F11C]').innerText(),'163');
   await p.locator('#cursor').evaluate(el=>{el.value='0.090';el.dispatchEvent(new Event('input',{bubbles:true}));});
   assert.match(await p.locator('#valueA').innerText(),/нет данных/);
   assert.match(await p.locator('#valueB').innerText(),/окно 2/);
   await file('A').setInputFiles({name:'bad.csv',mimeType:'text/csv',buffer:Buffer.from('wrong,units\n1,2')});
   await p.locator('#metaA.error').waitFor();assert.match(await p.locator('#valueA').innerText(),/файл не выбран/);
  }
  assert.deepEqual(errors,[]);
  console.log('PASS Chromium '+browser.version()+': Studio MODEL CSV/JSON and monitor CSV (mocked frames) exports, integrated archive + file:// & HTTP offline imports, cursor/gaps/cached plot, receipt heatmap, invalid replacement');
 }finally{await browser.close();if(server.listening)server.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
