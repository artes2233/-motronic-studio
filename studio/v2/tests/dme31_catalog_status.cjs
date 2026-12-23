const {test}=require('node:test'), assert=require('node:assert/strict')
const fs=require('node:fs'),path=require('node:path')
const ts=require('../editor/node_modules/typescript')
function load(name,deps={}){
 const e={}
 const js=ts.transpileModule(fs.readFileSync(path.join(__dirname,'../editor/src',name),'utf8'),
  {reportDiagnostics:true,compilerOptions:{target:ts.ScriptTarget.ES2021,module:ts.ModuleKind.CommonJS}})
 assert.deepEqual(js.diagnostics,[])
 new Function('exports','require',js.outputText)(e,id=>{assert.ok(deps[id],id);return deps[id]})
 return e
}
const catalog=load('dme31CatalogStatus.ts',{'./diagnosticStatusAdapter':load('diagnosticStatusAdapter.ts')})
const faults=load('dme31Fault.ts')
const data=require('../data/dme31-jobs.json')
test('existing UI catalog 34 statuses, blocked no numeric value, wrong inventory rejected',()=>{
 const map=catalog.stockCatalogStatuses(data.jobs)
 assert.equal(map.size,34)
 assert.equal(map.get('30'),'Недоступно для этой прошивки')
 assert.equal(map.get('06'),'Проверено в общей виртуальной сессии')
 assert.equal(map.get('34'),'Проверено отдельно в VM')
 assert.equal(catalog.stockCatalogStatuses([...data.jobs].reverse()).size,0)
 assert.equal(catalog.stockCatalogStatuses([...data.jobs.slice(1),data.jobs[1]]).size,0)
})
test('UI gate rejects stale/foreign run, OFF, offline and busy; old DTC is never re-enabled',()=>{
 const run='a'.repeat(32)
 const live={run,kind:'DME31_VM',source:'STOCK_B25_DME31_WINDOWS',status:'LIVE',capabilities:{readDtc:true},
  dtc:{status:'VERIFIED_EMPTY',run,epoch:1,readId:'fixture',responseTick:42,records:[]}}
 const accept=(v,active=run,linked=true,busy=false)=>faults.currentDiagnosticReply(v,active,linked,busy)
 assert.equal(faults.canReadDtc(accept(live),run),true)
 assert.equal(faults.checkedFaults(accept(live),run,1).status,'VERIFIED_EMPTY')
 for (const v of [accept(live,null),accept(live,'b'.repeat(32)),accept(live,run,false),accept(live,run,true,true),
  accept({...live,source:'MODEL'}),accept({...live,kind:'NONE'}),
  ...['OFF','CLOSED','CLOSING','FAILED','UNAVAILABLE'].map(status=>accept({...live,status}))]) {
  assert.equal(v,null)
  assert.equal(faults.canReadDtc(v,run),false)
  assert.equal(faults.checkedFaults(v,run,1).status,'UNAVAILABLE')
 }
})
