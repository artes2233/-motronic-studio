// Import and an offline proposal only. No network, transport, ECU, map file or actuator dependency.
import {mapBinding} from './recommendation-profile.mjs';
export const MAX_MSL_BYTES=8_388_608, MAX_REPORT_BYTES=1_048_576;
const MAX_ROWS=100_000, MAX_AXIS=25;
const CONTRACT='motronic.wideband.msl-contract.v1', PROJECT='motronic.mixture.msl-project.v1';
const ROLES=['time','rpm','load','signal','valid','running','warm','steady','fuelCut','misfire','closedLoop'];
const FLAG_FIELDS=['valid','running','warm','steady','fuelCut','misfire','closedLoop'];
const ORIGINS=['SYNTHETIC_FIXTURE','MEASURED_WIDEBAND_DECLARED'];
const sha=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
const bad=(code,reason)=>{const error=new Error(reason); error.code=code;throw error;};
const obj=v=>v!==null&&typeof v==='object'&&!Array.isArray(v);
const finite=(v,lo,hi)=>Number.isFinite(v)&&v>=lo&&v<=hi;
const text=(v,n=100)=>typeof v==='string'&&v.trim()===v&&v.length>0&&v.length<=n&&!/[\u0000-\u001f\u007f]/u.test(v);
const id=v=>typeof v==='string'&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,55}$/.test(v);
const tokens=s=>s.split('\t').map(v=>{v=v.trim();return v.startsWith('"')&&v.endsWith('"')?v.slice(1,-1):v;});
function unit(u){
 switch(u.trim().toLowerCase()){
  case 'sec':case 's':return 's';case 'ms':return 'ms';
  case 'rpm':case '1/min':case 'об/мин':return 'rpm';
  case 'lambda':case 'λ':return 'lambda';case 'afr':return 'AFR';
  case 'kpa':return 'kPa';case 'd2_raw':return 'D2_RAW';case '%':return '%';case 'bool':return 'bool';case 'bit':return 'bool';
  default:return null;
 }
}
const numeric=s=>/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(s)?Number(s):NaN;
const flag=s=>s==='0'?false:s==='1'?true:null;
const precision=x=>Math.round(x*1e6)/1e6;

