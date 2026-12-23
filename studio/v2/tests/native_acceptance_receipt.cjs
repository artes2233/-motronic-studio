'use strict';
const assert=require('node:assert/strict');
const HZ=12000000, STEP=480000;
const runId=/^[0-9a-f]{32}$/;
const integer=Number.isSafeInteger;
class Receipt{
 constructor(firstRun=null){this.firstRun=firstRun;this.C={frames:0,qualified:0,uiLive:0,pedalHigh:0,pedalLowAfterHigh:0};}
 update(v){
  if(!v.run){assert.ok(!this.run,'missing active run');return;}
  assert.match(v.run,runId);
  if(!this.run){assert.notEqual(v.run,this.firstRun,'recovery reused session');this.run=v.run;}
  assert.equal(v.run,this.run,'foreign run');
  assert.equal(v.source,'B25_VM');
  assert.equal(v.timingProfile,'B25_VM_COMPAT_12MHZ');
  assert.equal(v.nativeClockHz,HZ);
  const f=v.frame,e=v.mapEvidence;
  if(v.done){
   assert.equal(v.state,'Питание выключено','VM ended without confirmed OFF');
   assert.equal(f,null);
   assert.ok(e&&e.kind==='off');
   assert.equal(e.schema,'studio-v2-map-evidence/v1');
   assert.equal(e.run,this.run);
   assert.equal(e.epoch,1);
   assert.equal(e.nativeHz,HZ);
   assert.ok(this.last&&integer(e.nextSlot)&&integer(e.nativeTick));
   assert.ok(e.nativeTick>=this.last.nativeTick&&e.nextSlot>this.last.slot);
   assert.equal(e.nativeTick>=e.nextSlot*STEP&&e.nativeTick<e.nextSlot*STEP+200,true);
   this.off=e.nativeTick;return;
  }
  if(!f)return;
  const r=f.rpmEvidence;
  assert.ok(r&&r.schema==='studio-v2-b25-cd/v1'&&r.source==='STOCK_B25_VM_RAM','missing stock CD proof');
  assert.equal(r.run,this.run);assert.equal(r.slot,f.slot);assert.equal(r.nativeTick,f.nativeTick);
  assert.equal(r.nativeHz,HZ);assert.equal(r.address,0xcd);assert.equal(r.raw,f.ram[0]);
  assert.ok(integer(r.raw)&&r.raw>=0&&r.raw<=255);
  assert.ok(integer(f.slot)&&f.slot>=0&&integer(f.nativeTick)&&f.nativeTick>=(f.slot+1)*STEP&&f.nativeTick<(f.slot+1)*STEP+200);
  if(this.last){assert.ok(f.slot>=this.last.slot&&f.nativeTick>=this.last.nativeTick,'nonmonotonic frame');if(f.slot===this.last.slot)return;}
  assert.ok(e,'missing map window');
  {
   assert.equal(e.kind,'window');assert.equal(e.schema,'studio-v2-map-evidence/v1');assert.equal(e.semantics,'last-read-per-map-per-slot');assert.equal(e.run,this.run);
   assert.equal(e.epoch,1);assert.equal(e.nativeHz,HZ);assert.equal(e.slot,f.slot);assert.equal(e.nativeEnd,f.nativeTick);assert.equal(Math.abs(e.nativeEnd-e.nativeStart-STEP)<200,true);
   assert.ok(Array.isArray(e.hits)&&e.hits.every(h=>integer(h.map)&&h.map>=1&&h.map<=99&&integer(h.nativeTick)&&h.nativeTick>=e.nativeStart&&h.nativeTick<e.nativeEnd));
   if(e.hits.length)this.C.qualified++;
  }
  this.last=f; if(!this.first)this.first=f;
  this.C.frames++;
  if(r.raw>0&&f.pedal>=20)this.C.pedalHigh++;
  if(this.C.pedalHigh&&r.raw>0&&f.pedal===0)this.C.pedalLowAfterHigh++;
 }
 finish(seconds=60){
  assert.ok(this.first&&this.last&&this.off,'missing frames or OFF');
  const duration=(this.last.nativeTick-this.first.nativeTick)/HZ;
  assert.ok(duration>seconds,'active evidence span too short');
  assert.ok(this.C.qualified>=2&&this.C.uiLive>0,'no live tracking throughout this session');
  assert.ok(this.C.pedalHigh>0&&this.C.pedalLowAfterHigh>0,'applied pedal ramp/release not observed');
  return {run:this.run,durationModelSeconds:duration,offNativeTick:this.off,...this.C};
 }
}
module.exports={Receipt};
if(require.main===module && process.argv[2]==='--self-test'){
 const run='a'.repeat(32), alt='b'.repeat(32), mk=(slot,pedal=0)=>{
   const tick=(slot+1)*STEP;
   return {run,source:'B25_VM',timingProfile:'B25_VM_COMPAT_12MHZ',nativeClockHz:HZ,done:false,frame:{slot,nativeTick:tick,pedal,ram:[22],rpmEvidence:{schema:'studio-v2-b25-cd/v1',source:'STOCK_B25_VM_RAM',run,slot,nativeTick:tick,nativeHz:HZ,address:0xcd,raw:22}},mapEvidence:{schema:'studio-v2-map-evidence/v1',kind:'window',semantics:'last-read-per-map-per-slot',run,epoch:1,nativeHz:HZ,slot,nativeStart:tick-STEP,nativeEnd:tick,hits:[{map:27,nativeTick:tick-1}]}};
 };
 const off=(s=1502)=>({...mk(0),done:true,state:'Питание выключено',frame:null,mapEvidence:{schema:'studio-v2-map-evidence/v1',kind:'off',run,epoch:1,nativeHz:HZ,nextSlot:s,nativeTick:s*STEP}});
 const valid=(last=1501)=>{const r=new Receipt();r.update(mk(0));r.update(mk(23,60));r.update(mk(last));r.C.uiLive=1;r.update(off(last+1));return r;};
 assert.equal(valid().finish().durationModelSeconds,60.04);
 assert.throws(()=>valid(1500).finish(),/too short/);
 assert.throws(()=>new Receipt(run).update(mk(0)),/reused/);
 const fresh=(mut)=>{const r=new Receipt(),v=mk(0);mut(v);return()=>r.update(v)};
 assert.throws(fresh(v=>v.frame.rpmEvidence=null),/missing stock/);
 assert.throws(fresh(v=>v.frame.rpmEvidence.run=alt));
 assert.throws(fresh(v=>v.frame.rpmEvidence.raw=0));
 assert.throws(fresh(v=>v.mapEvidence.run=alt));
 assert.throws(fresh(v=>v.mapEvidence.hits[0].nativeTick=v.frame.nativeTick));
 assert.throws(fresh(v=>v.timingProfile='model'));
 const r=new Receipt();r.update(mk(10));assert.throws(()=>r.update(mk(6)),/nonmonotonic/);
 assert.throws(()=>r.update({...off(),state:'worker_eof'}),/without confirmed OFF/);
 assert.throws(()=>r.update({...off(),mapEvidence:null}));
 assert.throws(()=>{const x=valid();x.C.pedalLowAfterHigh=0;x.finish();},/pedal/);
 console.log('13 receipt assertions passed (synthetic); no Windows VM or browser ran');
}

