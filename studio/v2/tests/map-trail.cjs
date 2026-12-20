const assert=require('node:assert/strict')
const fs=require('node:fs'),path=require('node:path')
const ts=require(process.env.STUDIO_TYPESCRIPT||require.resolve('typescript',{paths:[path.resolve(__dirname,'../editor')]}))
const p=path.resolve(__dirname,'../editor/src/mapTrail.ts')
const compiled=ts.transpileModule(fs.readFileSync(p,'utf8'),{compilerOptions:{target:ts.ScriptTarget.ES2021,module:ts.ModuleKind.CommonJS}}).outputText
const api={}
new Function('exports',compiled)(api)
const {MAP_TRAIL_CELLS,advanceMapTrail:advance,trailForMap:trail}=api
const A='1'.repeat(32),B='2'.repeat(32)
const stock=new Uint8Array(32768)
const maps=[{dataAddr:0x6000,rows:3,cols:4},{dataAddr:0x6020,rows:1,cols:4}]
for(let i=0;i<12;i++)stock[0x6000+i]=i+10
stock[0x6021]=99
const t=8_100_000,cpu=0xe000
const sample=(a,i=0,n=3)=>[1,t+i,0x1234,cpu+a,stock[cpu-32768+a],n]
const hit=(a,i=0,row=Math.floor(a/4),col=a%4)=>[...sample(a,i).slice(0,5),row,col,22,66]
const view=(over={})=>({source:'B25_VM',run:A,done:false,frame:{slot:26,tick:8_640_012},hits:[],history:[],...over})
const run=(s,v)=>advance(s,view(v),maps,stock)
let s=run(null,{history:[sample(0),sample(1,100),sample(0,120,7)],hits:[hit(0,120)]})
assert.deepEqual(trail(s,1).map(x=>[x.address,x.tick,x.row,x.col,x.count]),[[cpu,t+120,0,0,7],[cpu+1,t+100,0,1,3]])
const duplicate=run(s,{history:[sample(0,120,7)]})
assert.deepEqual(trail(duplicate,1),trail(s,1))
const unknown=run(s,{hits:[hit(5,200)]})
assert.equal(trail(unknown,1)[0].count,null)
assert.equal(trail(run(unknown,{history:[sample(5,200,4)]}),1)[0].count,4)
const errors=[
 sample(12,999),sample(3,999,0),sample(4,999,360001),
 [2,t+999,0x1234,cpu+3,13,3],
 [1,8_640_012,0x1234,cpu+3,13,3],
 [1,t+999,0x1234,cpu+3,42,3],
 [1,t+999,65536,cpu+3,13,3],
 [1,t-200001,0x1234,cpu+3,13,3]
]
assert.deepEqual(trail(run(s,{history:errors,hits:[hit(4,999,0,0)]}),1),trail(s,1))
const many=run(s,{history:[
 ...Array.from({length:12},(_,i)=>sample(i,400+i)),
 [2,t+500,0x1234,0xe021,99,1]
]})
assert.equal(trail(many,1).length,MAP_TRAIL_CELLS)
assert.deepEqual(trail(many,1).map(x=>x.address),Array.from({length:8},(_,i)=>cpu+11-i))
assert.deepEqual(trail(many,2).map(x=>[x.address,x.row,x.col]),[[0xe021,0,1]])
assert.notDeepEqual(trail(s,1),trail(many,1))
const newer=run(many,{frame:{slot:30,tick:9_920_006},history:[sample(2,900000)]})
assert.strictEqual(run(newer,{frame:{slot:26,tick:8_640_012},history:[sample(3,999)]}),newer)
assert.strictEqual(run(newer,{frame:{slot:26,tick:8_641_000},history:[sample(3,999)]}),newer)
assert.strictEqual(run(newer,{frame:null,history:[sample(3,999)]}),newer)
const off=run(newer,{done:true,frame:null,history:[sample(3,999)],hits:[hit(3,999)]})
assert.strictEqual(off,newer)
const restart=run(off,{run:B,frame:null,history:[sample(3,999)]})
assert.equal(restart.run,B)
assert.deepEqual(trail(restart,1),[])
const fresh=run(restart,{run:B,history:[sample(4,805)]})
assert.deepEqual(trail(fresh,1).map(x=>x.address),[cpu+4])
for(const invalid of [{run:'fake'},{source:'M50_MODEL'},{run:null}]){
 assert.deepEqual(trail(run(fresh,{...invalid,history:[sample(3,999)]}),1),[])
}
assert.deepEqual(trail(null,1),[])
console.log('PASS map trail: bounded unique recency, duplicate/count join, 2D/1D cells, malformed/foreign/stale rejection, OFF history only and new-run isolation')
const {lineSegments,MAP_PATH_SAMPLES}=api
assert.deepEqual(lineSegments(s,1).map(e=>[e.a.address,e.b.address]),[[cpu,cpu+1],[cpu+1,cpu]])
assert.equal(lineSegments(duplicate,1).length,2)
const connected=run(null,{frame:{slot:32,tick:10_560_010},history:[sample(0,10),sample(1,320010),sample(2,960010),sample(3,1_280_010),sample(11,1_280_100)]})
assert.deepEqual(lineSegments(connected,1).map(e=>[e.a.address-cpu,e.b.address-cpu]),[[0,1],[2,3]])
assert.ok(lineSegments(connected,1).at(-1).opacity>lineSegments(connected,1)[0].opacity)
const over=run(null,{history:Array.from({length:30},(_,i)=>sample(i%2,1000+i))})
assert.equal(over.path.get(1).length,MAP_PATH_SAMPLES)
assert.equal(lineSegments(run(connected,{done:true,frame:null}),1).length,2)
assert.deepEqual(lineSegments(run(connected,{run:B,frame:null}),1),[])
console.log('PASS chronological path A→B→A, hard breaks on gaps and nonadjacent cells, fading, bounded history and run isolation')
