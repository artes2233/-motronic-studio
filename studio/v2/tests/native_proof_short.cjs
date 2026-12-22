'use strict';
// Production entry with existing StudioHost only. This script starts no worker, and never touches a physical ECU.
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {Receipt}=require('./native_acceptance_receipt.cjs');
const source='a8bf99f3a658a8db4351cb829680fd56763cdfbe';
const delay=ms=>new Promise(r=>setTimeout(r,ms));
const band=x=>x>=1720&&x<=1880;
const range=(a,x)=>a?[Math.min(a[0],x),Math.max(a[1],x)]:[x,x];
class ShortRun{
 constructor(coupled,previous=null){
  this.coupled=coupled;this.receipt=new Receipt(previous);this.previous=null;
  this.stats={frames:0,modelNear1800:0,cdNear1800:0,activeCoupling:0,adjacentMatches:0,
   modelRpm:null,stockCdRpm:null,pedal25Frames:0,stableLoad18Frames:0,starterFrames:0};
 }
 update(v,requestedOff=false){
  if(v.done&&!requestedOff)throw Error('PREMATURE_END');
  const r=this.receipt,f=v.frame,prior=r.last;r.update(v);
  if(!f||r.last===prior)return;
  const s=this.stats,m=f.model,cd=f.rpmEvidence.raw*40,w=v.mapEvidence;
  assert(Number.isFinite(f.rpm)&&f.rpm>=0&&Number.isFinite(f.ect),'INVALID_MODEL_STATE');
  assert.equal(m.holdRpm,0,'ARTIFICIAL_HOLD');
  s.frames++;s.modelRpm=range(s.modelRpm,Math.round(f.rpm));s.stockCdRpm=range(s.stockCdRpm,cd);
  s.modelNear1800+=Number(band(f.rpm));s.cdNear1800+=Number(band(cd));s.starterFrames+=Number(m.starter===true);
  s.pedal25Frames+=Number(f.pedal===25);s.stableLoad18Frames+=Number(f.pedal===25&&f.load===18&&f.air===20);
  const c=m.coupling;
  if(!this.coupled)assert(c==null,'STOCK_FRAME_WITH_COUPLING');
  else{
   assert(c&&c.schema==='studio-v2-engine-coupling/v1'&&c.source==='PARAMETERIZED_B25_VIRTUAL_PLANT','MISSING_COUPLED_RECEIPT');
   assert(c.run===r.run&&c.slot===f.slot&&c.nativeInputTick===w.nativeStart,'FOREIGN_COUPLED_RECEIPT');
   assert.equal(c.modelRpmMilli,Math.round(f.rpm*1000));
   if(c.state==='ACTIVE_HYPOTHESIS'){
    assert(c.consumedSlot===f.slot-1&&Number.isSafeInteger(c.acceptedNativeTick)&&c.acceptedNativeTick>=c.nativeSourceStart&&c.acceptedNativeTick<w.nativeStart,'STALE_COUPLED_RECEIPT');
    assert(Number.isFinite(c.assumedFuelGs)&&Number.isFinite(c.assumedAngleDeg),'MISSING_HYPOTHESIS');
    s.activeCoupling++;
    if(this.previous?.frame.slot===f.slot-1){
     const p=this.previous,o=p.logicalIoEvidence;
     assert(o&&o.schema==='studio-v2-b25-logical-io/v1'&&o.source==='STOCK_B25_VM_IO'&&o.run===r.run&&o.slot===p.frame.slot&&o.nativeHz===12000000,'MISSING_PREVIOUS_LOGICAL_WINDOW');
     assert(o.nativeEnd===w.nativeStart&&o.nativeStart===c.nativeSourceStart,'NONCONTIGUOUS_LOGICAL_WINDOW');
     assert(o.fuel6040.accepted>0&&o.fuel6040.lastRaw===c.rawFuel&&o.fuel6040.lastNativeTick===c.acceptedNativeTick,'FUEL_PROVENANCE_MISMATCH');
     assert(p.frame.ram[3]===c.angleRaw&&o.hso0.fall>0,'ANGLE_PROVENANCE_MISMATCH');
     s.adjacentMatches++;
    }
   }else assert.equal(m.torque,0,'COMBUSTION_WITHOUT_BOUND_INPUT');
  }
  this.previous=v;
 }
 summary(requireComplete){
  const s=this.stats,r=this.receipt;
  const status=s.frames>=5&&s.starterFrames>0&&s.stockCdRpm?.[1]>0&&r.off&&s.stableLoad18Frames>=3&&(!this.coupled||(s.activeCoupling>=3&&s.adjacentMatches>=2));
  if(requireComplete)assert.ok(status,'INSUFFICIENT_SHORT_RUN_EVIDENCE');
  return {profile:this.coupled?'coupled_hypothesis':'stock',cleanOff:Boolean(r.off),...s,
   nativeSpanSeconds:r.first&&r.last?(r.last.nativeTick-r.first.nativeTick)/12000000:null,
   observation1800:s.cdNear1800>=3?'CD_WINDOW_OBSERVED':'INSUFFICIENT_CD_SAMPLES',
   shortGate:status?'PASS':'NOT_ESTABLISHED'};
 }
}
async function main(){
 if(process.platform!=='win32'){
  console.log(JSON.stringify({status:'NOT_RUN',reason:'WINDOWS_APPCONTAINER_REQUIRED',source}));process.exitCode=2;return;
 }
 const url=new URL(process.argv[2]||'about:blank');
 assert(/^http:\/\/127\.0\.0\.1:[1-9][0-9]{0,4}\/$/.test(url.href),'Trusted localhost from fresh production Studio window required');
 const exe=process.argv[3];
 if(exe)assert(path.isAbsolute(exe)&&exe.toLowerCase().endsWith('.exe')&&fs.statSync(exe).isFile(),'Provide an absolute trusted Chromium .exe path');
 const {chromium}=require(require.resolve('playwright-core',{paths:[path.resolve(__dirname,'../editor')]}));
 const browser=await chromium.launch({headless:true,...(exe?{executablePath:exe}:{channel:'msedge'})});
 let page,active,lastRun=null,started=false;const errors=[],out=[];
 try{
  page=await browser.newPage({viewport:{width:1440,height:900}});page.setDefaultTimeout(12000);
  await page.route('**/*',r=>new URL(r.request().url()).origin===url.origin?r.continue():r.abort());
  page.on('pageerror',()=>errors.push('PAGE_ERROR'));
  await page.goto(url.href);
  const state=async()=>page.evaluate(async()=>{
   const r=await fetch('/api/state',{method:'POST',headers:{'X-Studio':window.STUDIO_KEY}});
   if(!r.ok)throw Error('СТУДИЯ: состояние недоступно');return r.json();
  });
  assert.equal((await state()).run,null,'Use a fresh dedicated StudioHost, not a running or stopped shared session');
  await page.getByRole('button',{name:'Стенд M50B25 ↗',exact:true}).click();
  const eng=page.locator('.engineShell'),btn=name=>eng.getByRole('button',{name,exact:true});
  async function sample(ms,stop=false,until=()=>false){
   const deadline=Date.now()+ms;
   do{
    const v=await state();
    if(v.run&&v.run!==lastRun)active.update(v,stop);
    else if(active.receipt.run)throw Error('ACTIVE_RUN_LOST_OR_REPLACED');
    if(until())return true;
    await delay(14);
   }while(Date.now()<deadline);
   return false;
  }
  for(const coupled of [false,true]){
   active=new ShortRun(coupled,lastRun);
   await eng.getByLabel('Профиль виртуального двигателя').selectOption(coupled?'startcoupled':'start');
   await btn('Пуск стенда').click();started=true;
   assert(await sample(15000,false,()=>active.stats.frames>=2),'VM_ON_NOT_CONFIRMED');
   assert.equal(active.receipt.last.rpm,0,'EXPECTED_STATIONARY_START');
   await eng.locator('button.starter').click();
   await sample(2600);
   await btn('25%').click();
   await sample(1700);
   const load=eng.getByLabel('Нагрузка стенда',{exact:true});
   await load.evaluate(el=>{
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(el,'18');
    el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));
   });
   await sample(3200);
   await btn('0%').click();await sample(2200);
   await btn('Стоп').click();
   assert(await sample(15000,true,()=>Boolean(active.receipt.off)),'MISSING_CLEAN_OFF');
   started=false;
   out.push(active.summary(false));lastRun=active.receipt.run;active=null;
  }
  assert.deepEqual(errors,[]);
  const pass=out.every(x=>x.shortGate==='PASS');
  console.log(JSON.stringify({status:pass?'PASS_SHORT_VIRTUAL_WINDOWS':'INCONCLUSIVE',source,browser:browser.version(),
   scope:'B25 virtual, coupled outputs are hypotheses; short observation does not exclude internal resets',
   cold:'NOT_AVAILABLE',reports:out},null,2));
  if(!pass)process.exitCode=2;
 }catch(e){
  if(active)out.push(active.summary(false));
  // No private raw windows, localhost port, access token or run ID are exported.
  const msg=/^[A-Z_]+$/.test(e.message)?e.message:'UI_OR_RECEIPT_ASSERTION';
  console.log(JSON.stringify({status:'UNCONFIRMED_SHORT_RUN',reason:msg,source,reports:out}));
  process.exitCode=2;
 }finally{
  if(started&&page)await page.locator('.engineShell').getByRole('button',{name:'Стоп',exact:true}).click({timeout:1500}).catch(()=>{});
  await browser.close();
 }
}
if(require.main===module) main().catch(e=>{console.log(JSON.stringify({status:'NOT_RUN',reason:'WINDOWS_BROWSER_OR_HOST_SETUP_FAILED',source}));process.exitCode=2;});
module.exports={ShortRun};
