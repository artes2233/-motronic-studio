const assert=require('node:assert/strict');
const {stripTypeScriptTypes}=require('node:module');
(async()=>{
const {currentMapReads:r}=await import('data:text/javascript;base64,'+Buffer.from(stripTypeScriptTypes(require('node:fs').readFileSync(require('node:path').resolve(__dirname,'../editor/src/currentMapEvidence.ts'),'utf8'))).toString('base64'));
const maps=[{dataAddr:0,rows:1,cols:1},{dataAddr:1,rows:1,cols:1}], stock=[1,2], run='a'.repeat(32),
slot=25, nativeStart=12000042,nativeEnd=12480026,nativeTick=12480000;
const hit={map:1,count:2,nativeTick,pc:10,address:32768,raw:1}, hit2={...hit,map:2,address:32769,raw:2};
const evidence={schema:'studio-v2-map-evidence/v1',nativeHz:12000000,run,epoch:1,kind:'window',semantics:'last-read-per-map-per-slot',slot,nativeStart,nativeEnd,hits:[hit,hit2]};
const view={source:'B25_VM',run,done:false,frame:{slot,nativeTick:nativeEnd},mapEvidence:evidence,hits:[[1,999,0,32768,1]]};
const call=(v)=>r(v,maps,stock); assert.deepEqual(call(view),[hit,hit2]);
for(const mapEvidence of [{...evidence,hits:[]}, {...evidence,hits:[hit,hit]}, {...evidence,hits:[{...hit,nativeTick:nativeStart-1}]},
{...evidence,hits:[{...hit,nativeTick:nativeEnd}]},{...evidence,hits:[{...hit,address:32769}]},{...evidence,hits:[{...hit,raw:2}]},
{...evidence,slot:24},{...evidence,nativeEnd:nativeEnd-1},{...evidence,nativeStart:nativeStart-250},{...evidence,run:'b'.repeat(32)},
{...evidence,epoch:2},{...evidence,nativeHz:8000000},{...evidence,kind:'off'},undefined]){
assert.deepEqual(call({...view,mapEvidence}),[]);
}
assert.deepEqual(call({...view,done:true}),[]);assert.deepEqual(call({...view,frame:null}),[]);
console.log('PASS currentMapEvidence: 1 positive (two maps sharing native tick), 16 negative/empty cases');
})().catch(e=>{console.error(e);process.exitCode=1;});
