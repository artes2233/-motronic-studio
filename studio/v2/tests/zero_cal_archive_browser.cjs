'use strict';
const assert=require('node:assert/strict'),path=require('node:path'),{pathToFileURL}=require('node:url');
const {chromium}=require('playwright-core');
(async()=>{
 const packaged=require('@sparticuz/chromium'), bundled=packaged.default??packaged;
 const exe=process.env.CHROMIUM_PATH||await bundled.executablePath();
 const browser=await chromium.launch({headless:true,executablePath:exe,args:['--no-sandbox','--disable-dev-shm-usage']});
 try {
  for(const corrupt of [false,true]){
   const page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[],outside=[];
   page.on('pageerror',err=>errors.push(err.message));
   page.on('request',req=>{if(/^https?:/.test(req.url()))outside.push(req.url());});
   if(corrupt)await page.addInitScript(()=>{
    let mo;
    Object.defineProperty(window,'MO',{configurable:true,get(){return mo},set(v){
     mo={...v,zeroCalArchive:{...v.zeroCalArchive,source:'LIVE',runtime:'READY'}};
    }});
   });
   await page.goto(pathToFileURL(path.join(__dirname,'../Studio.html')).href);
   await page.getByRole('button',{name:'← Карты',exact:true}).click();
   await page.getByRole('button',{name:'Логи · архив',exact:true}).click();
   const area=page.getByRole('region',{name:'Логи · архив'});
   await area.waitFor();
   await area.getByText('Zero Cal · архивное подтверждение',{exact:true}).click();
   const card=area.locator('details[data-source="ARCHIVE"][data-runtime="UNAVAILABLE"]');
   await card.getByText(/Свежий сеанс Zero Cal недоступен/).waitFor();
   if(corrupt){
    await card.getByText(/Сводка архива не прошла точную проверку/).waitFor();
    assert.equal(await card.getByRole('listitem').count(),0);
   }else{
    assert.equal(await card.getByRole('listitem').count(),2);
    await card.getByText(/Длинный опыт: 96 полных ответов .*62,576 модельных с; закрытие подтверждено в архиве/).waitFor();
   }
   assert.equal(await card.getByRole('button',{name:/пуск|подключить|запустить/i}).count(),0);
   assert.deepEqual(errors,[]);assert.deepEqual(outside,[]);
   await page.close();
  }
  console.log('PASS Studio Chromium: exact historical summary, corrupted LIVE markers rejected, no start and no network.');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
