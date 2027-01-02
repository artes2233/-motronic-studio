// Verify the complete compiled profile registry through the read-only RAW API.
// Blank inputs must never be identified, execute anything, or replace the selected project.
const fs=require('fs'),path=require('path'),assert=require('assert/strict')
;(async()=>{
  const data=path.join(__dirname,'../data'),read=n=>JSON.parse(fs.readFileSync(path.join(data,n),'utf-8'))
  const rows=['blocks.json','m17_277b_block.json','m31_402_blocks.json','m13_6c_profiles.json','m1x_archive_profiles.json','m11_6c_profiles.json','ms41_0659_reference.json','ms45_lg23_reference.json'].flatMap(read)
  const source=read('catalog_union_ids.json')
  const expected=new Set(source),sizes=new Set(rows.map(r=>r.size));sizes.add(16384)
  for(const row of rows)for(const [offset,size] of row.windows??[]){
    expected.add(row.id+'_'+offset.toString(16).toUpperCase().padStart(4,'0'));sizes.add(size)
  }
  const srv=require('./server.cjs')(),url=await new Promise((resolve,reject)=>{srv.stdout.once('data',d=>resolve(String(d).trim()));srv.once('exit',n=>reject(Error('Headless exited '+n)))})
  try {
    const key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1]
    const headers={'X-Key':key},ids=[]
    const before=(await(await fetch(url+'/api/state',{headers})).json())
    for(const size of sizes){
      const r=await fetch(url+'/api/raw/inspect',{method:'POST',headers:{...headers,'Content-Type':'application/octet-stream'},body:Buffer.alloc(size)})
      const x=await r.json();assert(r.ok,x.error);assert.equal(x.recognition,'UNKNOWN');assert.equal(x.readOnly,true)
      assert(!x.canExecute&&!x.canTransport&&!x.canWrite);assert(x.candidates.every(c=>c.size===size))
      ids.push(...x.candidates.map(c=>c.id))
    }
    assert.equal(new Set(ids).size,ids.length);assert.deepEqual([...ids].sort(),[...expected].sort())
    const after=await(await fetch(url+'/api/state',{headers})).json()
    assert.equal(after.source,'none');assert.equal(after.frame,null);assert.deepEqual(after.file,before.file)
    console.log('PASS: '+source.length+' source profiles, '+ids.length+' runtime IDs; RAW inspection preserves active project and cannot execute or write')
  }finally{srv.kill()}
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
