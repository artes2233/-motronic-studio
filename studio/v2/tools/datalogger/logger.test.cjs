'use strict';
const assert=require('node:assert/strict');
const {parse,at,segments,archiveRead,archiveReport,VM_FULL,FUEL_HEAD}=require('./logger.js');
const A='a'.repeat(32),B='b'.repeat(32);
function vm(id=A,slots=[20,21,29]){
 const lines=slots.map((slot,i)=>[id,slot,(slot+1)*320000+10,850+i*40,5,11,20,81,...[20,22,24,26,28,30,32,34],2.2,.5,13.8,.2,14.7,10,3,20,45,3,0,0,0,0,0,1].join(','));
 return [VM_FULL,...lines].join('\r\n');
}
function pair(id=B){
 const rows=Array.from({length:350},(_,slot)=>{
  const start=slot*480000,read=slot>=25,addr=slot%2?0xf11c:0xf1db;
  const receipt={end:start+480000+2,address:read?addr:-1,first:read?start+110:0,last:read?start+112:0,pc:read?0x3400:0,raw:read?132:-1,count:1,word:1024,ack:start+255,latch:start+220};
  return {slot,pedal:0,rpm:840,afr:14.6,torque:15,brake:2,injector:2,deltaAfr:0,deltaTorque:0,control:{...receipt},trial:{...receipt}};
 });
 return {schema:'fuel-pair/v1',profile:'B25_12MHZ_F0FC_PAIR',source:'VM_PAIR',hz:12000000,total:350,slots:350,complete:true,delta:8,run:id,rows};
}
function fuel(id=B){return [FUEL_HEAD,...[100,101,102].map(s=>['MODEL',id,s,'A1',20,850,,,,,1,1,14.7,16,3,2,0,0].join(','))].join('\n');}
function runTests(){
 let n=0;const test=(f)=>{f();n++};
 const v=parse(vm()),m=parse(fuel()),p=parse(JSON.stringify(pair()));
 test(()=>assert.equal(v.samples.length,3));
 test(()=>assert.equal(v.counts,null));
 test(()=>assert.equal(v.samples[0].vals.mafV,2.2));
 test(()=>assert.equal(v.channels.find(c=>c.key==='RAM_CD_decimal').layer,'ЭБУ VM · RAM'));
 test(()=>assert.equal(v.channels.find(c=>c.key==='rpm').layer,'Модель'));
 test(()=>assert.equal(at(v,.04).slot,21));
 test(()=>assert.equal(at(v,.09),null));
 test(()=>assert.equal(at(v,2),null));
 test(()=>assert.deepEqual(segments(v,'rpm').map(a=>a.length),[2,1]));
 test(()=>assert.equal(m.counts,null));
 test(()=>assert.equal(m.samples[0].t,0));
 test(()=>assert.equal(p.counts.trial[0]+p.counts.trial[191],325));
 test(()=>assert.equal(p.counts.control.length,192));
 const invalidCSV=[
 vm().replace(VM_FULL,VM_FULL.replace('air_C','air_F')),
 vm().replace(/\r\n[^\r\n]+$/u,x=>x.replace(A,B)),
 vm(A,[2,2]),vm(A,[2,1]),
 vm().replace('6720010','10080010'), // native 12MHz tick in an 8MHz UI field
 vm().replace('6720010','6719999'),vm().replace('6720010','6720200'),
 vm().replace('20,22,24,26','256,22,24,26'),
 vm().replace('2.2,0.5','NaN,0.5'),fuel().replace('A1','B'),
 fuel().replace('2,0,0\nMODEL','2,0,0\nVM_PAIR'),
 fuel().replace('850,,,,,','850,4,,,,'),
 ];
 for(const text of invalidCSV)test(()=>assert.throws(()=>parse(text)));
 const invalidPair=[
 x=>x.hz=8000000,x=>x.complete=false,x=>x.source='MODEL',x=>x.profile='other',x=>x.slots=349,
 x=>x.rows[0].slot=1,x=>x.rows[40].run=A,x=>x.rows[40].trial.run=A,
 x=>x.rows[40].trial.address=0xf1dc,x=>x.rows[40].trial.address=0xf11b,
 x=>x.rows[40].trial.last=x.rows[40].trial.end,x=>x.rows[40].trial.first=x.rows[39].trial.end-1,
 x=>x.rows[40].trial.count=0,x=>x.rows[40].trial.word=null,x=>x.rows[40].trial.ack=x.rows[40].trial.latch,
 ];
 for(const change of invalidPair)test(()=>{const x=pair();change(x);assert.throws(()=>parse(JSON.stringify(x)));});
 test(()=>assert.equal(archiveRead(v,.04,'control'),null)); // CSV never claims an address
 test(()=>assert.equal(archiveRead(m,.04,'control'),null));
 test(()=>assert.equal(archiveRead(p,.4,'control'),null));
 test(()=>assert.equal(archiveRead(p,2,'wrong'),null));
 test(()=>assert.equal(archiveRead(p,19,'trial'),null));
 test(()=>assert.deepEqual(archiveRead(p,1.04,'control'),{map:'F0FC',side:'control',address:0xf1db,slot:26,t:1.04,raw:132,last:26*480000+112,pc:0x3400,run:B}));
 test(()=>assert.deepEqual(archiveReport(v).issues.map(x=>x.kind),['GAP']));
 test(()=>assert.equal(archiveReport(v).issues[0].missingSlots,7));
 test(()=>assert.deepEqual(archiveReport(m).issues.map(x=>x.kind),['TELEMETRY_UNAVAILABLE']));
 test(()=>assert.match(archiveReport(p).signals.dtc,/неизвестно/));
 test(()=>assert.deepEqual(archiveReport(p).issues,[]));
 test(()=>{
  const log=parse(vm(A,[0,1,2,4,5,6,7]));
  for(const s of log.samples)s.vals.rpm=1200;
  const obs=archiveReport(log).issues.filter(x=>x.kind==='RPM_MISMATCH');
  assert.deepEqual(obs.map(x=>[x.firstSlot,x.lastSlot,x.maxRpmDelta,x.modelRpm,x.ramRpm]),[[0,2,400,1200,800],[4,7,400,1200,800]]);
 });
 test(()=>{
  const log=parse(vm(A,[0,1,3,4]));
  for(const s of log.samples)s.vals.rpm=1200;
  assert.deepEqual(archiveReport(log).issues.map(x=>x.kind),['GAP']); // sustained means adjacent
 });
 test(()=>{
  const log=parse(vm(A,[0,1,2]));
  log.samples.forEach(s=>{s.vals.RAM_CD_decimal=100;s.vals.rpm=4200;});
  assert.deepEqual(archiveReport(log).issues,[]); // 200 rpm but below 5%
 });
 test(()=>{
  const log=parse(vm(A,[0,1,2]));
  log.samples.forEach(s=>{s.vals.RAM_CD_decimal=17;s.vals.rpm=760;});
  assert.deepEqual(archiveReport(log).issues,[]); // exactly two CD codes
 });
 test(()=>{
  const x=pair();
  for(const i of [42,43])Object.assign(x.rows[i].trial,{count:0,word:null,ack:0,latch:0});
  const log=parse(JSON.stringify(x)),issues=archiveReport(log).issues;
  assert.deepEqual(issues.map(a=>[a.kind,a.side,a.firstSlot,a.lastSlot]),[['TELEMETRY_UNAVAILABLE','trial',42,43]]);
  assert.ok(archiveRead(log,42*.04,'trial')); // loss of a word does not erase a witnessed map read
 });
 console.log('PASS '+n+' offline logger assertions (synthetic fixtures)');
}
module.exports={vm,pair,runTests};if(require.main===module)runTests();
