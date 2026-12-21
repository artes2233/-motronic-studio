'use strict'
const fs=require('node:fs'),assert=require('node:assert/strict'),ts=require('../editor/node_modules/typescript')
const js=ts.transpileModule(fs.readFileSync(require('node:path').join(__dirname,'../editor/src/b25Prestart.ts'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS}}).outputText
const e={};new Function('exports',js)(e)
assert.deepEqual(e.startOperation('start'),{path:'start',air:20})
assert.deepEqual(e.startOperation('start',{coolant:'96',intake:'07'}),{path:'startprepared/96/7',air:7})
assert.deepEqual(e.startOperation('startcoupled'),{path:'startcoupled',air:20})
assert.deepEqual(e.startOperation('startcoupledgeo'),{path:'startcoupledgeo',air:20})
assert.equal(e.startOperation('startcoupled',{coolant:'96',intake:'12'}),null)
assert.equal(e.startOperation('startcoupledgeo',{coolant:'96',intake:'12'}),null)
for(const d of [{coolant:'-1',intake:'20'},{coolant:'101',intake:'0'},{coolant:'82',intake:'51'},
 {coolant:'8e1',intake:'20'},{coolant:'',intake:'20'},{coolant:'82',intake:'2.5'}])assert.equal(e.startOperation('start',d),null)
const run='1'.repeat(32),r={run,source:'HOST_MODEL_INPUTS',requestedCoolantC:96,requestedIntakeC:12,phase:'APPLIED_AT_REST',slot:4},f={slot:4,rpm:0,air:12,ect:96,model:{starter:false}}
assert.equal(e.qualifiedPrestart(r,run,f,false).phase,'APPLIED_AT_REST')
assert.equal(e.qualifiedPrestart(r,'2'.repeat(32),f,false),null)
for(const stale of [null,{...f,air:96},{...f,ect:12},{...f,slot:5},{...f,rpm:300},{...f,model:{starter:true}}])
 assert.equal(e.qualifiedPrestart(r,run,stale,false).phase,'WAITING_FRAME')
assert.equal(e.qualifiedPrestart({...r,source:'ECU'},run,f,false),null)
assert.equal(e.qualifiedPrestart({...r,phase:'CLOSED',slot:null},run,null,true).phase,'CLOSED')
console.log('PASS B25 Studio preparation bounds, default route, profile isolation and fresh same-run pre-starter evidence')
