// Mass-domain adapter for the standalone lifecycle model. The V3 plant supplies the same ledger in joules.
import {illustrativeTorque} from './torqueBalance'
import {stepThermalEnergy} from './thermalCore'
import type {ThermalState} from './thermalCore'
export {prepareThermal,thermalHypothesis} from './thermalCore'
export type {ThermalState} from './thermalCore'
type HeatInput={rpm:number;fuelG:number;airG:number;combustionWorkJ:number;frictionWorkJ:number}
export function stepThermal(p:Readonly<ThermalState>,q:HeatInput,dt:number):ThermalState{
 if(![q.fuelG,q.airG].every(v=>Number.isFinite(v)&&v>=0))throw Error('Недопустимая масса для теплового шага')
 return stepThermalEnergy(p,{rpm:q.rpm,combustionWorkJ:q.combustionWorkJ,frictionWorkJ:q.frictionWorkJ,
  availableChemicalJ:illustrativeTorque.lhvJg*Math.min(q.fuelG,q.airG/illustrativeTorque.stoich)},dt)
}
