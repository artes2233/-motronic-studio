const assert=require('node:assert/strict')
const {decode,hits,csv,address}=require('../ui/m173_archive.js')
const maps=require('../data/blocks.json').find(x=>x.id==='m17_660').maps
const extra={id:'extra-5324',addr:0x5324,rows:1,cols:5,bits:8}
const catalog=[...maps,extra],sha='a'.repeat(64),run='b'.repeat(32)
const m=maps.find(m=>m.rows>3&&m.cols>3),a=m.addr+m.cols+2
const mk=(rows,over={})=>JSON.stringify({format:'motronic-movc-archive-v1',source:'CPU_MOVC_ARCHIVE',block:'m17_660',tickUnit:'cpu-cycle-index',sha256:sha,run,trace:'MOVC1 2000001 '+rows.length+'\n'+rows.join('\n'),...over})
const rows=['0 10 '+a,'39999 10 '+a,'40000 11 '+(a+1),'1999999 12 21284']
const result=decode(mk(rows),catalog,sha)
assert.equal(catalog.length,219);assert.deepEqual([...hits(result,m.id,0)],[[a,2]]);assert.deepEqual([...hits(result,m.id,1)],[[a+1,1]])
assert.deepEqual([...hits(result,extra.id,49)],[[0x5324,1]])
assert.equal(address(m,{idx:(r,c)=>r*m.cols+c},1,2),a)
assert.equal(address(m,{idx:(r,c)=>c*m.cols+r},2,1),a)
const sweep=decode(mk(Array.from({length:32},(_,i)=>(39985+i)+' 333 '+(0x4a10+i))),catalog,sha)
assert.equal(sweep.used.size,0);assert(sweep.rows.every(e=>e.scan));assert.match(csv(sweep),/CPU_MOVC_ARCHIVE,USER_IMPORTED_UNVERIFIED/)
assert.equal(decode(mk([]),catalog,sha).rows.length,0)
for(const x of [{source:'LIVE'},{block:'m17_277'},{sha256:'c'.repeat(64)},{tickUnit:'ms'},{run:'=1'},{trace:'MOVC1 2000001 1\n0 10 17062\n0 10 17062'},{trace:'MOVC1 2000001 2\n1 10 17062\n0 10 17062'},{trace:'MOVC1 2000001 1\n2000000 10 17062'},{trace:'MOVC1 2000001 1\n0 65536 17062'},{trace:'MOVC1 2000001 1\n0 10 65536'}])assert.throws(()=>decode(mk(rows,x),catalog,sha))
assert.throws(()=>decode(mk(rows),catalog,'f'.repeat(64)));assert.throws(()=>decode(mk(rows),[...catalog,extra],sha));assert.throws(()=>decode('not-json',catalog,sha))
console.log('PASS offline MOVC archive: 219 maps, exact image and source/units guards, windows, orientation, extra body, scan suppression, CSV and malformed/foreign rejection')
