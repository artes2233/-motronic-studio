const assert=require('node:assert/strict'), fs=require('node:fs'), ts=require('typescript')
function load(p,requireHook=require){
 const src=fs.readFileSync('editor/src/'+p,'utf8')
 const js=ts.transpileModule(src,{compilerOptions:{target:ts.ScriptTarget.ES2021,module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.React}}).outputText
 const e={};new Function('exports','require',js)(e,requireHook);return e
}
const {canReadDtc,checkedFaults}=load('dme31Fault.ts')
const {checkChannels,planSampleStatus}=load('Dme31Guided.tsx',id=>id==='react'||id==='./dme31Data'?{}:require(id))
const run='1'.repeat(32),dtc={run,epoch:3,readId:'test',responseTick:20,records:[]}
const running={source:'STOCK_B25_DME31_WINDOWS',kind:'DME31_VM',status:'LIVE',run,capabilities:{readDtc:true}}
const reads=(d,view=running,epoch=3)=>checkedFaults({...view,dtc:{...dtc,...d}},run,epoch)
assert.equal(canReadDtc(running,run),true)
assert.equal(canReadDtc(running,'foreign'),false)
assert.equal(reads({status:'VERIFIED_EMPTY'}).status,'VERIFIED_EMPTY')
for(const d of [{status:'READ'},{status:'COMPLETE_WITH_RECORDS'},{status:'EMPTY_FIRST_NOT_ESTABLISHED'},{status:'VERIFIED_EMPTY',run:'foreign'},{status:'VERIFIED_EMPTY',epoch:4},{status:'VERIFIED_EMPTY',readId:''},{status:'VERIFIED_EMPTY',responseTick:0}]){
 assert.equal(reads(d).status,'UNAVAILABLE')
}
assert.equal(reads({status:'VERIFIED_EMPTY'},{...running,capabilities:{}}).status,'UNAVAILABLE')
assert.equal(reads({status:'VERIFIED_EMPTY'},{...running,status:'CLOSED'}).status,'UNAVAILABLE')
assert.equal(reads({status:'VERIFIED_EMPTY'},{...running,kind:'FIXTURE'}).status,'UNAVAILABLE')
const record={code:41,modelTick:15,raw:[41,1,0,0,0]}
assert.deepEqual(reads({status:'COMPLETE_WITH_RECORDS',records:[{code:41,raw:'29 01 00 00 00'}]}).records,[{...record,code:'29',modelTick:20}])
assert.equal(reads({status:'VERIFIED_EMPTY',records:[record]}).status,'UNAVAILABLE')
assert.equal(reads({status:'READ',records:[{...record,raw:[-1]}]}).status,'UNAVAILABLE')
assert.equal(reads({status:'READ',records:[{code:41,raw:'290z'}]}).status,'UNAVAILABLE')
assert.equal(reads({status:'PENDING'}).status,'PENDING')
const sample={job:'STATUS_MOTORDREHZAHL',raw:21,display:'840',unit:'1/min',responseTick:50}
const checks=checkChannels(['idle','response'],[sample])
assert.equal(checks.filter(s=>s.job===sample.job).length,1)
assert.equal(checks.find(s=>s.job===sample.job).observation,sample)
assert.equal(checks.find(s=>s.job==='STATUS_LMM_VOLT').observation,undefined)
assert.equal(checkChannels([],[]).length,0)
assert.equal(planSampleStatus(undefined,100),'MISSING')
assert.equal(planSampleStatus(sample,100),'STALE')
assert.equal(planSampleStatus({...sample,receivedAt:0},849),'FRESH')
assert.equal(planSampleStatus({...sample,receivedAt:0},850),'STALE')
assert.equal(planSampleStatus({...sample,receivedAt:901},900),'STALE')
assert.equal(planSampleStatus({...sample,receivedAt:NaN},100),'STALE')
assert.deepEqual(checkChannels(['mixture'],[]).map(x=>x.job),
 ['STATUS_MOTORTEMPERATUR','STATUS_L_SONDE','STATUS_DKP_VOLT','STATUS_LMM_VOLT','STATUS_MOTORDREHZAHL'])
console.log('PASS one-DME plan, channel deduplication, no stale/foreign/incomplete fault acceptance, confirmed empty and records distinct')
