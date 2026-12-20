import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {loadVerifiedTimeline} from '../dist/timeline.js';
const bytes=readFileSync(new URL('../dist/adc-fixture.json',import.meta.url));
const data=JSON.parse(bytes);let checks=0;
const eq=(a,b)=>{assert.deepEqual(a,b);checks++;};
for(const run of ['base','aba']){
 const timeline=await loadVerifiedTimeline(bytes,run),r=data.runs[run];
 eq(timeline.provenance.runId,run);eq(timeline.provenance.adcSha,r.adcSha);
 for(let ch=0;ch<8;ch++){
  const req=r.requests[ch],samples=r.samples[ch];
  // Independent linear oracle at every observed sample and every request boundary.
  const ticks=new Set([0,r.endTick,...req.flatMap(q=>[q[0]-1,q[0],q[0]+1]),...samples.flatMap(s=>[s[0]-1,s[0],s[0]+1])]);
  for(const t of ticks){if(t<0||t>r.endTick)continue;
   let q=req.filter(x=>x[0]<=t).at(-1),s=samples.filter(x=>x[0]<=t).at(-1),first=samples.find(x=>x[0]>q[0]&&x[0]<=t);
   const v=timeline.at(ch,t);
   eq([v.requested.tick,v.requested.raw10,v.requested.tapeRow],q);
   eq(v.lastSample?[v.lastSample.tick,v.lastSample.raw10,v.lastSample.pc,v.lastSample.command,v.lastSample.selector,v.lastSample.adcRow]:undefined,s);
   eq(v.lastSample?.ageTicks,s?t-s[0]:undefined);
   eq(v.firstSampleAfterRequest?.tick,first?.[0]);
   let expected='OBSERVED_MATCH';if(!samples.length)expected='NO_SAMPLE_IN_CAPTURE';else if(!s||s[0]<q[0])expected='AWAITING_SAMPLE';else if(s[0]===q[0])expected='SAME_TICK_ORDER_UNKNOWN';else if(s[1]!==q[1])expected='OBSERVED_MISMATCH';
   eq(v.state,expected);eq([v.applyTick,v.publicationTick,v.consumerTick],[null,null,null]);
  }
 }
 eq(timeline.allAt(0).length,8);eq(timeline.at(1,r.endTick).state,'NO_SAMPLE_IN_CAPTURE');
 for(const [ch,t] of [[-1,0],[8,0],[0,-1],[0,r.endTick+1],[0,NaN],[0,0.5]]){assert.throws(()=>timeline.at(ch,t));checks++;}
}
const a=await loadVerifiedTimeline(bytes,'aba'),b=await loadVerifiedTimeline(bytes,'base');
for(const [tick,raw,first] of [[12000000,800,12007432],[24000000,400,24007438]]){
 eq(a.at(0,tick).state,'AWAITING_SAMPLE');eq(a.at(0,tick).requested.raw10,raw);eq(a.at(0,first-1).state,'AWAITING_SAMPLE');eq(a.at(0,first).state,'OBSERVED_MATCH');eq(a.at(0,first).lastSample.raw10,raw);eq(a.at(0,first).firstSampleAfterRequest.delayTicks,first-tick);eq(b.at(0,first).lastSample.raw10,400);
}
let detached=a.at(0,12007432);detached.lastSample.raw10=0;eq(a.at(0,12007432).lastSample.raw10,800);
const bad=Buffer.from(bytes);bad[100]^=1;await assert.rejects(loadVerifiedTimeline(bad,'aba'),/SHA mismatch/);checks++;
await assert.rejects(loadVerifiedTimeline(bytes,'other'),/unknown run/);checks++;
await assert.rejects(loadVerifiedTimeline(bytes.subarray(0,100),'base'),/SHA mismatch/);checks++;
await assert.rejects(loadVerifiedTimeline(new Uint8Array(2000001),'base'),/size limit/);checks++;
// Verify no cross-run state leakage when moving cursor backward or switching instances.
eq(a.at(0,12007432).lastSample.raw10,800);eq(b.at(0,12007432).lastSample.raw10,400);eq(a.at(0,0).lastSample,null);
console.log(JSON.stringify({status:'PASS',assertions:checks,node:process.version,negative_tests:16,scope:'archived offline playback; no new VM'},null,2));
