// Latest stock VM logical signals; never physical actuator feedback.
type View={source:string;run:string|null;done:boolean;frame:{slot:number;nativeTick?:number}|null;mapEvidence?:unknown;iacEvidence?:unknown;logicalIoEvidence?:unknown}
type Window={run?:unknown;slot?:unknown;nativeStart?:unknown;nativeEnd?:unknown;nativeHz?:unknown}
type WindowMarker=Window&{schema?:unknown;kind?:unknown;epoch?:unknown;semantics?:unknown;hits?:unknown}
type Channel={initial?:unknown;final?:unknown;highTicks?:unknown;camRise?:unknown;camFall?:unknown;directRise?:unknown;directFall?:unknown}
type Iac=Window&{schema?:unknown;source?:unknown;hso2?:Channel;hso3?:Channel}
type LogicalIo=Window&{schema?:unknown;source?:unknown;hso0?:{rise?:unknown;fall?:unknown};fuel6040?:{accepted?:unknown;lastRaw?:unknown;lastNativeTick?:unknown};ignition6041?:{writes?:unknown}}
const n=(v:unknown,min:number,max:number):v is number=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=min&&v<=max
const count=(v:unknown):v is number=>n(v,0,65535)
function currentWindow(v:View,r:Window){
 const f=v.frame,m=v.mapEvidence as WindowMarker|null|undefined
 if(v.done||v.source!=='B25_VM'||!v.run||!/^[0-9a-f]{32}$/.test(v.run)||!f||
    !n(f.slot,0,Math.floor((Number.MAX_SAFE_INTEGER-200)/480000)-1)||
    !m||m.schema!=='studio-v2-map-evidence/v1'||m.kind!=='window'||m.epoch!==1||
    m.semantics!=='last-read-per-map-per-slot'||!Array.isArray(m.hits)||m.hits.length>99||
    m.run!==v.run||r.run!==v.run||m.slot!==f.slot||r.slot!==f.slot||
    m.nativeHz!==12000000||r.nativeHz!==m.nativeHz||
    !n(m.nativeStart,f.slot*480000,f.slot?f.slot*480000+199:0)||
    !n(m.nativeEnd,(f.slot+1)*480000,(f.slot+1)*480000+199)||m.nativeEnd!==f.nativeTick||
    r.nativeStart!==m.nativeStart||r.nativeEnd!==m.nativeEnd)return null
 return {start:m.nativeStart,end:m.nativeEnd,ticks:m.nativeEnd-m.nativeStart,nativeHz:12000000}
}
function winding(q:Channel|undefined,ticks:number){
 if(!q||!n(q.initial,0,1)||!n(q.final,0,1)||!n(q.highTicks,0,ticks)||!count(q.camRise)||!count(q.camFall)||!count(q.directRise)||!count(q.directFall))return null
 const rise=q.camRise+q.directRise,fall=q.camFall+q.directFall,edges=rise+fall
 if(rise-fall!==q.final-q.initial||(!edges&&q.highTicks!==q.initial*ticks))return null
 return {highPct:100*q.highTicks/ticks,edges}
}
export function stockVmIac(v:View){
 const r=v.iacEvidence as Iac|null|undefined
 if(!r||r.schema!=='studio-v2-b25-iac/v1'||r.source!=='STOCK_B25_VM_IOS0')return null
 const w=currentWindow(v,r)
 if(!w)return null
 const hso2=winding(r.hso2,w.ticks),hso3=winding(r.hso3,w.ticks)
 return hso2&&hso3?{hso2,hso3,windowMs:w.ticks*1000/w.nativeHz}:null
}
export function stockVmLogicalIo(v:View){
 const r=v.logicalIoEvidence as LogicalIo|null|undefined
 if(!r||r.schema!=='studio-v2-b25-logical-io/v1'||r.source!=='STOCK_B25_VM_IO')return null
 const w=currentWindow(v,r), h=r.hso0,f=r.fuel6040,i=r.ignition6041
 // HSO0 includes CAM changes only. Unobserved direct writes can break alternation.
 if(!w||!h||!count(h.rise)||!count(h.fall)||
    !f||!count(f.accepted)||(!f.accepted?(f.lastRaw!==null||f.lastNativeTick!==null):
    (!n(f.lastRaw,0,65535)||!n(f.lastNativeTick,w.start,w.end)))||!i||!count(i.writes))return null
 return {hso0Edges:h.rise+h.fall,fuelAccepted:f.accepted,
  fuelRaw:typeof f.lastRaw==='number'?f.lastRaw:null,ignitionWrites:i.writes,windowMs:w.ticks*1000/w.nativeHz}
}

