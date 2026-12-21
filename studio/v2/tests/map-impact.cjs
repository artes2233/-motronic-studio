'use strict';
const a=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs'),{createRequire}=require('node:module');
const editor=path.resolve(__dirname,'../editor'),ts=createRequire(editor+'/package.json')('typescript');
function model(){
 const src=ts.transpileModule(fs.readFileSync(editor+'/src/mapImpactModel.ts','utf8'),{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS}}).outputText;
 const module={exports:{}};new Function('module','exports',src)(module,module.exports);return module.exports;
}
// Synthetic data used only inside these tests: never the reference archive or a native result.
const Q=(value,unit)=>({value,unit}), options={rpm:3000,iat:20,ect:82,pedal:30,load:34};
function inputs(alt=false){
 return alt?{rpm:Q(50,'rev/s'),load:Q(.34,'fraction'),pedal:Q(.30,'fraction'),iat:Q(293.15,'K'),ect:Q(355.15,'K')}:
  {rpm:Q(options.rpm,'rpm'),load:Q(options.load,'%'),pedal:Q(options.pedal,'%'),iat:Q(options.iat,'C'),ect:Q(options.ect,'C')};
}
function phase(role,n=4,study='test-only-study-never-export'){
 return {schema:'studio-map-impact-phase/v1',source:'ARCHIVED_NATIVE_VIRTUAL',profile:'B25_7951_12MHZ',clockHz:12000000,map:'F0FC',metric:'6040_RAW16',phase:role,cleanEnd:true,study,windows:Array.from({length:n},(_,key)=>{
  const startTick=key*480000,endTick=startTick+480000;
  return {key,startTick,endTick,appliedTick:startTick+10,inputs:inputs(role!=='A1'),
   read:{address:0xf171,pc:0x3722,raw:role==='B'?138:130,tick:startTick+1000},
   output:{type:'6040_RAW16',word:role==='B'?1808:1725,latchTick:startTick+91000,acceptedTick:startTick+91032}};
 })};
}
function run(){
 const m=model(),p=()=>({A1:phase('A1'),B:phase('B'),A2:phase('A2')}),text=JSON.stringify;
 const analyse=(v=p(),limits=m.defaults)=>m.inspectPhases(Object.fromEntries(m.phases.filter(k=>v[k]).map(k=>[k,m.parsePhase(text(v[k]),k)])),limits);
 let n=0;const test=f=>{f();n++;};
 const good=analyse();
 test(()=>a.equal(good.status,'EFFECT_AND_RESTORED'));
 test(()=>a.equal(good.compared,4));test(()=>a.equal(good.stable,4));test(()=>a.equal(good.restored,4));
 test(()=>a.deepEqual(good.delta,{min:83,max:83,available:4}));
 test(()=>a.equal(good.maxDelayMs,7.5));
 test(()=>a.deepEqual(good.observed.A1.inputs,good.observed.B.inputs));
 test(()=>a.equal(analyse({A1:phase('A1')}).status,'NEED_PHASES'));
 test(()=>{const d=p();d.A2.study='other-study';a.equal(analyse(d).status,'SOURCE_MISMATCH');});
 for(const key of ['rpm','load','pedal','iat','ect'])test(()=>{
  const d=p();d.B.windows.forEach(w=>{w.inputs[key]=null;});const r=analyse(d);
  a.equal(r.status,'READ_UNRESOLVED');a.equal(r.reasons.inputsMissing,4);a.equal(r.observed.B.reads,4);
 });
 for(const [key,val,unit] of [['rpm',3100,'rpm'],['load',55,'%'],['pedal',35,'%'],['iat',15,'C'],['ect',92,'C']])test(()=>{
  const d=p();d.B.windows.forEach(w=>{w.inputs[key]=Q(val,unit);});const r=analyse(d);
  a.equal(r.status,'READ_UNRESOLVED');a.equal(r.reasons.inputsDiffer,4);
 });
 test(()=>{const d=p();d.A2.windows[1].output.word++;const r=analyse(d);a.equal(r.status,'RETURN_NOT_PROVEN');a.equal(r.returnReasons.notRestored,1);a.equal(r.restored,3);});
 test(()=>{const d=p();d.A2.windows[2].read.raw++;const r=analyse(d);a.equal(r.status,'RETURN_NOT_PROVEN');a.equal(r.returnReasons.notRestored,1);});
 test(()=>{const d=p();d.A2.windows.pop();const r=analyse(d);a.equal(r.status,'RETURN_NOT_PROVEN');a.equal(r.returnReasons.absent,1);});
 test(()=>{const d=p();d.A2.windows[1].output=null;const r=analyse(d);a.equal(r.status,'RETURN_NOT_PROVEN');a.equal(r.returnReasons.output,1);});
 test(()=>{const d=p();d.A2.windows[1].inputs.ect=Q(94,'C');const r=analyse(d);a.equal(r.status,'RETURN_NOT_PROVEN');a.equal(r.returnReasons.inputsDiffer,1);});
 test(()=>{const d=p();d.A2.windows[1].output.latchTick=d.A2.windows[1].read.tick;const r=analyse(d);a.equal(r.status,'RETURN_NOT_PROVEN');a.equal(r.returnReasons.order,1);});
 test(()=>{const d=p();d.B.windows.forEach(r=>{r.read.address++;});a.equal(analyse(d).reasons.cell,4);});
 test(()=>{const d=p();d.B.windows.forEach(r=>{r.read.pc++;});a.equal(analyse(d).reasons.cell,4);});
 test(()=>{const d=p();d.B.windows.forEach(r=>{r.output.word=1726;});a.equal(analyse(d).reasons.tooSmall,4);});
 test(()=>{const d=p();d.B.windows.forEach(r=>{r.read.raw=130;});a.equal(analyse(d).reasons.unchanged,4);});
 test(()=>{const d=p();d.B.windows.forEach(r=>{r.appliedTick=r.read.tick+1;});a.equal(analyse(d).reasons.order,4);});
 test(()=>{const d=p();d.B.windows.forEach(r=>{r.output.acceptedTick=r.output.latchTick-1;});a.equal(analyse(d).reasons.order,4);});
 test(()=>a.equal(analyse(p(),{...m.defaults,delayMs:5}).reasons.delay,4));
 test(()=>a.equal(analyse(p(),{...m.defaults,windows:5}).reasons.unstable,4));
 test(()=>{const d=p();d.B.windows.splice(2,1);const q=analyse(d);a.equal(q.status,'READ_UNRESOLVED');a.equal(q.reasons.absent,1);a.equal(q.reasons.unstable,3);});
 test(()=>{const d={A1:phase('A1',6),B:phase('B',6),A2:phase('A2',6)};d.B.windows.slice(3).forEach(r=>{r.output.word=1700;});const q=analyse(d);a.equal(q.status,'READ_UNRESOLVED');a.equal(q.reasons.disagreement,6);});
 test(()=>{const d=p();for(const role of m.phases)d[role].windows.forEach(r=>{r.read=null;});a.equal(analyse(d).status,'NO_READ');});
 test(()=>a.throws(()=>analyse(p(),{...m.defaults,delayMs:Infinity})));
 for(const change of [
   d=>d.source='MODEL',d=>d.source='PHYSICAL_ECU',d=>d.fixture=true,d=>d.cleanEnd=false,d=>d.phase='A2',d=>d.profile='unknown',
   d=>d.map='F425',d=>d.clockHz=8000000,d=>d.windows[0].read.address=0xf1dc,d=>d.windows[0].output.type='ms',
   d=>d.windows[1].key=0,d=>d.windows[0].inputs.rpm=Q(750,'mph'),d=>d.windows[0].inputs.ect=Q(175,'C'),
   d=>d.windows[0].inputs.pedal=Q(34,'fraction'),d=>d.windows[0].output.word=65536,
 ])test(()=>{const d=phase('A1');change(d);a.throws(()=>m.parsePhase(text(d),'A1'));});
 const exp=m.evidenceExport(good,m.defaults),v=JSON.parse(exp);
 test(()=>a.equal(v.scope,'SUPPLIED_VIRTUAL_ARCHIVE_ONLY'));
 test(()=>a.ok(!exp.includes('test-only-study-never-export')&&!exp.includes('startTick')));
 test(()=>a.equal(v.summary.restored,4));
 test(()=>a.equal(m.reference.comparisons[1].changedWord,77));
 test(()=>a.equal(m.reference.comparisons[2].matched,77));
 test(()=>a.equal(m.reference.comparisons[2].changedWord,0));
 test(()=>a.equal(m.reference.inputs.iat,null));
 test(()=>a.equal(m.reference.inputs.ect,null));
 test(()=>a.equal(JSON.parse(m.referenceExport()).scope,'PUBLISHED_VIRTUAL_AGGREGATE_ONLY'));
 console.log('PASS '+n+' Map Impact assertions: normalized inputs, origin, chronology, effect threshold, stability, strict restoration and reports (isolated synthetic fixtures)');
}
module.exports={phase,model};
if(require.main===module)run();
