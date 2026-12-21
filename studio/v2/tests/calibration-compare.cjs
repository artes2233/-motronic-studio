const assert=require('node:assert/strict')
const test=require('node:test')
const fs=require('node:fs')
const path=require('node:path')
const editor=path.join(__dirname,'../editor')
const ts=require(path.join(editor,'node_modules/typescript'))
const source=fs.readFileSync(path.join(editor,'src/calibrationCompare.ts'),'utf8')
const js=ts.transpileModule(source,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS}}).outputText
const c={}
new Function('exports',js)(c)
const axis={varId:null,raw:[]}
const reference=Uint8Array.from({length:0x8000},(_,i)=>i&0xff)
const scope=c.calibrationCatalog([
 {index:87,title:'Demo',tag:'F7FC',dataAddr:0x7802,rows:4,cols:1,bits:8,lsbFirst:false,signed:false,legacy:true,xAxis:axis,yAxis:axis},
 {index:3,title:'Demo',tag:'EF24',dataAddr:0x6f2a,rows:4,cols:1,bits:8,lsbFirst:false,signed:false,legacy:true,xAxis:axis,yAxis:axis}
],[['EA16','Слово',2,42]])
const get=id=>scope.find(e=>e.id===id)
const idle=get('map:F7FC'),maf=get('maf:EBFC'),a=c.classifyImage(reference,reference,scope)
function mutate(offset,value){const bytes=reference.slice();bytes[offset]=value;return bytes}
function mirrored(bytes){const both=new Uint8Array(0x10000);both.set(bytes);both.set(bytes,0x8000);return both}
test('exact profile, data-only clone and independent source bytes',()=>{
 assert.equal(a.kind,'STOCK_B25')
 const bytes=mutate(0x7805,70),b=c.classifyImage(bytes,reference,scope)
 assert.equal(b.kind,'CAL_B25')
 bytes[0]=99
 assert.equal(b.original[0],0)
 assert.equal(c.rawValue(b.bytes,idle,3),70)
 assert.equal(c.rawValue(a.bytes,idle,3),5)
})
test('different code/axis, unknown size, and scalar change never admit B25',()=>{
 for(const offset of [0,0x77ff,0x7801,0x7806,0x7a00,0x6a16])
  assert.equal(c.classifyImage(mutate(offset,0x91),reference,scope).kind,'UNKNOWN')
 assert.equal(c.classifyImage(Uint8Array.of(1,2,3),reference,scope).kind,'UNKNOWN')
})
test('normalize only a truly mirrored 64K pair; preserve physical bytes',()=>{
 const x=c.classifyImage(mirrored(reference),reference,scope)
 assert.equal(x.kind,'STOCK_B25');assert.equal(x.bytes.length,0x8000);assert.equal(x.original.length,0x10000)
 const bad=mirrored(reference);bad[0xfff0]^=1
 const y=c.classifyImage(bad,reference,scope)
 assert.equal(y.kind,'UNKNOWN');assert.equal(y.bytes.length,0x10000)
})
test('merge adjacent deltas with exclusive end; report missing bytes, not zero',()=>{
 const {changed,ranges}=c.compareBuffers(Uint8Array.of(0,1,2,3,4),Uint8Array.of(1,5,2,6))
 assert.deepEqual(changed,[0,1,3,4]);assert.deepEqual(ranges,[{start:0,end:2},{start:3,end:5}])
})
test('LE16 MAF reads both bytes and spans exactly 512 bytes',()=>{
 assert.deepEqual(c.span(maf),{start:0x6bfc,end:0x6dfc})
 assert.equal(c.rawValue(reference,maf,0),0xfdfc)
 assert.equal(c.rawValue(reference,maf,255),0xfbfa)
 assert.equal(c.rawValue(reference,maf,256),null)
})
test('draft is separate, respects unsigned bounds and blocks unknown profile or conflicts',()=>{
 const b=c.classifyImage(mutate(0x7805,70),reference,scope),nil=new Map()
 const next=c.addDraft(nil,b,a,scope,idle.id,3,73)
 assert.equal(nil.size,0);assert.equal(b.bytes[0x7805],70);assert.equal(c.cellBytes(b.bytes,idle,3,next),73)
 assert.equal(c.addDraft(next,b,a,scope,idle.id,3,70).size,0)
 assert.throws(()=>c.addDraft(next,b,a,scope,idle.id,3,256),/диапазона/)
 assert.throws(()=>c.addDraft(next,b,a,scope,idle.id,4,5),/диапазона/)
 const conflict={...idle,id:'field:overlap',kind:'field',start:idle.start+1}
 assert.equal(c.catalogConflict(idle,[...scope,conflict]),true)
 assert.throws(()=>c.addDraft(next,b,a,[...scope,conflict],idle.id,3,73),/недвиж|только/)
 const unknown=c.classifyImage(mutate(0,88),reference,scope)
 assert.throws(()=>c.addDraft(next,b,unknown,scope,idle.id,3,73),/только/)
 assert.throws(()=>c.addDraft(next,b,a,scope,scope.find(e=>e.kind==='field').id,0,42),/только/)
})
