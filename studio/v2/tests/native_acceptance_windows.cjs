'use strict';
// Run against the actual Windows StudioHost's own localhost address, not a fixture or replay server.
const assert=require('node:assert/strict');
const {Receipt}=require('./native_acceptance_receipt.cjs');
async function main(){
 assert.equal(process.platform,'win32','NOT_RUN: Windows host required');
 const arg=process.argv[2]||'';
 assert.match(arg,/^http:\/\/127\.0\.0\.1:[1-9][0-9]{0,4}\/$/,'Use the exact localhost URL shown in the fresh Studio V2 window');
 const url=new URL(arg);
 const {chromium}=require('playwright-core');
 const browser=await chromium.launch({channel:'msedge',headless:true});
 let page, first;
 try{
  const context=await browser.newContext({viewport:{width:1440,height:900},acceptDownloads:false});
  await context.route('**/*',route=>new URL(route.request().url()).origin===url.origin?route.continue():route.abort());
  page=await context.newPage();page.setDefaultTimeout(15000);
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  let current=null, failure=null, results=Promise.resolve(), idle=false;
  page.on('response',res=>{
   const u=new URL(res.url());
   if(u.origin!==url.origin||!u.pathname.startsWith('/api/')||res.request().method()!=='POST')return;
   const receipt=current;
   results=results.then(async()=>{
    if(!res.ok())throw new Error('Studio API HTTP '+res.status()+' for '+u.pathname.split('/')[2]);
    const v=await res.json();
    if(!receipt){assert.equal(v.run,null,'fresh Studio process required');idle=true;return;}
    if(!receipt.run&&u.pathname!=='/api/start'&&(!v.run||(first&&v.run===first.run&&v.done)))return;
    receipt.update(v);
   }).catch(e=>{failure??=e;});
  });
  const wait=async(test,label,timeout=15000)=>{
   const start=Date.now();
   do{await results;if(failure)throw failure;if(await test())return;await new Promise(ok=>setTimeout(ok,100));}
   while(Date.now()-start<timeout);
   throw Error('Timeout: '+label);
  };
  const live=page.locator('.cell.lit'), trail=page.locator('.cell.trailCell');
  const readCD=page.locator('[data-id=ecu-rpm-sidebar] code');
  const open=async tag=>{
   await page.locator('.tree button').filter({has:page.getByText(tag,{exact:true})}).click();
   await page.locator('.tabs .sel').getByRole('button',{name:tag,exact:true}).waitFor();
  };
  await page.goto(url.href,{waitUntil:'domcontentloaded'});
  await page.locator('.matrix').waitFor();
  await wait(()=>idle,'initial idle host');
  for(let attempt=0;attempt<2;attempt++){
   await open('F0FC');
   await page.locator('button.run').waitFor();
   assert.equal(await live.count(),0);
   // Idle requests may have been initiated before the user action.
   const receipt=new Receipt(first?.run);current=receipt;
   const wallStart=Date.now();
   await page.locator('button.run').click();
   await wait(()=>receipt.C.frames>=2,'native frames after ON');
   await page.getByRole('button',{name:'Стартер',exact:true}).click();
   await wait(()=>receipt.last?.rpmEvidence.raw>0,'stock VM CD greater than 0',30000);
   await page.getByRole('button',{name:'Газ 0%',exact:true}).click();
   const pedalCycle=async(captureTracking=false)=>{
    const high=receipt.C.pedalHigh;
    await page.evaluate(()=>document.activeElement?.blur());
    await page.keyboard.down('Space');
    try{
     await wait(()=>receipt.C.pedalHigh>high,'Space reaches VM input, not just the slider');
     if(captureTracking)await wait(async()=>{
      const has=await live.count()>0;
      if(has&&/^[1-9]\d* об\/мин$/.test(await readCD.innerText()))receipt.C.uiLive++;
      return receipt.C.uiLive>0&&/История сеанса: [1-9]/.test(await page.locator('.trackLegend').filter({hasText:'История сеанса:'}).first().innerText().catch(()=> ''));
     },'live selected-map marker, history and fresh stock CD while throttle is applied',30000);
    }
    finally{await page.keyboard.up('Space');}
    await wait(()=>receipt.last?.pedal===0&&receipt.C.pedalLowAfterHigh>0,'release reaches VM input');
   };
   await pedalCycle(true);
   // Exercise user-visible map switching, then return without restarting.
   await open('F425');await open('F0FC');
   const span=attempt===0?60:2;
   await wait(()=>receipt.last&&receipt.first&&(receipt.last.nativeTick-receipt.first.nativeTick)>HZFor(span),'same-session native span',240000);
   if(attempt===0)await pedalCycle(); // New input beyond the historical 60-second failure.
   await page.locator('button.stop').click();
   await wait(()=>!!receipt.off,'real OFF with native terminal receipt');
   await wait(async()=>await live.count()===0&&await readCD.innerText()==='—','clear current evidence after OFF');
   assert.ok(await trail.count()>0,'archive trail not retained after OFF');
   const report=receipt.finish(span);
   report.wallSeconds=(Date.now()-wallStart)/1000;
   if(attempt===0)first=report;
   else{
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({status:'PASS',scope:'Windows Studio V2 isolated virtual stock B25; not vehicle data',first,recovery:report},null,2));
   }
  }
 } finally{
  if(page){
   const off=page.locator('button.stop');
   if(await off.count())await off.click({timeout:1500}).catch(()=>{});
  }
  await browser.close();
 }
}
const HZFor=s=>s*12000000;
main().catch(e=>{console.error(e.message);process.exitCode=1;});

