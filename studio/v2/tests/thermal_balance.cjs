'use strict'
const assert=require('node:assert/strict'),fs=require('node:fs'),ts=require('../editor/node_modules/typescript')
const resolve=f=>require('node:path').join(__dirname,'../editor/src',f+'.ts')
function load(f,deps={}){
 const code=ts.transpileModule(fs.readFileSync(resolve(f),'utf8'),{
  compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2021}}).outputText,e={}
 new Function('exports','require',code)(e,k=>{assert.ok(k in deps,'unexpected dependency '+k);return deps[k]});return e
}
const torque=load('torqueBalance'),thermal=load('thermalBalance',{'./thermalCore':load('thermalCore'),'./torqueBalance':torque})
const {prepare,advanceLifecycle}=load('startLifecycle',{'./torqueBalance':torque,'./idleFeedback':load('idleFeedback'),'./thermalBalance':thermal})
const live={ignition:true,starter:false,fuel:true,spark:true,idleMode:'hso3-opens',accessoryNm:0}
const parked={...live,ignition:false}
function verify(s){
 const x=s.thermal
 assert.equal(s.coolantC,x.coolantC)
 assert.ok(Math.abs(x.balanceErrorJ)<1e-4,'storage energy does not close: '+x.balanceErrorJ)
 assert.ok(Math.abs(x.releasedFuelJ-x.combustionHeatJ-x.shaftCombustionJ-x.unmodeledCombustionLossJ)<1e-4,
  'fuel/heat/work split does not close')
}
function step(s,i,t){s=advanceLifecycle(s,i,t);verify(s);return s}
const round=(x,n=3)=>+x.toFixed(n)
const point=s=>({t:round(s.timeS),stage:s.stage,rpm:round(s.rpm,1),target:s.idle?.targetRpm==null?null:round(s.idle.targetRpm,1),
 iacSource:s.idle?.source??null,iacOpenPct:s.idle?round(s.idle.opening*100,2):null,tempSource:s.thermal.profile,
 cltC:round(s.coolantC),iatC:s.intakeC,ambientC:s.thermal.ambientC,metalC:round(s.thermal.metalC),radiatorC:round(s.thermal.radiatorC),
 thermPct:round(s.thermal.thermostat*100,2),fan:s.thermal.fan,radiatorW:round(s.thermal.radiatorFlowW,1),
 heatKJ:round(s.thermal.combustionHeatJ/1000,2),ambientKJ:round(s.thermal.surroundingsJ/1000,2),netJ:round(s.thermal.storedDeltaJ,2),
 thermalErrorJ:round(s.thermal.balanceErrorJ,8),rpmLoadNm:s.idle?.accessoryNm??0})

const cold=prepare({coolantC:-20,intakeC:-20}),hot=prepare({coolantC:82,intakeC:20})
for(const [k,v] of Object.entries({cold,hot})){
 assert.equal(v.rpm,0);assert.equal(v.fires,0);assert.equal(v.thermal.storedDeltaJ,0)
 assert.equal(step(v,live,.1).rpm,0,k+' no starter must not spin')
}
for(const missing of ['fuel','spark']){
 const bad=step(cold,{...live,starter:true,[missing]:false},12)
 assert.equal(bad.rpm,0);assert.equal(bad.fires,0);assert.equal(bad.stage,'failed')
 assert.equal(bad.firstFireS,null);assert.equal(bad.thermal.combustionHeatJ,0)
 assert.ok(bad.thermal.frictionHeatJ>0);assert.equal(bad.idle.enabled,false)
}
const cr=step(cold,{...live,starter:true},.1)
assert.equal(cr.stage,'cranking');assert.ok(cr.rpm>0&&cr.rpm<250)
assert.equal(cr.thermal.combustionHeatJ,0)
let s=step(cr,{...live,starter:true},1.9);assert.ok(s.firstFireS>.1&&s.firstFireS<2)
const coldFire=s.firstFireS
assert.ok(s.rpm>450&&s.rpm<1250&&s.thermal.combustionHeatJ>0&&s.intakeC===-20)
const warmup=[point(cr),point(s)];let firstWork=null,firstOpen=null,reached=null
s=step(s,live,8);warmup.push(point(s))
for(let n=1;n<=64;n++){
 s=step(s,live,60)
 if(!firstOpen&&s.thermal.thermostat>.005)firstOpen=point(s)
 if(!firstWork&&s.coolantC>=80)firstWork=point(s)
 if(!reached&&s.coolantC>=83&&s.thermal.thermostat>.18)reached=point(s)
 if(n%8===0)warmup.push(point(s))
}
assert.ok(firstOpen&&firstWork&&reached&&s.coolantC>82&&s.coolantC<94)
assert.ok(s.thermal.radiatorC>-10&&s.thermal.radiatorFlowW>300)
assert.ok(s.rpm<750&&s.rpm>550&&s.idle.enabled)
assert.ok(warmup[2].rpm>warmup.at(-1).rpm+200)
const running=s
const stopped=step(running,parked,20)
assert.equal(stopped.rpm,0)
assert.equal(stopped.fires,running.fires)
assert.equal(stopped.thermal.releasedFuelJ,running.thermal.releasedFuelJ)
assert.notEqual(stopped.thermal.coolantC,running.thermal.coolantC)
let cool=stopped
for(let n=0;n<25;n++)cool=step(cool,parked,60)
assert.equal(cool.rpm,0);assert.ok(cool.thermal.storedDeltaJ<stopped.thermal.storedDeltaJ)
assert.ok(cool.coolantC<stopped.coolantC-5&&cool.thermal.thermostat<stopped.thermal.thermostat)
const restart=step(cool,{...live,starter:true},2)
assert.ok(restart.firstFireS>cool.timeS&&restart.firstFireS<=cool.timeS+2)
assert.ok(restart.firstFireS-cool.timeS<coldFire)
assert.ok(restart.thermal.initialJ===cool.thermal.initialJ&&restart.coolantC>40)

