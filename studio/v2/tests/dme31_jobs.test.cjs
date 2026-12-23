'use strict'
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),test=require('node:test')
const ts=require('../editor/node_modules/typescript'),catalog=require('../data/dme31-jobs.json'),loaded={}
function load(id){
 if(loaded[id])return loaded[id]
 const source=fs.readFileSync(path.join(__dirname,'../editor/src',id+'.ts'),'utf8')
 const js=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText
 const exports=loaded[id]={};new Function('exports','require',js)(exports,ref=>load(ref.replace(/^\.\//,'')))
 return exports
}
const {discoverDisJobs,disInfo,disLifecycle,disNativeRead,disWatermark,simulateDisJob,newDisTraining}=load('dme31Jobs')
const {namedJob}=load('dme31Data')
const run='a'.repeat(32),foreign='b'.repeat(32),rpm='STATUS_MOTORDREHZAHL',temp='STATUS_MOTORTEMPERATUR'
const base={linked:false,selected:false,run:null,busy:false,training:false}
const map=c=>new Map(discoverDisJobs(catalog,{...base,...c}).map(j=>[j.id,j]))
function sample(job,change={}){
 const j=namedJob(job)
 return {job,run,slot:1,epoch:1,appliedTick:500,requestTick:510,responseTick:530,wireLine:6,
  raw:21,display:job===rpm?'840':'1.25',unit:j.unit,encoding:j.max===255?'RAW8':'RAW10',fresh:true,...change}
}
function reply(samples=[sample(rpm)],change={}){
 return {status:'LIVE',run,source:'STOCK_B25_DME31_WINDOWS',kind:'DME31_VM',
  identity:{value:'405 TEST FIXTURE',modelTick:100,wireLine:1},capabilities:{readDtc:true},samples,
  dtc:{status:'VERIFIED_EMPTY',run,epoch:1,responseTick:150,readId:run+':1',records:[]},...change}
}
test('34 positions in catalog order; mutually exclusive routes and blocked actions',()=>{
 const jobs=discoverDisJobs(catalog,base)
 assert.deepEqual(jobs.map(j=>j.id),catalog.jobs.map(j=>j.name))
 assert.equal(new Set(jobs.map(j=>j.id)).size,34)
 for(const [kind,num] of [['NATIVE_VM',10],['SIMULATED',18],['METADATA',1],['LIFECYCLE',2],['MODEL',1],['ARCHIVE',1],['BLOCKED',1]])assert.equal(jobs.filter(j=>j.kind===kind).length,num)
 assert.deepEqual(jobs.filter(j=>j.available).map(j=>j.id),['INFO','STATUS_GESCHWINDIGKEIT'])
 const open=map({linked:true,selected:true,run})
 for(const j of open.values())assert.equal(j.available,j.kind==='NATIVE_VM'||j.kind==='METADATA'||j.kind==='ARCHIVE'||j.id==='DIAGNOSE_ENDE',j.id)
 const demo=map({linked:true,selected:true,training:true,local:newDisTraining().local})
 const guarded=['UPROG_AUS','CO_ABGLEICH_PROGRAMMIEREN','CO_ABGLEICH_VERSTELLEN']
 for(const j of demo.values())assert.equal(j.available,j.kind==='SIMULATED'&&!guarded.includes(j.id)||j.kind==='METADATA'||j.kind==='ARCHIVE',j.id)
 assert.equal(map({linked:true,selected:true}).get('INITIALISIERUNG').available,true)
 assert.equal([...map({linked:true,selected:true,busy:true}).values()].some(j=>j.available),false)
 assert.ok(jobs.filter(j=>j.kind==='BLOCKED').every(j=>!!j.source&&!!j.reason))
})
test('INFO and session lifecycle never impersonate guest reads',()=>{
 const r=disInfo(catalog)
 assert.equal(r.kind,'METADATA')
 assert.equal(r.rows.find(x=>x.label==='Позиций').value,'34')
 assert.equal(r.rows.find(x=>x.label==='SHA-256 профиля').value,catalog.sha256)
 assert.equal(r.run,undefined)
 assert.equal(disLifecycle('INITIALISIERUNG',reply([], {status:'OPENING'}),run),null)
 assert.equal(disLifecycle('INITIALISIERUNG',reply(),foreign),null)
 assert.equal(disLifecycle('INITIALISIERUNG',reply(),run).kind,'LIFECYCLE')
 assert.equal(disLifecycle('DIAGNOSE_ENDE',reply([], {status:'CLOSING',nativeCloseTick:500}),run),null)
 assert.equal(disLifecycle('DIAGNOSE_ENDE',reply([], {status:'CLOSED',nativeCloseTick:0}),run),null)
 assert.equal(disLifecycle('DIAGNOSE_ENDE',reply([], {status:'CLOSED',nativeCloseTick:500}),run).status,'OK')
})
test('all eight named readings plus IDENT use only qualified same-run data',()=>{
 for(const id of catalog.jobs.map(j=>j.name).filter(j=>j!=='STATUS_LAST'&&namedJob(j))){
  const r=disNativeRead(id,reply([sample(id)]),run,null)
  assert.equal(r.jobId,id);assert.equal(r.kind,'NATIVE_VM');assert.equal(r.status,'READ');assert.equal(r.run,run);assert.equal(r.epoch,'1')
 }
 assert.equal(disNativeRead('IDENT',reply(),run,null).rows[0].value,'405 TEST FIXTURE')
 assert.equal(disNativeRead('STATUS_LAST',reply(),run,null),null)
})
test('reject replay, other run, old/mixed epochs, model data or ambiguous response',()=>{
 const r=reply(),w=disWatermark(r,rpm,run)
 assert.deepEqual(w,{epoch:1,tick:530,line:6})
 assert.equal(disNativeRead(rpm,r,run,w),null)
 assert.equal(disNativeRead(rpm,reply([sample(rpm,{responseTick:531})]),run,w).status,'READ')
 assert.equal(disNativeRead(rpm,r,run,null,2),null)
 assert.equal(disNativeRead(rpm,r,foreign,null),null)
 for(const s of [[sample(rpm,{run:foreign})],[sample(rpm),sample(temp,{epoch:2})],[sample(rpm),sample(rpm)],
  [sample(rpm,{display:'21'})],[sample(rpm,{wireLine:1})],[sample(rpm,{appliedTick:510})]])
  assert.equal(disNativeRead(rpm,reply(s),run,null),null)
 assert.equal(disNativeRead(rpm,reply(undefined,{source:'MODEL'}),run,null),null)
 assert.equal(disNativeRead(rpm,reply(undefined,{kind:'FIXTURE'}),run,null),null)
})
test('DTC states for complete read, empty, pending, invalid and stale epochs',()=>{
 const d=reply().dtc
 assert.equal(disNativeRead('FS_LESEN',reply(),run,null).status,'VERIFIED_EMPTY')
 const withDtc=reply(undefined,{dtc:{...d,status:'READ',records:[{code:41,raw:'29 01 02 03 04'}]}})
 const r=disNativeRead('FS_LESEN',withDtc,run,null)
 assert.equal(r.status,'READ');assert.equal(r.rows.find(x=>x.label==='Код 29').value,'29 01 02 03 04')
 for(const invalid of [{run:foreign},{epoch:99},{readId:''},{responseTick:99},{status:'READ'},{records:[{code:99,raw:'29 01 02 03 04'}]}]){
  assert.equal(disNativeRead('FS_LESEN',reply(undefined,{dtc:{...d,...invalid}}),run,null).status,'UNAVAILABLE')
 }
 assert.equal(disNativeRead('FS_LESEN',reply(undefined,{dtc:{status:'PENDING'}}),run,null),null)
 assert.equal(disNativeRead('FS_LESEN',reply(),run,null,2),null)
})
test('local fault clear plus all nine actuator cycles; zero-RPM guard and return to neutral',()=>{
 const initial=newDisTraining()
 const cleared=simulateDisJob('FS_LOESCHEN',initial)
 assert.equal(initial.faults.length,1);assert.deepEqual(cleared.state.faults,[])
 assert.equal(cleared.result.kind,'SIMULATED');assert.equal(cleared.result.run,undefined)
 let state=cleared.state
 const controls=[...Array.from({length:6},(_,i)=>'STEUERN_EV_'+(i+1)),'STEUERN_TEV','STEUERN_LL_STELLER','STEUERN_LSH']
 for(const id of controls){
  const next=simulateDisJob(id,state)
  assert.equal(next.result.kind,'SIMULATED');assert.equal(next.result.status,'OK');assert.equal(next.result.run,undefined)
  assert.deepEqual(next.state.activationCounts,{...state.activationCounts,[id]:1})
  assert.equal(next.state.cycles,state.cycles+1)
  assert.ok(Object.values(next.state.outputs).every(v=>v===0))
  assert.equal(next.state.idleOpen,0);assert.equal(next.state.idleClose,0);assert.equal(next.state.idlePosition,0)
  if(id==='STEUERN_LL_STELLER'){
   assert.equal(next.result.rows[2].value,'0 → 1 → 0 → 0')
   assert.equal(next.result.rows[3].value,'0 → 0 → 1 → 0')
  }else assert.equal(next.result.rows[2].value,'0 → 1 → 0')
  assert.equal(simulateDisJob(id,{...state,rpm:1}).result.status,'BLOCKED')
  state=next.state
 }
 assert.equal(state.cycles,9)
 assert.equal(simulateDisJob('UNKNOWN_JOB',state).state,state)
 assert.equal(simulateDisJob('CO_ABGLEICH_PROGRAMMIEREN',state).result.status,'BLOCKED')
 assert.equal(simulateDisJob('STEUERN_EV_1',null).result.status,'BLOCKED')
})
test('STATUS_LAST requires the same capable session plus a new complete response after the post-click barrier',()=>{
 const id='STATUS_LAST',baseSample={raw:143,display:'7.15',complete:true}
 const make=(v={},over={})=>reply([sample(id,{...baseSample,...v})],{capabilities:{readDtc:true,readDiagnosticLoad:true},...over})
 const r=make(),before={epoch:1,tick:500,line:5},c={linked:true,selected:true,run,reply:r}
 assert.equal(map(c).get(id).kind,'NATIVE_VM')
 assert.equal(map({...c,run:foreign}).get(id).kind,'BLOCKED')
 assert.equal(map({...c,training:true}).get(id).kind,'BLOCKED')
 assert.equal(map({...c,reply:reply()}).get(id).kind,'BLOCKED')
 assert.equal(disNativeRead(id,r,run,null),null)
 const got=disNativeRead(id,r,run,before)
 assert.equal(got.status,'READ')
 assert.match(got.message,/не длительность импульса форсунки/)
 assert.equal(got.rows[0].value,'7.15 мс')
 for(const [raw,display] of [[0,'0.00'],[18,'0.90'],[255,'12.75']])
  assert.equal(disNativeRead(id,make({raw,display}),run,before).rows[0].value,display+' мс')
 for(const bad of [{complete:undefined},{complete:false},{complete:'true'},{fresh:false},{run:foreign},{epoch:2},
  {wireLine:5},{requestTick:499,appliedTick:480},{raw:256,display:'12.80'},{unit:'V'},{encoding:'RAW10'},{display:'7.14'}])
  assert.equal(disNativeRead(id,make(bad),run,before),null,JSON.stringify(bad))
 for(const bad of [{capabilities:{readDiagnosticLoad:'true'}},{capabilities:{readDiagnosticLoad:false}},
  {source:'MODEL'},{kind:'FIXTURE'},{status:'CLOSED'},{samples:[...r.samples,...r.samples]},
  {samples:[...r.samples,sample(temp,{epoch:2})]},{identity:{...r.identity,wireLine:6}}])
  assert.equal(disNativeRead(id,make({},bad),run,before),null,JSON.stringify(bad))
 assert.equal(disNativeRead(id,r,run,{epoch:1,tick:530,line:6}),null)
 assert.equal(disNativeRead(id,r,run,before,2),null)
 const mockLegacy={status:'READY',kind:'DME31_VM',run,samples:r.samples}
 assert.deepEqual(load('dme31Data').diagnosticSamples({run,done:false,frame:{tick:530},diagnostics:mockLegacy},true).samples,[])
})
