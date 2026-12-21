'use strict';
const assert=require('node:assert/strict');
const word=v=>Number.isSafeInteger(v)&&v>=0&&v<=65535;
const tick=v=>Number.isSafeInteger(v)&&v>=0;
function validatePair(report,forbiddenRun){
 const r=report;
 assert.equal(r.schema,'fuel-pair/v1');assert.equal(r.source,'VM_PAIR');
 assert.equal(r.profile,'B25_12MHZ_F0FC_PAIR');assert.equal(r.hz,12000000);
 assert.match(r.run,/^[a-f0-9]{32}$/);assert.notEqual(r.run,forbiddenRun);
 assert.equal(r.delta,8);assert.equal(r.complete,true);assert.equal(r.total,350);
 assert.equal(r.slots,350);assert.equal(r.rows.length,350);
 const counts={baseline:0,effect:0,return:0,exactRestoredAddresses:0};
 const changed=new Set(),restored=new Set();
 r.rows.forEach((p,i)=>{
  assert.equal(p.slot,i);
  const a=p.control,b=p.trial;
  assert.ok(a&&b,'missing pair members');
  for(const [role,w] of [['control',a],['trial',b]]){
   const start=i?r.rows[i-1][role].end:0;
   assert.ok(tick(w.end)&&w.end>=480000*(i+1)&&w.end<480000*(i+1)+200,'bad window chronology');
   if(w.address===-1){assert.equal(w.raw,-1);continue;}
   assert.ok(Number.isInteger(w.address)&&w.address>=0xf11c&&w.address<=0xf1db);
   assert.ok(Number.isInteger(w.raw)&&w.raw>=0&&w.raw<=255);
   assert.ok(tick(w.first)&&tick(w.last)&&w.first>=start&&w.first<=w.last&&w.last<w.end);
  }
  if(p.next==null||p.cut)return;
  assert.ok(Number.isFinite(p.next)&&p.next>=.8&&p.next<=1.2);
  assert.ok(a.address>=0&&a.address===b.address&&a.pc===b.pc,'mixed map cell or PC');
  for(const w of [a,b])assert.ok(word(w.word)&&w.word>0&&tick(w.latch)&&tick(w.ack)&&w.latch>w.last&&w.ack>=w.latch+32&&w.ack<=w.end,'no paired post-read native latch');
  assert.ok(Math.abs(p.next-b.word/a.word)<1e-10);
  if(i>=100&&i<150){assert.equal(a.raw,b.raw);assert.equal(a.word,b.word);counts.baseline++;}
  if(i>=150&&i<250){
   assert.equal(b.raw,Math.min(255,a.raw+8));
   if(a.word!==b.word){changed.add(a.address);counts.effect++;}
  }
  if(i>=300){
   assert.equal(a.raw,b.raw);assert.equal(a.word,b.word);
   restored.add(a.address);counts.return++;
  }
 });
 counts.exactRestoredAddresses=[...changed].filter(x=>restored.has(x)).length;
 assert.ok(counts.baseline>=5&&counts.effect>=3&&counts.return>=5&&counts.exactRestoredAddresses>0,
   'A/B/A effect or same-address rollback not established');
 return {...counts,run:r.run};
}
function mapCsv(csv,run){
 const [header,...rows]=csv.trim().split(/\r?\n/);
 assert.match(header,/^run_id,slot,tick,model_rpm,pedal_pct,manual_load_pct,air_C,model_ect_C,RAM_CD_decimal,/);
 assert.ok(rows.length>=100&&rows.length<=12000);
 let last=-1;
 for(const row of rows){
  const [id,slot,tick]=row.split(',');assert.equal(id,run);
  const n=Number(slot),t=Number(tick);assert.ok(Number.isSafeInteger(n)&&n>last);
  assert.ok(Number.isSafeInteger(t)&&t>=(n+1)*320000&&t<(n+1)*320000+200);last=n;
 }
 return {rows:rows.length,lastSlot:last};
}
module.exports={validatePair,mapCsv};
