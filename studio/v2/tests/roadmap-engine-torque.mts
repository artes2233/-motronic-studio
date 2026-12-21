import assert from 'node:assert/strict'
import {test} from 'node:test'
import {advanceTorque,adaptVmFuel,illustrativeTorque} from '../editor/src/torqueBalance.ts'
import {warmPlant} from '../editor/src/plant.ts'
import {holdout} from './torque-holdout.mts'
const q={rpm:850,dt:.01,airGs:4,fuelGs:.25,sparkDeg:20,fuelEnabled:true,sparkEnabled:true,starterNm:0,brakeNm:0,frictionNm:10,pumpingNm:4}
test('no combustion without air, fuel, crank rotation, ignition or a supplied phase',()=>{
 for(const change of [{airGs:0},{fuelGs:0},{rpm:0},{sparkDeg:null},{fuelEnabled:false},{sparkEnabled:false}]){const x=advanceTorque({...q,...change});assert.equal(x.combustionJ,0);assert.equal(x.combustionNm,0)}
 assert(advanceTorque({...q,rpm:0,starterNm:68}).rpm>0)
})
test('fuel/air limit, spark sensitivity, ring of energy balance including stall/start',()=>{
 assert(advanceTorque(q).combustionJ>advanceTorque({...q,fuelGs:.15}).combustionJ)
 assert.equal(advanceTorque({...q,fuelGs:.5}).combustionJ,advanceTorque({...q,fuelGs:1}).combustionJ)
 assert(advanceTorque(q).combustionJ>advanceTorque({...q,sparkDeg:0}).combustionJ)
 for(const rpm of [0,.1,50,175,700,3500,6500])for(const fuelGs of [0,.01,.25,20])for(const brakeNm of [0,25,1000])for(const dt of [.001,.04,.1]){
  const x=advanceTorque({...q,rpm,fuelGs,brakeNm,dt})
  assert(x.rpm>=0&&x.combustionJ>=0&&x.combustionJ<=x.chemicalJ*illustrativeTorque.eta+1e-8&&Math.abs(x.residualJ)<1e-8)
 }
 const stop=advanceTorque({...q,rpm:10,dt:.1,brakeNm:100,fuelEnabled:false})
 assert.equal(stop.rpm,0);assert(stop.brakeJ>0&&stop.displacementRad>0)
})
test('invalid inputs and impossible efficiency fail explicitly',()=>{
 for(const i of [{...q,rpm:NaN},{...q,frictionNm:-1},{...q,dt:1}])assert.throws(()=>advanceTorque(i))
 assert.throws(()=>advanceTorque(q,{...illustrativeTorque,eta:1.1}))
})
const r={schema:'studio-v2-b25-logical-io/v1',source:'STOCK_B25_VM_IO',run:'r1',slot:3,nativeStart:1440000,nativeEnd:1920000,nativeHz:12000000,
 fuel6040:{accepted:2,lastRaw:110,lastNativeTick:1820000}}
const anchor={source:'MODEL_ANCHOR' as const,run:'r1',raw:100,fuelGs:.25}
test('J2 delta, following slot only; absent is never a cut, commands never give a physical spark angle',()=>{
 const x=adaptVmFuel(r,'r1',4,1920000,anchor);assert.equal(x.source,'VM_RATIO_MODEL_ANCHOR');assert.equal(x.fuelGs,.275);assert.equal(x.sparkDeg,null)
 const raw0=adaptVmFuel({...r,fuel6040:{...r.fuel6040,lastRaw:0}},'r1',4,1920000,anchor);assert.equal(raw0.fuelGs,0)
 for(const [rr,run,slot,t,a] of [[null,'r1',4,1920000,anchor],[r,'other',4,1920000,anchor],[r,'r1',3,1920000,anchor],
  [r,'r1',4,1919999,anchor],[r,'r1',4,1920000,null],[{...r,source:'MODEL'},'r1',4,1920000,anchor],
  [{...r,nativeHz:8000000},'r1',4,1920000,anchor],[{...r,fuel6040:{...r.fuel6040,accepted:0}},'r1',4,1920000,anchor],
  [{...r,fuel6040:{...r.fuel6040,lastNativeTick:1920001}},'r1',4,1920000,anchor],[r,'r1',4,1920000,{...anchor,run:'r2'}]
 ] as const){const v=adaptVmFuel(rr,run,slot,t,a);assert.equal(v.source,'UNAVAILABLE');assert.equal(v.fuelGs,null)}
})
test('same model receives J2 ratio explicitly; phase unknown, ignition off and fuel off give zero',()=>{
 const plant=warmPlant()
 const cmd=adaptVmFuel(r,'r1',4,1920000,anchor)
 assert(cmd.source==='VM_RATIO_MODEL_ANCHOR')
 const sim={balanceStep:advanceTorque,actuation:{source:cmd.source,fuelGs:cmd.fuelGs,sparkDeg:cmd.sparkDeg}}
 for(let i=0;i<10;i++)assert.equal(plant(5,0,20,false,sim).model.torque,0)
 assert(plant(5,0,20,false,{...sim,actuation:{...sim.actuation,sparkDeg:20}}).model.torque>0)
 for(const gate of [{cutSpark:true},{cutFuel:true}])assert.equal(plant(5,0,20,false,{...sim,...gate,actuation:{...sim.actuation,sparkDeg:20}}).model.torque,0)
 assert.throws(()=>plant(5,0,20,false,sim,3000))
})
test('A: fixed pedal, 0 / sustained step / removal, free shaft and no thermal idle governor',()=>{
 const {rows,sums}=holdout('load')
 assert.equal(new Set(rows.map(x=>x.pedal)).size,1)
 assert.equal(rows[149].brake,0);assert(rows[200].brake>0);assert.equal(rows[225].brake,0)
 assert(rows[224].rpm < rows[149].rpm-150);assert(rows[349].rpm>rows[224].rpm+150)
 assert(sums.combustion<sums.chemical*.32+1e-6);assert(sums.residualMax<1e-8)
})
test('B: at different pedal and brake, independent fuel/spark interruption; each recovers',()=>{
 const {rows,sums}=holdout('cut')
 assert(rows[99].nm>0&&rows[100].nm===0&&rows[124].rpm<rows[99].rpm&&rows[135].nm>0)
 assert(rows[199].nm>0&&rows[200].nm===0&&rows[224].rpm<rows[199].rpm&&rows[235].nm>0)
 assert.equal(rows[110].chemicalStep,0);assert(rows[210].chemicalStep>0);assert(rows[210].combustionStep===0)
 assert(sums.residualMax<1e-8)
})
