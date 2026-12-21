'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),{inspectCsv}=require('./alpha6_native_cold_load.cjs')
const run='1'.repeat(32),head='run_id,slot,tick,model_rpm,pedal_pct,manual_load_pct,air_C,model_ect_C,RAM_CD_decimal,model_starter,model_holdRpm'
const sample=[head,run+',1,640000,0,0,11,-20,-20,0,0,0',run+',2,960000,312,0,11,-20,-20,7,1,0'].join('\n')
test('same-run export receipt keeps CD separate from model and rejects missing/foreign/old data',()=>{
 const cold=r=>+r.air_C===-20&&+r.RAM_CD_decimal===7&&+r.model_rpm===312&&+r.model_starter===1&&+r.model_holdRpm===0
 assert.deepEqual(inspectCsv(sample,run,cold),{rows:2,firstSlot:1,lastSlot:2})
 assert.throws(()=>inspectCsv(sample,'2'.repeat(32),cold),/foreign/)
 assert.throws(()=>inspectCsv(sample.replace(',2,',',1,'),run,cold),/unordered/)
 assert.throws(()=>inspectCsv(sample.replace('RAM_CD_decimal','unknown'),run,cold),/incomplete/)
 assert.throws(()=>inspectCsv(sample.replace(',7,1,0',',,1,0'),run,cold),/missing/)
 assert.throws(()=>inspectCsv(sample.replace(',7,1,0',',0,1,0'),run,cold),/does not show/)
})
