const {test}=require('node:test'),assert=require('node:assert/strict')
const {parse,archiveReport,archiveRead,at,segments}=require('../tools/datalogger/logger.js')
const run='a'.repeat(32)
const sample=(sequence,timeMs,key,raw,value,unit)=>({source:'STOCK_KW71',provenance:'DME31.prg',quality:'DME31_PRG_DISPLAY_UNCALIBRATED',key,sequence,timeMs,raw,value,unit,payloadHex:raw.toString(16).padStart(2,'0')+'07'})
const doc=()=>({schema:'studio-stock-kw71/v1',source:'STOCK_KW71',run,clock:'host monotonic ms',hardware:'UNVERIFIED_ON_HARDWARE',samples:[sample(3,1000,'rpm',21,840,'1/min'),sample(5,1300,'loadMs',31,1.55,'ms')]})
test('STOCK_KW71 archive enters existing logger with sparse values and provenance',()=>{
 const a=parse(JSON.stringify(doc()));assert.equal(a.source,'STOCK_KW71');assert.equal(a.samples.length,2);assert.equal(at(a,0).vals.rpm,840);assert.equal(at(a,0).vals.coolant,undefined);assert.equal(archiveRead(a,0,'control'),null);assert.equal(at(a,.15),null);assert.equal(segments(a,'rpm').length,1)
 const report=archiveReport(a);assert.equal(report.issues.length,0);assert.match(report.signals.rpm,/DME31.prg/);assert.match(report.signals.dtc,/отсутствие DTC/)
})
for(const [label,mutate] of [
 ['wrong source',d=>d.source='VM'],['wrong provenance',d=>d.samples[0].provenance='GUESS'],['unknown channel',d=>d.samples[0].key='injector'],['duplicate sequence',d=>d.samples[1].sequence=3],['reverse clock',d=>d.samples[1].timeMs=500],['wrong raw payload',d=>d.samples[0].raw=255],['physical claim',d=>d.hardware='HARDWARE_VERIFIED'],['invented scaling',d=>d.samples[0].value=9000]])test('reject '+label,()=>{const d=doc();mutate(d);assert.throws(()=>parse(JSON.stringify(d)))})
