export const MAX_SIZE: number
export const F0FC: Readonly<{tag:'F0FC';base:number;rows:number;cols:number}>
export type Side = 'control'|'trial'
export interface ArchiveRead {map:'F0FC';side:Side;address:number;raw:number;pc:number;last:number;slot:number;t:number;run:string}
export interface Channel {key:string;title:string;unit:string;layer:string}
export interface Sample {slot:number;clock:number;t:number;vals:Record<string,number|null|undefined>}
export interface Archive {schema:string;run:string;source:'VM'|'VM_PAIR'|'MODEL'|'WIDEBAND_LIVE'|'MODEL_WIDEBAND'|'STOCK_KW71';channels:Channel[];samples:Sample[];duration:number;counts:Record<Side,number[]>|null}
export interface Finding {kind:'GAP'|'RPM_MISMATCH'|'TELEMETRY_UNAVAILABLE';from:number;to:number;firstSlot:number;lastSlot:number;detail:string;side?:Side;missingSlots?:number;maxRpmDelta?:number;modelRpm?:number;ramRpm?:number}
export interface Report {issues:Finding[];signals:{rpm:string;telemetry:string;dtc:string}}
export function parse(text:string):Archive
export function at(run:Archive|null,t:number):Sample|null
export function segments(run:Archive,key:string):[number,number][][]
export function archiveRead(run:Archive|null,t:number,side:Side):ArchiveRead|null
export function archiveReport(run:Archive|null):Report
