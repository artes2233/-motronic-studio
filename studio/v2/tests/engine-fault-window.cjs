// Component only. Load the presentation module with the same TypeScript compiler used by Studio.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path')
const ts=require('../editor/node_modules/typescript')
const load=(name,deps={})=>{const src=fs.readFileSync(path.join(__dirname,'../editor/src',name+'.ts'),'utf8'),exports={}
 new Function('exports','require',ts.transpileModule(src,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText)(exports,key=>{if(!(key in deps))throw Error(key);return deps[key]});return exports}
const {engineFaultWindow:read}=load('engineFaultWindow',{'./mapUnits':load('mapUnits')})
const run='a'.repeat(32),other='b'.repeat(32),nativeTick=4800000
const v={source:'B25_VM',run,done:false,frame:{slot:9,nativeTick,ram:[41,0,0,0,0,0,0,0],ect:.74,air:0,diagnosticEpoch:4,
 rpmEvidence:{schema:'studio-v2-b25-cd/v1',source:'STOCK_B25_VM_RAM',run,slot:9,nativeTick,nativeHz:12e6,address:205,raw:41}},
 diagnostics:{schema:'studio-v2-engine-dtc/v1',source:'SYNTHETIC_DTC_FIXTURE',kind:'FIXTURE',run,status:'READY',epoch:4,sameEngineReadDtc:true,
 dtc:{complete:true,run,epoch:4,readId:run+':4',slot:9,clockHz:12e6,requestTick:nativeTick-120000,responseTick:nativeTick-60000,status:'READ',records:[{code:41,raw:'29 00 00 00 00'}]}}}
const readV=v=>read(v,true,false),fresh=readV(v)
assert.equal(fresh.status,'READ');assert.equal(fresh.source,'FIXTURE');assert.deepEqual(fresh.context,{rpm:1640,ectC:.74,iatC:0,msAfterRead:5})
let t=structuredClone(v);t.diagnostics.dtc.records=[];t.diagnostics.dtc.status='VERIFIED_EMPTY';assert.equal(readV(t).status,'VERIFIED_EMPTY')
t=structuredClone(v);t.frame.rpmEvidence.run=other;assert.equal(readV(t).context.rpm,null)
const checks=[t=>t.done=true,t=>t.frame=null,t=>t.source='M50_MODEL',t=>t.diagnostics={status:'UNAVAILABLE',reason:'BLOCKED_NATIVE_PROFILE'},t=>t.diagnostics=undefined,
 t=>t.diagnostics.kind='DME31_VM',t=>t.diagnostics.source='STOCK_B25_DME31_WINDOWS',t=>t.diagnostics.run=other,t=>t.diagnostics.dtc.run=other,
 t=>t.diagnostics.epoch++,t=>t.frame.diagnosticEpoch++,t=>delete t.frame.diagnosticEpoch,t=>t.diagnostics.dtc.epoch++,t=>t.diagnostics.dtc.readId=other+':4',
 t=>t.diagnostics.dtc.complete=false,t=>t.diagnostics.dtc.clockHz=8e6,t=>t.diagnostics.dtc.slot--,t=>t.diagnostics.dtc.responseTick=nativeTick+1,
 t=>t.diagnostics.dtc.requestTick=t.diagnostics.dtc.responseTick,t=>{t.diagnostics.dtc.requestTick=1;t.diagnostics.dtc.responseTick=nativeTick-480000},
 t=>t.diagnostics.dtc.records=[],t=>t.diagnostics.dtc.status='PENDING',t=>t.diagnostics.dtc.status='VERIFIED_EMPTY',t=>t.diagnostics.dtc.records[0].raw='29',
 t=>t.diagnostics.dtc.records.push({code:40,raw:'29 00 00 00 00'}),t=>t.diagnostics.dtc.records=new Array(25).fill(t.diagnostics.dtc.records[0])]
for(const change of checks){t=structuredClone(v);change(t);const r=readV(t);assert.equal(r.status,'UNAVAILABLE');assert.equal(r.context,null);assert.deepEqual(r.records,[])}
assert.equal(read(v,false,false).status,'UNAVAILABLE');assert.equal(read(v,true,true).status,'UNAVAILABLE')
console.log('PASS_ENGINE_FAULT_WINDOW_FIXTURE_ONLY',checks.length,'negative variants + linked/busy, fresh READ, explicit EMPTY, missing RPM proof')
// Real React element projection (no DOM or browser claimed).
const cardSource=fs.readFileSync(path.join(__dirname,'../editor/src/EngineFaultCard.tsx'),'utf8'),cardExports={}
const reactExports={};new Function('exports',fs.readFileSync(path.join(__dirname,'../editor/vendor/react.production.js'),'utf8'))(reactExports)
new Function('exports','require',ts.transpileModule(cardSource,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,jsx:ts.JsxEmit.React,esModuleInterop:true}}).outputText)(cardExports,id=>{if(id!=='react')throw Error(id);return reactExports})
const tree=fault=>cardExports.default({fault}),text=x=>Array.isArray(x)?x.map(text).join(''):x?.props?text(x.props.children):typeof x==='number'||typeof x==='string'?String(x):''
assert.match(text(tree(fresh)),/Тестовые данные.*0x29.*5.0 мс.*1640 об\/мин.*ОЖ модели 0.7 °C.*впуск модели 0.0 °C/)
t=structuredClone(v);t.diagnostics.dtc.records=[];t.diagnostics.dtc.status='VERIFIED_EMPTY';const prior=tree(readV(t))
assert.match(text(prior),/Подтверждён пустой ответ/);t.done=true;const closed=tree(readV(t));assert.equal(closed.props['data-status'],'UNAVAILABLE');assert.doesNotMatch(text(closed),/0x29|пустой ответ|1640/)
assert.equal(tree(readV({...v,diagnostics:{status:'UNAVAILABLE'}})).props['data-origin'],'NONE')
console.log('PASS_REAL_REACT_CARD_PROJECTION source labels, receipt context, explicit empty, no stale codes or RPM after OFF; not a browser')
