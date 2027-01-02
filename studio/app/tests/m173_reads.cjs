'use strict'
const fs=require('node:fs'),assert=require('node:assert/strict'),cp=require('node:child_process')
const {decode,addr}=require('../ui/m173.js')
const layout=require('../../../docs/blocks/maps_m17.json').layouts.find(x=>x.id==='m17_660')
const maps=layout.items.map(x=>({...x,addr:x.at,bits:8,id:100000+x.at}))
assert.equal(maps.length,218)
const header=n=>'MOVC1 2000000 '+n+'\n'
const fake=header(2)+'5 500 18976\n40000 600 18977\n'
const [m,read]=[...decode(fake,maps).used][0]
assert.deepEqual(read.map(e=>e.slot),[0,1])
assert.equal(m.t,'Temperature Sensor Curve - Coolant')
assert.equal(addr(m,{idx:(r,c)=>c},0,1),18977)
assert.equal(addr(m,{idx:(r,c)=>r},1,0),18977)
assert.equal(decode(header(0),maps).used.size,0)
assert.equal(decode(header(1)+'50 2 18975',maps).used.size,0)
assert.equal(decode(header(32)+Array.from({length:32},(_,i)=>[100*i,100,18976+i].join(' ')).join('\n'),maps).used.size,0)
for(const bad of [fake.slice(0,18),fake.replace('40000','4'),fake.replace('18976','0'),fake.replace('2000000','1')])
  assert.throws(()=>decode(bad,maps))
console.log('PASS 218 table catalog, cell orientation, windows, axes, scans, empty and malformed traces')
const [worker,...files]=process.argv.slice(2)
function run(image,a,b){
  const r=cp.spawnSync(worker,['--m173-reads'],{input:image.toString('hex')+' 0 0 '+a+' '+b+' 0 0\n',encoding:'utf8',maxBuffer:5000000})
  assert.equal(r.status,0,r.stderr)
  return decode(r.stdout,maps)
}
if(worker){
  const image=Buffer.alloc(65536)
  // One MOVC via DPTR and one via PC, then a jump to self. No firmware needed.
  image.set([0x90,0x4a,0x20,0xe4,0x93,0x02,0x49,0xfe])
  image.set([0x74,0x20,0x83,0x80,0xfe],0x49fe)
  assert.deepEqual(run(image,0,0).rows.map(e=>e.addr),[0x4a20,0x4a21])
  console.log('PASS worker MOVC DPTR and PC')
}
for(const file of files){
  const d=fs.readFileSync(file),hw=Buffer.from(d.subarray(0xff02,0xff0c)).reverse().toString()
  assert.equal(d.length,65536)
  assert.equal(d.readUInt16BE(0xff00),d.subarray(0,0xff00).reduce((a,b)=>(a+b)&65535,0))
  for(const [a,b] of [[0,0],[80,80],[180,80],[80,180],[180,180]]){
    const trace=run(d,a,b),reads=t=>[...trace.used].find(([m])=>m.t==='Temperature Sensor Curve - '+t)[1].map(e=>e.addr).sort()
    const air=reads('Intake Air'),water=reads('Coolant')
    assert.deepEqual(air,a===0?[0x4a4b]:a===80?[0x4a46,0x4a47]:[0x4a44,0x4a45])
    assert.deepEqual(water,b===0?[0x4a31]:b===80?[0x4a29,0x4a2a]:[0x4a27,0x4a28])
    console.log('PASS',hw,'ADC2/3',a,b,'MOVC',trace.rows.length,'maps',trace.used.size,'air',air.map(n=>n.toString(16)),'coolant',water.map(n=>n.toString(16)))
  }
}
