'use strict'
const assert=require('node:assert/strict'),fs=require('node:fs'),ts=require('../editor/node_modules/typescript'),path=require('node:path')
const src=path.join(__dirname,'../editor/src')
function load(name,deps={}){
 const e={}
 let js=ts.transpileModule(fs.readFileSync(path.join(src,name+'.ts'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS}}).outputText
 new Function('exports','require',js)(e,k=>{assert.ok(k in deps);return deps[k]});return e
}
const a=load('b25Prestart'),b=load('plant',{'./b25Prestart':a})
const frost=a.startOperation('start',undefined,-20)
assert.deepEqual(frost,{path:'startfrost',air:-20})
assert.deepEqual(a.startOperation('start',undefined,20),{path:'startfrostwarmintake',air:20})
assert.equal(a.startOperation('start',undefined,10),null)
assert.deepEqual(a.startOperation('start'),{path:'start',air:20})
assert.equal(a.startOperation('start',{coolant:'-20',intake:'-20'}),null)
assert.equal(a.startOperation('start',{coolant:'82',intake:'20'},-20),null)
for(const p of ['startcoupledgeo','startcoupled','startiacplus','startiacminus'])
 assert.equal(a.startOperation(p,undefined,-20),null)
const f=b.warmPlant()(0,11,20)
f.slot=3;f.rpm=0;f.model.starter=false;f.air=-20;f.ect=-20
const run='1'.repeat(32),foreign='2'.repeat(32)
const prep={source:'HOST_MODEL_INPUTS',preset:'FROST_LAB',phase:'APPLIED_AT_REST',run,slot:3,requestedIntakeC:-20,requestedCoolantC:-20}
assert.equal(b.validReading(f),false)
assert.equal(b.validReading(f,a.isFrostPrestart(prep,run)?a.frostPrestartC:undefined),true)
assert.equal(b.validReading(f,a.isFrostPrestart(prep,foreign)?a.frostPrestartC:undefined),false)
assert.equal(b.validReading({...f,air:-19},a.frostPrestartC),false)
assert.equal(b.validReading({...f,ect:-21},a.frostPrestartC),false)
assert.equal(a.qualifiedPrestart(prep,run,f,false).phase,'APPLIED_AT_REST')
const mixed={...prep,requestedIntakeC:20}
const fm={...f,air:20}
assert.equal(b.validReading(fm,mixed.requestedIntakeC),true)
assert.equal(b.validReading(fm),false)
assert.equal(b.validReading({...fm,air:-20},mixed.requestedIntakeC),false)
assert.equal(a.qualifiedPrestart(mixed,run,fm,false).phase,'APPLIED_AT_REST')
assert.equal(a.qualifiedPrestart({...mixed,requestedIntakeC:19},run,fm,false),null)
for(const wrong of [null,{...f,slot:4},{...f,ect:82},{...f,air:20},{...f,rpm:250},{...f,model:{starter:true}}])
 assert.equal(a.qualifiedPrestart(prep,run,wrong,false).phase,'WAITING_FRAME')
for(const bad of [{...prep,requestedCoolantC:-19},{...prep,preset:'TEMPERATURE_ENTRY'},{...prep,source:'MEASURED'}])
 assert.equal(a.qualifiedPrestart(bad,run,f,false),null)
assert.equal(a.qualifiedPrestart({...prep,phase:'CLOSED',slot:null},run,null,true).phase,'CLOSED')
assert.equal(a.qualifiedPrestart(prep,run,null,true),null)
console.log('PASS fixed virtual frost only; stale invalid profiles/frames rejected; regular and separated temperature entry unchanged')
