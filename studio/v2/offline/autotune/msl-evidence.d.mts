import type {MapBinding} from "./recommendation-profile.mjs"
export const MAX_MSL_BYTES:number
export const MAX_REPORT_BYTES:number
export type MslSummary={format:string;rows:number;marked:number;timeUnit:'ms'|'s';durationMs:number;synthetic:boolean;columns:number;
  ratioChannels:{name:string;unit:'lambda'|'AFR'}[];requiredRoles:string[];admission:'FORMAT_ONLY'}
export type MslCell={r:number;c:number;targetLambda:number|null;observedLambda:number|null;correctionPct:number|null;
  reason:string|null;status:'WITHHELD'|'PROPOSAL_ONLY';metrics:{samples:number;coverageMs:number;visits:number;
  rawPct:number|null;madPct:number|null;agreement:number|null;limited:boolean}}
export type MslReport={schema:'motronic.mixture.msl-project.v1';mode:'OFFLINE_REVIEW';proposalOnly:true;applied:false;
 evidence:{origin:'SYNTHETIC_FIXTURE'|'MEASURED_WIDEBAND_DECLARED';physicalVerification:'NOT_INDEPENDENTLY_VERIFIED';
  captureId:string;instrument:string;calibrationRef:string;channelRef:string;stateRef:string;delayRef:string;
  logSha256:string;contractSha256:string;format:string;sourceTimeUnit:string;
  observedUnit:'AFR'|'lambda';observedAfrBasis:number|null;targetUnit:'AFR'|'lambda';targetAfrBasis:number|null};
 grid:{id:string;rpmEdges:number[];loadEdges:number[];loadUnit:'kPa'|'%'|'D2_RAW'};
 mapMatch?:MapBinding;
 timing:{delayMs:number;uncertaintyMs:number;maxGapMs:number;settleMs:number;minSpacingMs:number};
 qualification:{minSamples:number;minCoverageMs:number;maxCorrectionPct:number;maxMadPct:number};
 totals:{rows:number;accepted:number;excluded:number;reasons:Record<string,number>};formula:string;assumption:string;cells:MslCell[]}
export function inspectMsl(text:string):MslSummary
export function contractTemplate(logSha256:string):unknown
export function analyzeMsl(text:string,contract:unknown,digests:{logSha256:string;contractSha256:string}):MslReport
export function reopenMslReport(source:string):MslReport
