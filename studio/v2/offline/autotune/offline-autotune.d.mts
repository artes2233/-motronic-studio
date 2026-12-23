export type WidebandSource='SYNTHETIC_WIDEBAND'|'WIDEBAND_ARCHIVE'
export type MixtureCell={
  cell:string
  observedLambda:number|null
  targetLambda:number
  samples:number
  coverageMs:number
  sources:WidebandSource[]
  cellExclusions:Record<string,number>
  status:'PROPOSAL_ONLY'|'INSUFFICIENT_DATA'|'INCONSISTENT_DATA'
  confidence:'NONE'|'PRELIMINARY'|'HIGH_REPEATABILITY'
  correctionPct:number|null
  rawPct?:number
  spreadPct?:number
  reason?:string
  limited?:boolean
}
export type MixtureReport={
  schema:'motronic.autotune.offline.v1'
  mode:'OFFLINE_VIRTUAL'
  runId:string
  applied:false
  formula:string
  assumption:string
  warnings:string[]
  accepted:number
  excluded:number
  exclusionCounts:Record<string,number>
  cells:MixtureCell[]
}
export function proposeOffline(input:unknown):MixtureReport

export function proposeLive(input:unknown):Omit<MixtureReport,"schema"|"mode"|"cells"> & {schema:"motronic.autotune.live.v1";mode:"LIVE_REVIEW";cells:(Omit<MixtureCell,"sources"> & {sources:string[]})[]}
