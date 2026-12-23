// Validates the latest pinned native window. Rolling rates/history never become current reads.
type MapRow={dataAddr:number;rows:number;cols:number}
type Scope={source:string;run:string|null;done:boolean;frame:{slot:number;nativeTick?:number}|null;mapEvidence?:unknown}
export type NativeMapHit={map:number;count:number;nativeTick:number;pc:number;address:number;raw:number}
const natural=(n:unknown,min:number,max:number):n is number=>typeof n==='number'&&Number.isSafeInteger(n)&&n>=min&&n<=max
export function currentMapReads(v:Scope,maps:readonly MapRow[],stock:ArrayLike<number>):NativeMapHit[]{
 const e=v.mapEvidence as {schema?:unknown;nativeHz?:unknown;run?:unknown;epoch?:unknown;kind?:unknown;semantics?:unknown;slot?:unknown;nativeStart?:unknown;nativeEnd?:unknown;hits?:unknown}|null
 const f=v.frame
 if(v.done||!f||v.source!=='B25_VM'||!v.run||!/^[0-9a-f]{32}$/.test(v.run)||!e||
    e.schema!=='studio-v2-map-evidence/v1'||e.nativeHz!==12000000||e.run!==v.run||e.epoch!==1||
    e.kind!=='window'||e.semantics!=='last-read-per-map-per-slot'||e.slot!==f.slot||
    !natural(f.slot,0,Math.floor((Number.MAX_SAFE_INTEGER-200)/480000)-1)||
    !natural(e.nativeEnd,(f.slot+1)*480000,(f.slot+1)*480000+199)||e.nativeEnd!==f.nativeTick||
    !natural(e.nativeStart,f.slot*480000,f.slot?f.slot*480000+199:0)||
    !Array.isArray(e.hits)||e.hits.length>99)return []
 const ids=new Set<number>(),result:NativeMapHit[]=[]
 for(const h of e.hits){
  if(!h||f.slot<25||!natural(h.map,1,Math.min(99,maps.length))||ids.has(h.map)||!natural(h.count,1,360000)||
     !natural(h.nativeTick,e.nativeStart,e.nativeEnd-1)||!natural(h.pc,0,65535)||
     !natural(h.address,32768,65535)||!natural(h.raw,0,255))return []
  const m=maps[h.map-1],i=h.address-32768
  if(!m||i<m.dataAddr||i>=m.dataAddr+m.rows*m.cols||stock[i]!==h.raw)return []
  ids.add(h.map);result.push(h)
 }
 return result
}
