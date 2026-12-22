'use strict'
const assert=require('node:assert/strict'),fs=require('node:fs'),ts=require('../editor/node_modules/typescript')
function load(f,deps={}){
 const src=fs.readFileSync(require('node:path').join(__dirname,'../editor/src',f+'.ts'),'utf8')
 const code=ts.transpileModule(src,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2021}}).outputText,e={}
 new Function('exports','require',code)(e,k=>{assert.ok(k in deps);return deps[k]});return e
}
const idle=load('idleFeedback')
const {prepare,advanceLifecycle}=load('startLifecycle',{'./torqueBalance':load('torqueBalance'),'./idleFeedback':idle,'./thermalBalance':load('thermalBalance',{'./thermalCore':load('thermalCore'),'./torqueBalance':load('torqueBalance')})})
const drive={ignition:true,starter:false,fuel:true,spark:true}
function trial(c,t,mode,loadStep=false,missing=null,seconds=40){
 let s=prepare({coolantC:c,intakeC:t}),rows=[]
 for(let n=1;n<=seconds*20;n++){
  s=advanceLifecycle(s,{...drive,starter:n<=40||!!missing,idleMode:mode,
   ...(missing?{[missing]:false}:{}),accessoryNm:loadStep&&n>200&&n<=440?7:0},.05)
  assert.equal(s.idle.meteredGs,s.idle.bypassGs+s.idle.throttleGs)
  for(const v of [s.idle.hso2High,s.idle.hso3High,s.idle.opening])assert.ok(v>=0&&v<=1)
  rows.push(s)
 }
 const snapshots=seconds>=34?[.1,.5,.8,1,2,9.95,10.0,10.05,10.1,10.2,10.5,11,12,15,20,22,22.05,22.1,22.5,24,30,34].map(t=>{
  const x=rows[Math.round(t*20)-1],q=n=>+n.toFixed(4)
  return {t,rpm:q(x.rpm),stage:x.stage,cltC:q(x.coolantC),hso2Pct:q(x.idle.hso2High*100),hso3Pct:q(x.idle.hso3High*100),
    bypassGs:q(x.idle.bypassGs),mafGs:q(x.idle.mafSensedGs),accessoryNm:x.idle.accessoryNm,
    combustionNm:q(x.combustionNm),netNm:q(x.shaftNm)}
 }):[]
 const report=(s,e)=>{
  const r=rows.slice(s*20,e*20),mean=f=>r.reduce((a,x)=>a+f(x),0)/r.length
  const q=n=>+n.toFixed(3)
  return {meanRpm:q(mean(x=>x.rpm)),minRpm:q(Math.min(...r.map(x=>x.rpm))),
   targetRpm:r.at(-1).idle.targetRpm===null?null:q(mean(x=>x.idle.targetRpm)),
   cltC:q(mean(x=>x.coolantC)),bypassGs:q(mean(x=>x.idle.bypassGs)),mafGs:q(mean(x=>x.idle.mafSensedGs)),
   hso2Pct:q(mean(x=>x.idle.hso2High)*100),hso3Pct:q(mean(x=>x.idle.hso3High)*100),
   valvePct:q(mean(x=>x.idle.opening)*100),generatorNm:r.at(-1).idle.accessoryNm}
 }
 return {firstFireS:s.firstFireS===null?null:+s.firstFireS.toFixed(3),
   transition:seconds<34?null:{pre:report(8,10),entry:report(10,11),loaded:report(18,22),recovery:report(30,34)},
   last:report(seconds-2,seconds),snapshots,stage:s.stage,fires:s.fires}
}
const out={}
for(const [k,c,t] of [['cold',-20,-20],['warm',82,20]]){
 const a=trial(c,t,'fixed',true),b=trial(c,t,'hso3-opens',true),b0=trial(c,t,'hso3-opens')
 assert.equal(a.firstFireS,b.firstFireS);assert.ok(b.firstFireS>.1)
 assert.equal(a.transition.pre.valvePct,50)
 assert.equal(a.transition.pre.targetRpm,null)
 assert.ok(Math.abs(b.transition.pre.meanRpm-b.transition.pre.targetRpm)<20)
 assert.ok(b.transition.entry.minRpm<b.transition.pre.minRpm)
 assert.ok(b.transition.loaded.valvePct>b.transition.pre.valvePct)
 assert.ok(b.transition.loaded.hso2Pct<b.transition.pre.hso2Pct)
 assert.ok(b.transition.loaded.hso3Pct>b.transition.pre.hso3Pct)
 assert.ok(b.transition.loaded.mafGs>b.transition.pre.mafGs)
 assert.ok(Math.abs(b.transition.loaded.meanRpm-b.transition.loaded.targetRpm)<20)
 assert.ok(Math.abs(b.transition.recovery.meanRpm-b0.transition.recovery.meanRpm)<25)
 assert.ok(b.transition.recovery.bypassGs<b.transition.loaded.bypassGs)
 assert.ok(a.transition.pre.meanRpm-a.transition.loaded.meanRpm>70)
 out[k]={fixed:a,feedback:b,noStep:b0}
}
const coldLong=trial(-20,-20,'hso3-opens',false,null,600)
assert.ok(coldLong.last.cltC>-10&&coldLong.last.targetRpm<950)
assert.ok(coldLong.last.meanRpm<out.cold.feedback.transition.pre.meanRpm-25)
const coldLongFixed=trial(-20,-20,'fixed',false,null,600)
assert.equal(coldLongFixed.firstFireS,coldLong.firstFireS)
assert.ok(coldLongFixed.last.meanRpm>out.cold.fixed.transition.pre.meanRpm)
out.coldLong=coldLong
out.coldLongFixed=coldLongFixed
for(const m of ['fuel','spark']){
 const x=trial(-20,-20,'hso3-opens',false,m,12)
 assert.equal(x.firstFireS,null);assert.equal(x.stage,'failed');assert.equal(x.fires,0);assert.equal(x.last.meanRpm,0);assert.equal(x.last.targetRpm,null)
 out['missing_'+m]=x
}
assert.throws(()=>advanceLifecycle(prepare({coolantC:82,intakeC:20}),{...drive,accessoryNm:-1},.05))
assert.throws(()=>advanceLifecycle(prepare({coolantC:82,intakeC:20}),{...drive,accessoryNm:13},.05))
const normal=idle.stepIdle(idle.prepareIdle(),'hso3-opens',530,82,20,true,0,.1)
const inverse=idle.stepIdle(idle.prepareIdle(),'hso2-opens',530,82,20,true,0,.1)
assert.ok(normal.mafSensedGs>0&&normal.mafSensedGs<normal.meteredGs)
assert.equal(normal.hso3High,inverse.hso3High);assert.equal(normal.hso2High,inverse.hso2High)
assert.ok(normal.opening>.5&&inverse.opening<.5&&normal.meteredGs>inverse.meteredGs)
out.inverseSameCommand={openingPlus:normal.opening,openingMinus:inverse.opening}
console.log(JSON.stringify({source:'MODEL_ONLY',...out},null,2))
