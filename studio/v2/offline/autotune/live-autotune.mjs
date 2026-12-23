import {proposeLive} from './offline-autotune.mjs';
const finite=Number.isFinite;
const need=(condition,reason)=>{if(!condition)throw new TypeError(reason);};
const nearest=(axis,v)=>axis.reduce((best,n,i)=>Math.abs(n-v)<Math.abs(axis[best]-v)?i:best,0);
export function defaultTarget(){
 const rpm=[800,1500,2500,3500,4500,5500,6500],load=[0,20,40,60,80,100];
 return {unit:'lambda',rpm,load,values:load.map(()=>rpm.map(()=>1))};
}
export function analogConversion(volts){
 const valid=finite(volts)&&volts>=.5&&volts<=4.5;
 return {source:'AEM_30_0300_ANALOG_CONVERSION_ONLY',quality:valid?'VALID':volts<.5?'SENSOR_NOT_READY':'SENSOR_ERROR',
  lambda:valid?.1621*volts+.4990:null,afrGasoline:valid?2.3750*volts+7.3125:null};
}
export class LiveAutoTune {
 constructor({runId,source,target=defaultTarget(),stoichAfr=14.7,options={}}){
  need(typeof runId==='string'&&/^[a-zA-Z0-9_-]{1,80}$/.test(runId),'runId');
  need(['ZEROCAL_AA55','VIRTUAL_BENCH'].includes(source),'source');
  need(finite(stoichAfr)&&stoichAfr>=6&&stoichAfr<=25,'stoichAfr');
  need(target&&['lambda','AFR'].includes(target.unit),'target unit');
  for(const axis of [target.rpm,target.load])need(Array.isArray(axis)&&axis.length>=2&&axis.length<=64&&axis.every((v,i)=>finite(v)&&v>=0&&(!i||v>axis[i-1])),'target axes');
  need(Array.isArray(target.values)&&target.values.length===target.load.length&&target.values.every(row=>Array.isArray(row)&&row.length===target.rpm.length&&row.every(v=>finite(v)&&v>0)),'target values');
  this.runId=runId;this.source=source;this.stoichAfr=stoichAfr;this.target=structuredClone(target);
  this.options={delayMs:200,settleMs:200,minSpacingMs:100,minCoverageMs:3,minSamples:3,maxCorrectionPct:5,maxSpreadPct:3,
   minCoolant:75,maxThrottleDelta:2,maxLoadDelta:3,maxFrameGapMs:500,staleMs:1000,...options};
  const o=this.options;
  need([o.minCoolant,o.maxThrottleDelta,o.maxLoadDelta,o.maxFrameGapMs,o.staleMs].every(finite)&&o.minCoolant>=0&&o.minCoolant<=120&&o.maxThrottleDelta>=0&&o.maxLoadDelta>=0&&o.maxFrameGapMs>=10&&o.maxFrameGapMs<=2000&&o.staleMs>=100&&o.staleMs<=10000,'filter limits');
  this.frames=[];this.measurements=[];this.seen=0;this.sensorSession=null;this.rejected=0;
  this.report(); // Validate shared conservative limits and every target before accepting samples.
 }
 cell(frame){
  const t=this.target;
  if(frame.rpm<t.rpm[0]||frame.rpm>t.rpm.at(-1)||frame.load<t.load[0]||frame.load>t.load.at(-1))return 'OUTSIDE_MAP';
  return `${nearest(t.load,frame.load)}:${nearest(t.rpm,frame.rpm)}`;
 }
 frame(frame){
  need(frame.runId===this.runId&&frame.source===this.source,'foreign telemetry');
  // Zero Cal AA55 arrives with RAW words only until scales are proven: rpm/load/throttle/coolant
  // are null (unknown), never guessed. Such frames are kept for the log/O2 channel and block proposals.
  const fields=['rpm','load','throttle','coolant'];
  need(finite(frame.timeMs)&&frame.timeMs>=0&&fields.every(k=>frame[k]===null||finite(frame[k])),'telemetry numbers');
  const range={rpm:[0,10000],load:[0,100],throttle:[0,100],coolant:[-50,150]};
  need(fields.every(k=>frame[k]===null||frame[k]>=range[k][0]&&frame[k]<=range[k][1]),'telemetry range');
  need(!this.frames.length||frame.timeMs>this.frames.at(-1).timeMs,'telemetry order');
  need(frame.narrowbandVolts==null||finite(frame.narrowbandVolts)&&frame.narrowbandVolts>=0&&frame.narrowbandVolts<=5,'narrowband volts');
  need(frame.o2Integrator==null||Number.isInteger(frame.o2Integrator)&&frame.o2Integrator>=0&&frame.o2Integrator<=65535,'O2 integrator RAW16');
  // NB voltage is a separate comparison channel, never a lambda measurement.
  this.frames.push({...frame,narrowbandVolts:frame.narrowbandVolts??null,o2Integrator:frame.o2Integrator??null});if(this.frames.length>4000)this.frames.shift();
 }
 measurement(sample,nowMs){
  const expected=this.source==='VIRTUAL_BENCH'?'SYNTHETIC_WIDEBAND':'AEM_30_0300_SERIAL';
  if(!sample||sample.source!==expected||sample.quality!=='VALID'||!finite(sample.lambda)||sample.lambda<.55||sample.lambda>2||
   !finite(sample.receivedMs)||!finite(nowMs)||nowMs<sample.receivedMs||nowMs-sample.receivedMs>this.options.staleMs||
   !Number.isSafeInteger(sample.sequence)||sample.sequence<1||typeof sample.session!=='string'||!sample.session){this.rejected++;return false;}
  // A reconnect clears accumulation: never join independent sensor sessions/runs.
  if(this.sensorSession!==null&&sample.session!==this.sensorSession){this.measurements=[];this.seen=0;}
  this.sensorSession=sample.session;
  if(sample.sequence<=this.seen)return false;
  if(this.measurements.length&&sample.receivedMs<this.measurements.at(-1).startMs+1){this.rejected++;return false;}
  this.seen=sample.sequence;
  this.measurements.push({runId:this.runId,startMs:sample.receivedMs,endMs:sample.receivedMs+1,source:expected,unit:'lambda',quality:'VALID',value:sample.lambda});
  if(this.measurements.length>4000)this.measurements.shift();return true;
 }
 report(){
  const o=this.options,operatingWindows=[];
  for(let i=1;i<this.frames.length;i++){
   const f=this.frames[i-1],next=this.frames[i];
   if(next.timeMs-f.timeMs>o.maxFrameGapMs)continue;
   const both=k=>typeof f[k]==='boolean'&&typeof next[k]==='boolean';
   const qualified=g=>['rpm','load','throttle','coolant'].every(k=>finite(g[k]));
   if(!qualified(f)||!qualified(next)){
    // Unknown physical state: an UNKNOWN_STATE window, never a map cell.
    operatingWindows.push({runId:this.runId,startMs:f.timeMs,endMs:next.timeMs,cell:'UNQUALIFIED_TELEMETRY',running:null,warm:null,steady:null,fuelCut:null,misfire:null,closedLoop:null});
    continue;
   }
   const steady=Math.abs(next.throttle-f.throttle)<=o.maxThrottleDelta&&Math.abs(next.load-f.load)<=o.maxLoadDelta&&this.cell(f)===this.cell(next);
   operatingWindows.push({runId:this.runId,startMs:f.timeMs,endMs:next.timeMs,cell:this.cell(f),
    rpm:Math.min(f.rpm,next.rpm),load:Math.min(f.load,next.load),running:both('running')?f.running&&next.running:null,warm:Math.min(f.coolant,next.coolant)>=o.minCoolant,steady,
    fuelCut:both('fuelCut')?f.fuelCut||next.fuelCut:null,misfire:both('misfire')?f.misfire||next.misfire:null,
    closedLoop:both('closedLoop')?f.closedLoop||next.closedLoop:null});
  }
  // Merge contiguous equivalent safe states so settleMs is measured from entry, not every frame.
  const merged=[];
  for(const w of operatingWindows){const last=merged.at(-1);
   if(last&&last.endMs===w.startMs&&['cell','rpm','load','running','warm','steady','fuelCut','misfire','closedLoop'].every(k=>last[k]===w[k]))last.endMs=w.endMs;
   else merged.push({...w});
  }
  const cells={};this.target.values.forEach((row,r)=>row.forEach((v,c)=>{cells[`${r}:${c}`]=v;}));
  return {...proposeLive({mode:'LIVE_REVIEW',timeUnit:'ms',runId:this.runId,stoichAfr:this.stoichAfr,targets:{unit:this.target.unit,cells},options:o,operatingWindows:merged,measurements:this.measurements}),
   telemetrySource:this.source,rejectedInput:this.rejected,sensorSession:this.sensorSession};
 }
 exportLog(){
  return {schema:'motronic.wideband.log.v1',runId:this.runId,telemetrySource:this.source,timeUnit:'ms',clock:this.source==='VIRTUAL_BENCH'?'MODEL_MONOTONIC_MS':'HOST_MONOTONIC_MS',
   target:this.target,stoichAfr:this.stoichAfr,options:this.options,frames:this.frames.map(f=>({...f})),measurements:this.measurements.map(m=>({...m})),report:this.report()};
 }
 preview(cell){
  const row=this.report().cells.find(c=>c.cell===cell);
  need(row?.status==='PROPOSAL_ONLY','No qualified proposal');
  return {source:'VIRTUAL_ENGINE_PREVIEW',applied:false,cell,fuelScale:1+row.correctionPct/100,
   observedLambda:row.observedLambda,predictedLambda:row.observedLambda/(1+row.correctionPct/100),targetLambda:row.targetLambda};
 }
}
