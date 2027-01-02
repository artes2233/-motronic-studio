// File-only acceptance, pinned source inputs. No runtime, worker or diagnostic connection.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto')
const records=require('../data/m13_6c_manifest.json'),profiles=require('../data/m13_6c_profiles.json')
const archive=path.resolve(process.argv[2]||'.')
const sha=d=>crypto.createHash('sha256').update(d).digest('hex')
;(async()=>{
 const srv=require('./server.cjs')()
 try{
  const url=await new Promise((ok,no)=>{srv.stdout.once('data',d=>ok(String(d).trim()));srv.once('exit',n=>no(Error('Exit '+n)))})
  const key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1],headers={'X-Key':key}
  const get=async route=>{const r=await fetch(url+'/api/'+route,{headers});if(!r.ok)throw Error(await r.text());return r.json()}
  let n=0
  for(const r of records){
   const name=path.join(archive,r.path),bin=fs.readFileSync(name),id='m13_6c_'+r.hw.slice(-3)+'_'+r.sw.slice(-4),p=profiles.find(x=>x.id===id)
   assert.equal(sha(bin),r.sha);assert(p.referenceOnly)
   const open=await fetch(url+'/api/open?name='+encodeURIComponent(path.basename(name)),{method:'POST',headers:{...headers,'Content-Type':'application/octet-stream'},body:bin})
   assert(open.ok,await open.text())
   const s=await get('state'),passport=await get('passport'),cat=await get('catalog')
   assert.equal(s.file.block.id,id);assert.equal(s.source,'none');assert.equal(s.frame,null)
   assert(!s.file.block.bench&&!s.file.block.diag&&!s.file.block.full&&!s.file.block.carBauds.length&&!s.file.block.benchBauds.length)
   assert.deepEqual([passport.hw,passport.sw,passport.bmw],[r.hw,r.sw,r.bmw]);assert.equal(passport.sums,1)
   assert.equal(cat.id,id);assert.equal(cat.maps.length,p.maps.length)
   let hints=0
   for(const m of p.maps){
    const actual=cat.maps.find(x=>x.id===m.id);assert(actual)
    assert.deepEqual([actual.title,actual.note,actual.addr,actual.rows,actual.cols],[m.title,m.note,m.addr,m.rows,m.cols])
    if(m.title.startsWith('Предп. ')){hints++;assert(actual.note.startsWith('Гипотеза'));assert.equal(actual.proof,'none');assert(!actual.scale)}
   }
   assert.equal(hints,r.sw==='1267356203'?23:1)
   const out=await fetch(url+'/api/save',{headers});assert(out.ok);assert(Buffer.from(await out.arrayBuffer()).equals(bin))
   assert.equal(sha(fs.readFileSync(name)),r.sha);n++
   console.log('PASS',id,hints+' evidence-labelled hints',p.maps.length+' tables','byte-identical export')
  }
  assert.equal(n,9)
 }finally{srv.kill()}
})().catch(e=>{console.error('FAIL',e);process.exitCode=1})
