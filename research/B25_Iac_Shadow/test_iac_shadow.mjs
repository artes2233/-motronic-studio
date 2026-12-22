import assert from 'node:assert/strict'
import {makeIacShadow} from './iac_shadow.mjs'
const run='9'.repeat(32)
const config={run,polarity:1,reference2:.51,reference3:.49,valveRest:.5,valveGain:.9,valveTauSec:.14,
 airRangeKgH:10,torquePerKgH:2,viscousNmPerRadS:.28,inertiaKgM2:.18,referenceRpm:840,maxAgeTicks:0}
const ticks=480000
function fixture(slot,d2=.51,d3=.49){
 const scope={run,slot,nativeStart:slot*ticks,nativeEnd:(slot+1)*ticks,nativeHz:12000000}
 const chan=d=>({initial:0,final:0,highTicks:Math.round(ticks*d),camRise:1,camFall:1,directRise:0,directFall:0})
 return {source:'B25_VM',run,done:false,frame:{slot,nativeTick:scope.nativeEnd},
  mapEvidence:{...scope,schema:'studio-v2-map-evidence/v1',kind:'window',epoch:1,semantics:'last-read-per-map-per-slot',hits:[]},
  iacEvidence:{...scope,schema:'studio-v2-b25-iac/v1',source:'STOCK_B25_VM_IOS0',hso2:chan(d2),hso3:chan(d3)}}
}
const valid=fixture(0,.65,.35)
assert.throws(()=>makeIacShadow({...config,polarity:undefined}))
for(const alter of [
 v=>null,v=>({...v,run:'8'.repeat(32)}),v=>({...v,source:'M50_MODEL'}),v=>({...v,done:true}),v=>({...v,frame:null}),
 v=>({...v,frame:{...v.frame,nativeTick:479999}}),v=>({...v,iacEvidence:null}),
 v=>({...v,iacEvidence:{...v.iacEvidence,run:'8'.repeat(32)}}),
 v=>({...v,iacEvidence:{...v.iacEvidence,nativeHz:8000000}}),
 v=>({...v,iacEvidence:{...v.iacEvidence,hso2:{...v.iacEvidence.hso2,highTicks:480001}}}),
 v=>({...v,iacEvidence:{...v.iacEvidence,hso3:{...v.iacEvidence.hso3,camFall:0}}}),
]){
 const m=makeIacShadow(config)
 assert.equal(m.step(alter(valid),ticks,0).output,null)
 assert.equal(m.step(fixture(1),2*ticks,0).output.valve,config.valveRest)
}
for(const t of [ticks-1,ticks+1])assert.equal(makeIacShadow(config).step(valid,t,0).status,'NONCURRENT_WINDOW')
const gap=makeIacShadow(config)
assert.ok(gap.step(valid,ticks,0).output.valve>.5)
assert.equal(gap.step(fixture(2),3*ticks,0).status,'WINDOW_DISCONTINUITY')
assert.equal(gap.step(fixture(3),4*ticks,0).output.valve,.5)
assert.equal(gap.step(fixture(3),4*ticks,0).status,'NONMONOTONIC_CLOCK')
assert.equal(gap.step(fixture(3),5*ticks,0).status,'NONCURRENT_WINDOW')
assert.equal(gap.step(fixture(5),6*ticks,0).output.valve,.5)
const slack=makeIacShadow({...config,maxAgeTicks:30})
assert.equal(slack.step(valid,ticks,0).status,'MODELED')
assert.equal(slack.step(null,ticks+1,0).status,'NO_CURRENT_RUN')
for(const dt of [2,3,4])assert.equal(slack.step(valid,ticks+dt,0).status,'NONCURRENT_WINDOW')
assert.equal(slack.step(fixture(1),2*ticks+5,0).output.valve,config.valveRest)
function sim({polarity=1,failure='none',feedback=true}={}){
 const m=makeIacShadow({...config,polarity});let rpm=840
 let loadedMin=Infinity,loadedFinal,recovered
 for(let k=0;k<250;k++){
  const on=k>=50&&k<150, load=on?2:0
  // Toy P controller using preceding model RPM; receipts entirely synthetic.
  const s=feedback?Math.max(-.40,Math.min(.40,polarity*(840-rpm)*.0045)):0
  const v=fixture(k,.51+s/2,.49-s/2)
  const res=m.step(v,(k+1)*ticks,load,on?failure:'none')
  assert.equal(res.status,'MODELED');rpm=res.output.rpm
  if(on)loadedMin=Math.min(loadedMin,rpm)
  if(k===149)loadedFinal=rpm
  if(k===249)recovered=rpm
 }
 return {loadedMin,loadedFinal,recovered}
}
const fixed=sim({feedback:false}),closed=sim(),lost2=sim({failure:'drop-hso2'}),lost3=sim({failure:'drop-hso3'})
assert.ok(closed.loadedFinal>fixed.loadedFinal+5)
assert.ok(lost2.loadedFinal<closed.loadedFinal-10)
assert.ok(lost3.loadedFinal>closed.loadedFinal+10)
assert.ok(Object.values({fixed,closed,lost2,lost3}).every(r=>Math.abs(r.recovered-840)<1))
const one=(polarity,failure)=>makeIacShadow({...config,polarity}).step(valid,ticks,0,failure).output.valve
assert.ok(one(1,'drop-hso2')<one(1,'none')&&one(-1,'drop-hso2')>one(-1,'none'))
console.log(JSON.stringify({scope:'SYNTHETIC_SHADOW_NOT_OEM',fixed,closed,lost2,lost3},null,2))
