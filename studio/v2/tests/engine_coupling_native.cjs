'use strict';
// Pass the trusted existing StudioHost URL; no worker replacement, no physical connection.
const assert=require('node:assert/strict');
const {chromium}=require(require.resolve('playwright-core',{paths:[require('node:path').resolve(__dirname,'../editor')]}));
const sleep=ms=>new Promise(x=>setTimeout(x,ms));
async function main(){
 assert.equal(process.platform,'win32','NOT_RUN: Windows/AppContainer required');
 const url=new URL(process.argv[2]||'about:blank');
 assert(url.protocol==='http:'&&url.hostname==='127.0.0.1'&&url.pathname==='/'&&url.port&&!url.search&&!url.hash,'Trusted loopback Studio URL required');
 const browser=await chromium.launch({channel:'msedge'});let page,started=false,stopped=false;
 let run,frames=new Map(),applied=0,matched=0,rpm=[],sent=new Set();
 const state=async()=>page.evaluate(async()=>{
  const res=await fetch('/api/state',{method:'POST',headers:{'X-Studio':window.STUDIO_KEY}});
  if(!res.ok)throw Error('Studio state unavailable');return res.json();
 });
 const check=v=>{
  if(!v.run||!v.frame)return;
  if(!run)run=v.run;assert.equal(v.run,run);
  const f=v.frame,r=f.model.coupling,m=v.mapEvidence,io=v.logicalIoEvidence;
  if(frames.has(f.slot))return;
  assert.equal(r.slot,f.slot);assert.equal(r.run,run);assert.equal(m.run,run);assert.equal(io.run,run);
  assert.equal(r.source,'PARAMETERIZED_B25_VIRTUAL_PLANT');assert.equal(r.nativeInputTick,m.nativeStart);
  assert.equal(r.modelRpmMilli,Math.round(f.rpm*1000));assert.equal(r.modelAdc.length,6);
  assert.equal(r.modelAdc[0],f.model.mafAdc);assert.equal(f.model.holdRpm,0);
  if(r.state==='ACTIVE_HYPOTHESIS'){
   assert.equal(r.consumedSlot,f.slot-1);assert(r.acceptedNativeTick<=m.nativeStart&&r.acceptedNativeTick>=r.nativeSourceStart);
   applied++;rpm.push(f.rpm);sent.add(f.pedal);
   const prior=frames.get(f.slot-1);
   if(prior){
    assert.equal(prior.logicalIoEvidence.nativeEnd,r.nativeInputTick);
    assert.equal(prior.logicalIoEvidence.fuel6040.lastRaw,r.rawFuel);
    assert.equal(prior.logicalIoEvidence.fuel6040.lastNativeTick,r.acceptedNativeTick);
    assert.equal(prior.frame.ram[3],r.angleRaw);
    assert(prior.logicalIoEvidence.hso0.fall>0);matched++;
   }
  }else assert.equal(f.model.torque,0,'No model combustion without a fresh qualified input');
  frames.set(f.slot,v);
 };
 const harvest=async(seconds)=>{
  const begin=Date.now();while(Date.now()-begin<seconds*1000){
   const v=await state();if(v.done)throw Error('Stopped before OFF: '+v.state);check(v);await sleep(20);
  }
 };
 try{
  page=await browser.newPage();
  await page.route('**/*',route=>new URL(route.request().url()).origin===url.origin?route.continue():route.abort());
  await page.goto(url.href);assert.equal((await state()).run,null,'Use a fresh approved VM process');
  await page.getByRole('button',{name:'Стенд M50B25 ↗',exact:true}).click();
  await page.getByLabel('Профиль виртуального двигателя').selectOption('startcoupled');
  await page.getByRole('button',{name:'Пуск стенда',exact:true}).click();started=true;
  await harvest(3);
  await page.getByRole('button',{name:'25%',exact:true}).click();await harvest(3);
  await page.getByRole('button',{name:'0%',exact:true}).click();await harvest(3);
  await page.locator('.engineShell').getByRole('button',{name:'Стоп',exact:true}).click();
  for(let i=0;i<60;i++){const v=await state();if(v.done&&v.mapEvidence?.kind==='off'&&v.run===run){stopped=true;break}await sleep(100)}
  assert(stopped,'No clean OFF');assert(applied>=6&&matched>=3&&sent.has(0)&&sent.has(25),'Not enough qualifying observations across pedal states');
  assert(Math.max(...rpm)>Math.min(...rpm),'No model response');
  console.log(JSON.stringify({source:'LIVE_WINDOWS_B25_VM_HYPOTHESIS',run,frames:frames.size,applied,matched,cleanOff:stopped,rpmRange:[Math.min(...rpm),Math.max(...rpm)]}));
 }finally{
  if(started&&!stopped&&page)await page.locator('.engineShell').getByRole('button',{name:'Стоп',exact:true}).click({timeout:1200}).catch(()=>{});
  await browser.close();
 }
}
main().catch(e=>{console.error(e.message);process.exitCode=1});
