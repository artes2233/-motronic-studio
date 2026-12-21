import type {MslReport} from './msl-evidence.mjs'
import type {MapBinding} from './recommendation-profile.mjs'
export type ReviewBundle={schema:'motronic.mixture.calibration-review.v1';report:MslReport&{mapMatch:MapBinding};mapId:'map:F0FC';proposalUnit:'%';applied:false}
export function reviewContractTemplate(logSha256:string):unknown
export function makeRecommendationReview(input:MslReport):ReviewBundle
export function recommendationCsv(bundle:ReviewBundle):string
export function replayRecommendation(file:Uint8Array|ArrayBuffer,mslBytes:Uint8Array|ArrayBuffer,contractBytes:Uint8Array|ArrayBuffer):Promise<{bundle:ReviewBundle;kind:'JSON'|'CSV'}>
export function sourceBytes(text:string):Uint8Array<ArrayBuffer>
