'use strict';
// Native path only. Never starts a fixture, replaces the worker or talks to hardware.
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const {Receipt}=require('./native_acceptance_receipt.cjs');
const {validatePair,mapCsv}=require('./alpha6_acceptance_receipt.cjs');
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const HZ=12000000;
async function main(){
 assert.equal(process.platform,'win32','NOT_RUN: Windows StudioHost and Edge required');
 const arg=process.argv[2]||'', mode=process.argv[3]||'both';
 assert.match(arg,/^http:\/\/127\.0\.0\.1:[1-9][0-9]{0,4}\/$/,'Pass the trusted StudioHost URL on loopback');
 assert.ok(['both','soak','pair'].includes(mode),'Use both, soak or pair');
 const url=new URL(arg),{chromium}=require('playwright-core');
 const browser=await chromium.launch({channel:'msedge',headless:true});
 let page,current,err,chain=Promise.resolve(),idle=false,stopping=false,activePair=false,failedState;
 const errors=[],limits={mid1800Model:0,mid1800Ecu:0,maxModel:0,maxEcu:0,minCoolant:Infinity,maxCoolant:-Infinity,maxObservedGapModelSeconds:0};
 async function wait(test,label,ms=20000){
  const start=Date.now();
  do{
   await chain;if(err)throw err;
   if(await test())return;
   await pause(100);
  }while(Date.now()-start<ms);
  throw Error('Timeout: '+label);
 }
 try{
  const ctx=await browser.newContext({viewport:{width:1440,height:900},acceptDownloads:true});
  await ctx.route('**/*',route=>new URL(route.request().url()).origin===url.origin?route.continue():route.abort());
  page=await ctx.newPage();page.setDefaultTimeout(15000);
  page.on('pageerror',e=>errors.push(e.message));
  page.on('response',res=>{
   const u=new URL(res.url());
   if(u.origin!==url.origin||!u.pathname.startsWith('/api/')||res.request().method()!=='POST'||activePair)return;
   const receipt=current;
   chain=chain.then(async()=>{
    assert.ok(res.ok(),'Studio API HTTP '+res.status()+' '+u.pathname.split('/')[2]);
    const v=await res.json();
    if(!receipt){assert.equal(v.run,null,'fresh Studio process required');idle=true;return;}
    if(!receipt.run&&u.pathname!=='/api/start')return;
    if(v.done&&!stopping){failedState=v.state;throw Error('VM stopped before requested OFF: '+v.state);}
    const prior=receipt.last;
    receipt.update(v);
    const f=receipt.last;
    if(!f||f===prior||!f.rpmEvidence.raw)return;
    const model=f.rpm,ecu=f.rpmEvidence.raw*40;
    assert.ok(Number.isFinite(model)&&Number.isFinite(f.ect));
    limits.maxModel=Math.max(limits.maxModel,model);limits.maxEcu=Math.max(limits.maxEcu,ecu);
    limits.minCoolant=Math.min(limits.minCoolant,f.ect);limits.maxCoolant=Math.max(limits.maxCoolant,f.ect);
    if(model>=1720&&model<=1880)limits.mid1800Model++;
    if(ecu>=1720&&ecu<=1880)limits.mid1800Ecu++;
    if(prior)limits.maxObservedGapModelSeconds=Math.max(limits.maxObservedGapModelSeconds,(f.nativeTick-prior.nativeTick)/HZ);
   }).catch(e=>{err??=e;});
  });
  const button=name=>page.getByRole('button',{name,exact:true});
  const live=page.locator('.cell.lit'), readCD=page.locator('[data-id=ecu-rpm-sidebar] code');
  const open=async tag=>{
   await page.locator('.tree button').filter({has:page.getByText(tag,{exact:true})}).click();
   await page.locator('.tabs .sel').getByRole('button',{name:tag,exact:true}).waitFor();
  };
  const grab=async locator=>{
   const [dl]=await Promise.all([page.waitForEvent('download'),locator.click()]);
   return {name:dl.suggestedFilename(),text:await fs.readFile(await dl.path(),'utf8')};
  };
  const input=async(label,value)=>page.getByLabel(label,{exact:true}).evaluate((el,v)=>{
   if(el.disabled||v<Number(el.min)||v>Number(el.max))throw Error('Input unavailable: '+el.getAttribute('aria-label'));
   Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(el,String(v));
   el.dispatchEvent(new Event('input',{bubbles:true}));
   el.dispatchEvent(new Event('change',{bubbles:true}));
  },value);
  await page.goto(url.href,{waitUntil:'domcontentloaded'});
  await page.locator('.matrix').waitFor();
  await wait(()=>idle,'idle native host');
  const result={scope:'Windows StudioHost/Edge, virtual B25 only'};
  if(mode!=='pair'){
   await open('F0FC');current=new Receipt();
   await page.locator('button.run').click();
   await wait(()=>current.C.frames>=2,'VM ON');
   const cold={status:'NOT_AVAILABLE',reason:'Map VM UI lacks a pre-crank −20 °C coolant/intake control; no model substitute.',
     observedInitialCoolantC:current.first.ect,observedInitialIntakeC:current.first.air};
   await button('Стартер').click();
   await wait(()=>current.last?.rpmEvidence.raw>0,'stock CD greater than zero',30000);
   const crankTick=current.last.nativeTick, startWall=Date.now();
   const runningFor=s=>current.last&&(current.last.nativeTick-crankTick)>=s*HZ;
   const load=async n=>{
    await input('Нагрузка',n);
    await wait(()=>current.last?.load===n,'applied virtual brake load '+n);
   };
   const pedal=async n=>{
    await input('Педаль',n);
    await wait(()=>current.last?.pedal===n,'applied pedal '+n);
   };
   await button('Газ 0%').click();
   await wait(()=>runningFor(25),'initial no-pedal observation',80000);
   await load(18);await pedal(30);
   await wait(async()=>{
    const has=(await live.count())>0&&/^[1-9]\d* об\/мин$/.test(await readCD.innerText());
    if(has)current.C.uiLive++;
    return has&&/История сеанса: [1-9]/.test(await page.locator('.trackLegend').filter({hasText:'История сеанса:'}).first().innerText().catch(()=> ''));
   },'live map marker, trace and fresh stock CD',30000);
   await wait(()=>runningFor(40),'loaded window',70000);
   await pedal(0);await load(0);
   await open('F425');await open('F0FC');
   // Apply genuine keyboard throttle beyond the old 60-second failure.
   await wait(()=>runningFor(65),'beyond historical 60-second limit',110000);
   await page.evaluate(()=>document.activeElement?.blur());
   const prev=current.C.pedalHigh;
   await page.keyboard.down('Space');
   try{await wait(()=>current.C.pedalHigh>prev,'Space reaches next native window');}
   finally{await page.keyboard.up('Space');}
   await wait(()=>current.last?.pedal===0,'Space release reaches VM');
   for(const at of [150,300,450]){
    await wait(()=>runningFor(at),'native duration '+at,250000);
    await load(18);await pedal(30);
    await wait(()=>runningFor(at+7),'load held '+at,55000);
    await pedal(0);await load(0);
   }
   await wait(()=>runningFor(600),'ten native minutes',270000);
   const data=await grab(page.locator('.timeline').getByRole('button',{name:'↓ CSV',exact:true}));
   assert.equal(data.name,'VM_'+current.run+'.csv');
   const csv=mapCsv(data.text,current.run);
   assert.ok(csv.lastSlot>=current.last.slot-150,'export not current');
   stopping=true;
   await page.locator('button.stop').click();
   await wait(()=>!!current.off,'confirmed worker OFF',30000);
   await wait(async()=>await live.count()===0&&await readCD.innerText()==='—','clear live marker and stock CD');
   const receipt=current.finish(600);
   result.soak={...receipt,activatedNativeSeconds:(current.last.nativeTick-crankTick)/HZ,
    wallSeconds:(Date.now()-startWall)/1000,csv,cold,...limits,
    near1800:limits.mid1800Ecu>=3?'OBSERVED_NO_TERMINATION':'INSUFFICIENT_ECU_SAMPLES',
    limitation:'No termination in observed run is not an internal guest reset counter.'};
  }
  if(mode!=='soak'){
   activePair=true;await chain;if(err)throw err;
   await button('ECU Explorer').click();await button('Карта → мотор').click();
   await button('Запустить две VM · +8 RAW').click();
   await page.locator('.fuelState').filter({hasText:/Парный опыт завершён · OFF × 2/}).waitFor({timeout:90000});
   await page.getByText('Выход изменился и вернулся',{exact:true}).waitFor({timeout:30000});
   const panel=page.locator('.fuelLab');
   const json=await grab(panel.getByRole('button',{name:'↓ JSON',exact:true}));
   const pair=validatePair(JSON.parse(json.text),current?.run);
   assert.equal(json.name,'F0FC_VM_PAIR_'+pair.run+'.json');
   const csv=await grab(panel.getByRole('button',{name:'↓ CSV',exact:true}));
   assert.equal(csv.name,'F0FC_VM_PAIR_'+pair.run+'.csv');
   const [header,...rows]=csv.text.trim().split(/\r?\n/);
   assert.match(header,/^source,run,slot,stage,/);assert.equal(rows.length,350);
   rows.forEach((row,i)=>assert.ok(row.startsWith('VM_PAIR,'+pair.run+','+i+','+(i<150?'A1':i<250?'B':'A2')+',')));
   result.pair={...pair,csvRows:rows.length};
  }
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({status:result.soak&&(result.soak.cold.status!=='PASS'||result.soak.near1800!=='OBSERVED_NO_TERMINATION')?'PASS_WITH_GAPS':'PASS',...result},null,2));
 }catch(e){
  console.error(JSON.stringify({status:'FAIL',reason:e.message,state:failedState??null,run:current?.run??null,
   lastNativeTick:current?.last?.nativeTick??null,lastModelRpm:current?.last?.rpm??null,
   lastEcuRpm:current?.last?.rpmEvidence.raw==null?null:current.last.rpmEvidence.raw*40,...limits}));
  throw e;
 }finally{
  if(page){
   for(const loc of [page.locator('button.stop'),page.getByRole('button',{name:'Остановить опыт',exact:true})]){
    if(await loc.count())await loc.click({timeout:1500}).catch(()=>{});
   }
  }
  await browser.close();
 }
}
main().catch(e=>{console.error(e.message);process.exitCode=1;});