const warm=step(step(hot,{...live,starter:true},2),live,8)
let loaded=warm;let min=warm.rpm
for(let n=0;n<200;n++){loaded=step(loaded,{...live,accessoryNm:7},.05);min=Math.min(min,loaded.rpm)}
assert.ok(min<warm.rpm-35&&Math.abs(loaded.rpm-loaded.idle.targetRpm)<16)
assert.ok(loaded.idle.bypassGs>warm.idle.bypassGs)
const sham=step(warm,live,10)
assert.ok(loaded.thermal.combustionHeatJ>sham.thermal.combustionHeatJ,'load must change supplied heat, not rewrite temperature or speed')
const released=step(loaded,live,10)
assert.ok(Math.abs(released.rpm-released.idle.targetRpm)<16&&released.idle.bypassGs<loaded.idle.bypassGs)

const ia=prepare({coolantC:55,intakeC:-20,ambientC:20}),ib=prepare({coolantC:55,intakeC:40,ambientC:20})
assert.equal(ia.thermal.ambientC,ib.thermal.ambientC)
assert.deepEqual(step(ia,parked,15).thermal,step(ib,parked,15).thermal)
const densityTest={...live,starter:true,idleMode:'fixed'}
const i1=step(ia,densityTest,2),i2=step(ib,densityTest,2)
assert.ok(i1.idle.meteredGs>i2.idle.meteredGs);assert.ok(i1.thermal.combustionHeatJ>i2.thermal.combustionHeatJ)
const t0=thermal.prepareThermal(96,35),off={rpm:0,airG:0,fuelG:0,combustionWorkJ:0,frictionWorkJ:0}
let t=t0;for(let n=0;n<200;n++)t=thermal.stepThermal(t,off,.05)
assert.ok(t.fan&&t.thermostat>.8)
for(let n=0;n<90000;n++)t=thermal.stepThermal(t,off,.05)
assert.ok(!t.fan&&t.thermostat<.2)
assert.throws(()=>thermal.stepThermal(t,{...off,combustionWorkJ:1},.05))
// Same vector as the isolated C# ledger. No fuel/air, even tiny positive work is nonphysical.
assert.throws(()=>thermal.stepThermal(t,{...off,combustionWorkJ:1e-8},.05))
const pulse=thermal.stepThermal(thermal.prepareThermal(20,20),{rpm:700,fuelG:1000/43000,airG:1,combustionWorkJ:320,frictionWorkJ:30},.01)
assert(Math.abs(pulse.storedDeltaJ-515)<1e-8&&Math.abs(pulse.balanceErrorJ)<1e-8)
assert(Math.abs((pulse.metalC-20)*32000-395)<1e-8&&Math.abs((pulse.coolantC-20)*28000-120)<1e-8)
assert.equal(running.idle?.source,'MODEL_IDLE_LOOP');assert.equal(running.thermal.profile,'MODEL_THERMAL_3NODE_V1')
console.log(JSON.stringify({source:'MODEL_ONLY',profile:thermal.thermalHypothesis.id,coldFirstFireS:round(coldFire),warmFirstFireS:round(warm.firstFireS),
 firstOpen,firstWork,reached,warmup,parked:[point(running),point(stopped),point(cool)],
 hotRestart:{delayS:round(restart.firstFireS-cool.timeS),...point(restart)},
 generator:{minRpm:round(min,1),before:point(warm),loaded:point(loaded),sham:point(sham),released:point(released)},
 independentIAT:[point(i1),point(i2)]},null,2))
