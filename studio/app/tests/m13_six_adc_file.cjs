// Headless application file-open smoke. A successful isolated ADC component test is not an engine/diagnostic capability.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto')
const archive=path.resolve(process.argv[2]||'.')
const digest=d=>crypto.createHash('sha256').update(d).digest('hex')
;(async()=>{
 const srv=require('./server.cjs')()
 try{
  const url=await new Promise((ok,no)=>{srv.stdout.once('data',d=>ok(String(d).trim()));srv.once('exit',n=>no(Error('Exit '+n)))})
  const key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1],headers={'X-Key':key}
  const get=async route=>{const r=await fetch(url+'/api/'+route,{headers});if(!r.ok)throw Error(await r.text());return r.json()}
  let n=0
  for(const kind of ['m13_6c','m11_6c']){
   const records=JSON.parse(fs.readFileSync(path.join(__dirname,'../data',kind+'_manifest.json')))
   for(const r of records){
    const name=path.join(archive,r.path),bin=fs.readFileSync(name),id=kind+'_'+r.hw.slice(-3)+'_'+r.sw.slice(-4)
    assert.equal(digest(bin),r.sha)
    const open=await fetch(url+'/api/open?name='+encodeURIComponent(path.basename(name)),{method:'POST',headers:{...headers,'Content-Type':'application/octet-stream'},body:bin})
    assert(open.ok,await open.text())
    const s=await get('state'),p=await get('passport')
    assert.equal(s.file.block.id,id)
    assert.equal(s.source,'none');assert.equal(s.frame,null)
    assert(!s.file.block.bench&&!s.file.block.diag&&!s.file.block.full&&!s.file.block.carBauds.length&&!s.file.block.benchBauds.length)
    assert.deepEqual([p.hw,p.sw,p.bmw],[r.hw,r.sw,r.bmw])
    assert(p.file)
    assert.equal(p.sums,kind==='m13_6c'?1:0)
    const out=await fetch(url+'/api/save',{headers});assert(out.ok)
    assert(Buffer.from(await out.arrayBuffer()).equals(bin),'archive export changed')
    assert.equal(digest(fs.readFileSync(name)),r.sha)
    n++
   }
  }
  assert.equal(n,19)
  console.log('PASS 19 exact archives loaded by normal /api/open, passports and byte-identical exports, engine/diagnostic/transport capabilities stay unavailable')
 }finally{srv.kill()}
})().catch(e=>{console.error('FAIL',e);process.exitCode=1})

