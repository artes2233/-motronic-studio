'use strict'
const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),{pathToFileURL}=require('node:url'),path=require('node:path')
;(async()=>{
 const browser=await chromium.launch({executablePath:process.env.STUDIO_BROWSER||undefined,headless:true,args:['--no-sandbox']})
 try{
 const page=await browser.newPage(),errors=[]
 page.on('pageerror',e=>errors.push(String(e)))
 await page.goto(pathToFileURL(path.resolve(__dirname,'../Studio.html')).href)
 const btn=name=>page.getByRole('button',{name,exact:true}),val=async id=>Number(await page.getByTestId(id).innerText())
 await btn('Пуск и прогрев').click()
 await page.getByRole('region',{name:'Стенд пуска и прогрева'}).waitFor()
 assert.equal(await val('start-rpm'),0);assert.equal(await val('start-clt'),-20)
 await btn('Включить стартер').click();await page.waitForFunction(()=>Number(document.querySelector('[data-testid=start-fires]').textContent)>0);await btn('Отпустить стартер').click();await btn('Пауза').click()
 assert.ok(await val('start-rpm')>0);assert.equal(await page.getByLabel('Температура ОЖ до пуска').isDisabled(),true)
 await btn('+10 с').click();assert.ok(await val('start-clt')>-20);assert.ok(await val('start-fires')>0)
 await page.getByRole('img',{name:'История оборотов, температуры ОЖ и стартера'}).waitFor()
 await btn('Выключить зажигание').click();await btn('Пауза').click();await btn('+10 с').click();assert.equal(await val('start-rpm'),0)
 await btn('Сбросить опыт').click();await btn('Тёплый +82 / +20 °C').click();assert.equal(await val('start-clt'),82)
 await page.getByLabel('Искра модели').uncheck();await btn('Включить стартер').click();await btn('Пауза').click();await btn('+10 с').click()
 assert.equal(await val('start-rpm'),0);assert.equal(await val('start-fires'),0);assert.equal(await page.getByTestId('start-stage').innerText(),'Не завёлся')
 await btn('← Двигатель').click();await btn('Пуск и прогрев').waitFor();assert.deepEqual(errors,[])
 console.log('PASS engine → cold start → release → warmup → coast to zero → hot soak / no spark → failed → engine; browser '+browser.version())
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
