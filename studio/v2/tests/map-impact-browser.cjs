'use strict';
const a=require('node:assert/strict'),{chromium}=require('playwright-core'),path=require('node:path'),fs=require('node:fs'),{pathToFileURL}=require('node:url'),{phase}=require('./map-impact.cjs');
(async()=>{
 const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{channel:'msedge'})});
 const p=await browser.newPage({acceptDownloads:true,viewport:{width:1440,height:1000}}),errors=[],external=[];
 p.setDefaultTimeout(65000);
 p.on('pageerror',e=>errors.push(e.message));
 p.on('request',r=>{if(/^https?:/.test(r.url()))external.push(r.url());});
 const b=name=>p.getByRole('button',{name,exact:true});
 const fixture=d=>({name:'synthetic-test.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(d))});
 const verdict=v=>p.locator('[data-impact-verdict="'+v+'"]').waitFor();
 const readDownload=async(where,name)=>{
  const [dl]=await Promise.all([p.waitForEvent('download',{timeout:65000}),where.getByRole('button',{name,exact:true}).click()]);
  return {name:dl.suggestedFilename(),bytes:fs.readFileSync(await dl.path())};
 };
 try{
  const studio=process.env.STUDIO_HTML||path.resolve(__dirname,'../Studio.html');
  await p.goto(pathToFileURL(studio).href,{waitUntil:'domcontentloaded',timeout:90000});
  await b('← Карты').click();
  await b('ECU Explorer').click();await b('Лаборатория карты').click();
  const lab=p.getByRole('region',{name:'Лаборатория карты',exact:true});
  a.match(await lab.locator('[data-ref-stage=B]').innerText(),/6040.*77\/77/);
  a.match(await lab.locator('[data-ref-stage=A2]').innerText(),/0\/77.*точный возврат/);
  a.match(await lab.innerText(),/9,263 мс.*не время открытия/s);
  a.match(await lab.innerText(),/IAT и температура ОЖ не опубликованы/);
  const ref=await readDownload(lab,'↓ Отчёт F0FC-3000');
  a.equal(ref.name,'F0FC_3000_reference.json');a.equal(JSON.parse(ref.bytes).comparisons[1].changedWord,77);
  await b('Сравнить 3 фазы').click();
  for(const stage of ['A1','B','A2']){
   await p.getByLabel('Файл фазы '+stage,{exact:true}).setInputFiles(fixture(phase(stage)));
   await lab.locator('[data-impact-file='+stage+']').getByText(/4 окон.*F0FC/).waitFor();
  }
  await verdict('EFFECT_AND_RESTORED');
  a.match(await lab.getByRole('table',{name:'Нормализованные входы и чтения'}).innerText(),/3\s*000/);
  const analyse=await readDownload(lab,'↓ Отчёт сопоставления');
  const data=JSON.parse(analyse.bytes);
  a.equal(data.summary.restored,4);a.equal(data.summary.maxDelayMs,7.5);
  a.ok(!analyse.bytes.toString().includes('test-only-study-never-export')&&!analyse.bytes.toString().includes('startTick'));
  await p.getByRole('spinbutton',{name:'От чтения до фиксации, не более, мс'}).fill('5');
  await verdict('READ_UNRESOLVED');await lab.locator('[data-impact-reason=delay]').waitFor();
  await b('Сбросить пороги').click();await verdict('EFFECT_AND_RESTORED');
  const mismatch=phase('B');mismatch.windows.forEach(r=>{r.inputs.rpm={value:3100,unit:'rpm'};});
  await p.getByLabel('Файл фазы B',{exact:true}).setInputFiles(fixture(mismatch));
  await verdict('READ_UNRESOLVED');await lab.locator('[data-impact-reason=inputsDiffer]').waitFor();
  await p.getByLabel('Файл фазы B',{exact:true}).setInputFiles(fixture(phase('B')));await verdict('EFFECT_AND_RESTORED');
  const notRestored=phase('A2');notRestored.windows[0].output.word++;
  await p.getByLabel('Файл фазы A2',{exact:true}).setInputFiles(fixture(notRestored));
  await verdict('RETURN_NOT_PROVEN');await lab.locator('[data-impact-reason=notRestored]').waitFor();
  const badSource=phase('B');badSource.source='MODEL';
  await p.getByLabel('Файл фазы B',{exact:true}).setInputFiles(fixture(badSource));
  await verdict('NEED_PHASES');await lab.locator('[data-impact-file=B].milError').waitFor();
  const markedFixture=phase('B');markedFixture.fixture=true;
  await p.getByLabel('Файл фазы B',{exact:true}).setInputFiles(fixture(markedFixture));
  await lab.locator('[data-impact-file=B]').getByText(/синтетический набор/).waitFor();
  await b('Готовый экспорт Studio').click();
  const studioInput=p.getByLabel('Готовый экспорт F0FC',{exact:true});
  await studioInput.setInputFiles(fixture({schema:'fuel-pair/v1',source:'MODEL',run:'5'.repeat(32)}));
  await lab.locator('[data-impact-native].milError').waitFor();a.equal(await lab.locator('[data-impact-verdict=ARCHIVE_LIMITED]').count(),0);
  // A synthetic native-shaped fixture exercises the restricted importer, not the published proof.
  const binary=fs.readFileSync(process.env.STOCK_BIN||path.resolve(__dirname,'../runtime-win/7951.bin'));
  const raw=binary[0xf171-32768];
  const synthetic={schema:'fuel-pair/v1',source:'VM_PAIR',profile:'B25_12MHZ_F0FC_PAIR',run:'7'.repeat(32),total:350,slots:350,complete:true,delta:8,hz:12000000,
   rows:Array.from({length:350},(_,slot)=>{
    const start=slot*480000,active=slot>=150&&slot<250,read=slot>=25;
    const rec=trial=>({end:start+480000,address:read?0xf171:-1,raw:read?raw+(trial&&active?8:0):-1,pc:read?0x3722:0,
     first:read?start+110:0,last:read?start+115:0,count:1,word:trial&&active?1080:1000,ack:start+252,latch:start+220});
    return {slot,pedal:Math.max(0,Math.min((slot-50)*2,40)),rpm:2000,afr:14.7,torque:20,brake:1,lambdaV:.45,injector:2,cut:false,
     control:rec(false),trial:rec(true),next:read?active?1.08:1:null,scale:slot<26?null:slot>150&&slot<=250?1.08:1,deltaAfr:0,deltaTorque:0,deltaRpm:0};
   })};
  await studioInput.setInputFiles(fixture(synthetic));await verdict('ARCHIVE_LIMITED');
  const limited=await readDownload(lab,'↓ Отчёт о чтениях'),ld=JSON.parse(limited.bytes);
  a.equal(ld.verdict,'ARCHIVE_LIMITED');a.equal(ld.rows[1].changed,100);a.ok(!limited.bytes.toString().includes(synthetic.run));
  await b('Закрыть ×').click();a.match(await p.locator('footer').innerText(),/0 изм/);
  a.deepEqual(external,[]);a.deepEqual(errors,[]);
  console.log('PASS Chromium '+browser.version()+': ordinary Studio entry, public F0FC export, normalized A/B/A and negatives, MODEL archive rejection, VM_PAIR limited, no requests/edits');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
