// Offline component experiment; deliberately no worker, hardware or file transport.
import assert from 'node:assert/strict'
import {stepV3Air, v3ManualBrakeNm} from '../editor/src/v3AirFilm.ts'
import {advanceTorque} from '../editor/src/torqueBalance.ts'
const dt=.01, initialLoad=11, stepLoad=64, ect=82, iat=20, baselineA=.4428
const balance=(a:number)=>1-2*a // fixture two channels: A, 1-A
const baselineValve=100*(.5+.85*(balance(baselineA)-.2896))
type Arm='current'|'fixed'|'inverse'
type State={rpm:number,valve:number,air:ReturnType<typeof stepV3Air>|null}
const advance=(s:State,target:number,load:number)=>{
 const valve=s.valve+(target-s.valve)*(-Math.expm1(-dt/.18))
 const air=stepV3Air(s.air,s.rpm,0,valve,iat,ect,dt)
 const q=advanceTorque({rpm:s.rpm,dt,airGs:air.cylinderGs,fuelGs:.6,sparkDeg:20,
  fuelEnabled:true,sparkEnabled:true,starterNm:0,brakeNm:v3ManualBrakeNm(load,s.rpm),
  frictionNm:6+.013*s.rpm,pumpingNm:2+.003*s.rpm})
 assert(Math.abs(q.residualJ)<1e-7&&Math.abs(air.residualG)<1e-7)
 return {rpm:q.rpm,valve,air}
}
export function paired(){
 let seed:State={rpm:1040,valve:baselineValve,air:null}
 // All arms share the *entire* warm state, including manifold mass and MAF filter.
 for(let i=0;i<1200;i++)seed=advance(seed,baselineValve,initialLoad)
 const trial=(arm:Arm,loaded:boolean,excited:boolean)=>{
  let s=structuredClone(seed),minimum=s.rpm,minAt=0,tail=0,tailCount=0
  for(let i=0;i<240;i++){ // endpoints 0.01 ... 2.40 s; load still on for entire interval
   const priorSlot=Math.floor(i/4)-1 // commands only from completed 40ms windows
   const k=excited?Math.max(0,Math.min(1,(priorSlot+1)/10)):0
   const a=baselineA+(.5552-baselineA)*k, delta=balance(a)-balance(baselineA)
   const target=Math.max(0,Math.min(100,baselineValve+(arm==='fixed'?0:arm==='current'?1:-1)*85*delta))
   s=advance(s,target,loaded?stepLoad:initialLoad)
   if(s.rpm<minimum){minimum=s.rpm;minAt=(i+1)*dt}
   if(i>=200){tail+=s.rpm;tailCount++}
  }
  assert.equal(tailCount,40)
  return {minRpm:minimum,minAtS:minAt,tailRpm:tail/tailCount,endRpm:s.rpm,valve:s.valve,iacGs:s.air!.iacGs,mafGs:s.air!.mafGs}
 }
 const rows=(['current','fixed','inverse'] as const).map(arm=>{
  const loaded=trial(arm,true,true),noStep=trial(arm,false,false),pulseOnly=trial(arm,false,true)
  return {arm,loaded,noStep,pulseOnly,tailDeficitVsBaseline:noStep.tailRpm-loaded.tailRpm,
   tailDeficitSamePulse:pulseOnly.tailRpm-loaded.tailRpm,recoveryWhileLoaded:loaded.tailRpm-loaded.minRpm}
 })
 return {source:'SYNTHETIC_COMPONENT_ONLY',hardwarePolarity:'UNKNOWN',guestRpm:null,
  inputs:{ect,iat,closedThrottle:true,load:[initialLoad,stepLoad],initialRpm:seed.rpm,baselineValve,
   hso2Illustrative:[baselineA,.5552],durationS:2.4,tailWindowS:[2,2.4],fuelGs:.6,sparkDeg:20},rows}
}
export function verify(){
 const r=paired(),[cur,fixed,inv]=r.rows
 assert.deepEqual(cur.noStep,fixed.noStep);assert.deepEqual(fixed.noStep,inv.noStep)
 assert(Math.abs(fixed.noStep.endRpm-r.inputs.initialRpm)<.01)
 assert.deepEqual(fixed.noStep,fixed.pulseOnly)
 assert(cur.loaded.valve<fixed.loaded.valve&&fixed.loaded.valve<inv.loaded.valve)
 assert(cur.loaded.iacGs<fixed.loaded.iacGs&&fixed.loaded.iacGs<inv.loaded.iacGs)
 assert(cur.loaded.tailRpm<fixed.loaded.tailRpm&&fixed.loaded.tailRpm<inv.loaded.tailRpm)
 for(const x of r.rows)assert(x.tailDeficitSamePulse>0&&x.loaded.minAtS<=2.4&&x.loaded.minRpm>0)
 assert.equal(r.hardwarePolarity,'UNKNOWN');assert.equal(r.guestRpm,null)
 return r
}
process.stdout.write(JSON.stringify(verify(),null,2)+'\n')
