// Regression for the actual Alpha 6 Studio HTML. No hardware, network, or VM worker.
const { chromium }=require('playwright-core');
const assert=require('node:assert/strict'),path=require('node:path'),{pathToFileURL}=require('node:url');
(async()=>{
 const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{channel:'msedge'})});
 try{
  for(const [width,height,theme] of [[1440,900,'dark'],[1152,768,'classic']]){
   const page=await browser.newPage({viewport:{width,height}}), errors=[], remote=[];
   const b=(n)=>page.getByRole('button',{name:n,exact:true});
   page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(/^https?:/.test(r.url()))remote.push(r.url())});
   await page.addInitScript(t=>localStorage.setItem('mo4.theme',t),theme);
   await page.goto(pathToFileURL(process.env.STUDIO_HTML||path.resolve(__dirname,'../Studio.html')).href);
   await b('← Карты').click();await page.locator('.maps-editor').waitFor();
   assert.equal(await page.locator('main').getAttribute('class').then(c=>c.split(' ').includes(theme==='dark'?'night':'classic')),true);
   await b('Таблица').click();assert.equal(await b('Таблица').getAttribute('aria-pressed'),'true');
   const focus=page.locator('.maps-editor [data-i="15"]');await focus.click();assert.equal(await focus.getAttribute('aria-selected'),'true');
   assert.equal(await page.locator('.maps-cell-index').textContent(),'R2 · C4');
   await page.getByRole('combobox',{name:'Шкала карты'}).selectOption('raw');
   assert.equal(await page.locator('.maps-units-chip').textContent(),'RAW');
   const place=async selector=>page.locator(selector).evaluate(e=>{const r=e.getBoundingClientRect();return {x:r.left,end:r.right,y:r.top,bottom:r.bottom,h:r.height};});
   const art=await place('.maps-editor'), work=await place('.maps-editor .grid');
   assert.ok(work.h>90&&work.x>=art.x&&work.end<=art.end+1);
   for(const sel of ['.maps-heading .seg','.maps-edits > button:last-child','.maps-units-chip']){
    const x=await place(sel);assert.ok(x.x>=art.x-1&&x.end<=art.end+1,sel+' fits panel');
   }
   await b('2D').click();assert.equal(await b('2D').getAttribute('aria-pressed'),'true');assert.equal(await page.locator('.maps-editor .grid').count(),0);await page.locator('.maps-editor .chart canvas').waitFor();
   await b('Вместе').click();await page.locator('.maps-editor .grid').waitFor();await page.locator('.maps-editor .chart canvas').waitFor();
   const field=page.getByRole('searchbox',{name:'Найти карту по имени или адресу'});
   await field.fill('EF6A');await page.locator('.maps-catalog .tree button').filter({hasText:'EF6A'}).click();
   assert.equal(await page.locator('.maps-id').textContent(),'EF6A');assert.equal(await page.locator('.maps-catalog .tree [aria-current="true"]').count(),1);
   await field.fill('ДМРВ');await page.locator('.mafTreeButton').click();await page.getByRole('region',{name:'Таблица ДМРВ B25'}).waitFor();
   assert.equal(await page.locator('.mafTreeButton').getAttribute('aria-pressed'),'true');
   await b('← Карты').click();await field.fill('');await page.locator('.tabs').getByRole('button',{name:'F0FC',exact:true}).click();
   await b('ECU Explorer').click();
   for(const [label,component] of [['Калибровки A/B','.calibrationWindow'],['Паспорт ЭБУ','.ecuExplorerDialog'],['Карта → мотор','.fuelWindow'],['Лаборатория карты','.mapImpactDialog']]){
    await b(label).click();await page.locator(component).waitFor();await page.locator(component).getByRole('button',{name:'Закрыть ×'}).click();
   }
   if(process.env.MAPS_SCREENSHOT_DIR){await page.screenshot({path:path.join(process.env.MAPS_SCREENSHOT_DIR,'maps-'+width+'.png')});}
   assert.deepEqual(errors,[]);assert.deepEqual(remote,[]);await page.close();
   console.log('PASS '+width+'x'+height+' '+theme+'; editor entry, geometry, selection, scale, 2D/table/combined, EF6A, EBFC, four original tool entry points');
  }
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
