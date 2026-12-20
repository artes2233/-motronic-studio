import assert from 'node:assert/strict';
import { assess } from './assess.mjs';
const p={period:.25,jitter:.04,baseline:1,load:1,recovery:1,band:15,onset:20,settle:.5};
const a={engine:'M50B25',firmware:'fixture',run:'A',capture:'ca',receipt:'ra',split:'calibration',channel:'RPM_ACTUAL_MEASURED',timebase:'monotonic_elapsed_s',units:'rpm',step:1,release:2,samples:[800,805,795,800,800,770,755,760,775,799,803,801,800].map((rpm,i)=>({rpm,t:i*.25}))};
const b={...a,run:'B',capture:'cb',receipt:'rb',split:'holdout'};
const auth=r=>[a,b].some(q=>JSON.stringify(r)===JSON.stringify(q));
const checks=[];
function test(name, f){f();checks.push(name)}
test('synthetic positive',()=>{const r=assess(p,[a,b],auth);for(const x of r)assert.deepEqual([x.status,x.idle_rpm,x.drop_rpm,x.onset_s,x.return_s,x.idle_spread_rpm],['METRICS_ONLY',800,45,.25,.25,10])});
for(const channel of ['RPM_MODEL_COMPUTED','RPM_TARGET'])test(channel,()=>assert.throws(()=>assess(p,[a,{...b,channel}],auth),/PROVENANCE/));
test('self-issued receipt',()=>assert.throws(()=>assess(p,[a,{...b,receipt:'self-issued'}],auth),/UNVERIFIED_MEASUREMENT/));
test('same capture',()=>assert.throws(()=>assess(p,[a,{...b,capture:a.capture}],auth),/PROVENANCE/));
test('extra field',()=>assert.throws(()=>assess(p,[a,{...b,notes:'fixture'}],auth),/PROVENANCE/));
const fakeOnly=()=>true;
test('wrong markers',()=>assert.equal(assess(p,[{...a,step:2.25,release:3.25},b],fakeOnly)[0].status,'INSUFFICIENT_TIMING'));
function gaps(name,samples,g,j){test(name,()=>{const x=assess(p,[{...a,samples},b],fakeOnly)[0];assert.deepEqual([x.status,x.gaps,x.jitter],['INSUFFICIENT_TIMING',g,j])})}
gaps('one missing sample',a.samples.filter((_,i)=>i!==6),1,0);
gaps('wrong time scale',a.samples.map(s=>({...s,t:s.t*.7})),0,12);
gaps('sample jitter',a.samples.map((s,i)=>i===5?{...s,t:s.t+.05}:s),0,2);
console.log(JSON.stringify({status:'PASS_SYNTHETIC_ONLY',passed:checks.length,checks,real_runs:0}));
