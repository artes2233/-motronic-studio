'use strict'
const assert=require('node:assert/strict'),fs=require('node:fs'),ts=require('../editor/node_modules/typescript')
function load(f,deps={}){
 const src=fs.readFileSync(require('node:path').join(__dirname,'../editor/src',f+'.ts'),'utf8')
 const code=ts.transpileModule(src,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2021}}).outputText,e={}
 new Function('exports','require',code)(e,k=>{assert.ok(k in deps);return deps[k]});return e
}
const {prepare,advanceLifecycle}=load('startLifecycle',{'./torqueBalance':load('torqueBalance'),'./idleFeedback':load('idleFeedback'),'./thermalBalance':load('thermalBalance',{'./thermalCore':load('thermalCore'),'./torqueBalance':load('torqueBalance')})})
const drive={ignition:true,starter:true,fuel:true,spark:true}
function step(s,i,t){return advanceLifecycle(s,i,t)}
function trial(c,t){
 let s=prepare({coolantC:c,intakeC:t})
 assert.equal(s.rpm,0);assert.equal(s.coolantC,c);assert.equal(s.intakeC,t);assert.equal(s.firstFireS,null)
 const seen=new Set(['stopped']),samples=[],milestones=[.1,.5,1,2,5,10,60,180,600]
 for(let n=1;n<=12000;n++){
   s=step(s,{...drive,starter:n<=40},.05);seen.add(s.stage)
   if(milestones.includes(n/20))samples.push({t:n/20,rpm:+s.rpm.toFixed(1),clt:+s.coolantC.toFixed(2),starter:s.starter,stage:s.stage})
 }
 assert.ok(seen.has('cranking')&&seen.has('first-fire')&&seen.has('running'))
 assert.ok(s.firstFireS>.1&&s.firstFireS<2);assert.ok(s.rpm>430&&s.fires>0);assert.equal(s.source,'LIFECYCLE_MODEL')
 const cut=step(s,{...drive,starter:false,ignition:false},.1)
 assert.ok(cut.rpm>0&&cut.rpm<s.rpm);assert.equal(cut.stage,'coasting')
 const stopped=step(cut,{...drive,starter:false,ignition:false},15)
 assert.equal(stopped.rpm,0);assert.equal(stopped.fires,s.fires);assert.equal(stopped.stage,'stopped')
 return {firstFire:+s.firstFireS.toFixed(3),samples}
}
const cold=trial(-20,-20),warm=trial(82,20)
assert.ok(cold.firstFire>warm.firstFire);assert.ok(cold.samples.at(-1).clt>cold.samples[0].clt)
assert.deepEqual(trial(-20,-20),cold)
for(const x of ['fuel','spark']){
 let s=prepare({coolantC:-20,intakeC:-20});const input={...drive,[x]:false}
 s=step(s,input,2);assert.ok(s.rpm>0);assert.equal(s.fires,0);assert.equal(s.stage,'cranking')
 s=step(s,input,10);assert.equal(s.rpm,0);assert.equal(s.stage,'failed');assert.equal(s.fires,0);assert.equal(s.starter,false)
 s=step(s,{...input,starter:false},.05);s=step(s,drive,2)
 assert.ok(s.fires>0&&s.rpm>430)
}
const noStarter=step(prepare({coolantC:-20,intakeC:-20}),{...drive,starter:false},10)
assert.equal(noStarter.rpm,0);assert.equal(noStarter.fires,0);assert.equal(noStarter.coolantC,-20)
for(const invalid of [NaN,111,-41,Infinity])assert.throws(()=>prepare({coolantC:invalid,intakeC:10}))
assert.throws(()=>step(noStarter,drive,.001))
console.log(JSON.stringify({scope:'deterministic standalone lifecycle, not a stock ECU test',cold,warm},null,2))
