'use strict';
const assert=require('assert').strict,fs=require('fs'),crypto=require('crypto');
const M=require('./map_panel'), data=M.validate(JSON.parse(fs.readFileSync('map_preview.json')));
let maps=0,cells=0;
for(const v of Object.values(data.variants))for(const m of v.map_previews){
 const two=m.axes.length===2,nrows=two?m.axis_counts[0]:1,ncols=m.axis_counts[two?1:0];
 const bytes=[];
 for(let r=0;r<nrows;r++)for(let c=0;c<ncols;c++){
   const d=M.cell(m,r,c);
   assert.equal(d.offset,bytes.length);
   assert.equal(d.cpu,m.body_cpu+bytes.length);
   assert.equal(d.file,m.body_file+bytes.length);
   bytes.push(d.value);
 }
 assert.equal(crypto.createHash('sha256').update(Buffer.from(bytes)).digest('hex'),m.body_sha256);
 maps++;cells+=bytes.length;
}
assert.equal(maps,42);
const b=data.variants.b25.map_previews.find(x=>x.id===25);
assert.deepEqual(b.axis_counts,[6,3]);
assert.deepEqual(M.cell(b,5,2),{value:116,offset:17,cpu:0xf0d9,file:0x70d9});
assert.throws(()=>M.cell(b,2,5),/ориентации/);
const m=data.variants.b25.map_previews.find(x=>x.id===26);
assert.deepEqual(m.axis_counts,[16]);assert.equal(M.cell(m,0,15).value,140);
assert.throws(()=>M.cell(m,1,0),/ориентации/);
assert.equal(data.variants.b25.rom_sha256,M.sha.b25);
assert.notEqual(data.variants.cfaf.rom_sha256,M.sha.b25);
const tamper=structuredClone(data);tamper.variants.b25.map_previews[0].axis_counts.reverse();
assert.throws(()=>M.validate(tamper),/ось/);
console.log(maps,'tables',cells,'oriented/displayed cells, all body SHA verified');
