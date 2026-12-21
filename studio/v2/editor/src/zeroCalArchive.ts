// Strict presentation for a compact historical proof, not a live transport or launch option.
export type ZeroCalRun={
 profile:string;namedRpm:number;namedCoolant:number;modelSeconds:number;archivedOff:true
}
export type ZeroCalArchive={
 schema:'studio-zero-cal-archive-summary/v1';source:'ARCHIVE';runtime:'UNAVAILABLE';profile:'ZERO_CAL_14400';
 modelClockHz:8000000;archiveSha256:string;runs:[ZeroCalRun,ZeroCalRun]
}
const SHA='df6d568bd8e8c0495afd63ef32656b5a4012771b13ca51817c5483ea62c721a7'
function rec(x:unknown):Record<string,unknown>|null {
 return typeof x==='object'&&x!==null&&!Array.isArray(x)?x as Record<string,unknown>:null
}
export function zeroCalArchive(value:unknown):ZeroCalArchive|null{
 const x=rec(value)
 if(!x||x.schema!=='studio-zero-cal-archive-summary/v1'||x.source!=='ARCHIVE'||x.runtime!=='UNAVAILABLE'||
   x.profile!=='ZERO_CAL_14400'||x.modelClockHz!==8_000_000||x.archiveSha256!==SHA||!Array.isArray(x.runs)||x.runs.length!==2)return null
 const expect=[['ZERO_CAL_14400_CADENCE_PROBE',2,2.777743],['ZERO_CAL_14400_VIRTUAL_DME31_60S',48,62.576298]] as const
 for(let i=0;i<expect.length;i++){
  const r=rec(x.runs[i]),[profile,count,seconds]=expect[i]
  if(!r||r.profile!==profile||r.namedRpm!==count||r.namedCoolant!==count||r.modelSeconds!==seconds||r.archivedOff!==true)return null
 }
 return x as ZeroCalArchive
}
