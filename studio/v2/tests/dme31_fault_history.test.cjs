'use strict'
// Pure synthetic receipts. No transport, native worker, physical ECU, or firmware.
const {test}=require('node:test'),a=require('node:assert/strict')
const {emptyFaultHistory,openFaultHistory,appendFaultHistory,closeFaultHistory}=require('../editor/src/dme31FaultHistory.ts')
const {shortTestReport}=require('../editor/src/dme31Fault.ts')
const A='a'.repeat(32),B='b'.repeat(32),C='c'.repeat(32)
function poll(h,{run=A,epoch=1,slot=1,tick=300,dt=200,status='READ',otherD={},other={},fresh=true}={}){
 const d={run,epoch,status,readId:run+':'+epoch,responseTick:dt,records:status==='READ'?[{code:41,raw:'29 01 00 00 00'}]:[],...otherD}
 const sample={job:'STATUS_MOTORDREHZAHL',run,slot,epoch,appliedTick:tick-20,requestTick:tick-10,responseTick:tick,wireLine:5,raw:21,encoding:'RAW8',display:'840',unit:'1/min',fresh}
 const v={run,status:'LIVE',source:'STOCK_B25_DME31_WINDOWS',kind:'DME31_VM',identity:{value:'synthetic',modelTick:100,wireLine:3},samples:[sample],capabilities:{readDtc:true},dtc:d,...other}
 return appendFaultHistory(h,shortTestReport(v,h.current?.run??null,true,false,v.samples,''),d)
}
const opened=()=>openFaultHistory(emptyFaultHistory(),A)
test('two unique runs: READ, close, qualified VERIFIED_EMPTY stays in second run',()=>{
 let h=poll(opened());a.deepEqual(h.current.entries[0].codes,[{code:'29',raw:'29 01 00 00 00'}])
 h=closeFaultHistory(h,A,true);a.equal(h.current,null);a.equal(h.previous.end,'CLOSED')
 h=openFaultHistory(h,B);h=poll(h,{run:B,status:'VERIFIED_EMPTY'})
 a.equal(h.current.run,B);a.equal(h.previous.run,A);a.deepEqual(h.current.entries.map(x=>x.status),['VERIFIED_EMPTY']);a.equal(h.previous.entries[0].status,'READ')
 h=closeFaultHistory(h,B,true);a.equal(h.previous.run,B);a.equal(h.older.run,A);a.equal(h.current,null)
})
test('unavailable is neither empty nor a DTC; duplicate unchanged reason is coalesced',()=>{
 let h=poll(opened(),{status:'UNAVAILABLE',otherD:{reason:'No full read'}})
 h=poll(h,{status:'UNAVAILABLE',tick:301,otherD:{reason:'No full read'}})
 a.equal(h.current.entries.length,1);a.equal(h.current.entries[0].status,'UNAVAILABLE');a.equal(h.current.entries[0].tick,null)
 h=poll(h,{tick:302});a.deepEqual(h.current.entries.map(x=>x.status),['UNAVAILABLE','READ'])
})
test('foreign response, foreign DTC epoch/run, stale sample and pre-IDENT DTC rejected',()=>{
 const h=opened()
 for(const args of [{run:B},{otherD:{run:B}},{otherD:{epoch:2}},{fresh:false},{dt:90},{otherD:{readId:'foreign:1'}},{otherD:{records:[{code:'29',raw:'92'}]}},{other:{source:'MODEL'}},{other:{status:'CLOSED'}}])
    a.equal(poll(h,args).current.entries.length,0,JSON.stringify(args))
})
test('deduplicate receipt and reject older epochs, windows and read ticks',()=>{
 const h=poll(opened(),{epoch:3,tick:420,dt:400})
 for(const args of [{epoch:3,tick:430,dt:400},{epoch:3,tick:435,dt:405},{epoch:2,tick:440,dt:410},{epoch:4,tick:419,dt:410},{epoch:4,tick:440,dt:399}])
    a.equal(poll(h,args).current.entries.length,1,JSON.stringify(args))
 const next=poll(h,{epoch:4,tick:440,dt:410,status:'VERIFIED_EMPTY'})
 a.deepEqual(next.current.entries.map(x=>x.status),['READ','VERIFIED_EMPTY'])
})
test('pending and invalid complete replies are not proof of an empty memory',()=>{
 for(const args of [{status:'PENDING'},{status:'ACK'},{status:'READ',otherD:{records:[]}},{status:'VERIFIED_EMPTY',otherD:{records:[{code:1,raw:'01 00 00 00 00'}]}}])
  a.equal(poll(opened(),args).current.entries.length,0)
})
test('close a foreign run is ignored; closed sessions cannot accept new observations; only two retained',()=>{
 let h=poll(opened());a.equal(closeFaultHistory(h,B,true),h);h=closeFaultHistory(h,A,false);a.equal(h.previous.end,'INTERRUPTED');a.equal(poll(h),h)
 h=openFaultHistory(h,B);h=openFaultHistory(h,C);a.equal(h.current.run,C);a.equal(h.previous.run,B);a.equal(h.previous.end,'INTERRUPTED')
})
test('retain only 32 events and preserve a full response after an unavailable observation',()=>{
 let h=poll(opened())
 for(let i=0;i<40;i++)h=poll(h,{epoch:2+i,tick:400+i,status:'UNAVAILABLE',otherD:{reason:'NO_READ'}})
 a.equal(h.current.entries.length,32);a.equal(h.current.lastReadId,A+':1');a.equal(h.current.maxTick,200)
})


test('a duplicate native completion advances the sample watermark, not the historical entries',()=>{
 let h=poll(opened(),{epoch:1,tick:300,dt:200});h=poll(h,{epoch:1,tick:410,dt:200})
 a.equal(h.current.maxWindow,410);a.equal(h.current.entries.length,1)
 a.equal(poll(h,{epoch:2,tick:400,dt:250}).current.entries.length,1)
})
