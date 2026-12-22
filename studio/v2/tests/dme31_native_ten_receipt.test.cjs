'use strict'
const assert=require('node:assert/strict'),test=require('node:test')
const {review,endpoints}=require('./dme31_native_ten_receipt.cjs')
const run='a'.repeat(32),scope={run,source:'STOCK_B25_DME31_WINDOWS',kind:'DME31_VM'}
const identity={value:'SYNTHETIC CONTRACT FIXTURE',modelTick:100,wireLine:1}
const all=Object.entries(endpoints).map(([job,[m,unit]],i)=>({job,run,slot:i,epoch:1,appliedTick:110+i,requestTick:120+i,responseTick:130+i,wireLine:3+i,
 raw:21,display:job==='STATUS_MOTORDREHZAHL'?'840':'1',unit,encoding:m===255?'RAW8':'RAW10',fresh:true}))
const dtc={run,epoch:1,status:'READ',readId:run+':1',responseTick:160,records:[{code:41,raw:'29 01 02 03 04'}]}
const view=(samples,d)=>({...scope,status:'LIVE',identity,samples,dtc:d,capabilities:{readDtc:true}})
const closed={...scope,status:'CLOSED',nativeCloseTick:200}
const status=(o,job)=>o.jobs.find(r=>r.job===job).status
test('synthetic contract only: ten normalized replies, one run/epoch and terminal receipt',()=>{
 const x=review([view(all.slice(0,4)),view(all.slice(4),dtc)],closed)
 assert.equal(x.status,'RECEIPT_CONTRACT_COMPLETE')
 assert.equal(x.jobs.length,10)
 assert.ok(x.jobs.every(r=>r.status==='READ'))
 assert.match(x.scope,/NOT_NATIVE_EXECUTION/)
 const empty=review([view(all,{...dtc,status:'VERIFIED_EMPTY',records:[]})],closed)
 assert.equal(status(empty,'FS_LESEN'),'VERIFIED_EMPTY')
 assert.equal(empty.status,'RECEIPT_CONTRACT_COMPLETE')
})
test('missing, pending, expired or no provider never becomes verified empty',()=>{
 for(const d of [null,{status:'PENDING'},{status:'UNAVAILABLE'},{...dtc,status:'READ',records:[]}]){
  const x=review([view(all,d)],closed)
  assert.notEqual(x.status,'RECEIPT_CONTRACT_COMPLETE')
  assert.equal(status(x,'FS_LESEN'),'NO_DATA')
 }
 const x=review([view([{...all[0],fresh:false},...all.slice(1)],dtc)],closed)
 assert.equal(x.status,'INCOMPLETE')
 assert.equal(status(x,all[0].job),'NO_DATA')
 assert.equal(review().status,'NO_ADMITTED_RUN')
 assert.ok(review().jobs.every(j=>j.status==='NO_DATA'))
})
test('no mixing run, epoch, source or noncausal data',()=>{
 for(const altered of [
  {...view(all,dtc),run:'b'.repeat(32)},
  {...view(all,dtc),source:'STOCK_B25_VM_RAM'},
  view([{...all[0],epoch:2},...all.slice(1)],dtc),
  view([{...all[0],requestTick:all[0].appliedTick},...all.slice(1)],dtc),
  view(all,{...dtc,epoch:2}),
  view(all,{...dtc,readId:'b'.repeat(32)+':1'})
 ]) assert.equal(review([view(all.slice(0,3)),altered],closed).status,'REJECTED')
})
test('all answers cannot imply closure or be accepted before their response ticks',()=>{
 for(const terminal of [null,{...closed,nativeCloseTick:155},{...closed,run:'b'.repeat(32)},{...closed,status:'CLOSING'}]){
  const r=review([view(all,dtc)],terminal)
  assert.equal(r.status,'INCOMPLETE')
  assert.equal(status(r,'FS_LESEN'),'READ')
 }
})
