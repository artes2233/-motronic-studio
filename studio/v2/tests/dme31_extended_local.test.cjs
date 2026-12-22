'use strict'
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),test=require('node:test')
const ts=require('../editor/node_modules/typescript'),catalog=require('../data/dme31-jobs.json'),loaded={}
function load(id){
 if(loaded[id])return loaded[id]
 const source=fs.readFileSync(path.join(__dirname,'../editor/src',id+'.ts'),'utf8')
 const js=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText
 const exports=loaded[id]={};new Function('exports','require',js)(exports,ref=>load(ref.replace(/^\.\//,'')));return exports
}
const {discoverDisJobs,newDisTraining,simulateDisJob,disNativeRead}=load('dme31Jobs')
const {DIS_TEACHING_CO_KEY,disArchiveSpeed,disEngineModelRead,parseTeachingCo}=load('disLocalDiagnostics')
const run='3'.repeat(32),model={source:'ENGINE_MODEL',run,tick:640000,loadPct:12,brakeNm:36.4,flags:{running:true,starter:false,fan:true,fuelCut:false}}
const localJobs=['RAM_LESEN','ROM_LESEN','ADC_LESEN','UPROG_EIN','UPROG_AUS','CO_ABGLEICH_LESEN','CO_ABGLEICH_VERSTELLEN','CO_ABGLEICH_PROGRAMMIEREN']
test('all 34 catalog positions resolve solely to an explicit supported source class; native commands unchanged',()=>{
 const c={linked:true,selected:true,run,busy:false,training:false,local:newDisTraining().local,coInput:'1',engineModel:model}
 const jobs=discoverDisJobs(catalog,c)
 assert.equal(jobs.length,34)
 assert.deepEqual(Object.fromEntries([...new Set(jobs.map(j=>j.kind))].map(k=>[k,jobs.filter(j=>j.kind===k).length])),
  {LIFECYCLE:2,METADATA:1,SIMULATED:18,NATIVE_VM:10,ARCHIVE:1,MODEL:1,BLOCKED:1})
 assert.ok(localJobs.every(id=>jobs.some(j=>j.id===id&&j.kind==='SIMULATED'&&!j.available)))
 assert.ok(jobs.filter(j=>j.kind==='MODEL').every(j=>j.available))
 assert.ok(discoverDisJobs(catalog,{...c,engineModel:null}).filter(j=>j.kind==='MODEL').every(j=>!j.available))
 const injected={run,source:'STOCK_B25_DME31_WINDOWS',kind:'DME31_VM',status:'LIVE'}
 for(const id of [...localJobs,'STATUS_GESCHWINDIGKEIT','STATUS_DIGITAL','STATUS_LAST'])assert.equal(disNativeRead(id,injected,run,null),null)
})
test('RAM sees changed named exercise state, ROM remains the fixed invented marker, ADC only three labelled RAW values',()=>{
 let s=newDisTraining()
 const reads=id=>simulateDisJob(id,s)
 const ram=()=>reads('RAM_LESEN').result.rows
 assert.equal(ram().find(r=>r.label.startsWith('Учебных записей')).value,'1')
 const rom=reads('ROM_LESEN').result.rows
 const abc=reads('ADC_LESEN').result
 assert.equal(abc.kind,'SIMULATED');assert.equal(abc.run,undefined);assert.equal(abc.rows.length,3);assert.ok(abc.rows.every(r=>r.label.endsWith('RAW')))
 s=reads('FS_LOESCHEN').state
 assert.equal(ram().find(r=>r.label.startsWith('Учебных записей')).value,'0')
 assert.deepEqual(reads('ROM_LESEN').result.rows,rom)
 assert.equal(reads('RAM_LESEN/fff').result.status,'BLOCKED')
 assert.equal(simulateDisJob('ROM_LESEN',{...s,rpm:900}).result.status,'BLOCKED')
})
test('CO teaching stages are separate, only save touches fixed isolated local key, re-open and discard work',()=>{
 const box=new Map(),writes=[]
 const storage={getItem:k=>box.get(k)??null,setItem:(k,v)=>{box.set(k,v);writes.push([k,v])}}
 let s=newDisTraining(storage)
 const act=(id,v,backend=storage)=>{const {state,result}=simulateDisJob(id,s,v,backend);s=state;return result}
 assert.equal(act('CO_ABGLEICH_VERSTELLEN','7').status,'BLOCKED')
 assert.equal(act('UPROG_EIN').status,'OK')
 assert.equal(act('UPROG_EIN').status,'BLOCKED')
 assert.equal(act('CO_ABGLEICH_PROGRAMMIEREN').status,'BLOCKED')
 for(const bad of ['','21','1.5','1e1','−3','10 '])assert.equal(act('CO_ABGLEICH_VERSTELLEN',bad).status,'BLOCKED')
 assert.equal(parseTeachingCo('-20'),-20)
 assert.equal(act('CO_ABGLEICH_VERSTELLEN','7').status,'OK')
 assert.equal(s.local.saved,0);assert.equal(s.local.draft,7);assert.deepEqual(writes,[])
 assert.equal(act('CO_ABGLEICH_PROGRAMMIEREN',undefined,{getItem:()=>null,setItem:()=>{throw Error('blocked')}}).status,'UNAVAILABLE')
 assert.equal(s.local.draft,7);assert.equal(s.local.saved,0)
 assert.equal(act('CO_ABGLEICH_PROGRAMMIEREN').status,'OK')
 assert.deepEqual(writes,[[DIS_TEACHING_CO_KEY,'7']])
 assert.equal(act('CO_ABGLEICH_LESEN').rows.find(r=>r.label.startsWith('Сохранено')).value,'7')
 assert.equal(act('CO_ABGLEICH_VERSTELLEN','8').status,'OK')
 assert.equal(act('UPROG_AUS').status,'OK')
 assert.equal(s.local.draft,null);assert.equal(s.local.saved,7)
 assert.deepEqual(newDisTraining(storage).local,{editing:false,draft:null,saved:7})
})
test('model evidence is bounded and explicit; P22 archive stays unitless',()=>{
 const m=disEngineModelRead('STATUS_DIGITAL',model)
 assert.equal(m.kind,'MODEL');assert.equal(m.run,run)
 assert.equal(m.rows.find(r=>r.label==='Вентилятор модели').value,'да')
 assert.equal(disEngineModelRead('STATUS_LAST',model).rows.find(r=>r.label==='Момент тормоза модели').value,'36.40 Н·м')
 for(const bad of [null,{...model,source:'NATIVE_VM'},{...model,run:'fake'},{...model,tick:0},{...model,loadPct:101},{...model,flags:{running:true}}])
  assert.equal(disEngineModelRead('STATUS_LAST',bad).status,'UNAVAILABLE')
 const a=disArchiveSpeed(catalog)
 assert.equal(a.status,'OK');assert.equal(a.kind,'ARCHIVE');assert.equal(a.run,undefined)
 assert.ok(a.rows.some(r=>r.label==='Счётчик · RAW8'&&r.value==='19'))
 assert.ok(a.rows.every(r=>!r.value.includes('км/ч')))
 assert.equal(disArchiveSpeed({...catalog,jobs:[]}).status,'UNAVAILABLE')
})
