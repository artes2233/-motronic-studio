const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs')
const html=fs.readFileSync('Studio.html','utf8')
const script=html.slice(html.indexOf('<script>')+8,html.lastIndexOf('</script>'))
const box={window:{},crypto:require('node:crypto').webcrypto}
vm.runInNewContext(script.replace("load('src/App')})();","window.test=load})();"),box)
const {demo,validateReport,verdict}=box.window.test('src/fuelStudy')
const stock=Buffer.from(box.window.MO.bin,'base64')
const sham=demo(stock[0x711c],0),trial=demo(stock[0x711c],8)
assert.ok(sham.rows.every(r=>r.deltaAfr===0&&r.deltaTorque===0))
assert.equal(trial.rows.length,350)
assert.equal(trial.rows[150].deltaAfr,0)
assert.ok(trial.rows[151].deltaAfr<0)
assert.equal(trial.rows[250].scale,1.0625)
assert.equal(trial.rows[251].scale,1)
assert.ok(trial.rows.every(r=>!r.control&&!r.trial&&r.rpm<=3000.001))
assert.throws(()=>validateReport(trial,trial.run,stock))
for(const i of [100,200,300]){
 const rows=trial.rows.slice(i,i+50)
 const mean=k=>rows.reduce((a,b)=>a+b[k],0)/rows.length
 console.log('MODEL',i,'AFR',mean('afr'),'brake',mean('brake'),'rpm',mean('rpm'),'injector',mean('injector'))
}
console.log('PASS offline 350 slots, 0 and +8 RAW, delayed feedback, reset and model label')
if(process.argv[2]){
 const r=JSON.parse(fs.readFileSync(process.argv[2],'utf8'))
 assert.equal(verdict(validateReport(r,r.run,stock)),'Выход изменился и вернулся')
 for(const mutate of [q=>q.run='0'.repeat(32),q=>q.rows[151].scale=1,q=>q.rows[150].trial.last=q.rows[150].trial.latch,
  q=>q.rows[150].trial.raw++,q=>q.rows[151].slot--,q=>q.source='MODEL',q=>q.rows.pop(),q=>q.complete=false,
  q=>q.rows[150].trial.word=0,q=>q.rows[150].trial.address++,q=>q.rows[149].trial.ack=1]){
   let bad=structuredClone(r);mutate(bad);assert.throws(()=>validateReport(bad,r.run,stock))
 }
 console.log('PASS C# synthetic pair to compiled TypeScript, 11 negative reports')
}
