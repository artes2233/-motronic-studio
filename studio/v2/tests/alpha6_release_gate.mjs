// Node 24. Exercises production parsers, never opens a device or reads a firmware image.
import assert from 'node:assert/strict';
import test from 'node:test';
import {stockVmRpm} from '../editor/src/mapUnits.ts';
import {stockVmIo} from '../editor/src/stockVmIo.ts';
import {stockVmIac,stockVmLogicalIo} from '../editor/src/stockVmObservations.ts';
import {currentMapReads} from '../editor/src/currentMapEvidence.ts';
import {diagnosticSamples} from '../editor/src/dme31Data.ts';
import {createDiagnosticStatusAdapter} from '../editor/src/diagnosticStatusAdapter.ts';

const A='a'.repeat(32), B='b'.repeat(32);
const maps=[{dataAddr:1,rows:1,cols:1}], bytes=Uint8Array.from([0,42]);
function windowFor(run,slot){
 const nativeStart=slot*480000,nativeEnd=nativeStart+480000,tick=nativeEnd*2/3;
 const scope={run,slot,nativeStart,nativeEnd,nativeHz:12000000};
 const ramScope={run,slot,nativeTick:nativeEnd,nativeHz:12000000,source:'STOCK_B25_VM_RAM'};
 const winding={initial:0,final:0,highTicks:120000,camRise:1,camFall:1,directRise:0,directFall:0};
 return {source:'B25_VM',run,done:false,frame:{slot,tick,nativeTick:nativeEnd,rpm:1173,ram:[25,0,0,82,0xdc,6,0,0],
  rpmEvidence:{...ramScope,schema:'studio-v2-b25-cd/v1',address:205,raw:25},
  ioEvidence:{...ramScope,schema:'studio-v2-b25-io/v1',angleAddress:174,angleRaw:82,fuelAddress:0x44d8,fuelRaw:1756}},
  mapEvidence:{...scope,schema:'studio-v2-map-evidence/v1',epoch:1,kind:'window',semantics:'last-read-per-map-per-slot',
    hits:[{map:1,count:1,raw:42,nativeTick:nativeStart+1,pc:1,address:32769}]},
  iacEvidence:{...scope,schema:'studio-v2-b25-iac/v1',source:'STOCK_B25_VM_IOS0',hso2:winding,hso3:winding},
  logicalIoEvidence:{...scope,schema:'studio-v2-b25-logical-io/v1',source:'STOCK_B25_VM_IO',
   hso0:{rise:1,fall:1},fuel6040:{accepted:1,lastRaw:1756,lastNativeTick:nativeStart+5},ignition6041:{writes:2}},
  diagnostics:{status:'READY',kind:'FIXTURE',run,samples:[{run,epoch:1,slot,job:'STATUS_MOTORDREHZAHL',
   requestTick:tick-100,responseTick:tick-10,raw:20,display:'800',unit:'1/min',wireLine:17}]}};
}
const flags=v=>[!!stockVmRpm(v),!!stockVmIo(v),!!currentMapReads(v,maps,bytes).length,!!stockVmIac(v),!!stockVmLogicalIo(v)];
const none=Array(5).fill(false),all=Array(5).fill(true);
const clone=x=>structuredClone(x);
const w=windowFor(A,30);
test('same window keeps model, stock VM RAM and named fixture RPM distinct',()=>{
 assert.deepEqual(flags(w),all);
 assert.deepEqual([w.frame.rpm,stockVmRpm(w).rpm,Number(diagnosticSamples(w,true).samples[0].display)],[1173,1000,800]);
 assert.equal(diagnosticSamples(w,true).kind,'FIXTURE');
});
test('each corrupt/foreign receipt suppresses only its own channels and defined dependents',()=>{
 const keys=['rpmEvidence','ioEvidence','mapEvidence','iacEvidence','logicalIoEvidence'];
 const expected=[[false,true,true,true,true],[true,false,true,true,true],[true,true,false,false,false],[true,true,true,false,true],[true,true,true,true,false]];
 for(let i=0;i<keys.length;i++)for(const fault of [{run:B},{slot:29},{nativeHz:8000000}]){
  const v=clone(w);Object.assign((i<2?v.frame:v)[keys[i]],fault);
  assert.deepEqual(flags(v),expected[i],keys[i]+JSON.stringify(fault));
  assert.equal(diagnosticSamples(v,true).kind,'FIXTURE');
 }
});
test('same slot number across two runs does not upgrade previous run receipts',()=>{
 const v=windowFor(B,30);
 for(const k of ['rpmEvidence','ioEvidence'])v.frame[k]=w.frame[k];
 for(const k of ['mapEvidence','iacEvidence','logicalIoEvidence','diagnostics'])v[k]=w[k];
 assert.deepEqual(flags(v),none);assert.equal(diagnosticSamples(v,true).kind,'NONE');
 assert.deepEqual(flags(windowFor(B,31)),all);
});
test('OFF, missing frame and absent named response never become values',()=>{
 for(const v of [{...w,done:true},{...w,frame:null},{...w,run:null}]){
  assert.deepEqual(flags(v),none);assert.equal(diagnosticSamples(v,true).kind,'NONE');
 }
 const noDiag={...w,diagnostics:{status:'UNAVAILABLE',kind:'NONE',run:A,samples:[]}};
 assert.deepEqual(flags(noDiag),all);assert.equal(diagnosticSamples(noDiag,true).samples.length,0);
});
test('a catalog description alone cannot authorize a read or fabricate its value',()=>{
 const profile={profile:'TEST',romSha256:'1'.repeat(64),maskSha256:'2'.repeat(64)};
 const states=['JOINT_VM','ISOLATED_VM','METADATA_ONLY','LIFECYCLE_ONLY','BLOCKED_PROFILE','NOT_ADMITTED','DISABLED_STATE_CHANGE'];
 const adapter=createDiagnosticStatusAdapter(states.map(id=>({id,status:id})),states,profile);
 const live={...profile,mode:'virtual',open:true};
 for(const id of states){
  assert.equal(adapter.canOfferNamedRead(id,live,states),id==='JOINT_VM');
  assert.equal(adapter.statusRow(id,live,states).value,null);
  for(const blocked of [null,{...live,mode:'archive'},{...live,open:false},{...live,profile:'OTHER'}])
   assert.equal(adapter.canOfferNamedRead(id,blocked,states),false);
  assert.equal(adapter.canOfferNamedRead(id,live,[]),false);
 }
});
