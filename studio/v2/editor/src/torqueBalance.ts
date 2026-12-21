// Four-stroke lumped shaft. Every field here is a model quantity, never a diagnosis.
export type TorqueInput = {
 rpm:number;dt:number;airGs:number;fuelGs:number;sparkDeg:number|null;fuelEnabled:boolean;sparkEnabled:boolean;
 starterNm:number;brakeNm:number;frictionNm:number;pumpingNm:number
}
export type TorqueParams = {inertia:number;stoich:number;lhvJg:number;eta:number;bestAngle:number;widthDeg:number;capNm:number}
export const illustrativeTorque:Readonly<TorqueParams>=Object.freeze({inertia:.22,stoich:14.7,lhvJg:43000,eta:.32,bestAngle:20,widthDeg:35,capNm:320})
const rad=Math.PI/30
function positive(x:number){return Number.isFinite(x)&&x>0}
function nonnegative(x:number){return Number.isFinite(x)&&x>=0}
export function advanceTorque(q:TorqueInput,p:Readonly<TorqueParams>=illustrativeTorque){
 if(![q.rpm,q.airGs,q.fuelGs,q.starterNm,q.brakeNm,q.frictionNm,q.pumpingNm].every(nonnegative)||
    !positive(q.dt)||q.dt>.1||typeof q.fuelEnabled!=='boolean'||typeof q.sparkEnabled!=='boolean'||
    !(q.sparkDeg===null||Number.isFinite(q.sparkDeg))||![p.inertia,p.stoich,p.lhvJg,p.eta,p.widthDeg,p.capNm].every(positive)||
    !Number.isFinite(p.bestAngle)||p.eta>1)throw Error('Недопустимый вход модели момента')
 const w=q.rpm*rad, incoming=q.fuelEnabled?q.fuelGs:0
 const canBurn=!!(w&&q.sparkEnabled&&q.sparkDeg!==null)
 const burnRate=canBurn?Math.min(incoming,q.airGs/p.stoich):0
 // Timing is a configurable simulation surrogate, not an M50 spark calibration.
 const timing=canBurn?Math.exp(-Math.pow(((q.sparkDeg as number)-p.bestAngle)/p.widthDeg,2)/2):0
 const indicatedW=burnRate*p.lhvJg*p.eta*timing
 const external=q.starterNm-q.brakeNm-q.frictionNm-q.pumpingNm
 // Energy-conserving mean-speed integrator. Tcomb=min(Tcap,P/meanOmega).
 // No dividing by stopped rpm, positive combustion cannot start a stationary crank.
 const k=q.dt/(2*p.inertia), a=w+k*external
 const root=Math.sqrt(a*a+4*k*indicatedW)
 const mid=indicatedW===0?Math.max(0,a):a>=0?(a+root)/2:(2*k*indicatedW)/(root-a)
 let combustionNm=indicatedW&&mid?Math.min(p.capNm,indicatedW/mid):0
 let netNm=external+combustionNm, moving=q.dt, w1=w+netNm*q.dt/p.inertia
 if(w1<0){
  // Stop at zero; account work only over the positive-motion segment.
  combustionNm=w?Math.min(p.capNm,indicatedW/(w/2)):0
  netNm=external+combustionNm
  moving=w&&netNm<0?Math.min(q.dt,-w*p.inertia/netNm):0
  w1=0
 }
 const displacementRad=(w+w1)/2*moving, chemicalJ=incoming*p.lhvJg*q.dt
 const combustionJ=combustionNm*displacementRad, starterJ=q.starterNm*displacementRad
 const lossJ=(q.frictionNm+q.pumpingNm)*displacementRad,brakeJ=q.brakeNm*displacementRad
 const shaftDeltaJ=.5*p.inertia*(w1*w1-w*w)
 return {source:'PARAMETERIZED_MODEL' as const,rpm:w1/rad,combustionNm,netNm,displacementRad,chemicalJ,combustionJ,
         shaftDeltaJ,starterJ,lossJ,brakeJ,residualJ:combustionJ+starterJ-lossJ-brakeJ-shaftDeltaJ}
}
// Shape of the pre-existing accepted J2 payload (no reader, writes or protocol here).
export type LogicalFuelReceipt = {schema:string;source:string;run:string;slot:number;nativeStart:number;nativeEnd:number;nativeHz:number;
 fuel6040:{accepted:number;lastRaw:number|null;lastNativeTick:number|null}}
export type FuelAnchor = {source:'MODEL_ANCHOR';run:string;raw:number;fuelGs:number}
export function adaptVmFuel(r:LogicalFuelReceipt|null,run:string,slot:number,windowStart:number,anchor:FuelAnchor|null){
 // Only consumption in the very next continuous window. Missing does not mean fuel cut.
 const raw=r?.fuel6040?.lastRaw,tick=r?.fuel6040?.lastNativeTick
 if(!r||!run||r.run!==run||r.source!=='STOCK_B25_VM_IO'||r.schema!=='studio-v2-b25-logical-io/v1'||
    r.nativeHz!==12000000||!Number.isSafeInteger(slot)||slot<1||!Number.isSafeInteger(r.slot)||r.slot!==slot-1||
    !Number.isSafeInteger(r.nativeStart)||!Number.isSafeInteger(r.nativeEnd)||r.nativeStart<0||r.nativeEnd<=r.nativeStart||
    r.nativeEnd!==windowStart||!Number.isSafeInteger(r.fuel6040?.accepted)||r.fuel6040.accepted<1||r.fuel6040.accepted>65535||
    raw==null||!Number.isInteger(raw)||raw<0||raw>65535||
    tick==null||!Number.isSafeInteger(tick)||tick<r.nativeStart||tick>r.nativeEnd||
    !anchor||anchor.source!=='MODEL_ANCHOR'||anchor.run!==run||!Number.isInteger(anchor.raw)||anchor.raw<1||anchor.raw>65535||
    !positive(anchor.fuelGs))return {source:'UNAVAILABLE' as const,fuelGs:null,sparkDeg:null}
 return {source:'VM_RATIO_MODEL_ANCHOR' as const,fuelGs:anchor.fuelGs*raw/anchor.raw,sparkDeg:null,raw,slot:r.slot}
}
