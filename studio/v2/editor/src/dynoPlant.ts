import {advanceTorque,illustrativeTorque} from './torqueBalance'
import type {TorqueInput,TorqueParams} from './torqueBalance'

export type DynoSetup={
 connection:'neutral'|'gear';mode:'inertia'|'loaded'
 gearRatio:number;finalRatio:number;wheelRadiusM:number;rollerRadiusM:number
 rollerInertia:number;wheelInertia:number
 rollerLossNm:number;gearLossNm:number;rollingN:number;airDragNPerMps2:number
}
export type DynoControls={rollerBrakeNm:number;alternatorW:number;acW:number}
export const dynoExample:Readonly<DynoSetup>=Object.freeze({connection:'gear',mode:'inertia',
 gearRatio:3,finalRatio:3.15,wheelRadiusM:.30325,rollerRadiusM:.25,
 rollerInertia:26,wheelInertia:1.8,rollerLossNm:2.5,gearLossNm:1.4,rollingN:55,airDragNPerMps2:.39})
const rad=Math.PI/30
function inside(x:number,lo:number,hi:number){return Number.isFinite(x)&&x>=lo&&x<=hi}
export function validateDynoSetup(p:Readonly<DynoSetup>){
 if((p.connection!=='neutral'&&p.connection!=='gear')||(p.mode!=='loaded'&&p.mode!=='inertia')||
 !inside(p.gearRatio,.4,7)||!inside(p.finalRatio,1,6)||!inside(p.wheelRadiusM,.2,.5)||!inside(p.rollerRadiusM,.12,.9)||
 !inside(p.rollerInertia,1,180)||!inside(p.wheelInertia,.1,12)||!inside(p.rollerLossNm,0,80)||!inside(p.gearLossNm,0,40)||
 !inside(p.rollingN,0,800)||!inside(p.airDragNPerMps2,0,4))throw Error('Проверьте диапазоны параметров стенда')
}
// Torque measured by the model after internal engine losses is not the contact torque at the roller.
// Ideal rigid speed ratio, separate loss terms, no slip/shift/clutch model.
export function advanceDyno(m:TorqueInput,p:Readonly<DynoSetup>,c:Readonly<DynoControls>,engine:Readonly<TorqueParams>=illustrativeTorque){
 validateDynoSetup(p)
 if(!inside(c.rollerBrakeNm,0,700)||!inside(c.alternatorW,0,3000)||!inside(c.acW,0,6000)||m.brakeNm!==0)throw Error('Вне диапазона нагрузок стенда')
 const engaged=p.connection==='gear', axle=engaged?1/(p.gearRatio*p.finalRatio):0
 const distanceRatio=p.wheelRadiusM*axle,roller=distanceRatio/p.rollerRadiusM
 const w0=m.rpm*rad,speed0=distanceRatio*w0
 const loaded=engaged&&p.mode==='loaded'
 // Torque-limited accessories at low speed; requested mechanical watts only at sufficient RPM.
 const alternatorNm=c.alternatorW/Math.max(w0,65),acNm=c.acW/Math.max(w0,55)
 const rollerLoss=engaged?p.rollerLossNm:0,gearLoss=engaged?p.gearLossNm:0
 const roadForce=loaded?p.rollingN+p.airDragNPerMps2*speed0**2:0
 const commandedBrake=loaded?c.rollerBrakeNm:0,rollerResistance=rollerLoss+commandedBrake+roadForce*p.rollerRadiusM
 const totalInertia=engine.inertia+p.rollerInertia*roller**2+p.wheelInertia*axle**2
 const x=advanceTorque({...m,brakeNm:rollerResistance*roller+gearLoss+alternatorNm+acNm},{...engine,inertia:totalInertia})
 const w1=x.rpm*rad,dtheta=x.displacementRad
 const deltaSquared=(w1*w1-w0*w0)/2
 const engineJ=engine.inertia*deltaSquared,rollerJ=p.rollerInertia*roller**2*deltaSquared,wheelJ=p.wheelInertia*axle**2*deltaSquared
 const gearLossJ=gearLoss*dtheta,rollerLossJ=rollerLoss*roller*dtheta,roadJ=roadForce*distanceRatio*dtheta,brakeJ=commandedBrake*roller*dtheta
 const alternatorJ=alternatorNm*dtheta,acJ=acNm*dtheta
 const engineShaftNm=x.combustionNm-m.frictionNm-m.pumpingNm
 const rollerNm=engaged&&dtheta>0?(rollerJ+rollerLossJ+brakeJ+roadJ)/(dtheta*roller):0
 const residualJ=x.combustionJ+x.starterJ-x.lossJ-gearLossJ-rollerLossJ-roadJ-brakeJ-alternatorJ-acJ-engineJ-rollerJ-wheelJ
 return {...x,dynoSource:'VIRTUAL_DYNO_MODEL' as const,engineShaftNm,rollerNm,engineKw:engineShaftNm*w1/1000,rollerKw:rollerNm*w1*roller/1000,
  rollerRpm:x.rpm*roller,speedKmh:w1*distanceRatio*3.6,totalInertia,reflectedBrakeNm:rollerResistance*roller,
  energy:{engineJ,rollerJ,wheelJ,internalLossJ:x.lossJ,gearLossJ,rollerLossJ,roadJ,brakeJ,alternatorJ,acJ,residualJ}}
}
