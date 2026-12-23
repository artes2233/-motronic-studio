// Fixed read-only geometry: v1 intentionally admits only the one qualified B25 map.
// Reference: Studio tracker body index B25 #27; the second axis is D2 codes, not kPa/%.
const rpm=Object.freeze([800,1000,1320,1720,2200,2520,2960,3360,3760,4120,4520,5000,5400,5760,6000,6400]);
const d2=Object.freeze([20,30,40,52,64,78,92,106,120,134,148,162]);
export const REVIEW_GEOMETRY=Object.freeze({
 profile:'B25_7951',stockSha256:'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
 mapId:'map:F0FC',gridId:'b25-f0fc-knots',mode:'EXACT_KNOT',rpmUnit:'RPM',loadUnit:'D2_RAW',proposalUnit:'%',
 rpmKnots:rpm,d2Knots:d2,
});
const edges=knots=>[knots[0]-(knots[1]-knots[0])/2,...knots.slice(1).map((k,i)=>(k+knots[i])/2),
 knots.at(-1)+(knots.at(-1)-knots.at(-2))/2];
export const REVIEW_GRID=Object.freeze({id:REVIEW_GEOMETRY.gridId,rpmEdges:Object.freeze(edges(rpm)),loadEdges:Object.freeze(edges(d2))});
export const identicalKnots=(a,b)=>Array.isArray(a)&&a.length===b.length&&b.every((v,i)=>a[i]===v);
const reference=x=>typeof x==='string'&&x.trim()===x&&x.length>0&&x.length<=120&&!/[\u0000-\u001f\u007f]/u.test(x);
export function mapBinding(x,grid,loadUnit){
 const {profile,stockSha256,mapId,gridId,mode,rpmUnit,proposalUnit,rpmKnots,d2Knots}=REVIEW_GEOMETRY;
 if(!x||x.profile!==profile||x.stockSha256!==stockSha256||x.mapId!==mapId)
  throw Error('Профиль / карта не совпали: требуются эталон B25 7951 и F0FC.');
 if(x.baselineSha256!==stockSha256)
  throw Error('Не совпал исходный BIN прогона: для просмотра нужен явно указанный отпечаток эталона A (7951 B25).');
 if(x.rpmUnit!==rpmUnit||x.loadUnit!==loadUnit||loadUnit!=='D2_RAW'||x.proposalUnit!==proposalUnit)
  throw Error('Единицы не совпали: нужны об/мин и исходный D2_RAW, результат только в %. kPa/% нагрузки не переводятся.');
 if(x.mode!==mode||grid?.id!==gridId||!identicalKnots(x.rpmKnots,rpmKnots)||!identicalKnots(x.d2Knots,d2Knots)||
    !identicalKnots(grid.rpmEdges,REVIEW_GRID.rpmEdges)||!identicalKnots(grid.loadEdges,REVIEW_GRID.loadEdges))
  throw Error('Оси не совпали: приём только на точных узлах F0FC, без переноса между сетками.');
 if(!reference(x.d2Ref)||!reference(x.profileRef))
  throw Error('Нет источника синхронного D2 RAW и подтверждения профиля данного прогона.');
 return {...REVIEW_GEOMETRY,rpmKnots:[...rpmKnots],d2Knots:[...d2Knots],d2Ref:x.d2Ref,profileRef:x.profileRef,baselineSha256:x.baselineSha256};
}
export function editorGeometryMatches(entry){
 return entry?.id===REVIEW_GEOMETRY.mapId&&entry.kind==='map'&&entry.rows===rpm.length&&entry.cols===d2.length&&entry.width===1&&!entry.signed&&
  entry.axes?.y?.varId===0xcd&&entry.axes?.x?.varId===0xd2&&
  identicalKnots(entry.axes.y.raw,rpm.map(v=>v/40))&&identicalKnots(entry.axes.x.raw,d2);
}
