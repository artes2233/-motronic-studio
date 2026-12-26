'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{chromium}=require(process.env.PLAYWRIGHT||'playwright');
const read=name=>fs.readFileSync(path.join(__dirname,'../ui',name),'utf8');
(async()=>{
 const browser=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{executablePath:process.env.CHROMIUM_PATH||undefined});
 try{
  const page=await browser.newPage({viewport:{width:1280,height:860}}), errors=[];page.on('pageerror',e=>errors.push(e.message));
  // Use the actual app markup + the two new modules without an ECU server.
  // Other existing scripts require a running .NET app, not needed for this panel test.
  await page.setContent(read('index.html').replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi,'').replace(/<link\b[^>]*>/gi,''));
  await page.addScriptTag({content:read('ms41-telemetry.js')});await page.addScriptTag({content:read('ms41-panel.js')});
  await page.locator('#log').evaluate(el=>{document.querySelector('#dock').append(el);el.hidden=false});await page.locator('#ms41Open').click();assert(await page.locator('#ms41Box').isVisible());
  assert.match(await page.locator('#ms41Status').innerText(),/ЭБУ не подключён/);
  await page.locator('#ms41Profile').selectOption('MS41.1');
  const csv='time_s,rpm,ect_c,lambda1_v\n0,800,82,\n0.1,850,82,0.6\n0.2,900,83,0.7';
  await page.locator('#ms41File').setInputFiles({name:'sample.csv',mimeType:'text/csv',buffer:Buffer.from(csv)});
  await page.waitForFunction(()=>document.querySelector('#ms41Status').textContent.includes('OFFLINE_CSV'));
  assert.match(await page.locator('#ms41Status').innerText(),/MS41.1.*3 кадров.*10.00 Гц.*НЕТ/);
  assert.match(await page.locator('#ms41Rows').innerText(),/Обороты.*3\/3.*900.00/s);
  assert.match(await page.locator('#ms41Rows').innerText(),/Лямбда B2.*0\/3/s);
  await page.locator('#ms41Channel').selectOption('lambda1_v');assert(await page.locator('#ms41Plot line').count()>2);
  await page.locator('#ms41Profile').selectOption('MS41.0');assert.equal(await page.locator('#ms41Rows tr').count(),0);
  await page.locator('#ms41File').setInputFiles({name:'wrong.csv',mimeType:'text/csv',buffer:Buffer.from('time_s,rpm,profile\n0,800,MS41.1\n1,900,MS41.1')});
  await page.waitForFunction(()=>document.querySelector('#ms41Status').textContent.includes('Ошибка'));
  assert.equal(await page.locator('#ms41Rows tr').count(),0);
  await page.locator('#ms41Close').click();assert(!(await page.locator('#ms41Box').isVisible()));assert.deepEqual(errors,[]);
  console.log('PASS MS41 dialog: actual HTML controls, offline source/rate, chart, unavailable, profile switch, rejection, close');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
