import {warmPlant} from './plant'
import {advanceDyno,validateDynoSetup} from './dynoPlant'
import type {DynoSetup,DynoControls} from './dynoPlant'
import type {advanceTorque} from './torqueBalance'

export function newDynoRun(profile:Readonly<DynoSetup>){
 validateDynoSetup(profile)
 const p=Object.freeze({...profile}),plant=warmPlant()
 return (pedal:number,controls:Readonly<DynoControls>)=>{
  if(!Number.isInteger(pedal)||pedal<0||pedal>100)throw Error('Педаль: 0–100 %')
  let last:ReturnType<typeof advanceDyno>|undefined,energy=0,residualMax=0,chemicalJ=0,sourceInputJ=0,rollerContactJ=0
  const steps={engineJ:0,rollerJ:0,wheelJ:0,internalLossJ:0,gearLossJ:0,rollerLossJ:0,roadJ:0,brakeJ:0,alternatorJ:0,acJ:0,residualJ:0}
  const step:typeof advanceTorque=(q)=>{
   const x=advanceDyno(q,p,controls)
   for(const k of Object.keys(steps) as (keyof typeof steps)[])steps[k]+=x.energy[k]
   residualMax=Math.max(residualMax,Math.abs(x.energy.residualJ));energy+=x.combustionJ;sourceInputJ+=x.starterJ;chemicalJ+=x.chemicalJ
   rollerContactJ+=x.energy.rollerJ+x.energy.rollerLossJ+x.energy.roadJ+x.energy.brakeJ
   last=x;return x
  }
  const reading=plant(pedal,0,20,false,{balanceStep:step},0)
  if(!last)throw Error('Не выполнен шаг стенда')
  const x:ReturnType<typeof advanceDyno>=last
  return {source:x.dynoSource,profile:p,pedal,...controls,seconds:(reading.slot+1)*.04,rpm:reading.rpm,rollerRpm:x.rollerRpm,speedKmh:x.speedKmh,
   engineShaftNm:x.engineShaftNm,rollerNm:x.rollerNm,engineKw:x.engineKw,rollerKw:x.rollerKw,totalInertia:x.totalInertia,
   crankWorkJ:energy,starterWorkJ:sourceInputJ,fuelEnergyJ:chemicalJ,rollerContactJ,residualMax,...steps}
 }
}
export type DynoSample=ReturnType<ReturnType<typeof newDynoRun>>
export function dynoCsv(rows:readonly DynoSample[]){
 const profile='connection mode gearRatio finalRatio wheelRadiusM rollerRadiusM rollerInertia wheelInertia rollerLossNm gearLossNm rollingN airDragNPerMps2'.split(' ') as (keyof DynoSetup)[]
 const result='source seconds pedal rollerBrakeNm alternatorW acW rpm rollerRpm speedKmh engineShaftNm rollerNm engineKw rollerKw totalInertia crankWorkJ starterWorkJ fuelEnergyJ rollerContactJ engineJ rollerJ wheelJ internalLossJ gearLossJ rollerLossJ roadJ brakeJ alternatorJ acJ residualJ residualMax'.split(' ') as (Exclude<keyof DynoSample,'profile'>)[]
 return [[...result,...profile].join(','),...rows.map(r=>[...result.map(k=>r[k]),...profile.map(k=>r.profile[k])].join(','))].join('\r\n')+'\r\n'
}
