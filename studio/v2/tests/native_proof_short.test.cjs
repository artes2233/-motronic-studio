'use strict';
const test=require('node:test'),a=require('node:assert/strict');
const {ShortRun}=require('./native_proof_short.cjs');
const R='a'.repeat(32),Q='b'.repeat(32),H=12e6,S=480000;
function frame(slot, mode='stock', run=R){
 const e=(slot+1)*S,n=e-S;
 const v={source:'B25_VM',timingProfile:'B25_VM_COMPAT_12MHZ',nativeClockHz:H,run,done:false,
  frame:{slot,nativeTick:e,pedal:25,load:18,air:20,ect:82,rpm:1803,ram:[45,0,0,80],model:{starter:slot===0,holdRpm:0,torque:slot?5:0},
   rpmEvidence:{schema:'studio-v2-b25-cd/v1',source:'STOCK_B25_VM_RAM',run,slot,nativeTick:e,nativeHz:H,address:0xcd,raw:45}},
  mapEvidence:{schema:'studio-v2-map-evidence/v1',kind:'window',semantics:'last-read-per-map-per-slot',run,epoch:1,nativeHz:H,slot,nativeStart:n,nativeEnd:e,hits:[]},
  logicalIoEvidence:{schema:'studio-v2-b25-logical-io/v1',source:'STOCK_B25_VM_IO',run,slot,nativeStart:n,nativeEnd:e,nativeHz:H,
   hso0:{rise:1,fall:1},fuel6040:{accepted:1,lastRaw:1000,lastNativeTick:e-1}}};
 if(mode==='coupled')v.frame.model.coupling={schema:'studio-v2-engine-coupling/v1',source:'PARAMETERIZED_B25_VIRTUAL_PLANT',run,slot,
  nativeInputTick:n,nativeSourceStart:slot?n-S:null,modelRpmMilli:1803000,consumedSlot:slot?slot-1:null,
  acceptedNativeTick:slot?n-1:null,rawFuel:slot?1000:null,angleRaw:slot?80:null,assumedFuelGs:slot?.2:null,
  assumedAngleDeg:slot?18:null,state:slot?'ACTIVE_HYPOTHESIS':'NO_CONTIGUOUS_WINDOW'};
 return v;
}
const off=(slot,run=R)=>({...frame(0,'stock',run),done:true,frame:null,state:'Питание выключено',
 mapEvidence:{schema:'studio-v2-map-evidence/v1',kind:'off',run,epoch:1,nativeHz:H,nextSlot:slot,nativeTick:slot*S}});
function series(active,mode){
 const run=mode==='stock'?R:Q;
 for(let i=0;i<5;i++)active.update(frame(i,mode,run));
 active.update(off(5,run),true);return active.summary(true);
}
test('stock and coupled short evidence are independent; only real frames count',()=>{
 const stock=series(new ShortRun(false),'stock'),coupled=series(new ShortRun(true,R),'coupled');
 a.equal(stock.cleanOff,true);a.equal(stock.adjacentMatches,0);a.equal(coupled.adjacentMatches,4);
 a.equal(coupled.stockCdRpm[0],1800);a.equal(coupled.modelRpm[0],1803);a.equal(coupled.observation1800,'CD_WINDOW_OBSERVED');
});
test('unclean and unsolicited OFF not accepted',()=>{
 const r=new ShortRun(false);r.update(frame(0));a.throws(()=>r.update(off(1)),/PREMATURE_END/);
 const wrong=off(1);wrong.state='Виртуальный процесс завершился без кадра';a.throws(()=>r.update(wrong,true),/without confirmed OFF/);
});
test('reject reused run, injected stock profile mode, artificial hold and mismatched fuel provenance',()=>{
 a.throws(()=>new ShortRun(false,R).update(frame(0)),/reused/);
 a.throws(()=>new ShortRun(false).update(frame(0,'coupled')),/STOCK_FRAME_WITH_COUPLING/);
 const model=frame(0);model.frame.model.holdRpm=1800;
 a.throws(()=>new ShortRun(false).update(model),/ARTIFICIAL_HOLD/);
 const r=new ShortRun(true);r.update(frame(0,'coupled'));const wrong=frame(1,'coupled');wrong.frame.model.coupling.rawFuel=1001;
 a.throws(()=>r.update(wrong),/FUEL_PROVENANCE_MISMATCH/);
});
test('RPM traces are not confused; repeated sample does not qualify or prove 1800',()=>{
 const r=new ShortRun(false);
 const v=frame(0);v.frame.rpmEvidence.raw=42;v.frame.ram[0]=42;
 r.update(v);r.update(v);
 a.equal(r.summary(false).frames,1);a.equal(r.summary(false).modelNear1800,1);
 a.equal(r.summary(false).observation1800,'INSUFFICIENT_CD_SAMPLES');
});
test('coupled run fails closed on foreign/stale metadata or adding torque without inputs',()=>{
 const mutate=(f,re)=>{const r=new ShortRun(true);r.update(frame(0,'coupled'));const v=frame(1,'coupled');f(v.frame.model);a.throws(()=>r.update(v),re);};
 mutate(m=>m.coupling.run=Q,/FOREIGN/);
 mutate(m=>m.coupling.acceptedNativeTick=0,/FUEL_PROVENANCE|STALE/);
 mutate(m=>m.coupling.state='FUEL_UNOBSERVED',/COMBUSTION_WITHOUT_BOUND_INPUT/);
});
