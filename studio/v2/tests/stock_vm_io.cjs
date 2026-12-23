'use strict';
const assert=require('node:assert/strict');
const {stripTypeScriptTypes}=require('node:module');
const fs=require('node:fs'),path=require('node:path');
(async()=>{
 const src=fs.readFileSync(path.join(__dirname,'../editor/src/stockVmIo.ts'),'utf8');
 const {stockVmIo}=await import('data:text/javascript;base64,'+Buffer.from(stripTypeScriptTypes(src)).toString('base64'));
 const run='b'.repeat(32), slot=25,nativeTick=12480012;
 const receipt={schema:'studio-v2-b25-io/v1',source:'STOCK_B25_VM_RAM',run,slot,nativeTick,nativeHz:12000000,fuelAddress:0x44d8,fuelRaw:1756,angleAddress:0xae,angleRaw:82};
 const frame={slot,nativeTick,ram:[20,0,0,82,0xdc,6,0,0],ioEvidence:receipt};
 const v={source:'B25_VM',done:false,run,frame};
 assert.deepEqual(stockVmIo(v),{fuelRaw:1756,angleRaw:82,angleDegrees:16.5,nativeTick});
 const update=f=>({...v,frame:{...frame,...f}}), mock=r=>update({ioEvidence:{...receipt,...r}});
 assert.deepEqual(stockVmIo(update({ram:Array(8).fill(0),ioEvidence:{...receipt,fuelRaw:0,angleRaw:0}})),{fuelRaw:0,angleRaw:0,angleDegrees:78,nativeTick});
 const bad=[
  {...v,done:true},{...v,frame:null},{...v,source:'MODEL'},{...v,run:null},update({ioEvidence:null}),update({ram:[0,0,0,82,220]}),
  update({ram:[0,0,0,82,220,7,0,0]}),update({nativeTick:(slot+1)*480000+200}),update({ram:[0,0,0,-1,220,6,0,0]}),
  ...[{schema:'wrong'},{source:'MODEL'},{run:'c'.repeat(32)},{slot:24},{nativeTick:nativeTick+1},{nativeHz:8000000},
      {fuelAddress:0x4649},{fuelRaw:'1756'},{angleAddress:0xcd},{angleRaw:81}].map(mock)
 ];
 for(const x of bad)assert.equal(stockVmIo(x),null);
 console.log('PASS VM RAM words: 2 accepted; '+bad.length+' missing/crossed/unproven snapshots rejected; no physical pulses');
})().catch(e=>{console.error(e);process.exitCode=1;});
