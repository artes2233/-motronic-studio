import assert from 'node:assert/strict'
import {test} from 'node:test'
import {admitCalibration,evaluateCapturedCharge} from '../editor/src/lg1CalibrationContract.ts'
import {fixture} from './fixtures/lg1-calibration/fixture-data.mts'
test('dimensioned arithmetic, voltage-dependent separate offset, bounded BTDC at phased crank',()=>{
 const {profile,sample,trust}=fixture(),p=admitCalibration(profile,trust),g=evaluateCapturedCharge(p,sample,trust)
 assert.equal(g.status,'FIXTURE_ONLY_NOT_CALIBRATION')
 assert.equal(g.avgRpm,800)
 assert.equal(g.pulseUs,2800);assert.equal(g.deadTimeUs,800);assert.equal(g.effectiveUs,2000);assert.equal(g.injectedMg,4)
 assert.equal(g.massRatio,14.7);assert.equal(g.sparkBtdcDeg.linearEstimate,15)
 assert.equal(g.sparkBtdcDeg.lower,11.6);assert.equal(g.sparkBtdcDeg.upper,18.4)
 const q=evaluateCapturedCharge(p,{...sample,environment:{...sample.environment,terminalVolts:14}},trust)
 assert.equal(q.pulseUs,2800);assert.equal(q.deadTimeUs,600);assert.equal(q.injectedMg,4.4)
})
test('KB44-style digital 6040 or normal diagnostic load are not pulse width; AE or HSO not spark',()=>{
 const {profile,sample,trust}=fixture(),p=admitCalibration(profile,trust)
 for(const fuelInput of ['DIGITAL_6040_ONLY','UNKNOWN_DIGITAL'])assert.throws(()=>admitCalibration({...profile,fuelInput},trust),/NO_TIME_UNITS/)
 assert.throws(()=>admitCalibration({...profile,fuelInput:'DME31_LASTSIGNAL_MS'},trust),/UNSUPPORTED_FUEL_INPUT/)
 for(const kind of ['DIAGNOSTIC_AE_ANGLE','LOGICAL_HSO0_EDGE','COIL_DWELL_ESTIMATE'])
  assert.throws(()=>evaluateCapturedCharge(p,{...sample,spark:{...sample.spark,kind}},trust),/SPARK_EVENT/)
})
test('measured path must be admitted by independent role/digest pins, fixture does not qualify',()=>{
 const {profile,trust,sample}=fixture(),p=admitCalibration(profile,trust)
 assert.throws(()=>admitCalibration({...profile,classification:'TRUSTED_EXTERNAL_BYTES'},trust),/TRUST_MODE/)
 const copy={...p};assert.throws(()=>evaluateCapturedCharge(copy,sample,trust),/PROFILE_NOT_ADMITTED/)
 assert.throws(()=>admitCalibration({...profile,romSha256:'f'.repeat(64)},trust),/SCHEMA_OR_ROM/)
 const fakeFlow={...profile.provenance.flow,sha256:'f'.repeat(64)}
 assert.throws(()=>admitCalibration({...profile,provenance:{...profile.provenance,flow:fakeFlow}},trust),/EVIDENCE_NOT_PINNED/)
 assert.throws(()=>admitCalibration({...profile,provenance:{...profile.provenance,flow:profile.provenance.deadTime}},trust),/EVIDENCE_PROVENANCE/)
 const short=new Map(trust.pins);short.delete(profile.provenance.deadTime.id)
 assert.throws(()=>evaluateCapturedCharge(p,sample,{...trust,pins:short}),/EVIDENCE_NOT_PINNED/)
})
test('not extrapolated or clamped outside injector, voltage, pressure and mixture envelopes',()=>{
 const {profile,sample,trust}=fixture(),p=admitCalibration(profile,trust)
 for(const v of [9.999,14.001,NaN]){
  assert.throws(()=>evaluateCapturedCharge(p,{...sample,environment:{...sample.environment,terminalVolts:v}},trust),/VOLTAGE_OUTSIDE/)
 }
 assert.throws(()=>evaluateCapturedCharge(p,{...sample,environment:{...sample.environment,deltaKpa:331}},trust),/DELTA_PRESSURE/)
 assert.throws(()=>evaluateCapturedCharge(p,{...sample,driver:{...sample.driver,offUs:1011500}},trust),/SHORT_PULSE/)
 assert.throws(()=>evaluateCapturedCharge(p,{...sample,trappedAir:{...sample.trappedAir,mg:20}},trust),/MIXTURE_OUTSIDE/)
 assert.throws(()=>evaluateCapturedCharge(p,{...sample,trappedAir:{...sample.trappedAir,kind:'MAF'}},trust),/TRAPPED_CHARGE_UNAVAILABLE/)
 assert.throws(()=>evaluateCapturedCharge(p,{...sample,driver:{...sample.driver,pulseCount:2}},trust),/UNSUPPORTED/)
 assert.throws(()=>evaluateCapturedCharge(p,{...sample,driver:{...sample.driver,offUs:1150000}},trust),/MISSING_OR_UNSUPPORTED/)
})
test('capture refuses unphased, wrong-cylinder, wrong-clock, missing tooth and stale timing',()=>{
 const {profile,sample,trust}=fixture(),p=admitCalibration(profile,trust)
 assert.throws(()=>evaluateCapturedCharge(p,{...sample,cycleBoundarySource:'MODEL_RPM'},trust),/UNPHASED_CYCLE/)
 for(const other of [{run:'other'}, {cycle:1}, {clockId:'other'}, {cylinder:4}]){
  assert.throws(()=>evaluateCapturedCharge(p,{...sample,spark:{...sample.spark,...other}},trust),/MIXED_RUN_CYCLE_OR_CLOCK/)
 }
 assert.throws(()=>evaluateCapturedCharge(p,{...sample,crankBracket:{...sample.crankBracket,missingToothGap:true}},trust),/NONADJACENT/)
 assert.throws(()=>evaluateCapturedCharge(p,{...sample,crankBracket:{...sample.crankBracket,rightDegAtdc:0}},trust),/NONADJACENT/)
 assert.throws(()=>evaluateCapturedCharge(p,{...sample,spark:{...sample.spark,atUs:1100000}},trust),/NOT_BRACKETED/)
 assert.throws(()=>evaluateCapturedCharge(p,{...sample,environment:{...sample.environment,observedUs:1120000}},trust),/NOT_SYNCHRONOUS/)
 const limited=admitCalibration({...profile,envelope:{...profile.envelope,timingBtdcDeg:[0,16]}},trust)
 assert.throws(()=>evaluateCapturedCharge(limited,sample,trust),/PHASE_UNCERTAINTY_OR_OUTSIDE_ENVELOPE/)
})
