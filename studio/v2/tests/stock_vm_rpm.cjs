'use strict';
const assert=require('node:assert/strict');
const {stripTypeScriptTypes}=require('node:module');
const fs=require('node:fs'),path=require('node:path');
(async()=>{
 const src=fs.readFileSync(path.join(__dirname,'../editor/src/mapUnits.ts'),'utf8');
 const {stockVmRpm}=await import('data:text/javascript;base64,'+Buffer.from(stripTypeScriptTypes(src)).toString('base64'));
 const run='a'.repeat(32),slot=25,nativeTick=12480017;
 const receipt={schema:'studio-v2-b25-cd/v1',source:'STOCK_B25_VM_RAM',run,slot,nativeTick,nativeHz:12000000,address:0xcd,raw:108};
 const v={source:'B25_VM',run,done:false,frame:{slot,nativeTick,ram:[108,0,0,0,0,0,0,0],rpm:6500,rpmEvidence:receipt}};
 assert.deepEqual(stockVmRpm(v),{rpm:4320,raw:108,nativeTick});
 const frame=(update)=>({...v,frame:{...v.frame,...update}}), mock=(update)=>frame({rpmEvidence:{...receipt,...update}});
 assert.deepEqual(stockVmRpm(frame({ram:[0,0,0,0,0,0,0,0],rpmEvidence:{...receipt,raw:0}})),{rpm:0,raw:0,nativeTick});
 for(const bad of [
  {...v,source:'M50_MODEL'},{...v,run:'b'.repeat(32)},{...v,done:true},{...v,frame:null},
  frame({rpmEvidence:null}),frame({rpmEvidence:undefined}),frame({ram:[109,0,0,0,0,0,0,0]}),frame({ram:[108]}),
  frame({ram:null}),frame({nativeTick:nativeTick+1}),frame({slot:Number.MAX_SAFE_INTEGER}),
  frame({nativeTick:12480200,rpmEvidence:{...receipt,nativeTick:12480200}}),
  mock({source:'SYNTHETIC'}),mock({slot:24}),mock({nativeHz:8000000}),mock({address:0xcf}),mock({nativeTick:nativeTick-1}),
  mock({raw:-1}),mock({raw:256}),mock({raw:108.5}),mock({raw:'108'})
 ])assert.equal(stockVmRpm(bad),null);
 assert.equal(stockVmRpm({...v,frame:{...v.frame,rpm:4320,rpmEvidence:undefined}}),null);
 console.log('PASS stockVmRpm: 2 valid and 22 rejected/missing; model 6500 vs RAM 4320');
})().catch(e=>{console.error(e);process.exitCode=1});
