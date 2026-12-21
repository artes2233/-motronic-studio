// Browser/Node offline transport for recommendations; no ROM, overlays, device or network imports.
import {analyzeMsl,contractTemplate,MAX_MSL_BYTES,MAX_REPORT_BYTES,reopenMslReport} from './msl-evidence.mjs';
import {mapBinding,REVIEW_GEOMETRY,REVIEW_GRID} from './recommendation-profile.mjs';
const schema='motronic.mixture.calibration-review.v1';
const encoder=new TextEncoder();
const decoder=new TextDecoder('utf-8',{fatal:true});
const stable=v=>JSON.stringify(ordered(v));
const ordered=v=>v&&typeof v==='object'?(Array.isArray(v)?v.map(ordered):
 Object.fromEntries(Object.keys(v).sort().map(k=>[k,ordered(v[k])]))):v;
const field=o=>o??'';
const csvColumns=['schema','profile','map_id','origin','msl_sha256','contract_sha256','rpm_unit','load_unit','proposal_unit',
 'row','column','rpm','d2_raw','status','target_lambda','observed_lambda','proposal_pct','samples','coverage_ms','reason'];
export function reviewContractTemplate(logSha256){
 const c=contractTemplate(logSha256);
 return {...c,loadUnit:'D2_RAW',columns:{...c.columns,rpm:'RPM',load:'D2_RAW'},
  target:{id:REVIEW_GRID.id,unit:'lambda',afrBasis:null,rpmEdges:[...REVIEW_GRID.rpmEdges],loadEdges:[...REVIEW_GRID.loadEdges],
   values:REVIEW_GEOMETRY.rpmKnots.map(()=>REVIEW_GEOMETRY.d2Knots.map(()=>null))},
  mapMatch:{...REVIEW_GEOMETRY,d2Ref:'',profileRef:'',baselineSha256:''}};
}
export function makeRecommendationReview(input){
 if(!input?.mapMatch)throw Error('Этот отчёт не связан с редактором: нужен отдельный D2_RAW и узлы F0FC, kPa/% не подходят.');
 const report=reopenMslReport(JSON.stringify(input));
 const binding=report.mapMatch;
 if(!report.cells.some(c=>c.status==='PROPOSAL_ONLY'))
  throw Error('Нет ни одной допущенной ячейки. Причины остались в исходном отчёте MSL.');
 return {schema,report,mapId:binding.mapId,proposalUnit:binding.proposalUnit,applied:false};
}
export function recommendationCsv(bundle){
 const {schema,report}=bundle,{mapMatch:m,evidence:e}=report;
 return [csvColumns.join(','),...report.cells.map(c=>[
  schema,m.profile,m.mapId,e.origin,e.logSha256,e.contractSha256,m.rpmUnit,m.loadUnit,m.proposalUnit,
  c.r+1,c.c+1,m.rpmKnots[c.r],m.d2Knots[c.c],c.status,
  c.targetLambda,c.observedLambda,c.correctionPct,c.metrics.samples,c.metrics.coverageMs,c.reason
 ].map(field).join(','))].join('\n')+'\n';
}
async function digest(bytes){
 if(!globalThis.crypto?.subtle)throw Error('Локальная проверка SHA-256 недоступна в этом браузерном контексте.');
 return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
}
function requireSource(bytes,limit,name){
 if(!(bytes instanceof ArrayBuffer)&&!(bytes instanceof Uint8Array))throw Error('Нет исходного файла '+name+'.');
 if(!bytes.byteLength||bytes.byteLength>limit)throw Error('Некорректный размер '+name+'.');
}
export async function replayRecommendation(file,mslBytes,contractBytes){
 requireSource(file,MAX_REPORT_BYTES,'JSON/CSV предложений');
 requireSource(mslBytes,MAX_MSL_BYTES,'MSL');
 requireSource(contractBytes,MAX_REPORT_BYTES,'JSON-контракта');
 const source=decoder.decode(mslBytes);
 const contractText=decoder.decode(contractBytes);
 const formatted=decoder.decode(file).trimStart();
 let context,raw,kind;
 if(formatted.startsWith('{')){
  kind='JSON';
  try{raw=JSON.parse(formatted);}catch{throw Error('Некорректный JSON предпросмотра.');}
  if(raw?.schema!==schema||raw.applied!==false)throw Error('Нужен отдельный JSON предложений F0FC, не изменённый BIN и не старый отчёт.');
  const r=raw.report;
  const map=mapBinding(r?.mapMatch,r?.grid,r?.grid?.loadUnit);
  if(raw.mapId!==map.mapId||raw.proposalUnit!==map.proposalUnit)throw Error('Внешний идентификатор карты или единица не совпали.');
  context=r?.evidence;
 }else{
  kind='CSV';const lines=formatted.replace(/\r\n/g,'\n').split('\n');
  if(lines[0]!==csvColumns.join(','))throw Error('CSV не является экспортом предложений F0FC.');
  const [s,p,m,origin,logSha256,contractSha256,rpmUnit,loadUnit,proposalUnit]=lines[1]?.split(',')??[];
  if(s!==schema||p!==REVIEW_GEOMETRY.profile||m!==REVIEW_GEOMETRY.mapId)throw Error('Профиль / карта CSV не совпали.');
  if(rpmUnit!=='RPM'||loadUnit!=='D2_RAW'||proposalUnit!=='%')throw Error('Единицы CSV не совпали.');
  context={origin,logSha256,contractSha256};
 }
 const [logSha256,contractSha256]=await Promise.all([digest(mslBytes),digest(contractBytes)]);
 if(context?.logSha256!==logSha256||context?.contractSha256!==contractSha256)
  throw Error('Источник не совпал: SHA-256 исходного MSL или JSON-контракта отличается.');
 let meta;
 try{meta=JSON.parse(contractText);}catch{throw Error('Не удалось прочитать исходный JSON-контракт.');}
 const report=analyzeMsl(source,meta,{logSha256,contractSha256});
 if(context?.origin!==report.evidence.origin)throw Error('Источник не совпал: маркировка происхождения отличается от исходного MSL и контракта.');
 const replay=makeRecommendationReview(report);
 const same=kind==='JSON'?stable(raw)===stable(replay):
  formatted.replace(/\r\n/g,'\n').trimEnd()===recommendationCsv(replay).trimEnd();
 if(!same)throw Error('Карточка не совпала с расчётом: проверьте оси/ячейки, значения и метрики. Перенос между сетками запрещён.');
 return {bundle:replay,kind};
}
// Synthetic fixture helper. Browser export preserves the exact text hashed by analyzeMsl.
export const sourceBytes=text=>encoder.encode(text);