type CouplingView=View&{frame:({slot:number;nativeTick?:number;rpm?:number;model?:{coupling?:unknown;mafV?:number}})|null}
type CouplingMarker={schema?:string;source?:string;run?:string;slot?:number;consumedSlot?:number|null;nativeInputTick?:number;nativeSourceStart?:number|null;
 acceptedNativeTick?:number|null;rawFuel?:number|null;anchorRaw?:number|null;angleRaw?:number|null;state?:string;assumedFuelGs?:number|null;assumedAngleDeg?:number|null;
 modelRpmMilli?:number;modelAdc?:number[];calibration?:string;manifoldKPa?:number|null;cylinderAirGs?:number|null}
export function couplingWindow(v:CouplingView){
 const f=v.frame,r=f?.model?.coupling as CouplingMarker|null|undefined,m=v.mapEvidence as WindowMarker|null
 if(!f||!r||!m||r.schema!=='studio-v2-engine-coupling/v1'||r.source!=='PARAMETERIZED_B25_VIRTUAL_PLANT'||r.slot!==f.slot||r.run!==v.run)return null
 const w=currentWindow(v,m)
 if(!w||!stockVmLogicalIo(v)||r.nativeInputTick!==w.start||r.modelRpmMilli!==Math.round((f.rpm??NaN)*1000)||
    !n(r.modelRpmMilli,0,6800000)||!Array.isArray(r.modelAdc)||r.modelAdc.length!==6||!r.modelAdc.every(x=>n(x,0,1023))||
    !Number.isFinite(f.model?.mafV)||Math.abs(r.modelAdc[0]-Math.max(0,Math.min(1023,Math.round((f.model!.mafV!-1.899)/.003175))))>1)return null
 if(r.calibration!==undefined&&r.calibration!=='UNVERIFIED_RELATIVE_FLOW'&&r.calibration!=='LAB_GEOMETRIC_START_LG1'&&r.calibration!=='MODEL_ONLY_V3_AIR_FILM'&&r.calibration!=='MODEL_ONLY_V3_WITH_LG1_ACTUATION')return null
 if(r.calibration==='LAB_GEOMETRIC_START_LG1'&&
    (typeof r.manifoldKPa!=='number'||!Number.isFinite(r.manifoldKPa)||r.manifoldKPa<=0||r.manifoldKPa>101.3250001||
     typeof r.cylinderAirGs!=='number'||!Number.isFinite(r.cylinderAirGs)||r.cylinderAirGs<0))return null
 const state=r.state
 if(!state||!['NO_CONTIGUOUS_WINDOW','FUEL_UNOBSERVED','NO_FUEL_ANCHOR','FUEL_RATIO_OUTSIDE_MODEL','SPARK_HYPOTHESIS_UNAVAILABLE','ANGLE_OUTSIDE_MODEL','CALIBRATION_REQUIRED','ACTIVE_HYPOTHESIS'].includes(state))return null
 if(r.consumedSlot===null){if(state!=='NO_CONTIGUOUS_WINDOW'||f.slot!==0||r.nativeSourceStart!==null)return null}
 else if(!n(r.consumedSlot,0,f.slot-1)||r.consumedSlot!==f.slot-1||!n(r.nativeSourceStart,Math.max(0,w.start-480199),w.start-1))return null
 if(r.acceptedNativeTick!==null&&(!n(r.acceptedNativeTick,r.nativeSourceStart??-1,w.start)||!n(r.rawFuel,0,65535)))return null
 if(r.assumedFuelGs!==null&&(!Number.isFinite(r.assumedFuelGs)||r.assumedFuelGs!<0||!n(r.anchorRaw,1,65535)))return null
 if(state==='ACTIVE_HYPOTHESIS'){
  if(r.acceptedNativeTick==null||r.assumedFuelGs==null||!n(r.angleRaw,0,255)||r.assumedAngleDeg!==78-.75*r.angleRaw||r.assumedAngleDeg< -25||r.assumedAngleDeg>55)return null
 }else if(r.assumedAngleDeg!==null)return null
 return {...r,slot:f.slot,modelAdc:r.modelAdc,state}
}

