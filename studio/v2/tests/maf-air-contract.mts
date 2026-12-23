import assert from 'node:assert/strict'
import {stepV3Air} from '../editor/src/v3AirFilm.ts'
import {qualifyMeter,target011} from '../editor/src/mafCurveAudit.ts'
const dt=.01,p0=101325
function run(valve:number,t=20,rpm=850,throttle=0){
 let s=stepV3Air(null,rpm,throttle,valve,t,82,dt)
 for(let n=0;n<999;n++)s=stepV3Air(s,rpm,throttle,valve,t,82,dt)
 return s
}
const flow=[10,35,60].map(v=>run(v))
for(let i=0;i<3;i++){
 const r=flow[i];assert(Math.abs(r.freshGs-r.iacGs-r.throttleGs)<1e-12)
 assert(Math.abs(r.freshGs-r.cylinderGs)<1e-5)
 assert(Math.abs(r.freshGs-r.mafGs)<1e-5)
 if(i)assert(r.iacGs>flow[i-1].iacGs&&r.pressurePa>flow[i-1].pressurePa)
}
const mid=run(35),step=stepV3Air(mid,850,0,60,20,82,dt)
assert(step.mafGs>mid.mafGs&&step.mafGs<step.freshGs)
const boundary=run(35.00001);assert(Math.abs(boundary.mafGs-mid.mafGs)<1e-5)
const balance=()=>{
 let m=mid,totalIn=0,totalOut=0,worstG=0
 for(let i=0;i<250;i++){
  const x=stepV3Air(m,i<150?850:0,i>65&&i<100?8:0,i<65?60:25,20,82,dt)
  totalIn+=x.freshGs*dt;totalOut+=x.cylinderGs*dt;worstG=Math.max(worstG,Math.abs(x.residualG));m=x
 }
 const observed=1000*(m.massKg-mid.massKg)
 assert(Math.abs(totalIn-totalOut-observed)<1e-6&&worstG<1e-7);return {totalInG:totalIn,totalOutG:totalOut,storedChangeG:observed,worstG}
}
const zero=stepV3Air(null,0,0,0,20,82,dt)
assert.equal(stepV3Air(zero,0,100,100,20,82,dt).freshGs,0)
function gasAt(p:number){return {...zero,massKg:zero.massKg*p/p0,mafGs:0}}
const low=stepV3Air(gasAt(55000),0,0,35,20,82,.001),
 high=stepV3Air(gasAt(95000),0,0,35,20,82,.001)
assert(low.freshGs>high.freshGs&&high.freshGs>0)
const lowTemp=run(35,-20),highTemp=run(35,50);assert(lowTemp.freshGs>mid.freshGs&&mid.freshGs>highTemp.freshGs)
const tail=stepV3Air({...zero,mafGs:4},0,100,100,20,82,.025)
assert(Math.abs(tail.mafGs-4/Math.E)<1e-12)
for(const bad of [{massKg:NaN},{massKg:-1},{massKg:Infinity},{mafGs:-1},{mafGs:NaN}])assert.throws(()=>stepV3Air({...mid,...bad},850,0,35,20,82,dt),/V3_AIR_INVALID_HISTORY/)
assert.throws(()=>stepV3Air(mid,850,0,110,20,82,dt))
assert.equal(qualifyMeter(null,target011).status,'UNKNOWN')
const pt=(q:number,id:string,run:string)=>({id,run,flowGs:q,voltage:1+.025*q})
const sample={part:target011,source:'SYNTHETIC_TEST' as const,conditions:'fixed temperature and supply; synthetic',referenceId:'bench-contract-fixture',
 fit:[pt(0,'a','A'),pt(40,'b','A'),pt(80,'c','A')],hold:[pt(10,'d','B'),pt(70,'e','B')],maxErrorV:.02}
const ok=qualifyMeter(sample,target011)
assert.equal(ok.status,'MODEL_ONLY');assert.equal(ok.estimateV(10),1.25);assert.equal(ok.estimateV(81),null)
for(const c of [{...sample,part:'0280212025'}, {...sample,hold:[pt(2,'x','A'),pt(60,'y','B')]},{...sample,hold:[pt(30,'x','B'),pt(15,'y','B')]},{...sample,hold:[pt(0,'x','B'),pt(45,'y','B')]},{...sample,hold:[pt(10,'x','B'),{...pt(70,'y','B'),voltage:4.9}]}]){
 assert.equal(qualifyMeter(c,target011).status,'UNKNOWN')
}
console.log(JSON.stringify({source:'SYNTHETIC_COMPONENT_ONLY',rpm:850,ectC:82,iatC:20,throttle:0,
 valveSweep:[10,35,60].map((v,i)=>({valve:v,...flow[i]})),pulse10ms:{freshGs:step.freshGs,filteredGs:step.mafGs},filterTail25ms:tail.mafGs,
 intakeComparisonGs:[lowTemp.freshGs,mid.freshGs,highTemp.freshGs],manifoldAt55And95kPaGs:[low.freshGs,high.freshGs],
 integrated:balance(),barometricPressure:'FIXED_101325_PA',sensor011:'UNKNOWN'},null,2))
