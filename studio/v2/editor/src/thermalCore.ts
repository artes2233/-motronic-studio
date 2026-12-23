// Model-only three-node ledger, shared by Studio and the supported Linux application mirror. No guest I/O.
export const thermalHypothesis=Object.freeze({
 id:'MODEL_THERMAL_3NODE_V1' as const,
 metalCapacityJK:32000,coolantCapacityJK:28000,radiatorCapacityJK:8000,
 combustionHeatFraction:.50,frictionHeatFraction:.50,metalShare:.76,
 thermostatBeginC:80,thermostatFullC:94,thermostatLagS:4,
 fanOnC:94,fanOffC:91,
 metalCoolantOffWK:24,metalCoolantPumpedWK:100,
 radiatorPassiveWK:1,radiatorPumpedWK:180,
 metalAmbientWK:5,metalAmbientRotatingWK:1.5,coolantAmbientWK:2,
 radiatorAmbientWK:10,radiatorAmbientRotatingWK:52,radiatorFanWK:42,
 pumpNominalRpm:850
})
export type ThermalState={
 profile:typeof thermalHypothesis.id; ambientC:number;metalC:number;coolantC:number;radiatorC:number
 thermostat:number;fan:boolean; initialJ:number;storedDeltaJ:number;balanceErrorJ:number
 releasedFuelJ:number;shaftCombustionJ:number;combustionHeatJ:number;frictionHeatJ:number;unmodeledCombustionLossJ:number
 surroundingsJ:number;radiatorSurroundingsJ:number;radiatorFlowW:number
}
const h=thermalHypothesis
const clip=(x:number,lo=0,hi=1)=>Math.min(hi,Math.max(lo,x))
const stored=(metal:number,fluid:number,rad:number)=>h.metalCapacityJK*metal+h.coolantCapacityJK*fluid+h.radiatorCapacityJK*rad
export function prepareThermal(coolantC:number,ambientC:number):ThermalState{
 if(![coolantC,ambientC].every(c=>Number.isFinite(c)&&c>=-40&&c<=110))throw Error('Недопустимая начальная температура тепловой модели')
 return {profile:h.id,ambientC,metalC:coolantC,coolantC,radiatorC:ambientC,thermostat:0,fan:false,initialJ:stored(coolantC,coolantC,ambientC),
  storedDeltaJ:0,balanceErrorJ:0,releasedFuelJ:0,shaftCombustionJ:0,combustionHeatJ:0,frictionHeatJ:0,unmodeledCombustionLossJ:0,surroundingsJ:0,radiatorSurroundingsJ:0,radiatorFlowW:0}
}
// Internal energy transfers appear once on each side with opposite sign.
// Conservation is checked against change in all three independently stored temperatures.
export type IntervalEnergy={rpm:number;availableChemicalJ:number;combustionWorkJ:number;frictionWorkJ:number}
// Already limited by the smaller of delivered fuel and available cylinder air; no heat from unburned fuel.
export function stepThermalEnergy(p:Readonly<ThermalState>,q:IntervalEnergy,dt:number):ThermalState{
 if(!(dt>0&&dt<=.1)||![q.rpm,q.availableChemicalJ,q.combustionWorkJ,q.frictionWorkJ].every(v=>Number.isFinite(v)&&v>=0))throw Error('Недопустимый тепловой шаг')
 const fuel=q.combustionWorkJ>0?q.availableChemicalJ:0
 if(q.combustionWorkJ>fuel)throw Error('Работа сгорания превышает химическую энергию смеси')
 const combustion=clip(h.combustionHeatFraction*fuel,0,Math.max(0,fuel-q.combustionWorkJ))
 const friction=h.frictionHeatFraction*q.frictionWorkJ
 const flow=clip(q.rpm/h.pumpNominalRpm)
 const valve=clip((p.coolantC-h.thermostatBeginC)/(h.thermostatFullC-h.thermostatBeginC))
 const thermostat=p.thermostat+(valve-p.thermostat)*(-Math.expm1(-dt/h.thermostatLagS))
 const fan=p.fan?p.coolantC>h.fanOffC:p.coolantC>=h.fanOnC
 const metalCoolant=(h.metalCoolantOffWK+h.metalCoolantPumpedWK*flow)*(p.metalC-p.coolantC)*dt
 const radiatorFlowW=(h.radiatorPassiveWK+h.radiatorPumpedWK*flow*thermostat)*(p.coolantC-p.radiatorC)
 const coolantRadiator=radiatorFlowW*dt
 const metalOutside=(h.metalAmbientWK+h.metalAmbientRotatingWK*flow)*(p.metalC-p.ambientC)*dt
 const coolantOutside=h.coolantAmbientWK*(p.coolantC-p.ambientC)*dt
 const radiatorOutside=(h.radiatorAmbientWK+h.radiatorAmbientRotatingWK*flow+(fan?h.radiatorFanWK:0))*(p.radiatorC-p.ambientC)*dt
 const metalC=p.metalC+(h.metalShare*combustion+friction-metalCoolant-metalOutside)/h.metalCapacityJK
 const coolantC=p.coolantC+((1-h.metalShare)*combustion+metalCoolant-coolantRadiator-coolantOutside)/h.coolantCapacityJK
 const radiatorC=p.radiatorC+(coolantRadiator-radiatorOutside)/h.radiatorCapacityJK
 const surroundingsJ=p.surroundingsJ+metalOutside+coolantOutside+radiatorOutside
 const combustionHeatJ=p.combustionHeatJ+combustion,frictionHeatJ=p.frictionHeatJ+friction
 const storedDeltaJ=stored(metalC,coolantC,radiatorC)-p.initialJ
 return {...p,metalC,coolantC,radiatorC,thermostat,fan,storedDeltaJ,
  balanceErrorJ:storedDeltaJ-(combustionHeatJ+frictionHeatJ-surroundingsJ),
  releasedFuelJ:p.releasedFuelJ+fuel,shaftCombustionJ:p.shaftCombustionJ+q.combustionWorkJ,
  combustionHeatJ,frictionHeatJ,unmodeledCombustionLossJ:p.unmodeledCombustionLossJ+Math.max(0,fuel-combustion-q.combustionWorkJ),
  surroundingsJ,radiatorSurroundingsJ:p.radiatorSurroundingsJ+radiatorOutside,radiatorFlowW}
}
