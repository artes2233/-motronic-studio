import {proposeLive} from './offline-autotune.mjs'
export type Target={unit:'lambda'|'AFR';rpm:number[];load:number[];values:number[][]}
export type Telemetry={runId:string;timeMs:number;source:'ZEROCAL_AA55'|'VIRTUAL_BENCH';rpm:number|null;load:number|null;throttle:number|null;coolant:number|null;running:boolean|null;fuelCut:boolean|null;misfire:boolean|null;closedLoop:boolean|null;narrowbandVolts:number|null;o2Integrator?:number|null}
export type Sample={source:string;quality:string;lambda:number|null;receivedMs:number;sequence:number;session:string}
export function defaultTarget():Target
export function analogConversion(volts:number):{source:string;quality:string;lambda:number|null;afrGasoline:number|null}
export class LiveAutoTune {
 constructor(input:{runId:string;source:Telemetry['source'];target?:Target;stoichAfr?:number;options?:Record<string,number>})
 runId:string;source:Telemetry['source'];frames:Telemetry[];measurements:unknown[];options:Record<string,number>
 frame(frame:Telemetry):void
 measurement(sample:Sample,nowMs:number):boolean
 report():ReturnType<typeof proposeLive>
 exportLog():unknown
 preview(cell:string):{source:string;applied:false;cell:string;fuelScale:number;observedLambda:number;predictedLambda:number;targetLambda:number}
}
