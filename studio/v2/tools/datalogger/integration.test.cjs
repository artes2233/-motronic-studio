'use strict';
// Reproducible UI test: real Studio source-built HTML and exporters; virtual responses mocked.
const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),http=require('node:http'),
 path=require('node:path'),fs=require('node:fs'),{pathToFileURL}=require('node:url'),{pair}=require('./logger.test.cjs');
const studio=process.env.STUDIO_HTML||path.resolve(__dirname,'../../Studio.html');
const stock=fs.readFileSync(process.env.STOCK_BIN||path.resolve(__dirname,'../../runtime-win/7951.bin'));
const vmRun='f'.repeat(32),pairRun='a'.repeat(32),key='4'.repeat(32);
const report=pair(pairRun);
report.rows.forEach((r,i)=>{
 r.pedal=Math.max(0,Math.min((i-50)*2,40));
 r.scale=i?report.rows[i-1].next:null;
 r.next=i<25?null:i>=150&&i<250?1.07:1;
 Object.assign(r,{lambdaV:.45,cut:false,deltaRpm:0});
 for(const side of ['control','trial']){
  const w=r[side],trial=side==='trial'&&i>=150&&i<250;
  w.raw=w.address<0?-1:Math.min(255,stock[w.address-32768]+(trial?8:0));
  w.word=trial?1070:1000;
 }
 if(i===60){
  Object.assign(r.trial,{count:0,word:null,ack:0,latch:0});r.next=null;
 }
});
(async()=>{
 const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{channel:'msedge'})});
 const p=await browser.newPage({acceptDownloads:true,viewport:{width:1440,height:1000}}),errors=[],ops=[];
 p.setDefaultTimeout(65000);p.on('pageerror',e=>errors.push(e.message));
 const button=name=>p.getByRole('button',{name,exact:true});
 const seek=async (sec)=>{const c=p.getByRole('slider',{name:'Курсор двух заездов'});await c.fill(String(sec));await p.locator('[data-log-time]').getByText(sec.toFixed(3)+' с',{exact:true}).waitFor();};
 const meta=(id,re)=>p.locator('[data-log-meta='+id+']').getByText(re);
 const file=(id)=>p.getByLabel('Файл заезда '+id,{exact:true});
 const action=(id,side)=>p.getByRole('region',{name:'Карта заезда '+id}).getByRole('button',{name:'К ячейке F0FC · '+side,exact:true});
 const download=async (context,ext)=>{
  const [dl]=await Promise.all([p.waitForEvent('download'),p.locator(context).getByRole('button',{name:'↓ '+ext,exact:true}).click()]);
  return {name:dl.suggestedFilename(),mimeType:ext==='CSV'?'text/csv':'application/json',buffer:fs.readFileSync(await dl.path())};
 };
 let mode='live',poll=0;
 const server=http.createServer((req,res)=>{
  if(req.url==='/Studio.html'&&req.method==='GET'){res.setHeader('Content-Type','text/html; charset=utf-8');res.end(fs.readFileSync(studio,'utf8').replace('__MOTRONIC_LOCAL__',key));return;}
  if(req.method!=='POST'||req.headers['x-studio']!==key){res.writeHead(404);res.end();return;}
  ops.push(req.url);res.setHeader('Content-Type','application/json');
  if(req.url==='/api/report/'+pairRun&&mode==='pair'){res.end(JSON.stringify(report));return;}
  if(req.url!=='/api/state'){res.writeHead(403);res.end(JSON.stringify({error:'Mock denies mutation'}));return;}
  if(mode==='pair'){
   res.end(JSON.stringify({source:'B25_VM',run:pairRun,state:'SYNTHETIC',done:true,pair:{complete:true,slots:350,run:pairRun},frame:null,hits:[],history:[],totals:Array(100).fill(0)}));return;
  }
  const slot=mode==='steady'?100+poll++:[20,21,22,29][Math.min(poll++,3)], tick=(slot+1)*320000;
  const frame={slot,tick,nativeTick:(slot+1)*480000,rpm:1100,ect:82,air:20,pedal:0,load:11,ram:[20,22,24,26,28,30,32,34],model:{tpsV:.5,mafV:2,battery:13.8,o2:.45,afr:14.7,spark:10,injector:2,torque:28,idle:25,dwell:2,brakeNm:0,holdRpm:0,fuelCut:false,fan:false,starter:false,running:true}};
  res.end(JSON.stringify({source:'B25_VM',run:vmRun,state:'SYNTHETIC',done:false,frame,hits:[],history:[],totals:Array(100).fill(0)}));
 });
 try{
  await new Promise(ok=>server.listen(0,'127.0.0.1',ok));
  const host='http://127.0.0.1:'+server.address().port+'/Studio.html';
  await p.goto(host,{waitUntil:'domcontentloaded',timeout:90000});
  await p.waitForFunction(()=>document.querySelector('.state')?.textContent==='SYNTHETIC');
  let vm;
  for(let i=0;i<8;i++){
   const exported=await download('.timeline','CSV');
   if(exported.buffer.toString().includes(',29,')){vm=exported;break;}
  }
  assert.ok(vm,'four mock monitor frames must be exported through Studio');
  mode='pair';
  await button('Карта → мотор').click();
  await p.locator('.fuelTitle').getByRole('button',{name:'↓ JSON',exact:true}).waitFor();
  const json=await download('.fuelTitle','JSON'),csv=await download('.fuelTitle','CSV');
  assert.equal(JSON.parse(json.buffer).run,pairRun);assert.match(csv.buffer.toString(),/VM_PAIR/);
  await button('Закрыть ×').click();
  mode='steady';poll=0;
  await p.waitForFunction(()=>document.querySelector('.right .meter b')?.textContent==='1100');
  for(const target of [host,pathToFileURL(studio).href]){
   if(target!==host)await p.goto(target,{waitUntil:'domcontentloaded',timeout:90000});
   if(await button('← Карты').isVisible())await button('← Карты').click();
   const checkpoint=ops.length;
   await button('Логи · архив').click();
   assert.equal(await p.locator('.desk').isVisible(),false);
   await file('A').setInputFiles(vm);await meta('A',/8 МГц UI.*4 окон/).waitFor();
   await file('B').setInputFiles(json);await meta('B',/VM_PAIR.*350 окон/).waitFor();
   assert.equal(await p.locator('polyline[data-capture]').count(),2);
   assert.equal(await p.locator('[data-finding=RPM_MISMATCH]').count(),1);
   assert.equal(await p.locator('[data-finding=GAP]').count(),1);
   assert.equal(await p.locator('[data-finding=TELEMETRY_UNAVAILABLE]').count(),1);
   assert.match(await p.getByRole('region',{name:'Карта заезда A'}).innerText(),/нет адресов чтений/);
   await p.locator('polyline[data-capture=B]').evaluate(el=>el.dataset.cacheProbe='yes');
   await seek(.08);
   assert.match(await p.locator('[data-log-value=A]').innerText(),/окно 22/);
   assert.match(await p.locator('[data-log-value=B]').innerText(),/окно 2/);
   assert.equal(await p.locator('[data-cache-probe=yes]').count(),1);
   assert.equal(await action('B','Опыт').isEnabled(),false);
   await seek(.16);assert.match(await p.locator('[data-log-value=A]').innerText(),/нет данных/);
   await seek(6); // window 150 (F1DB): trial archive value differs from currently editable stock.
   await action('B','Опыт').click();
   const pin=p.locator('[data-archive-pin=F1DB]');
   await pin.waitFor();assert.equal(await pin.textContent(),String(stock[0xf1db-32768]));
   const banner=p.locator('.archiveLocator');
   assert.match(await banner.innerText(),new RegExp('Заезд B.*опыт.*окно 150','s'));
   assert.match(await banner.innerText(),new RegExp('F1DB · '+(stock[0xf1db-32768]+8)+' RAW'));
   assert.match(await banner.innerText(),/Данные файла, не LIVE/);
   assert.equal(await p.locator('.traceHead,[data-testid=map-operating-head]').count(),0);
   assert.equal(await p.locator('.right .meter b').innerText(),target===host?'1100':'—');
   assert.match(await p.locator('footer').innerText(),/0 изм/);
   await button('К журналу').click();
   assert.equal(await p.locator('[data-log-time]').innerText(),'6.000 с');
   await button('Пуск повтора').click();await button('Пауза').waitFor();
   await button('Редактор').click();
   assert.equal(await p.locator('[data-archive-pin]').count(),0);
   await button('Логи · архив').click();await button('Пуск повтора').waitFor();
   await file('B').setInputFiles(csv);await meta('B',/F0FC CSV.*VM_PAIR.*350 окон/).waitFor();
   await seek(6);assert.match(await p.getByRole('region',{name:'Карта заезда B'}).innerText(),/нет адресов/);
   assert.equal(await action('B','Опыт').count(),0);
   await file('A').setInputFiles({name:'bad.csv',mimeType:'text/csv',buffer:Buffer.from('unsupported,schema\n1,2')});
   await p.locator('[data-log-meta=A].archiveError').waitFor();
   await button('Редактор').click();assert.equal(await p.locator('[data-archive-pin]').count(),0);
   assert.ok(ops.slice(checkpoint).every(op=>op==='/api/state'),'Archive sent a non-monitor request');
  }
  assert.deepEqual(errors,[]);
  console.log('PASS Chromium '+browser.version()+': Studio tab, native-shape mocked report → real exports → A/B cursor, F0FC pin, CSV refusal, archive report, no live substitution; localhost and file://');
 }finally{await browser.close();if(server.listening)server.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
