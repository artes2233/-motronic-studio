import test from 'node:test';
import assert from 'node:assert/strict';
import {LiveAutoTune,analogConversion,defaultTarget} from './live-autotune.mjs';
import {proposeOffline} from './offline-autotune.mjs';
const frame=(timeMs,extra={})=>({runId:'test',source:'ZEROCAL_AA55',timeMs,rpm:2500,load:40,throttle:25,coolant:85,running:true,fuelCut:false,misfire:false,closedLoop:false,narrowbandVolts:.7,...extra});
function fixture({source='ZEROCAL_AA55',target=defaultTarget(),options={}}={}){
 return new LiveAutoTune({runId:'test',source,target,options:{delayMs:200,settleMs:200,...options}});
}
function measure(s,t,value=1.05,extra={}){return s.measurement({session:'fake',source:s.source==='VIRTUAL_BENCH'?'SYNTHETIC_WIDEBAND':'AEM_30_0300_SERIAL',quality:'VALID',lambda:value,receivedMs:t,sequence:t+1,...extra},t);}
function fill(s,change={}){for(let t=0;t<=2000;t+=100)s.frame(frame(t,{source:s.source,...change}));for(let t=500;t<1800;t+=100)measure(s,t);return s.report();}
const active=r=>r.cells.find(c=>c.samples);
test('live per-cell proposals use shared offline math without applying',()=>{
 const s=fixture(),r=fill(s),c=active(r);assert.equal(r.mode,'LIVE_REVIEW');assert.equal(r.applied,false);assert.equal(c.status,'PROPOSAL_ONLY');assert.ok(Math.abs(c.correctionPct-5)<1e-8);assert.equal(c.samples,13);assert.equal(s.exportLog().frames[0].narrowbandVolts,.7);
 const p=s.preview(c.cell);assert.equal(p.applied,false);assert.ok(Math.abs(p.predictedLambda-1)<1e-9);
});
test('minimum samples and spacing are enforced',()=>{const s=fixture({options:{minSamples:6}});for(let t=0;t<=1200;t+=100)s.frame(frame(t));[500,510,600,700].forEach(t=>measure(s,t));const r=s.report();assert.equal(active(r).correctionPct,null);assert.equal(r.exclusionCounts.CORRELATED_SAMPLE,1);});
for(const [name,fields,reason] of [
 ['coolant',{coolant:60},'WARMUP'],['decel',{fuelCut:true},'FUEL_CUT'],['stopped',{running:false},'START_OR_STOP'],
 ['misfire',{misfire:true},'MISFIRE'],['closed loop',{closedLoop:true},'ACTIVE_FUEL_FEEDBACK']
])test('filter '+name,()=>{const r=fill(fixture(),fields);assert.equal(r.accepted,0);assert.equal(r.exclusionCounts[reason],13);});
test('throttle and load transients reject the delayed measurement',()=>{
 for(const key of ['throttle','load']){const s=fixture({options:{settleMs:0}});s.frame(frame(0));s.frame(frame(500,{[key]:40+20}));measure(s,400);assert.equal(s.report().exclusionCounts.TRANSIENT,1);}
});
test('lag moves measurement back to the originating cell',()=>{
 const s=fixture({options:{settleMs:0}});for(let t=0;t<=1000;t+=100)s.frame(frame(t,{load:t<500?20:40}));measure(s,550);const r=s.report();assert.equal(active(r).cell,'1:2');
});
test('missing windows do not hold last operation state',()=>{const s=fixture();s.frame(frame(0));s.frame(frame(2000));measure(s,800);assert.equal(s.report().exclusionCounts.NO_SINGLE_ALIGNED_WINDOW,1);});
test('foreign run, source, clock ordering and invalid telemetry fail closed',()=>{
 for(const f of [frame(0,{runId:'other'}),frame(0,{source:'B25_VM'}),frame(0,{rpm:NaN}),frame(0,{narrowbandVolts:8})])assert.throws(()=>fixture().frame(f));
 const s=fixture();s.frame(frame(100));assert.throws(()=>s.frame(frame(100)));assert.throws(()=>s.frame(frame(99)));
});
test('sensor quality, age, future clock, source and duplicate sequence rejected',()=>{
 const s=fixture();
 for(const extra of [{quality:'STALE'},{quality:'GARBAGE'},{lambda:NaN},{lambda:2.1},{source:'SYNTHETIC_WIDEBAND'},{session:''}])assert.equal(measure(s,500,1.05,extra),false);
 const sample={source:'AEM_30_0300_SERIAL',quality:'VALID',lambda:1,receivedMs:100,sequence:1,session:'fake'};
 assert.equal(s.measurement(sample,1101),false);assert.equal(s.measurement(sample,99),false);assert.equal(s.measurement(sample,1100),true);assert.equal(s.measurement(sample,1100),false);
});
test('reconnect discards old sensor accumulation',()=>{const s=fixture();fill(s);measure(s,1900,1.1,{session:'new'});assert.equal(s.measurements.length,1);assert.equal(active(s.report()).correctionPct,null);});
test('AFR targets require explicit conversion; invalid limits/maps rejected',()=>{
 const target=defaultTarget();target.unit='AFR';target.values=target.values.map(r=>r.map(()=>14.7));assert.equal(active(fill(fixture({target}))).targetLambda,1);
 for(const options of [{minSamples:1},{minCoolant:NaN},{delayMs:-1},{maxFrameGapMs:99999},{staleMs:0}])assert.throws(()=>fixture({options}));
 for(const mutate of [t=>t.rpm.reverse(),t=>t.values[0].pop(),t=>t.values[0][0]=99]){const t=defaultTarget();mutate(t);assert.throws(()=>fixture({target:t}));}
});
test('virtual bench stays synthetic and cannot consume physical sensor',()=>{const s=fixture({source:'VIRTUAL_BENCH'});const c=active(fill(s));assert.deepEqual(c.sources,['SYNTHETIC_WIDEBAND']);assert.equal(measure(s,1900,1.05,{source:'AEM_30_0300_SERIAL'}),false);assert.throws(()=>proposeOffline({mode:'LIVE_REVIEW'}));});
test('analog coefficients and readiness/error rails are explicit conversion only',()=>{
 const a=analogConversion(3);assert.ok(Math.abs(a.lambda-.9853)<1e-9);assert.ok(Math.abs(a.afrGasoline-14.4375)<1e-9);
 for(const v of [-1,0,.499,4.501,5,NaN,Infinity])assert.equal(analogConversion(v).lambda,null);assert.equal(analogConversion(.5).quality,'VALID');assert.equal(analogConversion(4.5).quality,'VALID');
});

