'use strict';
const assert=require('node:assert/strict');
const {parse,at,segments,VM_FULL,FUEL_HEAD}=require('./logger.js');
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
 console.log('PASS '+n+' offline logger assertions (synthetic fixtures)'); 
}
module.exports={vm,pair,runTests};if(require.main===module)runTests();

