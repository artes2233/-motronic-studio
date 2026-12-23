'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const {validatePair,mapCsv}=require('./alpha6_acceptance_receipt.cjs');
const forbidden='f'.repeat(32);
function fixture(){
 const rows=Array.from({length:350},(_,slot)=>{
  const end=(slot+1)*480000,start=end-480000,read=slot>=100,changed=slot>=150&&slot<250;
  const mk=trial=>({end,address:read?0xf11c:-1,pc:0x9999,raw:read?(changed&&trial?136:128):-1,
   first:start+1,last:start+2,word:changed&&trial?1060:1000,latch:start+50,ack:start+100});
  return {slot,cut:false,next:read?(changed?1.06:1):null,control:mk(false),trial:mk(true)};
 });
 return {schema:'fuel-pair/v1',source:'VM_PAIR',profile:'B25_12MHZ_F0FC_PAIR',
   hz:12000000,run:'a'.repeat(32),delta:8,complete:true,total:350,slots:350,rows};
}
test('accept native report shape and exact rollback in synthetic qualification',()=>{
 assert.deepEqual(validatePair(fixture(),forbidden),{run:'a'.repeat(32),baseline:50,effect:100,return:50,exactRestoredAddresses:1});
});
for(const [label,mut] of [
 ['model substituted',r=>r.source='MODEL'],
 ['same session reused',r=>r.run=forbidden],
 ['missing window',r=>r.rows.splice(149,1)],
 ['unpaired address',r=>r.rows[170].trial.address++],
 ['old latch',r=>r.rows[170].trial.latch=r.rows[170].trial.last],
 ['nonpositive acknowledgement interval',r=>r.rows[170].trial.ack=r.rows[170].trial.latch+10],
 ['no meaningful effect',r=>{for(const p of r.rows.slice(150,250)){p.trial.word=p.control.word;p.next=1;}}],
 ['rollback shape but different word',r=>{r.rows[302].trial.word=1060;r.rows[302].next=1.06;}],
 ['rollback other cell',r=>{for(const p of r.rows.slice(300)){p.trial.address++;p.control.address++;}}],
 ['forged ratio',r=>r.rows[180].next=1.1],
])test('reject '+label,()=>{const r=fixture();mut(r);assert.throws(()=>validatePair(r,forbidden));});
const run='a'.repeat(32),head='run_id,slot,tick,model_rpm,pedal_pct,manual_load_pct,air_C,model_ect_C,RAM_CD_decimal,rest';
function csv(mut){
 const rows=Array.from({length:101},(_,i)=>[run,i,(i+1)*320000,800,0,0,20,82,20,1]);
 if(mut)mut(rows);
 return [head,...rows.map(r=>r.join(','))].join('\r\n');
}
test('accept monotonic same-run UI CSV',()=>assert.deepEqual(mapCsv(csv(),run),{rows:101,lastSlot:100}));
test('reject foreign run CSV',()=>assert.throws(()=>mapCsv(csv(rows=>rows[22][0]=forbidden),run)));
test('reject replay or duplicate slot in CSV',()=>assert.throws(()=>mapCsv(csv(rows=>rows[21]=rows[20]),run)));
test('reject wrong-rate tick in CSV',()=>assert.throws(()=>mapCsv(csv(rows=>rows[22][2]=(22+1)*480000),run)));