test('logger reopens measured/synthetic lambda and separate O2 channels without interpolation',async()=>{
 const {createRequire}=await import('node:module');const {parse,at,segments}=createRequire(import.meta.url)('../../tools/datalogger/logger.js');
 const s=fixture();fill(s,{o2Integrator:123,narrowbandVolts:null});const doc=s.exportLog(),log=parse(JSON.stringify(doc));
 assert.equal(log.source,'WIDEBAND_LIVE');assert.ok(log.channels.some(c=>c.key==='o2Integrator'));assert.equal(log.samples.find(p=>p.vals.o2Integrator===123).vals.narrowbandV,null);
 assert.equal(at(log,.025),null);assert.ok(segments(log,'widebandLambda').length>0);
 const malformed=structuredClone(doc);malformed.measurements[0].source='SYNTHETIC_WIDEBAND';assert.throws(()=>parse(JSON.stringify(malformed)));
 const mixed=structuredClone(doc);mixed.frames[0].runId='foreign';assert.throws(()=>parse(JSON.stringify(mixed)));
 const volts=fixture();assert.throws(()=>volts.frame(frame(0,{o2Integrator:65536})));
});
test('logger never fills stale, invalid or missing sensor observations',async()=>{
 const {createRequire}=await import('node:module');const {parse}=createRequire(import.meta.url)('../../tools/datalogger/logger.js');
 const doc={schema:'motronic.wideband.log.v1',runId:'fake',timeUnit:'ms',clock:'HOST_MONOTONIC_MS',telemetrySource:'UNAVAILABLE',frames:[],measurements:[],rawReadings:[
  {source:'AEM_30_0300_SERIAL',observedMs:0,receivedMs:-1,quality:'NO_DATA',lambda:null,staleMs:1000},
  {source:'AEM_30_0300_SERIAL',observedMs:100,receivedMs:100,quality:'VALID',lambda:1.05,staleMs:1000},
  {source:'AEM_30_0300_SERIAL',observedMs:1200,receivedMs:100,quality:'STALE',lambda:null,staleMs:1000}]};
 const p=parse(JSON.stringify(doc));assert.equal(p.samples[2].vals.widebandLambda,null);
 doc.rawReadings[2].quality='VALID';doc.rawReadings[2].lambda=1.05;assert.throws(()=>parse(JSON.stringify(doc)));
});