export function parseMsl(log){
 if(typeof log!=='string'||BufferlessLength(log)>MAX_MSL_BYTES||/\0/u.test(log))bad('MSL_ENCODING','Нужен текстовый MSL (UTF-8 / ASCII) до 8 МиБ, не бинарный MLG.');
 const lines=log.replace(/^\uFEFF/,'').split(/\r?\n/);
 const at=lines.slice(0,32).findIndex(l=>l.includes('\t')&&tokens(l).includes('Time'));
 if(at<0||!lines[at+1])bad('MSL_HEADER','Нет пары строк MSL: колонки с Time и строка единиц.');
 const headers=tokens(lines[at]),units=tokens(lines[at+1]);
 if(headers.length<2||headers.length>512||units.length!==headers.length||
    headers.some(h=>!text(h,128))||new Set(headers).size!==headers.length)
  bad('MSL_COLUMNS','Строки колонок и единиц различаются или есть пустые/повторные имена.');
 const time=headers.indexOf('Time'),u=unit(units[time]);
 if(u!=='ms'&&u!=='s')bad('MSL_TIME_UNIT','У Time должна быть явная единица sec/s или ms.');
 const rows=[];
 let previous=-Infinity,first=null,marked=0;
 for(let i=at+2;i<lines.length;i++){
  const raw=lines[i];
  if(!raw.trim())continue;
  if(/^\s*"?MARK(?:\b|\t)/.test(raw)){marked++;continue;}
  if(rows.length>=MAX_ROWS)bad('MSL_LIMIT','MSL содержит более 100 000 строк.');
  // Failing closed on row length prevents a missing field silently shifting every mapped channel.
  const fields=tokens(raw);
  if(fields.length!==headers.length)bad('MSL_ROW_WIDTH','Неверная ширина строки '+(i+1)+'.');
  const s=numeric(fields[time])* (u==='s'?1000:1);
  if(!finite(s,-1e10,1e10)||s<=previous)bad('MSL_CLOCK','Нужна одна непрерывная шкала Time без повторов и сбросов: строка '+(i+1)+'.');
  if(first===null)first=s;
  if(s-first>43_200_000)bad('MSL_LIMIT','Одна сессия не должна превышать 12 часов.');
  rows.push({t:precision(s-first),fields});previous=s;
 }
 if(rows.length<2)bad('MSL_EMPTY','Нужно минимум два наблюдения.');
 if(rows.some((row,i)=>i&&row.t<=rows[i-1].t))bad('MSL_CLOCK','Такты неразличимы после нормализации в миллисекунды.');
 return {headers,units,rows,timeUnit:u,marked,synthetic:lines.slice(0,at).some(x=>/^;\s*MOTRONIC_SYNTHETIC_FIXTURE\s*$/.test(x.trim()))};
}
function BufferlessLength(v){return typeof v==='string'?new TextEncoder().encode(v).byteLength:Infinity;}
export function inspectMsl(log){
 const m=parseMsl(log);
 return {format:'TUNERSTUDIO_MSL_TEXT',rows:m.rows.length,marked:m.marked,timeUnit:m.timeUnit,durationMs:m.rows.at(-1).t,
  synthetic:m.synthetic,columns:m.headers.length,
  ratioChannels:m.headers.map((name,i)=>({name,unit:unit(m.units[i])})).filter(v=>v.unit==='AFR'||v.unit==='lambda'),
  requiredRoles:[...ROLES],admission:'FORMAT_ONLY'};
}
export function contractTemplate(logSha){
 if(!sha(logSha))bad('FINGERPRINT','Нет SHA-256 исходного MSL.');
 return {schema:CONTRACT,logSha256:logSha,
  capture:{id:'',origin:'',instrument:'',calibrationRef:'',channelRef:'',stateRef:'',delayRef:''},
  columns:{...Object.fromEntries(ROLES.map(k=>[k,''])),time:'Time'},
  observed:{unit:'',afrBasis:null},loadUnit:'',flagEncoding:{unitless01:false},
  target:{id:'',unit:'lambda',afrBasis:null,rpmEdges:[],loadEdges:[],values:[]},
  timing:{delayMs:null,uncertaintyMs:null,maxGapMs:null,settleMs:null,minSpacingMs:null},
  qualification:{minSamples:null,minCoverageMs:null,maxCorrectionPct:null,maxMadPct:null}};
}
function basis(o){
 if(o.unit==='lambda')return 1;
 if(o.unit==='AFR'&&finite(o.afrBasis,4,30))return o.afrBasis;
 bad('AFR_BASIS','Для каждого AFR нужна собственная документированная шкала AFR при λ=1.');
}
const loadUnits=['kPa','%','D2_RAW'];
const maxLoad=u=>u==='%'?100:u==='D2_RAW'?255:500;
const edges=(x,lo,hi)=>Array.isArray(x)&&x.length>=2&&x.length<=MAX_AXIS+1&&x.every((v,i)=>finite(v,lo,hi)&&(!i||v>x[i-1]));
export function analyzeMsl(log,meta,digests){
 const m=parseMsl(log),q=meta?.qualification,t=meta?.timing,cap=meta?.capture,obs=meta?.observed,g=meta?.target;
 if(meta?.schema!==CONTRACT||!sha(digests?.logSha256)||!sha(digests?.contractSha256)||!sha(meta?.logSha256))
  bad('CONTRACT_REQUIRED','Нужен контракт MSL v1 с отпечатками исходного файла и контракта.');
 if(meta.logSha256!==digests.logSha256)bad('SOURCE_MISMATCH','SHA-256 MSL не совпадает с контрактом.');
 if(!obj(cap)||!id(cap.id)||!ORIGINS.includes(cap.origin)||!['instrument','calibrationRef','channelRef','stateRef','delayRef'].every(k=>text(cap[k],120)))
  bad('SOURCE_UNQUALIFIED','Укажите происхождение, ШДК, свидетельства привязки каналов/состояний, калибровки и задержки.');
 if(m.synthetic&&cap.origin!=='SYNTHETIC_FIXTURE')bad('SYNTHETIC_IS_NOT_MEASURED','Маркированный тестовый MSL нельзя выдать за измерение.');
 if(!obj(meta.columns)||!ROLES.every(k=>text(meta.columns[k],128))||
    new Set(ROLES.map(k=>meta.columns[k])).size!==ROLES.length)
  bad('COLUMN_MAPPING','Нужны раздельные Time, RPM, нагрузка, измерение ШДК, валидность и 6 флагов состояний.');
 const index=Object.fromEntries(ROLES.map(k=>[k,m.headers.indexOf(meta.columns[k])]));
 if(ROLES.some(k=>index[k]<0)||meta.columns.time!=='Time')
  bad('COLUMN_MISSING','Отмеченный в контракте канал отсутствует в MSL.');
 if(/target|command|request|desired|цель|задан/i.test(meta.columns.signal))
  bad('TARGET_NOT_MEASURED','Целевая/командная смесь не является измеренным каналом ШДК.');
 const channelUnit=k=>unit(m.units[index[k]]);
 if(!obj(obs)||!['lambda','AFR'].includes(obs.unit)||channelUnit('signal')!==obs.unit)
  bad('SIGNAL_UNIT','Единица измеренного канала должна прямо совпасть с λ или AFR; напряжение не принимается.');
 if(channelUnit('rpm')!=='rpm'||!loadUnits.includes(meta.loadUnit)||channelUnit('load')!==meta.loadUnit||
    FLAG_FIELDS.some(k=>channelUnit(k)!=='bool'&&!(meta.flagEncoding?.unitless01===true&&!m.units[index[k]])))
  bad('STATE_UNIT','RPM, нагрузка и логические флаги должны иметь явные соответствующие единицы MSL.');
 if(!obj(g)||!id(g.id)||!edges(g.rpmEdges,0,25_000)||!edges(g.loadEdges,0,maxLoad(meta.loadUnit))||
    !Array.isArray(g.values)||g.values.length!==g.rpmEdges.length-1)
  bad('TARGET_GRID','Нужна контрольная сетка цели с возрастающими границами RPM/нагрузки.');
 let binding=null;
 if(meta.loadUnit==='D2_RAW'||meta.mapMatch!==undefined){
  if(!/^D2(?:[ _]RAW)?$/i.test(meta.columns.load))
   bad('D2_SOURCE','Для переноса нужен отдельный синхронный канал D2_RAW, не безымянная нагрузка.');
  binding=mapBinding(meta.mapMatch,g,meta.loadUnit);
 }
 const observedBasis=basis(obs),targetBasis=basis(g),type=g.unit;
 const targets=g.values.map(row=>{
  if(!Array.isArray(row)||row.length!==g.loadEdges.length-1||row.some(x=>x!==null&&!finite(x/targetBasis,.6,1.6)||x!==null&&typeof x!=='number'))
   bad('TARGET_GRID','Форма цели или диапазон λ неверны. Пустая цель задаётся null.');
  return row.map(x=>x===null?null:x/targetBasis);
 });
 if(targets.every(row=>row.every(x=>x===null)))bad('TARGET_GRID','Контрольная карта не содержит ни одной цели.');
 if(!obj(t)||!finite(t.delayMs,0,5000)||!finite(t.uncertaintyMs,0,Math.min(1000,t.delayMs))||
    !finite(t.maxGapMs,5,500)||!finite(t.settleMs,0,5000)||!finite(t.minSpacingMs,50,2500))
  bad('TIME_POLICY','Нужны явные задержка, неопределённость, предел пропуска, выдержка и независимый интервал.');
 if(!obj(q)||!Number.isInteger(q.minSamples)||!finite(q.minSamples,3,10000)||
    !finite(q.minCoverageMs,100,120000)||!finite(q.maxCorrectionPct,.1,10)||!finite(q.maxMadPct,.1,10))
  bad('QUALITY_POLICY','Нужны положительные пороги качества; предел предложения не больше ±10%.');

 const counts=Object.create(null),samplesByCell=new Map(),windows=[];
 const bump=k=>{counts[k]=(counts[k]??0)+1;};
 const bin=(v,e)=>{for(let i=0;i<e.length-1;i++)if(v>=e[i]&&v<e[i+1])return i;return -1;};
 function operation(item){
  const codes=Object.fromEntries(FLAG_FIELDS.map(k=>[k,flag(item.fields[index[k]])]));
  const rr=numeric(item.fields[index.rpm]),cc=numeric(item.fields[index.load]);
  const r=bin(rr,g.rpmEdges),c=bin(cc,g.loadEdges);
  const why=FLAG_FIELDS.slice(1).some(k=>codes[k]===null)?'STATE_UNKNOWN':!codes.running?'START_OR_STOP':
   !codes.warm?'WARMUP':!codes.steady?'TRANSIENT':codes.fuelCut?'FUEL_CUT':codes.misfire?'MISFIRE':
   codes.closedLoop?'ACTIVE_FEEDBACK':r<0||c<0?'OUTSIDE_GRID':
   binding&&(rr!==binding.rpmKnots[r]||cc!==binding.d2Knots[c])?'NOT_AT_MAP_KNOT':targets[r][c]===null?'NO_TARGET':null;
  return {why,r,c,valid:codes.valid};
 }
 const ops=m.rows.map(operation);
 // Join only observed, contiguous same-cell/state intervals. Both boundary samples agree;
 // otherwise a transition is not retroactively treated as a steady window.
 for(let i=0;i<m.rows.length-1;i++){
  const a=m.rows[i].t,b=m.rows[i+1].t,x=ops[i],y=ops[i+1];
  if(b-a>t.maxGapMs)continue;
  let why=x.why===y.why&&x.r===y.r&&x.c===y.c?x.why:'BOUNDARY_TRANSITION';
  const prev=windows.at(-1);
  if(prev?.end===a&&prev.why===why&&prev.r===x.r&&prev.c===x.c)prev.end=b;
  else windows.push({start:a,end:b,why,r:x.r,c:x.c});
 }
 let wi=0;
 for(let i=0;i<m.rows.length;i++){
  const row=m.rows[i],gap=m.rows[i+1]?.t-row.t;
  if(!finite(gap,0.000001,t.maxGapMs)){bump('TIME_GAP_OR_LAST');continue;}
  if(ops[i].valid!==true){bump('WIDEBAND_NOT_VALID');continue;}
  const val=numeric(row.fields[index.signal])/observedBasis;
  if(!finite(val,.6,1.6)){bump('SIGNAL_OUT_OF_RANGE');continue;}
  const center=row.t-t.delayMs,lo=center-t.uncertaintyMs,hi=center+t.uncertaintyMs;
  while(wi<windows.length&&windows[wi].end<=lo)wi++;
  const w=windows[wi];
  if(!w||w.start>lo||w.end<=hi){bump('DELAY_WINDOW_UNRESOLVED');continue;}
  if(w.why){bump(w.why);continue;}
  if(lo-w.start<t.settleMs){bump('SETTLING');continue;}
  const k=w.r+':'+w.c,s=samplesByCell.get(k)??[];
  if(s.length&&center-s.at(-1).t<t.minSpacingMs){bump('CORRELATED');continue;}
  s.push({lambda:val,t:center,ms:Math.min(gap,t.minSpacingMs),window:wi});samplesByCell.set(k,s);
 }
 const median=values=>{const sorted=[...values].sort((a,b)=>a-b),mid=sorted.length>>1;
  return sorted.length%2?sorted[mid]:(sorted[mid-1]+sorted[mid])/2;};
 const cells=[];
 for(const [r,row] of targets.entries())for(const [c,targetLambda] of row.entries()){
  const records=samplesByCell.get(r+':'+c)??[],n=records.length,
   coverageMs=precision(records.reduce((a,b)=>a+b.ms,0)),visits=new Set(records.map(x=>x.window)).size;
  const observedLambda=n?precision(median(records.map(x=>x.lambda))):null;
  const errors=targetLambda===null?[]:records.map(x=>100*(x.lambda/targetLambda-1));
  const rawPct=n?median(errors):null,madPct=rawPct===null?null:median(errors.map(x=>Math.abs(x-rawPct)));
  const agreement=rawPct===null?null:errors.filter(x=>Math.abs(x)<.5||Math.sign(x)===Math.sign(rawPct)).length/n;
  const reason=targetLambda===null?'NO_TARGET':n<q.minSamples?'MIN_SAMPLES':coverageMs<q.minCoverageMs?'MIN_COVERAGE':
   madPct>q.maxMadPct||agreement<.75?'DISAGREEMENT':null;
  const correctionPct=reason?null:Math.max(-q.maxCorrectionPct,Math.min(q.maxCorrectionPct,precision(rawPct)));
  cells.push({r,c,targetLambda:targetLambda===null?null:precision(targetLambda),observedLambda,correctionPct,reason,
   status:reason?'WITHHELD':'PROPOSAL_ONLY',metrics:{samples:n,coverageMs,visits,
    rawPct:rawPct===null?null:precision(rawPct),madPct:madPct===null?null:precision(madPct),agreement,
    limited:!reason&&Math.abs(rawPct)>q.maxCorrectionPct+1e-9}});
 }
 const accepted=cells.reduce((n,row)=>n+row.metrics.samples,0);
 return {schema:PROJECT,mode:'OFFLINE_REVIEW',proposalOnly:true,applied:false,
  evidence:{origin:cap.origin,physicalVerification:'NOT_INDEPENDENTLY_VERIFIED',captureId:cap.id,
   instrument:cap.instrument,calibrationRef:cap.calibrationRef,channelRef:cap.channelRef,stateRef:cap.stateRef,delayRef:cap.delayRef,
   logSha256:digests.logSha256,contractSha256:digests.contractSha256,format:'TUNERSTUDIO_MSL_TEXT',
   sourceTimeUnit:m.timeUnit,observedUnit:obs.unit,observedAfrBasis:obs.unit==='AFR'?observedBasis:null,
   targetUnit:type,targetAfrBasis:type==='AFR'?targetBasis:null},
  grid:{id:g.id,rpmEdges:[...g.rpmEdges],loadEdges:[...g.loadEdges],loadUnit:meta.loadUnit},
  ...(binding?{mapMatch:binding}:{}),
  timing:{delayMs:t.delayMs,uncertaintyMs:t.uncertaintyMs,maxGapMs:t.maxGapMs,settleMs:t.settleMs,minSpacingMs:t.minSpacingMs},
  qualification:{minSamples:q.minSamples,minCoverageMs:q.minCoverageMs,maxCorrectionPct:q.maxCorrectionPct,maxMadPct:q.maxMadPct},
  totals:{rows:m.rows.length,accepted,excluded:m.rows.length-accepted,reasons:counts},
  formula:'fuel % = 100 × (observed λ / target λ − 1)',
  assumption:'Steady air and locally proportional fuel response. Not an ECU map, a direct tune or an identity check.',cells};
}

// Reopening is a display operation, not a second computation or an authenticity check.
export function reopenMslReport(source){
 if(typeof source!=='string'||BufferlessLength(source)>MAX_REPORT_BYTES)bad('REPORT_SIZE','Размер проектного отчёта больше 1 МиБ.');
 let r;try{r=JSON.parse(source.replace(/^\uFEFF/,''));}catch{bad('REPORT_JSON','Не удалось прочитать JSON-отчёт.');}
 const e=r?.evidence,g=r?.grid,tot=r?.totals,policy=r?.qualification,time=r?.timing;
 if(r?.schema!==PROJECT||r.mode!=='OFFLINE_REVIEW'||r.proposalOnly!==true||r.applied!==false||
    !obj(e)||!ORIGINS.includes(e.origin)||e.physicalVerification!=='NOT_INDEPENDENTLY_VERIFIED'||
    !id(e.captureId)||!sha(e.logSha256)||!sha(e.contractSha256)||e.format!=='TUNERSTUDIO_MSL_TEXT'||
    !['s','ms'].includes(e.sourceTimeUnit)||!['lambda','AFR'].includes(e.observedUnit)||!['lambda','AFR'].includes(e.targetUnit)||
    !['instrument','calibrationRef','channelRef','stateRef','delayRef'].every(k=>text(e[k],120))||
    !['observed','target'].every(k=>e[k+'Unit']==='AFR'?finite(e[k+'AfrBasis'],4,30):e[k+'AfrBasis']===null)||
    !obj(g)||!id(g.id)||!loadUnits.includes(g.loadUnit)||!edges(g.rpmEdges,0,25_000)||!edges(g.loadEdges,0,maxLoad(g.loadUnit))||
    !obj(policy)||!Number.isInteger(policy.minSamples)||!finite(policy.minSamples,3,10000)||
    !finite(policy.minCoverageMs,100,120000)||!finite(policy.maxCorrectionPct,.1,10)||!finite(policy.maxMadPct,.1,10)||
    !obj(time)||!finite(time.delayMs,0,5000)||!finite(time.uncertaintyMs,0,Math.min(1000,time.delayMs))||
    !finite(time.maxGapMs,5,500)||!finite(time.settleMs,0,5000)||!finite(time.minSpacingMs,50,2500)||
    !obj(tot)||!Number.isInteger(tot.rows)||!Number.isInteger(tot.accepted)||!Number.isInteger(tot.excluded)||
    !finite(tot.rows,2,MAX_ROWS)||tot.accepted<0||tot.excluded<0||tot.accepted+tot.excluded!==tot.rows||!obj(tot.reasons))
  bad('REPORT_SCHEMA','Это не совместимый офлайн-отчёт «Только предложение».');
 const binding=g.loadUnit==='D2_RAW'||r.mapMatch!==undefined?mapBinding(r.mapMatch,g,g.loadUnit):null;
 const count=g.loadEdges.length-1,ns=(x,lo,hi)=>x===null||finite(x,lo,hi);
 if(!Array.isArray(r.cells)||r.cells.length!==(g.rpmEdges.length-1)*count||
    r.cells.some((c,i)=>!obj(c)||c.r!==Math.floor(i/count)||c.c!==i%count||
      !ns(c.targetLambda,.6,1.6)||!ns(c.observedLambda,.6,1.6)||!ns(c.correctionPct,-policy.maxCorrectionPct,policy.maxCorrectionPct)||
      !obj(c.metrics)||!Number.isInteger(c.metrics.samples)||!finite(c.metrics.samples,0,tot.rows)||
      !finite(c.metrics.coverageMs,0,43_200_000)||!Number.isInteger(c.metrics.visits)||!finite(c.metrics.visits,0,c.metrics.samples)||
      !ns(c.metrics.rawPct,-100,200)||!ns(c.metrics.madPct,0,200)||!ns(c.metrics.agreement,0,1)||typeof c.metrics.limited!=='boolean'||
      !(c.status==='PROPOSAL_ONLY'&&c.correctionPct!==null&&c.reason===null&&c.targetLambda!==null&&c.observedLambda!==null&&c.metrics.samples>=policy.minSamples||
        c.status==='WITHHELD'&&c.correctionPct===null&&['NO_TARGET','MIN_SAMPLES','MIN_COVERAGE','DISAGREEMENT'].includes(c.reason))))
  bad('REPORT_CELLS','Строки карты не совпадают с формой, метриками или ограничениями отчёта.');
 const allowed=['TIME_GAP_OR_LAST','WIDEBAND_NOT_VALID','SIGNAL_OUT_OF_RANGE','DELAY_WINDOW_UNRESOLVED','STATE_UNKNOWN',
  'START_OR_STOP','WARMUP','TRANSIENT','FUEL_CUT','MISFIRE','ACTIVE_FEEDBACK','OUTSIDE_GRID','NO_TARGET','BOUNDARY_TRANSITION','SETTLING','CORRELATED',...(binding?['NOT_AT_MAP_KNOT']:[])];
 if(Object.entries(tot.reasons).some(([k,n])=>!allowed.includes(k)||!Number.isInteger(n)||!finite(n,1,tot.rows))||
    Object.values(tot.reasons).reduce((a,b)=>a+b,0)!==tot.excluded||
    r.cells.reduce((a,b)=>a+b.metrics.samples,0)!==tot.accepted)
  bad('REPORT_COUNTS','Метрики отчёта не сходятся.');
 // Whitelist fields: a file cannot smuggle raw rows, GPS, addresses or write instructions into a project.
 return {schema:PROJECT,mode:'OFFLINE_REVIEW',proposalOnly:true,applied:false,
  evidence:{origin:e.origin,physicalVerification:e.physicalVerification,captureId:e.captureId,instrument:e.instrument,
   calibrationRef:e.calibrationRef,channelRef:e.channelRef,stateRef:e.stateRef,delayRef:e.delayRef,
   logSha256:e.logSha256,contractSha256:e.contractSha256,format:e.format,sourceTimeUnit:e.sourceTimeUnit,
   observedUnit:e.observedUnit,observedAfrBasis:e.observedAfrBasis,targetUnit:e.targetUnit,targetAfrBasis:e.targetAfrBasis},
  grid:{id:g.id,rpmEdges:g.rpmEdges,loadEdges:g.loadEdges,loadUnit:g.loadUnit},
  ...(binding?{mapMatch:binding}:{}),
  timing:{delayMs:time.delayMs,uncertaintyMs:time.uncertaintyMs,maxGapMs:time.maxGapMs,settleMs:time.settleMs,minSpacingMs:time.minSpacingMs},
  qualification:{minSamples:policy.minSamples,minCoverageMs:policy.minCoverageMs,maxCorrectionPct:policy.maxCorrectionPct,maxMadPct:policy.maxMadPct},
  totals:{rows:tot.rows,accepted:tot.accepted,excluded:tot.excluded,reasons:tot.reasons},
  formula:'fuel % = 100 × (observed λ / target λ − 1)',
  assumption:'Steady air and locally proportional fuel response. Not an ECU map, a direct tune or an identity check.',
  cells:r.cells.map(c=>({r:c.r,c:c.c,targetLambda:c.targetLambda,observedLambda:c.observedLambda,
   correctionPct:c.correctionPct,reason:c.reason,status:c.status,metrics:{samples:c.metrics.samples,coverageMs:c.metrics.coverageMs,
   visits:c.metrics.visits,rawPct:c.metrics.rawPct,madPct:c.metrics.madPct,agreement:c.metrics.agreement,limited:c.metrics.limited}}))};
}
