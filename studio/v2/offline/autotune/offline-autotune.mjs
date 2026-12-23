// Analysis-only: no I/O, ECU client, calibration table writer or device dependency.
const pos = v => Number.isFinite(v) && v > 0;
const units = new Set(["lambda", "AFR"]);
const ratio = (v, unit, stoich) => unit === "lambda" ? v : v / stoich;
const error = message => { throw new TypeError(message); };
const buildCounts = () => Object.create(null);
function checkIntervals(rows, name) {
  if (!Array.isArray(rows)) error(name+" must be an array");
  let previousEnd = -Infinity;
  for (const w of rows) {
    if (!w || !Number.isFinite(w.startMs) || !Number.isFinite(w.endMs) ||
        w.startMs < 0 || w.endMs <= w.startMs || w.startMs < previousEnd) {
      error(name+": unordered, overlapping or invalid interval");
    }
    previousEnd=w.endMs;
  }
}
function blocked(w,live) {
  for (const k of ["running","warm","steady","fuelCut","misfire","closedLoop"]) {
    if (typeof w[k] !== "boolean" && !(live&&["running","fuelCut","misfire","closedLoop"].includes(k))) return "UNKNOWN_STATE";
  }
  if (w.running===false) return "START_OR_STOP";
  if (!w.warm) return "WARMUP";
  if (!w.steady) return "TRANSIENT";
  if (w.fuelCut) return "FUEL_CUT";
  if (w.misfire) return "MISFIRE";
  if (w.closedLoop) return "ACTIVE_FUEL_FEEDBACK";
  return null;
}
function weightedMedian(rows) {
  const sorted=[...rows].sort((a,b)=>a.value-b.value);
  let remain=rows.reduce((s,r)=>s+r.ms,0)/2;
  for (const r of sorted) { remain-=r.ms; if (remain<=0) return r.value; }
  return sorted.at(-1).value;
}
function windowIndex(windows,t) {
  let lo=0,hi=windows.length;
  while(lo<hi){const i=lo+Math.floor((hi-lo)/2);if(windows[i].endMs<=t)lo=i+1;else hi=i;}
  return lo;
}
export function proposeOffline(input) { return analyze(input,false); }
export function proposeLive(input) { return analyze(input,true); }
function analyze(input,live) {
  if (!input || input.mode!==(live?"LIVE_REVIEW":"OFFLINE_VIRTUAL") || input.timeUnit!=="ms" ||
      typeof input.runId!=="string" || !input.runId.trim()) error("explicit offline run and ms required");
  const {operatingWindows:ops,measurements:obs,targets,options:o}=input;
  checkIntervals(ops,"operatingWindows"); checkIntervals(obs,"measurements");
  if (!o || !Number.isFinite(o.delayMs) || o.delayMs<0 ||
      !Number.isFinite(o.settleMs) || o.settleMs<0 || !pos(o.minSpacingMs) ||
      !pos(o.minCoverageMs) || !Number.isSafeInteger(o.minSamples) || o.minSamples<3 ||
      !pos(o.maxCorrectionPct) || o.maxCorrectionPct>10 || !pos(o.maxSpreadPct))
    error("invalid delay, coverage or conservative limits");
  if(!targets || !units.has(targets.unit) || !targets.cells || Array.isArray(targets.cells) ||
     typeof targets.cells!=="object") error("invalid explicit target unit or cells");
  if(targets.unit==="AFR" && !pos(input.stoichAfr)) error("AFR targets require explicit stoichAfr");
  const targetLambda=new Map();
  for (const [key,v] of Object.entries(targets.cells)) {
    if(!key.trim() || !pos(v)) error("invalid target cell "+key);
    const l=ratio(v,targets.unit,input.stoichAfr);
    if(l<.6 || l>1.6) error("target outside supported lambda range for "+key);
    targetLambda.set(key,l);
  }
  if(!targetLambda.size) error("empty target table");
  if (ops.some(w=>w.runId!==input.runId)||obs.some(r=>r.runId!==input.runId)) error("mixed runId");
  const exclusionCounts=buildCounts(), exclusions=[], buckets=new Map(), cellExclusions=new Map();
  function reject(index,r,reason,cell) {
    exclusionCounts[reason]=(exclusionCounts[reason]??0)+1;
    exclusions.push({measurementIndex:index,startMs:r.startMs,endMs:r.endMs,reason});
    if(targetLambda.has(cell)){
      const counts=cellExclusions.get(cell)??buildCounts();
      counts[reason]=(counts[reason]??0)+1;
      cellExclusions.set(cell,counts);
    }
  }
  for (const [j,r] of obs.entries()) {
    const start=r.startMs-o.delayMs,end=r.endMs-o.delayMs,w=ops[windowIndex(ops,start)];
    const aligned=w&&start>=w.startMs&&end<=w.endMs?w:null;
    const drop=reason=>reject(j,r,reason,aligned?.cell);
    if(!(live?["SYNTHETIC_WIDEBAND","AEM_30_0300_SERIAL"]:["SYNTHETIC_WIDEBAND","WIDEBAND_ARCHIVE"]).includes(r.source)) {drop("UNSUPPORTED_SENSOR");continue;}
    if(r.quality!=="VALID") {drop("MEASUREMENT_INVALID");continue;}
    if(!units.has(r.unit)||(r.unit==="AFR"&&!pos(input.stoichAfr))) {drop("UNKNOWN_UNIT");continue;}
    const l=ratio(r.value,r.unit,input.stoichAfr);
    if(!pos(r.value)||l<.6||l>1.6) {drop("OUT_OF_RANGE");continue;}
    if(!aligned) {drop("NO_SINGLE_ALIGNED_WINDOW");continue;}
    const reason=blocked(w,live); if(reason){drop(reason);continue;}
    // Conservative sample rejection, not a substitute for a qualified ECU flag.
    // RPM/load are already dimensioned by the caller; RAW AA55 never reaches here.
    if(live&&Number.isFinite(w.rpm)&&w.rpm<600){drop("CRANKING_RPM");continue;}
    if(live&&w.rpm>=1500&&w.load<=5&&l>=1.2){drop("LIKELY_OVERRUN");continue;}
    if(start<w.startMs+o.settleMs){drop("SETTLING");continue;}
    if(!targetLambda.has(w.cell)){drop("NO_TARGET_CELL");continue;}
    const b=buckets.get(w.cell)??{rows:[],lastStart:-Infinity};
    if(start-b.lastStart<o.minSpacingMs){drop("CORRELATED_SAMPLE");continue;}
    b.lastStart=start;
    b.rows.push({lambda:l,value:100*(l/targetLambda.get(w.cell)-1),
      ms:Math.min(end-start,o.minSpacingMs),source:r.source});
    buckets.set(w.cell,b);
  }
  const cells=[];
  for(const [cell,t] of targetLambda) {
    const rows=buckets.get(cell)?.rows??[],coverageMs=rows.reduce((a,r)=>a+r.ms,0);
    const sources=[...new Set(rows.map(r=>r.source))];
    const q={cell,targetLambda:t,observedLambda:sources.length===1?weightedMedian(rows.map(r=>({...r,value:r.lambda}))):null,
      samples:rows.length,coverageMs,sources,cellExclusions:cellExclusions.get(cell)??buildCounts()};
    if(rows.length<o.minSamples||coverageMs<o.minCoverageMs){
      cells.push({...q,status:"INSUFFICIENT_DATA",reason:!rows.length?"NO_QUALIFIED_DATA":rows.length<o.minSamples?"MIN_SAMPLES":"MIN_COVERAGE",confidence:"NONE",correctionPct:null});continue;
    }
    const rawPct=weightedMedian(rows);
    const spreadPct=weightedMedian(rows.map(r=>({...r,value:Math.abs(r.value-rawPct)})));
    const sameSignMs=rows.filter(r=>Math.abs(r.value)<.5||Math.sign(r.value)===Math.sign(rawPct))
      .reduce((s,r)=>s+r.ms,0);
    if(spreadPct>o.maxSpreadPct||sameSignMs/coverageMs<.75||q.sources.length!==1){
      cells.push({...q,status:"INCONSISTENT_DATA",reason:q.sources.length!==1?"MIXED_SOURCES":spreadPct>o.maxSpreadPct?"EXCESS_SPREAD":"DIRECTION_DISAGREEMENT",confidence:"NONE",correctionPct:null,rawPct,spreadPct});continue;
    }
    const correctionPct=Math.min(o.maxCorrectionPct,Math.max(-o.maxCorrectionPct,rawPct));
    cells.push({...q,status:"PROPOSAL_ONLY",rawPct,spreadPct,correctionPct,
      limited:Math.abs(rawPct)>o.maxCorrectionPct+1e-10,
      confidence:rows.length>=o.minSamples*2&&coverageMs>=o.minCoverageMs*2?"HIGH_REPEATABILITY":"PRELIMINARY"});
  }
  return {schema:live?"motronic.autotune.live.v1":"motronic.autotune.offline.v1",mode:live?"LIVE_REVIEW":"OFFLINE_VIRTUAL",runId:input.runId,applied:false,
    formula:"relative fuel % = 100 × (observed lambda / target lambda − 1)",
    assumption:"Steady air, proportional effective fuel mass and inactive fuel feedback. No inferred map byte, injector time, calibration or actuator output.",
    warnings:live?[...new Set(ops.flatMap(w=>["running","fuelCut","misfire","closedLoop"].filter(k=>typeof w[k]!=="boolean").map(k=>"UNKNOWN_"+k)))]:[],
    accepted:obs.length-exclusions.length,excluded:exclusions.length,exclusionCounts,exclusions,cells};
}