type V3Inputs={thermal?:unknown;source?:unknown;fuelCalibration?:unknown;combustionAuthorized?:unknown;pressureKPa?:unknown;throttleGs?:unknown;iacGs?:unknown;airInGs?:unknown;mafFilteredGs?:unknown;
 cylinderGs?:unknown;filmStoredG?:unknown;cylinderFuelGs?:unknown;modelDeliveredFuelGs?:unknown;filmMassResidualG?:unknown;airMassResidualG?:unknown}
type V3Read=CouplingView&{frame:({model:{v3AirFilm?:unknown}})|null}
export function v3Window(v:V3Read){
 const c=couplingWindow(v),q=v.frame?.model.v3AirFilm as V3Inputs|undefined,tag=c?.calibration
 if((tag!=='MODEL_ONLY_V3_AIR_FILM'&&tag!=='MODEL_ONLY_V3_WITH_LG1_ACTUATION')||!q||q.source!==tag||typeof q.combustionAuthorized!=='boolean')return null
 const plausible=(x:unknown,lo:number,hi:number):x is number=>typeof x==='number'&&Number.isFinite(x)&&x>=lo&&x<=hi
 const {pressureKPa,throttleGs,iacGs,airInGs,mafFilteredGs,cylinderGs,filmStoredG,cylinderFuelGs,modelDeliveredFuelGs,filmMassResidualG,airMassResidualG}=q
 if(!plausible(pressureKPa,.0001,300)||!plausible(throttleGs,0,1500)||!plausible(iacGs,0,1500)||!plausible(airInGs,0,1500)||
    !plausible(mafFilteredGs,0,1500)||!plausible(cylinderGs,0,1500)||!plausible(filmStoredG,0,250)||
    !plausible(cylinderFuelGs,0,200)||!plausible(modelDeliveredFuelGs,0,200)||!plausible(filmMassResidualG,-1e-6,1e-6)||!plausible(airMassResidualG,-1e-6,1e-6)||
    Math.abs(airInGs-throttleGs-iacGs)>1e-6)return null
 if(tag==='MODEL_ONLY_V3_AIR_FILM'){
  if(q.fuelCalibration!=='UNAVAILABLE'||q.combustionAuthorized||modelDeliveredFuelGs!==0||cylinderFuelGs!==0||filmStoredG!==0)return null
 }else if(q.fuelCalibration!=='LG1_HYPOTHESIS_NOT_CALIBRATION'||q.combustionAuthorized&&c?.state!=='ACTIVE_HYPOTHESIS')return null
 // Optional, present only in fresh qualified experiment frames. Old snapshots do not prove a thermal source.
 const t=q.thermal as Record<string,unknown>|undefined
 const thermal=tag==='MODEL_ONLY_V3_WITH_LG1_ACTUATION'&&t&&t.source==='MODEL_THERMAL_3NODE_V1'&&t.meaning==='PARAMETERIZED_MODEL_NOT_ECU'&&
  plausible(t.coolantC,-40,125)&&plausible(t.iatC,-30,100)&&plausible(t.outsideC,-40,110)&&plausible(t.residualJ,-.001,.001)?
  {coolantC:t.coolantC,iatC:t.iatC,outsideC:t.outsideC}:null
 return {thermal,source:tag,pressureKPa,throttleGs,iacGs,airInGs,mafFilteredGs,cylinderGs,filmStoredG,cylinderFuelGs,modelDeliveredFuelGs}
}
