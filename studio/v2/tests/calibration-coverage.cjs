'use strict';
const a=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs'),{createRequire}=require('node:module');
const base=path.resolve(__dirname,'../editor'),fixture=path.resolve(__dirname,'../../windows/v1.3.6/tests/fixtures/data');
const ts=createRequire(base+'/package.json')('typescript'),cache=new Map();
function load(name){
 if(cache.has(name))return cache.get(name);
 const src=ts.transpileModule(fs.readFileSync(path.resolve(base,'src',name+'.ts'),'utf8'),{
  compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS}}).outputText;
 const mod={exports:{}};new Function('require','module','exports',src)(load,mod,mod.exports);
 cache.set(name,mod.exports);return mod.exports;
}
const {exactB25Coverage:e}=load('coverageGapEvidence');
const {bindCoverage,checklist,describeGap,exportGap}=load('calibrationGapModel');
const {makeExplorer}=load('ecuPassportModel');
const csv=fs.readFileSync(path.resolve(__dirname,'../data/coverage.csv'),'utf8');
const maps=fs.readFileSync(fixture+'/tracker/body-index.csv','utf8').trim().split(/\r?\n/).slice(1).map(line=>{
 const [id,tag,,addr,,rows,cols]=line.split(',');
 return {index:+id,tag,title:tag,category:'RAW',legacy:true,dataAddr:parseInt(addr,16)-32768,rows:+rows,cols:+cols,yAxis:{varId:null},xAxis:{varId:null}};
});
const scalars=JSON.parse(fs.readFileSync(fixture+'/stock-scalars.json','utf8')).entries.map(s=>[s.cpu_address_hex,s.label,s.width_bytes,0]);
const cat=makeExplorer(maps,scalars,csv), at=id=>cat.entries.find(x=>x.id===id), b=bindCoverage(e,cat,e.romSha);
let n=0;const t=f=>{f();n++};
t(()=>a.ok(b));
t(()=>a.deepEqual(b.count,{maps:99,fields:51,archivedReads:89,ordinaryInputs:61,labOnly:28,notObserved:10,scopedEffects:3,
 scopedReturns:3,staticFieldRefs:65,fieldRoles:20,fieldDirectReadReceipts:0,fieldArithmeticOnly:1}));
t(()=>a.equal(b.byId.size,150));
t(()=>a.ok(!b.byId.has('maf:EBFC')));
t(()=>a.deepEqual(e.maps.filter(r=>r.readPhase===null).map(r=>r.tag),['EF58','EFAA','F0A7','F0B1','F1F6','F200','F3A1','F742','F806','F824']));
t(()=>a.deepEqual(e.maps.filter(r=>r.impact).map(r=>r.tag),['F0FC','F20A','F425']));
t(()=>a.ok(e.maps.every(r=>r.matrix?cat.hits.has(r.index):!cat.hits.has(r.index))));
t(()=>a.ok(e.maps.filter(r=>r.next==='LAB_REPLAY_NOT_EXPOSED').every(r=>r.readPhase&&!r.matrix)));
const plan=checklist(b,at('map:F0FC'));
t(()=>a.deepEqual(plan.ordinaryControls,{pedalPercent:45,modelLoadPercent:11,modelIatC:20}));
t(()=>a.deepEqual(plan.map.cpuBody,['F11C','F1DB']));
t(()=>a.equal(plan.sourceMode,'A01.S07'));
t(()=>a.match(plan.observeOnly.ect,/уставка неизвестна/));
t(()=>a.match(plan.observeOnly.phase,/Фазу записать отдельно/));
t(()=>a.match(plan.criterion,/в том же сеансе.*свежее чтение/));
t(()=>a.match(plan.limitation,/тест ещё не запущен/));
t(()=>a.equal(checklist(b,at('map:EF58')),null));
t(()=>a.equal(checklist(b,at('map:EF24')),null));
t(()=>a.equal(checklist(b,at('field:EA16')),null));
t(()=>a.equal(checklist(b,at('maf:EBFC')),null));
t(()=>a.match(describeGap(b.byId.get('field:EA16')).read,/эффективный адрес.*Отдельного события чтения байта нет/));
t(()=>a.match(describeGap(b.byId.get('map:F425')).effect,/Локальная модель.*фактической искры не подтверждены/));
t(()=>a.match(describeGap(b.byId.get('map:F20A')).restoration,/вызове 35.*не полный откат/));
t(()=>a.match(describeGap(b.byId.get('map:F0FC')).restoration,/77 из 77.*всего состояния VM не проверялся/));
t(()=>a.match(describeGap(b.byId.get('map:F3A1')).next,/ответ виртуального приёмника.*не подтверждён/));
t(()=>a.match(describeGap(b.byId.get('map:F0A7')).next,/пуск.*не подтверждены/));
const sent=exportGap(b), doc=JSON.parse(sent);
t(()=>a.equal(doc.scope,'EXACT_STOCK_B25_VIRTUAL_ARCHIVES_ONLY'));
t(()=>a.equal(doc.maps.concat(doc.fields).length,150));
t(()=>a.equal(doc.fields.filter(r=>r.nextStatus==='UNKNOWN').length,51));
t(()=>a.equal(doc.maps.filter(r=>r.nextStatus==='READ_ONLY_PLAN').length,61));
t(()=>a.ok(!/\b[a-f0-9]{32}\b|ui_pid|first_model_tick|rom_bytes_hex|libfile|file:\/\/|\/workspace\//.test(sent)));
t(()=>a.ok(!sent.includes(csv.split('\n')[1].split(',')[0])));
t(()=>a.equal(bindCoverage(e,cat,'another-profile'),null));
const rejects=[
 x=>{x.maskSha=x.romSha}, x=>{x.maps.pop()},x=>{x.fields[0]=x.fields[1]},x=>{x.fields[0].width=7},x=>{x.fields[0].xrefs=0},
 x=>{x.maps[0].first='FFFF'},x=>{x.maps[0].index=7},x=>{x.maps[0].matrix.load++},x=>{x.maps[0].matrix.windows++},x=>{x.maps[0].matrix.mode='A01.S08'},
 x=>{x.maps[0].readPhase=null},x=>{x.maps[6].impact='FRAME_WORD_CONTROL_RETURN'},x=>{x.maps[6].next='START_HINT_ONLY'},x=>{x.source.clockHz=12000000},
];
for(const edit of rejects)t(()=>{const bad=structuredClone(e);edit(bad);a.equal(bindCoverage(bad,cat,e.romSha),null)});
t(()=>a.equal(bindCoverage(e,makeExplorer(maps,scalars,'corrupt'),e.romSha),null));
console.log('PASS '+n+' Coverage assertions: profiles, geometry, archive gaps, ordinary plans, scoped effect/return, export hygiene and negative gates.');
