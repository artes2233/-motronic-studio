'use strict';
const a=require('node:assert/strict'),{chromium}=require('playwright-core'),path=require('node:path'),fs=require('node:fs'),{pathToFileURL}=require('node:url');
(async()=>{
 const browser=await chromium.launch({headless:true,args:['--no-sandbox'],...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{channel:'msedge'})});
 const p=await browser.newPage({acceptDownloads:true,viewport:{width:1440,height:1000}}),errors=[],external=[];
 p.on('pageerror',x=>errors.push(String(x)));p.on('request',r=>{if(/^https?:/i.test(r.url()))external.push(r.url())});
 p.setDefaultTimeout(65000);
 const b=name=>p.getByRole('button',{name,exact:true}),q=p.getByRole('searchbox',{name:'Поиск по паспорту'}),entries=p.locator('[data-entry-id]');
 const filter=p.getByLabel('Фильтр доказательств'),card=p.getByRole('region',{name:'Пробел и следующий тест'});
 const dl=async label=>{
  const [file]=await Promise.all([p.waitForEvent('download'),b(label).click()]);return {name:file.suggestedFilename(),data:JSON.parse(fs.readFileSync(await file.path(),'utf8'))}
 };
 try{
  const src=process.env.STUDIO_HTML||path.resolve(__dirname,'../Studio.html');
  await p.goto(pathToFileURL(src).href,{waitUntil:'domcontentloaded',timeout:90000});
  if(await b('← Карты').isVisible())await b('← Карты').click();
  await b('ECU Explorer').click();await b('Паспорт ЭБУ').click();
  a.match(await p.getByLabel('Сводка паспорта').innerText(),/89 \/ 99.*архив Linux 8 МГц.*28 только стенд.*10 не наблюдались.*3 локальных/s);
  a.equal(await entries.count(),151);
  await filter.selectOption('missing');a.equal(await entries.count(),10);
  await q.fill('EF58');a.equal(await entries.count(),1);
  a.equal(await card.getAttribute('data-coverage-status'),'unknown');
  a.match(await card.innerText(),/Не наблюдалось в 87.*Следующий тест · UNKNOWN/s);
  a.equal(await b('↓ План чтения JSON').count(),0);
  await filter.selectOption('unknown');await q.fill('');
  a.equal(await entries.count(),89); // 28 lab-only + 10 not observed + 51 fields.
  await q.fill('EF24');a.match(await card.innerText(),/лабораторной ленте.*обычный сценарий неизвестен/s);
  await q.fill('EA16');a.match(await card.innerText(),/эффективный адрес.*Отдельного события чтения байта нет/s);
  await q.fill('');await filter.selectOption('causal');
  a.equal(await entries.count(),3);
  await q.fill('CPU F482');
  a.match(await card.innerText(),/Локальная модель F425.*фактической искры не подтверждены.*648 строк.*1876 строк/s);
  await q.fill('F0FC');
  a.equal(await card.getAttribute('data-coverage-status'),'read-only-plan');
  a.match(await card.innerText(),/Педаль 45% · нагрузка 11% · воздух 20 °C.*A01\.S07.*F11C–F1DB/s);
  a.match(await card.innerText(),/План не запускает стенд и не применяет входы/);
  const plan=await dl('↓ План чтения JSON');a.equal(plan.name,'B25_F0FC_plan.json');
  a.deepEqual(plan.data.ordinaryControls,{pedalPercent:45,modelLoadPercent:11,modelIatC:20});
  const report=await dl('↓ Полнота B25 JSON');a.equal(report.name,'B25_exact_calibration_coverage.json');
  a.equal(report.data.maps.length,99);a.equal(report.data.fields.length,51);a.equal(report.data.counts.fieldDirectReadReceipts,0);
  await b('Показать карты режима').click();a.equal(await q.inputValue(),'A01.S07');
  a.match(await p.locator('[data-passport-entry]').getAttribute('data-passport-entry'),/^map:/);
  await q.fill('F0FC');await b('Открыть карту в редакторе').click();
  a.equal(await p.locator('.tabs .sel button').first().innerText(),'F0FC');
  a.equal(await p.locator('.trackLiveBadge').count(),0);
  a.match(await p.locator('footer').innerText(),/0 изм/);
  a.deepEqual(external,[]);a.deepEqual(errors,[]);
  console.log('PASS Chromium '+browser.version()+': deployed Studio entry, 150 scoped archive records, no-plan and field gates, private-free report, F0FC checklist and navigation without VM, edits or network.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
