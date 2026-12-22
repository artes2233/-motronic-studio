import a from 'node:assert/strict'
import {test} from 'node:test'
import {edge,summarize} from './check.mjs'
const model=(rpm,name='BRAKE',starter=false)=>({rpm,name,starter,pedal:0,load:60,air:50,ect:82.225,cut:false})
const native='S 0 0 480002 41988 0 0 0 0 0 0 0 0 0 0\nS 1 480002 960008 82114 44571 0 1 0 0 0 0 0 0 0\n'
test('threshold is strict and after motion only',()=>{
 a.equal(edge([model(0),model(40000),model(39999)]),2)
 a.equal(edge([model(0),model(39999),model(0)]),null)
 a.equal(edge([model(40000),model(40000)]),null)
})
test('native response at last completed window remains separate from failed request',()=>{
 const r=[model(0),model(44571),model(27889),model(91342,'REQUEST_RESTART',true)]
 const x=summarize(r,native,'VM_FAULT cycle=960101 pc=0xbd7e reset=1\n',{status:'EXCLUDED_NO_CLEAN_OFF',completedWindows:2,fault:{pc:'BD7E'}})
 a.equal(x.confirmedTail.at(-1).rpmModel,44.571)
 a.equal(x.confirmedTail.at(-1).rpmEcuCd,40)
 a.equal(x.nextUnconfirmedWindow.rpmModel,27.889)
 a.ok(!Object.hasOwn(x.nextUnconfirmedWindow,'rpmEcuCd'))
 a.equal(x.faultOffsetFromLastConfirmedTicks,93)
 a.equal(x.firstRequestedSub40AfterMotion,2)
 a.equal(x.requestedRestartWindow,3)
 a.equal(x.restartWindowCompleted,false)
})
test('ordinary OFF is a clean finish and contains no failure window',()=>{
 const r=summarize([model(0),model(44571)],native,'',{status:'CLEAN_OFF',windows:2})
 a.equal(r.nextUnconfirmedWindow,null);a.equal(r.fault,null);a.equal(r.faultOffsetFromLastConfirmedTicks,null)
})
test('inconsistent receipt length rejects response',()=>{
 a.throws(()=>summarize([model(0)],native,'',{status:'CLEAN_OFF',windows:1}),/Receipt framing mismatch/)
})
