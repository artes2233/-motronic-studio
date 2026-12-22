// All values and hashes here are deliberately made-up arithmetic fixtures, not an OEM table.
import {stock7951Sha} from '../../../editor/src/lg1CalibrationContract.ts'
import type {EvidencePin,CalibrationTrust} from '../../../editor/src/lg1CalibrationContract.ts'
const kinds=['INJECTOR_DRIVER_PART_BINDING','INJECTOR_LINEAR_FLOW_AT_DELTA_P','INJECTOR_EFFECTIVE_OFFSET_CURVE',
 'CKP_COMPRESSION_TDC_AND_SECONDARY','CAPTURED_TRAPPED_AIR_CALIBRATION','SYNCHRONIZED_MEASUREMENT_CAPTURE'] as const
export function fixture(){
 const pins:EvidencePin[]=kinds.map((kind,i)=>({id:'FIXTURE-'+i,kind,sha256:String(i+1).repeat(64)}))
 const trust:CalibrationTrust={mode:'SYNTHETIC_FIXTURE',pins:new Map(pins.map(x=>[x.id,x]))}
 const part='fixture-injector-X',id='example-FIXTURE-only'
 const profile={schema:'lg1-charge-calibration/v1',id,romSha256:stock7951Sha,injectorPart:part,classification:'SYNTHETIC_FIXTURE',
  fuelInput:'OBSERVED_DRIVER_PULSE_US',phaseInput:'SECONDARY_DISCHARGE_AND_PHASED_CKP_TDC',airInput:'CAPTURED_TRAPPED_AIR_MG_PER_CYCLE',
  pulseProgram:'SINGLE_MEASURED_PULSE_PER_CYLINDER_PER_720',flowMgPerMs:2,
  deadTimeByTerminalVoltage:[{volts:10,offsetUs:1000},{volts:14,offsetUs:600}],
  crank:{slotsPer360:60,referenceErrorDeg:.4,maxBracketWidthDeg:8},
  envelope:{wireUs:[1200,12000],linearEffectiveUs:[1200,10500],deltaKpa:[270,330],rpm:[300,1400],trappedAirMg:[20,250],
   afr:[10,20],timingBtdcDeg:[-20,40]},provenance:{part:pins[0],flow:pins[1],deadTime:pins[2],crankAndSpark:pins[3],air:pins[4]}}
 const key={run:'example-run-01',cycle:2,cylinder:1,clockId:'fixture-shared-clock'}
 const sample={schema:'lg1-captured-charge/v1',romSha256:profile.romSha256,profileId:id,injectorPart:part,provenance:pins[5],...key,
  cycleBoundarySource:'TWO_CONSECUTIVE_PHASED_720_MARKS',cycleStartUs:1000000,cycleEndUs:1150000,
  driver:{kind:'INJECTOR_DRIVER_OBSERVED_EDGES',pulseCount:1,onUs:1010000,offUs:1012800,...key},
  environment:{kind:'SYNCHRONOUS_TERMINAL_VOLTAGE_AND_DELTA_PRESSURE',observedUs:1011300,terminalVolts:12,deltaKpa:300,...key},
  trappedAir:{kind:'CALIBRATED_TRAPPED_AIR_MASS_NOT_MAF',observedUs:1120000,mg:58.8,...key},
  crankBracket:{kind:'PHASED_CKP_ADJACENT_MEASURED_EDGES',reference:'COMPRESSION_TDC_SAME_CYLINDER',referenceId:pins[3].id,missingToothGap:false,
   leftUs:1110000,rightUs:1111250,leftDegAtdc:-18,rightDegAtdc:-12,...key},
  spark:{kind:'SECONDARY_DISCHARGE_OBSERVED',atUs:1110625,...key}}
 return {profile,sample,trust}
}
