import assert from 'node:assert/strict';
import test from 'node:test';
import {createHash} from 'node:crypto';
import {analyzeMsl,reopenMslReport} from './msl-evidence.mjs';
import {mslDemo,mslDemoContract,mslMapDemo,mslMapDemoContract} from './msl-demo.mjs';
import {editorGeometryMatches,REVIEW_GEOMETRY} from './recommendation-profile.mjs';
import {makeRecommendationReview,recommendationCsv,replayRecommendation,reviewContractTemplate,sourceBytes} from './recommendation-review.mjs';
const digest=s=>createHash('sha256').update(s).digest('hex');
const json=x=>sourceBytes(JSON.stringify(x,null,2)+'\n');
function capture({adjust=()=>{},editLog=x=>x,ordinary=false}={}){
 const log=editLog(ordinary?mslDemo():mslMapDemo()),logSha256=digest(log);
 const meta=ordinary?mslDemoContract(logSha256):mslMapDemoContract(logSha256);
 adjust(meta);
 const contract=json(meta),contractSha256=digest(contract);
 return {log,meta,contract,report:analyzeMsl(log,meta,{logSha256,contractSha256})};
}
const baseline=()=>capture();
const applyReplay=(file,x)=>replayRecommendation(file,sourceBytes(x.log),x.contract);

test('kPa and % reports do not export to the F0FC code axis',()=>{
 assert.throws(()=>makeRecommendationReview(capture({ordinary:true}).report),/D2_RAW/);
 assert.throws(()=>makeRecommendationReview(capture({ordinary:true,editLog:s=>s.replace('\tkPa\t','\t%\t'),adjust:m=>{m.loadUnit='%';}}).report),/D2_RAW/);
});
test('profile evidence must be explicit; a differently declared baseline is refused',()=>{
 assert.throws(()=>capture({adjust:m=>{m.mapMatch.profile='B20'}}),/Профиль/);
 assert.throws(()=>capture({adjust:m=>{m.mapMatch.baselineSha256='f'.repeat(64)}}),/исходный BIN/);
 assert.throws(()=>capture({adjust:m=>{m.mapMatch.d2Ref=''}}),/источника синхронного/);
 const t=reviewContractTemplate('0'.repeat(64));
 assert.equal(t.mapMatch.baselineSha256,'');assert.equal(t.mapMatch.d2Ref,'');
 assert.ok(t.target.values.flat().every(x=>x===null));
});
test('different axes, grid, source channel or unit fail closed',()=>{
 assert.throws(()=>capture({adjust:m=>{m.mapMatch.rpmKnots=m.mapMatch.rpmKnots.map((v,i)=>i===2?v+1:v)}}),/Оси/);
 assert.throws(()=>capture({adjust:m=>{m.target.loadEdges[2]+=1}}),/Оси/);
 assert.throws(()=>capture({adjust:m=>{m.mapMatch.proposalUnit='RAW'}}),/Единицы/);
 assert.throws(()=>capture({editLog:s=>s.replace(/\tD2_RAW\t/,'\tMAF\t'),adjust:m=>{m.columns.load='MAF'}}),/синхронный канал/);
});
test('exact geometry produces two positional proposals and excludes off-knot rows',()=>{
 const {report}=baseline();
 assert.equal(report.evidence.origin,'SYNTHETIC_FIXTURE');
 assert.equal(report.cells.length,192);
 assert.ok(report.totals.reasons.NOT_AT_MAP_KNOT>0);
 assert.deepEqual(report.cells.filter(c=>c.correctionPct!==null).map(c=>[c.r,c.c,c.correctionPct]),[[2,1,5],[5,4,-4.444444]]);
 assert.equal(reopenMslReport(JSON.stringify(report)).mapMatch.mapId,'map:F0FC');
});
test('a fully shifted RPM signal never creates a proposal even inside the ranges',()=>{
 const {report}=capture({editLog:s=>s.replaceAll('\t1320\t','\t1321\t').replaceAll('\t2520\t','\t2521\t')});
 assert.equal(report.totals.accepted,0);
 assert.throws(()=>makeRecommendationReview(report),/Нет ни одной/);
});
test('unit tests verify exact editor axes and direction, no transpose or alternate profile geometry',()=>{
 const m=REVIEW_GEOMETRY,entry={id:m.mapId,kind:'map',rows:16,cols:12,width:1,signed:false,axes:{
  x:{varId:0xd2,raw:m.d2Knots},y:{varId:0xcd,raw:m.rpmKnots.map(v=>v/40)}}};
 assert.equal(editorGeometryMatches(entry),true);
 assert.equal(editorGeometryMatches({...entry,cols:16}),false);
 assert.equal(editorGeometryMatches({...entry,axes:{x:entry.axes.y,y:entry.axes.x}}),false);
 assert.equal(editorGeometryMatches({...entry,axes:{...entry.axes,x:{...entry.axes.x,raw:[...m.d2Knots].reverse()}}}),false);
});
test('actual bytes replay both exported types into the same report, no private rows or write surface',async()=>{
 const x=baseline(),bundle=makeRecommendationReview(x.report);
 const exported=recommendationCsv(bundle);
 for(const [kind,bytes] of [['JSON',json(bundle)],['CSV',sourceBytes(exported.replace(/\n/g,'\r\n'))]]){
  const view=await applyReplay(bytes,x);
  assert.deepEqual(view,{bundle,kind});
 }
 assert.equal(bundle.applied,false);
 assert.doesNotMatch(JSON.stringify(bundle),/Ignored channel|rawByte|patch|commands/);
 assert.doesNotMatch(exported,/^=|0x|Контроллер модели|Ignored channel/m);
 assert.equal(exported.trimEnd().split('\n').length,193);
});
test('even a whitespace-only change to original bytes invalidates exact source',async()=>{
 const x=baseline(),file=json(makeRecommendationReview(x.report));
 await assert.rejects(replayRecommendation(file,sourceBytes(x.log+'\r\n'),x.contract),/Источник/);
 await assert.rejects(replayRecommendation(file,sourceBytes(x.log),sourceBytes(new TextDecoder().decode(x.contract)+' ')),/Источник/);
});
test('edited origin, coordinates, axes or correction cannot be loaded by retaining source digests',async()=>{
 const x=baseline(),bundle=makeRecommendationReview(x.report);
 const source=structuredClone(bundle);source.report.evidence.origin='MEASURED_WIDEBAND_DECLARED';
 await assert.rejects(applyReplay(json(source),x),/маркировка происхождения/);
 const axes=structuredClone(bundle);axes.report.mapMatch.d2Knots[1]=29;
 await assert.rejects(applyReplay(json(axes),x),/Оси/);
 const magnitudes=structuredClone(bundle);magnitudes.report.cells[25].correctionPct=4;
 await assert.rejects(applyReplay(json(magnitudes),x),/не совпала с расчётом/);
 await assert.rejects(applyReplay(sourceBytes(recommendationCsv(bundle).replace(',1320,30,PROPOSAL',',1320,40,PROPOSAL')),x),/не совпала с расчётом/);
 await assert.rejects(applyReplay(sourceBytes(recommendationCsv(bundle).replaceAll('D2_RAW','kPa')),x),/Единицы/);
});
