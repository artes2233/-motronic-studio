// Offline acceptance of a dimensioned charge/ignition profile, outside the live LG1 path.
// Nothing in this module actuates or reads an ECU. Digest provenance is not metrological validation.
export const stock7951Sha='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
const kinds=['INJECTOR_DRIVER_PART_BINDING','INJECTOR_LINEAR_FLOW_AT_DELTA_P','INJECTOR_EFFECTIVE_OFFSET_CURVE',
 'CKP_COMPRESSION_TDC_AND_SECONDARY','CAPTURED_TRAPPED_AIR_CALIBRATION','SYNCHRONIZED_MEASUREMENT_CAPTURE'] as const
type Kind=typeof kinds[number]
export type EvidencePin={id:string;kind:Kind;sha256:string}
// The caller independently supplies the hashes of an operator-vetted set of evidence files.
export type CalibrationTrust={mode:'TRUSTED_EXTERNAL_BYTES'|'SYNTHETIC_FIXTURE';pins:ReadonlyMap<string,EvidencePin>}
type Interval=readonly[number,number]
type Profile={
 id:string;romSha256:string;injectorPart:string;
 mode:'TRUSTED_EXTERNAL_BYTES'|'SYNTHETIC_FIXTURE';
 wireUs:Interval;linearUs:Interval;deltaKpa:Interval;rpm:Interval;trappedAirMg:Interval;afr:Interval;timingBtdcDeg:Interval;
 flowMgPerMs:number;offsetCurve:ReadonlyArray<{volts:number;offsetUs:number}>;
 crankSlots:number;phaseReferenceErrorDeg:number;maxBracketWidthDeg:number;
 refs:{part:EvidencePin;flow:EvidencePin;offset:EvidencePin;timing:EvidencePin;air:EvidencePin}
}
export type CalibrationProfile=Readonly<Profile>
type Obj={ [key:string]:unknown }
const locked=new WeakSet<object>()
const marker=(s:unknown):s is string=>typeof s==='string'&&/^[A-Za-z0-9][A-Za-z0-9._:-]{0,79}$/.test(s)
const digest=(s:unknown):s is string=>typeof s==='string'&&/^[0-9a-f]{64}$/.test(s)
const num=(s:unknown):s is number=>typeof s==='number'&&Number.isFinite(s)
const integer=(s:unknown):s is number=>typeof s==='number'&&Number.isSafeInteger(s)
const object=(v:unknown):Obj=>{if(!v||typeof v!=='object'||Array.isArray(v))throw Error('OBJECT_REQUIRED');return v as Obj}
const need=(requirement:unknown,reason:string)=>{if(!requirement)throw Error(reason)}
const inBand=(s:unknown,b:Interval):s is number=>num(s)&&s>=b[0]&&s<=b[1]
function interval(s:unknown,name:string,lo:number,hi:number):Interval{
 if(!Array.isArray(s)||s.length!==2||!inBand(s[0],[lo,hi])||!inBand(s[1],[lo,hi])||s[0]>=s[1])throw Error(name)
 return Object.freeze([s[0],s[1]] as const)
}
function fixed<T extends object>(v:T):Readonly<T>{return Object.freeze(v)}
function verifiedPin(v:unknown,kind:Kind,trust:CalibrationTrust):EvidencePin{
 const e=object(v)
 if(!marker(e.id)||e.kind!==kind||!digest(e.sha256))throw Error('EVIDENCE_PROVENANCE')
 const external=trust.pins.get(e.id)
 if(!external||external.id!==e.id||external.kind!==kind||external.sha256!==e.sha256)throw Error('EVIDENCE_NOT_PINNED')
 return fixed({id:e.id,kind,sha256:e.sha256})
}
export function admitCalibration(input:unknown,trust:CalibrationTrust):CalibrationProfile{
 const p=object(input)
 if(p.schema!=='lg1-charge-calibration/v1'||!marker(p.id)||!digest(p.romSha256)||p.romSha256!==stock7951Sha)throw Error('SCHEMA_OR_ROM')
 if(p.fuelInput==='DIGITAL_6040_ONLY'||p.fuelInput==='UNKNOWN_DIGITAL')throw Error('DIGITAL_WORD_HAS_NO_TIME_UNITS')
 need(p.fuelInput==='OBSERVED_DRIVER_PULSE_US','UNSUPPORTED_FUEL_INPUT')
 need(p.phaseInput==='SECONDARY_DISCHARGE_AND_PHASED_CKP_TDC','UNSUPPORTED_PHASE_INPUT')
 need(p.airInput==='CAPTURED_TRAPPED_AIR_MG_PER_CYCLE','UNSUPPORTED_AIR_INPUT')
 need(p.pulseProgram==='SINGLE_MEASURED_PULSE_PER_CYLINDER_PER_720','UNSUPPORTED_PULSE_PROGRAM')
 if(p.classification!==trust.mode||!['TRUSTED_EXTERNAL_BYTES','SYNTHETIC_FIXTURE'].includes(trust.mode))throw Error('PROFILE_TRUST_MODE')
 if(!marker(p.injectorPart)||!num(p.flowMgPerMs)||p.flowMgPerMs<=0)throw Error('INJECTOR_PART_OR_FLOW')
 const q=object(p.envelope),g=object(p.crank),r=object(p.provenance)
 if(!integer(g.slotsPer360)||g.slotsPer360<12||g.slotsPer360>360||
    !inBand(g.referenceErrorDeg,[0,30])||!inBand(g.maxBracketWidthDeg,[0,45])||
    360/g.slotsPer360+2*g.referenceErrorDeg>g.maxBracketWidthDeg)throw Error('CRANK_RESOLUTION_OR_ERROR')
 if(!Array.isArray(p.deadTimeByTerminalVoltage)||p.deadTimeByTerminalVoltage.length<2||p.deadTimeByTerminalVoltage.length>32)throw Error('DEAD_TIME_GRID')
 const voltage=p.deadTimeByTerminalVoltage.map(object)
 const offsetCurve=voltage.map((x,i)=>{
  if(!inBand(x.volts,[1,25])||!inBand(x.offsetUs,[0,100000])||(i>0&&!(x.volts>(voltage[i-1].volts as number))))throw Error('DEAD_TIME_GRID')
  return fixed({volts:x.volts,offsetUs:x.offsetUs})
 })
 const wireUs=interval(q.wireUs,'WIRE_DURATION_RANGE',1,1200000),linearUs=interval(q.linearEffectiveUs,'LINEAR_DURATION_RANGE',1,1200000)
 if(linearUs[1]>wireUs[1])throw Error('LINEAR_DURATION_RANGE')
 const profile=fixed({id:p.id,romSha256:p.romSha256,injectorPart:p.injectorPart,mode:trust.mode,
  wireUs,linearUs,deltaKpa:interval(q.deltaKpa,'PRESSURE_RANGE',1,1200),
  rpm:interval(q.rpm,'RPM_RANGE',1,15000),trappedAirMg:interval(q.trappedAirMg,'TRAPPED_AIR_RANGE',.01,10000),
  afr:interval(q.afr,'MIXTURE_RANGE',.01,200),timingBtdcDeg:interval(q.timingBtdcDeg,'TIMING_RANGE',-90,90),
  flowMgPerMs:p.flowMgPerMs,offsetCurve:Object.freeze(offsetCurve),crankSlots:g.slotsPer360,
  phaseReferenceErrorDeg:g.referenceErrorDeg,maxBracketWidthDeg:g.maxBracketWidthDeg,
  refs:fixed({part:verifiedPin(r.part,'INJECTOR_DRIVER_PART_BINDING',trust),
   flow:verifiedPin(r.flow,'INJECTOR_LINEAR_FLOW_AT_DELTA_P',trust),
   offset:verifiedPin(r.deadTime,'INJECTOR_EFFECTIVE_OFFSET_CURVE',trust),
   timing:verifiedPin(r.crankAndSpark,'CKP_COMPRESSION_TDC_AND_SECONDARY',trust),
   air:verifiedPin(r.air,'CAPTURED_TRAPPED_AIR_CALIBRATION',trust)})})
 locked.add(profile);return profile
}
type Frame={run:string; cycle:number; cylinder:number;clockId:string}
function sameFrame(x:Obj,k:Frame){return x.run===k.run&&x.cycle===k.cycle&&x.cylinder===k.cylinder&&x.clockId===k.clockId}
function offsetAt(p:CalibrationProfile,v:unknown){
 const t=p.offsetCurve
 if(!inBand(v,[t[0].volts,t[t.length-1].volts]))throw Error('VOLTAGE_OUTSIDE_OFFSET_CURVE')
 for(let i=1;i<t.length;i++)if(v<=t[i].volts){
  const a=t[i-1],b=t[i]
  return a.offsetUs+(v-a.volts)*(b.offsetUs-a.offsetUs)/(b.volts-a.volts)
 }
 throw Error('VOLTAGE_OUTSIDE_OFFSET_CURVE')
}
export function evaluateCapturedCharge(p:CalibrationProfile,input:unknown,trust:CalibrationTrust){
 if(!locked.has(p)||p.mode!==trust.mode)throw Error('PROFILE_NOT_ADMITTED')
 for(const e of Object.values(p.refs))verifiedPin(e,e.kind,trust)
 const s=object(input)
 if(s.schema!=='lg1-captured-charge/v1'||s.romSha256!==p.romSha256||s.profileId!==p.id||s.injectorPart!==p.injectorPart)throw Error('CAPTURE_PROFILE_MISMATCH')
 const capture=verifiedPin(s.provenance,'SYNCHRONIZED_MEASUREMENT_CAPTURE',trust)
 if(!marker(s.run)||!integer(s.cycle)||s.cycle<0||!integer(s.cylinder)||s.cylinder<1||s.cylinder>6||!marker(s.clockId))throw Error('INVALID_FRAME_KEY')
 const key={run:s.run,cycle:s.cycle,cylinder:s.cylinder,clockId:s.clockId}
 if(!integer(s.cycleStartUs)||s.cycleStartUs<0||!integer(s.cycleEndUs)||s.cycleEndUs<=s.cycleStartUs||
    s.cycleBoundarySource!=='TWO_CONSECUTIVE_PHASED_720_MARKS')throw Error('UNPHASED_CYCLE_TIME')
 const startUs=s.cycleStartUs,endUs=s.cycleEndUs
 const within=(time:unknown):time is number=>integer(time)&&time>=startUs&&time<endUs
 const cycleUs=endUs-startUs,avgRpm=120000000/cycleUs
 if(!inBand(avgRpm,p.rpm))throw Error('RPM_OUTSIDE_PROFILE')
 const driver=object(s.driver),env=object(s.environment),air=object(s.trappedAir),ckp=object(s.crankBracket),spark=object(s.spark)
 for(const channel of [driver,env,air,ckp,spark])if(!sameFrame(channel,key))throw Error('MIXED_RUN_CYCLE_OR_CLOCK')
 if(driver.kind!=='INJECTOR_DRIVER_OBSERVED_EDGES'||driver.pulseCount!==1||
    !within(driver.onUs)||!within(driver.offUs)||driver.offUs<=driver.onUs)throw Error('MISSING_OR_UNSUPPORTED_DRIVER_PULSE')
 const pulseUs=driver.offUs-driver.onUs
 if(!(pulseUs<cycleUs)||!inBand(pulseUs,p.wireUs))throw Error('WIRE_DURATION_OUTSIDE_PROFILE')
 if(env.kind!=='SYNCHRONOUS_TERMINAL_VOLTAGE_AND_DELTA_PRESSURE'||!within(env.observedUs)||
    env.observedUs<driver.onUs||env.observedUs>driver.offUs)throw Error('VOLTAGE_PRESSURE_NOT_SYNCHRONOUS')
 if(!inBand(env.deltaKpa,p.deltaKpa))throw Error('DELTA_PRESSURE_OUTSIDE_PROFILE')
 const deadTimeUs=offsetAt(p,env.terminalVolts),effectiveUs=pulseUs-deadTimeUs
 if(!inBand(effectiveUs,p.linearUs))throw Error('SHORT_PULSE_OR_OFFSET_OUTSIDE_LINEAR_PROFILE')
 const injectedMg=effectiveUs/1000*p.flowMgPerMs
 if(!(num(injectedMg)&&injectedMg>0))throw Error('MASS_NOT_FINITE')
 if(air.kind!=='CALIBRATED_TRAPPED_AIR_MASS_NOT_MAF'||!within(air.observedUs)||!inBand(air.mg,p.trappedAirMg))throw Error('TRAPPED_CHARGE_UNAVAILABLE_OR_OUTSIDE_PROFILE')
 const massRatio=air.mg/injectedMg
 if(!inBand(massRatio,p.afr))throw Error('MIXTURE_OUTSIDE_VALIDATED_ENVELOPE')
 if(ckp.kind!=='PHASED_CKP_ADJACENT_MEASURED_EDGES'||ckp.reference!=='COMPRESSION_TDC_SAME_CYLINDER'||
    ckp.referenceId!==p.refs.timing.id||ckp.missingToothGap!==false||!within(ckp.leftUs)||!within(ckp.rightUs)||
    ckp.rightUs<=ckp.leftUs||!num(ckp.leftDegAtdc)||!num(ckp.rightDegAtdc)||
    Math.abs((ckp.rightDegAtdc-ckp.leftDegAtdc)-360/p.crankSlots)>1e-6)throw Error('UNPHASED_OR_NONADJACENT_CRANK_BRACKET')
 if(spark.kind!=='SECONDARY_DISCHARGE_OBSERVED'||!within(spark.atUs)||spark.atUs<ckp.leftUs||spark.atUs>ckp.rightUs)
  throw Error('SPARK_EVENT_UNAVAILABLE_OR_NOT_BRACKETED')
 // This is an interval, not a claim of constant angular velocity between teeth.
 const low=-ckp.rightDegAtdc-p.phaseReferenceErrorDeg, high=-ckp.leftDegAtdc+p.phaseReferenceErrorDeg
 if(high-low>p.maxBracketWidthDeg+1e-8||!inBand(low,p.timingBtdcDeg)||!inBand(high,p.timingBtdcDeg))
  throw Error('PHASE_UNCERTAINTY_OR_OUTSIDE_ENVELOPE')
 return fixed({status:p.mode==='SYNTHETIC_FIXTURE'?'FIXTURE_ONLY_NOT_CALIBRATION':'EXTERNAL_CAPTURE_WITHIN_PROFILE',
  sourceId:capture.id,profileId:p.id, key:fixed(key),avgRpm,pulseUs,deadTimeUs,effectiveUs,injectedMg,trappedAirMg:air.mg,massRatio,
  sparkBtdcDeg:fixed({lower:low,upper:high,
    linearEstimate:-(ckp.leftDegAtdc+(ckp.rightDegAtdc-ckp.leftDegAtdc)*(spark.atUs-ckp.leftUs)/(ckp.rightUs-ckp.leftUs))}),
  modelEnvelope:'PER_CYLINDER_ONLY_NOT_ECU_OEM_CERTIFICATION'})
}