// Exact detail shape KlineConnect.tsx emits for every accepted AA55 frame (PR #6).
const aa55=(timeMs,o2=300)=>({runId:'kline_run',timeMs,clockMs:timeMs+5,source:'ZEROCAL_AA55',rpm:null,load:null,throttle:null,coolant:null,
 running:null,fuelCut:null,misfire:null,closedLoop:null,narrowbandVolts:null,o2Integrator:o2,raw:Array.from({length:26},(_,i)=>i===16?o2&255:i===17?o2>>8:0),quality:'AA55_SUM8_RAW_UNITS_UNQUALIFIED'});
test('K-line AA55 RAW telemetry feeds the studio:telemetry AutoTune contract and blocks proposals',async()=>{
 const s=new LiveAutoTune({runId:'kline_run',source:'ZEROCAL_AA55'});
 for(let t=0;t<=2000;t+=100)s.frame(aa55(t,300+t/100));
 for(let t=500;t<1800;t+=100)measure(s,t,1.05);
 const r=s.report();
 assert.equal(s.frames.length,21);assert.equal(s.frames.at(-1).o2Integrator,320);
 assert.equal(r.accepted,0);assert.equal(r.exclusionCounts.UNKNOWN_STATE,13);
 assert.ok(r.cells.every(c=>c.status!=='PROPOSAL_ONLY'));assert.equal(r.applied,false);
 const {createRequire}=await import('node:module');const {parse}=createRequire(import.meta.url)('../../tools/datalogger/logger.js');
 const log=parse(JSON.stringify(s.exportLog()));assert.equal(log.source,'WIDEBAND_LIVE');
 const point=log.samples.find(p=>p.vals.o2Integrator===305);assert.ok(point);assert.equal(point.vals.rpm,null);assert.equal(point.vals.coolant,null);
 assert.throws(()=>s.frame({...aa55(2100),rpm:NaN}));assert.throws(()=>s.frame({...aa55(2200),coolant:200}));
});
test('mixed qualified and AA55-null frames never join into one proposal window',()=>{
 const s=fixture();for(let t=0;t<=2000;t+=100)s.frame(t===1000?{...aa55(t),runId:'test'}:frame(t));
 for(let t=500;t<1800;t+=100)measure(s,t);const r=s.report();
 assert.ok(r.exclusionCounts.UNKNOWN_STATE>=1);assert.ok(r.accepted<13);
});

test('unknown engine flags warn visibly but dimensioned steady samples remain eligible',()=>{
 const r=fill(fixture(),{running:null,fuelCut:null,closedLoop:null,misfire:null});
 assert.equal(r.accepted,13);assert.equal(active(r).status,'PROPOSAL_ONLY');
 assert.deepEqual(r.warnings.sort(),['UNKNOWN_closedLoop','UNKNOWN_fuelCut','UNKNOWN_misfire','UNKNOWN_running']);
});
test('available rpm/load/lambda exclude cranking and lean overrun even without flags',()=>{
 for(const [extra,lambda,reason] of [
  [{rpm:400,running:null},1.05,'CRANKING_RPM'],
  [{rpm:2500,load:0,running:null,fuelCut:null,closedLoop:null},1.4,'LIKELY_OVERRUN']
 ]){
  const s=fixture({target:{unit:'lambda',rpm:[0,400,2500],load:[0,40],values:[[1,1,1],[1,1,1]]}});
  for(let t=0;t<=2000;t+=100)s.frame(frame(t,extra));
  for(let t=500;t<1800;t+=100)measure(s,t,lambda);
  assert.equal(s.report().accepted,0);assert.equal(s.report().exclusionCounts[reason],13);
 }
});
