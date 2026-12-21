export type MapBinding={
 profile:'B25_7951';stockSha256:string;mapId:'map:F0FC';gridId:'b25-f0fc-knots';mode:'EXACT_KNOT'
 rpmUnit:'RPM';loadUnit:'D2_RAW';proposalUnit:'%';rpmKnots:readonly number[];d2Knots:readonly number[]
 d2Ref:string;profileRef:string;baselineSha256:string
}
export const REVIEW_GEOMETRY:Readonly<Omit<MapBinding,'d2Ref'|'profileRef'|'baselineSha256'>>
export const REVIEW_GRID:Readonly<{id:MapBinding['gridId'];rpmEdges:readonly number[];loadEdges:readonly number[]}>
export function editorGeometryMatches(entry:unknown):boolean
export function identicalKnots(a:unknown,b:readonly number[]):boolean
export function mapBinding(value:unknown,grid:unknown,loadUnit:unknown):MapBinding
