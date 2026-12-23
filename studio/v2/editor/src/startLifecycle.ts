import {prepareThermal,stepThermal,thermalHypothesis,ThermalState} from './thermalBalance'
import {prepareIdle,stepIdle,accessoryTorque,IdleState,IdleMode} from './idleFeedback'
import {advanceTorque} from './torqueBalance'
// Standalone, deterministic model profile. No ECU reads, writes, or hardware.
export type Stage='stopped'|'cranking'|'first-fire'|'running'|'warming'|'coasting'|'failed'
export type Inputs={starter:boolean; ignition:boolean; fuel:boolean; spark:boolean; idleMode?:IdleMode; accessoryNm?:number}
export type Soak={coolantC:number; intakeC:number; ambientC?:number}
export type EngineState=Soak & {
  source:'LIFECYCLE_MODEL'; thermal:ThermalState; timeS:number; omega:number; rpm:number; stage:Stage
  starter:boolean; starterS:number; timedOut:boolean; cutout:boolean; attempt:boolean; elapsedTurns:number
  nextCylinderRad:number; fires:number; firstFireS:number|null; stableS:number; idle:IdleState|null; combustionNm:number; shaftNm:number
  sinceFireS:number; pendingFuelG:number; pendingAirG:number; sparkDeg:number|null; stopCause:string
}
export type Burn={fuelG:number; airG:number; sparkDeg:number|null}
// Per-combustion boundary: zero fuel/air or missing spark phase means no firing. No default OEM calibration.
export type Combustion=(s:Readonly<EngineState>)=>Burn
const radPerEvent=2*Math.PI/3,dt=.005
const bound=(x:number,a:number,b:number)=>Math.max(a,Math.min(b,x))
export function prepare({coolantC,intakeC,ambientC=intakeC}:Soak):EngineState {
  if(![coolantC,intakeC].every(t=>Number.isFinite(t)&&t>=-40&&t<=110))throw Error('Температуры вне диапазона −40…110 °C')
  return {source:'LIFECYCLE_MODEL',coolantC,intakeC,thermal:prepareThermal(coolantC,ambientC),timeS:0,omega:0,rpm:0,stage:'stopped',starter:false,starterS:0,timedOut:false,cutout:false,attempt:false,elapsedTurns:0,nextCylinderRad:0,fires:0,firstFireS:null,stableS:0,idle:null,combustionNm:0,shaftNm:0,sinceFireS:0,pendingFuelG:0,pendingAirG:0,sparkDeg:null,stopCause:''}
}
// Simple isolated fixture, not a replay of DME fuel/coil commands. Fixed idle air
// supply limits energy per firing at higher speed without requesting a target RPM.
export const exampleBurn:Combustion=s=>{
  const airG=Math.min(.15,4.3*60/(3*Math.max(1,s.rpm)))*293.15/(273.15+s.intakeC)
  return {fuelG:airG/14.7,airG,sparkDeg:8}
}
export function advanceLifecycle(previous:Readonly<EngineState>,i:Inputs,seconds:number,burn:Combustion=exampleBurn):EngineState {
  const n=Math.round(seconds/dt)
  if(!Number.isFinite(seconds)||n<1||n>12000||Math.abs(n*dt-seconds)>1e-8)throw Error('Шаг должен быть кратен 5 мс (до 60 с)')
  const s={...previous}
  const accessoryNm=accessoryTorque(i.accessoryNm??0)
  for(let k=0;k<n;k++){
    if(!i.starter){s.starterS=0;s.timedOut=false;s.cutout=false}
    if(i.starter&&s.rpm>=430)s.cutout=true
    if(i.starter&&i.ignition&&!s.attempt&&s.rpm===0){s.attempt=true;s.firstFireS=null;s.stopCause=''}
    s.starter=!!(i.starter&&i.ignition&&!s.timedOut&&!s.cutout&&s.starterS<8&&s.rpm<430)
    if(s.starter){s.starterS+=dt;if(s.starterS+1e-10>=8)s.timedOut=true}
    const cold=bound((20-s.coolantC)/60,0,1)
    const motor=s.starter?Math.max(0,67*(1-s.rpm/360)):0
    const resistance=10+9*cold+.095*s.omega+.00065*s.omega*s.omega
    const driving=i.ignition&&i.fuel&&i.spark
    const mode=i.idleMode
    const eligible=driving&&!s.starter&&s.firstFireS!==null&&s.sinceFireS<.22&&s.rpm>180
    s.idle=mode===undefined?null:stepIdle(s.idle??prepareIdle(),mode,s.rpm,s.coolantC,s.intakeC,eligible,accessoryNm,dt)
    if(!driving){s.pendingFuelG=0;s.pendingAirG=0;s.sparkDeg=null}
    const fraction=-Math.expm1(-dt/.032), fuel=s.pendingFuelG*fraction,air=s.pendingAirG*fraction
    s.pendingFuelG-=fuel;s.pendingAirG-=air
    const next=advanceTorque({rpm:s.rpm,dt,airGs:air/dt,fuelGs:fuel/dt,sparkDeg:s.sparkDeg,
      sparkEnabled:driving,fuelEnabled:driving,starterNm:motor,brakeNm:accessoryNm,frictionNm:resistance,pumpingNm:0})
    s.combustionNm=next.combustionNm;s.shaftNm=next.netNm
    const angle=next.displacementRad
    s.rpm=next.rpm;s.omega=s.rpm*Math.PI/30
    s.nextCylinderRad+=angle;s.elapsedTurns+=angle/(2*Math.PI)
    s.sinceFireS+=dt
    s.timeS+=dt
    while(s.nextCylinderRad>=radPerEvent){
      s.nextCylinderRad-=radPerEvent
      if(driving&&s.elapsedTurns>1.5+2*cold&&s.rpm>95){
        const b={...burn(s)}
        if(s.idle&&burn===exampleBurn){
          // Treat the simulated measured upstream flow as the fuel model input.
          const chargePerUnit=60/(3*Math.max(1,s.rpm))
          b.airG=Math.min(.15,s.idle.meteredGs*chargePerUnit)
          b.fuelG=Math.min(.15,s.idle.mafSensedGs*chargePerUnit)/14.7
        }
        if(!Number.isFinite(b.fuelG)||!Number.isFinite(b.airG)||b.fuelG<0||b.airG<0||!(b.sparkDeg===null||Number.isFinite(b.sparkDeg)))throw Error('Неверный заряд цилиндра')
        if(b.fuelG>0&&b.airG>0&&b.sparkDeg!==null){s.pendingFuelG+=b.fuelG;s.pendingAirG+=b.airG;s.sparkDeg=b.sparkDeg;s.fires++;if(s.firstFireS===null)s.firstFireS=s.timeS;s.sinceFireS=0}
      }
    }
    s.thermal=stepThermal(s.thermal,{rpm:next.rpm,fuelG:fuel,airG:air,combustionWorkJ:next.combustionJ,frictionWorkJ:next.lossJ},dt)
    s.coolantC=s.thermal.coolantC
    const firing=driving&&s.fires>0&&s.sinceFireS<.22
    if(firing&&s.rpm>=420&&!s.starter)s.stableS+=dt
    else s.stableS=0
    if(s.stableS>=.45)s.stage=s.stableS>4&&s.coolantC<thermalHypothesis.thermostatBeginC?'warming':'running'
    else if(firing)s.stage='first-fire'
    else if(s.starter)s.stage='cranking'
    else if(s.omega>0)s.stage='coasting'
    else {
      const failed=s.attempt&&s.firstFireS===null&&i.ignition
      s.stage=(failed||s.stopCause)&&i.ignition?'failed':'stopped'
      s.attempt=false
      if(failed)s.stopCause=s.timedOut?'Лимит стартера: двигатель не подхватил':'После прокрутки нет вспышек'
      if(!i.ignition)s.stopCause=''
      s.elapsedTurns=0;s.nextCylinderRad=0;s.pendingFuelG=0;s.pendingAirG=0;s.sparkDeg=null
    }
  }
  return s
}
