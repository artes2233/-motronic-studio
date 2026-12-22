import assert from 'node:assert/strict'
import {test} from 'node:test'
import {warmPlant} from '../../editor/src/plant.ts'
import {advanceTorque} from '../../editor/src/torqueBalance.ts'
test('warm fixture: intake is not the external heat bath or an instantaneous coolant floor',()=>{
 const run=(iat:number,outsideC:number)=>{
  const p=warmPlant(),o={cutSpark:true,balanceStep:advanceTorque,outsideC}
  p(0,11,20,false,{...o,coolant:0})
  return p(0,11,iat,false,o)
 }
 const w=run(50,20),c=run(0,20),none=run(50,0)
 assert.equal(w.ect,c.ect);assert.equal(none.ect,0)
 assert(w.ect>0&&w.ect<.01&&w.model.balance!.combustionJ===0)
 console.log('MODEL JS 0 vs 50 C IAT over 40ms, same outside:',w.ect,c.ect)
})
