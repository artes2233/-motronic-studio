import test from 'node:test';
import assert from 'node:assert/strict';
import {createMapEvidenceV1 as make} from './mapEvidence.mjs';
const worker={},scope={run:'test',epoch:2,worker};
const envelope={...scope,origin:'PINNED_NATIVE_PIPE'};
const recorder=()=>make(scope,{stockCell:(map,address)=>address===32767+map?16:undefined});
const step=(slot,h=[])=>({...envelope,kind:'frame',h,
 s:['S',slot,slot*480000,(slot+1)*480000,slot+1,900000,h.length,...Array(8).fill(0)].join(' ')});
const close=(slot,patch={})=>({...envelope,kind:'terminal',off:['OFF',slot,slot*480000].join(' '),exitCode:0,...patch});
const first=()=>{const r=recorder();for(let i=0;i<25;i++)r.frame(step(i));return r};
const h1='H 1 5 12000000 14064 32768 16',h2='H 2 2 12000000 14064 32769 16';
test('preserves exact native ticks and two maps at one tick',()=>{
 const r=first(),v=r.frame(step(25,[h2,h1]));
 assert.equal(v.nativeStart,12000000);assert.equal(v.nativeEnd,12480000);
 assert.equal(v.nativeHz,12000000);assert.equal(v.hits.length,2);
 assert.deepEqual(v.hits[1],{map:1,count:5,nativeTick:12000000,pc:14064,address:32768,raw:16});
 r.stopRequested();
 assert.deepEqual(r.close(close(26)),{schema:'studio-v2-map-evidence/v1',kind:'off',run:'test',epoch:2,nextSlot:26,nativeTick:12480000,nativeHz:12000000});
 assert.throws(()=>r.frame(step(26)));
});
test('rejects old, cached, synthetic or foreign scopes',()=>{
 const r=recorder();
 for(const patch of [{origin:'HTTP_ROLLING'},{origin:'SYNTHETIC'},{kind:'cache'},{run:'old'},{epoch:1},{worker:{}}])
  assert.throws(()=>r.frame({...step(0),...patch}));
 r.frame(step(0));assert.throws(()=>r.frame(step(0)));assert.throws(()=>r.frame(step(2)));
});
test('rejects incomplete, duplicate or malformed map evidence',()=>{
 for(const h of [[h1,h1],[h1.replace('12000000','12480000')],[h1.replace('32768','32769')],[h1.replace(/16$/,'17')]])
  assert.throws(()=>first().frame(step(25,h)));
 assert.throws(()=>first().frame({...step(25,[h1]),h:[]}));
});
test('requires exact observed OFF and successful process exit',()=>{
 assert.throws(()=>recorder().close(close(0)));
 for(const patch of [{off:'OFF 1 2'},{off:'OFF 00 00'},{exitCode:1},{origin:'SYNTHETIC'},{worker:{}}]){
  const r=recorder();r.stopRequested();
  assert.throws(()=>r.frame(step(0)));assert.throws(()=>r.close(close(0,patch)));
  assert.throws(()=>r.close(close(0)));
 }
 const a=recorder();a.abort();assert.throws(()=>a.frame(step(0)));
});
