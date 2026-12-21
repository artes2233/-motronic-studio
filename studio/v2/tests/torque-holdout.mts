// Deterministic validation inputs not used for choosing model coefficients; not OEM vehicle logs.
import {advanceTorque} from '../editor/src/torqueBalance.ts'
import {warmPlant} from '../editor/src/plant.ts'
export function holdout(name:'load'|'cut'){
 const plant=warmPlant(),rows=[],sums={chemical:0,combustion:0,starter:0,loss:0,brake:0,shaftDelta:0,residualMax:0}
 let chemicalStep=0,combustionStep=0
 const balanceStep:typeof advanceTorque=(q,p)=>{
  const x=advanceTorque(q,p)
  sums.chemical+=x.chemicalJ;sums.combustion+=x.combustionJ;sums.starter+=x.starterJ;sums.loss+=x.lossJ;sums.brake+=x.brakeJ;
  sums.shaftDelta+=x.shaftDeltaJ;sums.residualMax=Math.max(sums.residualMax,Math.abs(x.residualJ));chemicalStep+=x.chemicalJ;combustionStep+=x.combustionJ;return x
 }
 for(let i=0;i<400;i++){
  chemicalStep=0;combustionStep=0
  const pedal=name==='load'?0:12,load=name==='load'?(i>=150&&i<225?45:0):17
  const cutFuel=name==='cut'&&i>=100&&i<125,cutSpark=name==='cut'&&i>=200&&i<225
  const r=plant(pedal,load,20,false,{balanceStep,cutFuel,cutSpark},0)
  rows.push({s:(i+1)*.04,pedal,load,rpm:r.rpm,nm:r.model.torque,brake:r.model.brakeNm,air:r.model.airGs!,fuelCut:cutFuel,sparkCut:cutSpark,chemicalStep,combustionStep})
 }
 return {source:'PARAMETERIZED_MODEL',name,rows,sums}
}
