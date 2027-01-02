// Actual original-archive inputs, not synthetic ROMs. Browser + normal HTTP file path.
// The inputs are fetched separately from the pinned public sources; no binary is committed.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto')
const cases=[
 ['m52_23.bin','20698906f7e56833e95459c43a99c2f9c6e92f61335a099b19549ece74fcc672','m52_23',203,'011186002300814D','0261203667','1037357037','1430105',2],
 ['m52_34.bin','7548921b1a714ce4eacc2c290f49807a07504daa3590755fd972d66fce3dfb1f','m52_34',232,'0111660034008134','0261203667','1267356972','1429924',2],
 ['m52_40.bin','19b41b242d06b37c02afe789bd33407da08c86150bceac993c3e254ffdcbad69','m52_40',232,'0111660040008106','0261203667','1037356261','1438877',2],
 ['bms46_f000.bin','d3c3abb5236240906a9d8851b31802e0751c233ebe0bba58d2c51f66e137679d','bms46_f000',247,'01119700F000Q28G','','','',2],
 ['bms46_d100_8000.bin','59dcde4f32786248d86b4765657c46d234fd6ae93a6f436ffad8edfe7fc0aaa0','bms46_d100_8000',209,'01119700D100Q21F','','','',1]
]
const sha=d=>crypto.createHash('sha256').update(d).digest('hex')
;(async()=>{
 const root=process.argv[2];assert(root,'usage: node files_m52_bms_identity.cjs <input_directory>')
 const inputs=cases.map(c=>{const f=path.join(root,c[0]),d=fs.readFileSync(f);assert.equal(sha(d),c[1],c[0]+' SHA');return{c,f,d}})
 const srv=require('./server.cjs')(),url=await new Promise((ok,no)=>{srv.stdout.once('data',d=>ok(String(d).trim()));srv.once('exit',n=>no(Error('Headless exit '+n)))})
 try {
  const key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1],h={'X-Key':key}
  const api=async(s,b,bin=false)=>{const r=await fetch(url+'/api/'+s,{method:b===undefined?'GET':'POST',headers:{...h,'Content-Type':bin?'application/octet-stream':'application/json'},body:b===undefined?undefined:bin?b:JSON.stringify(b)});const j=await r.json();assert(r.ok,JSON.stringify(j));return j}
  const open=(f,d)=>api('open?name='+encodeURIComponent(f),d,true)
  const passport=()=>api('passport')
  const save=async()=>{const r=await fetch(url+'/api/save',{headers:h});assert(r.ok);return Buffer.from(await r.arrayBuffer())}
  const stockGuard=async()=>{const s=await api('state');assert.equal(s.file.codeIsStock,false);assert.equal(s.source,'none');assert(!s.file.block.bench&&!s.file.block.diag);assert.deepEqual(s.file.block.carBauds,[]);assert.deepEqual(s.file.block.benchBauds,[]);return s}
  // Deliberately untrusted filename: identification must come from the content.
  for(const{c,d}of inputs){
   const [name,hash,id,count,program,hw,sw,bmw,sums]=c
   await open('renamed-'+name,d)
   const p=await passport(),s=await stockGuard(),cat=await api('catalog'),cal=await api('cal')
   assert.equal(s.file.block.id,id);assert.equal(cat.id,id);assert.equal(cat.maps.length,count)
   assert.deepEqual([p.program,p.hw,p.sw,p.bmw,p.sums,p.sumsBad,p.codeKnown,p.code],[program,hw,sw,bmw,sums,0,false,null])
   assert(p.file&&!p.full&&!p.zcBauds.length)
   assert.equal(cal.name,'renamed-'+name);assert.equal(Buffer.from(cal.data,'hex').length,cat.end-cat.start)
   for(const m of cat.maps)assert(m.addr>=cat.start&&m.addr+m.rows*m.cols*(m.bits/8)<=cat.end,m.title+' outside calibration')
   assert((await save()).equals(d));assert.equal(sha(d),hash)
   console.log('PASS',id,program,hw||'HW unknown',sw||'SW unknown',bmw||'BMW unknown',count+' items',sums+'/'+sums+' sums', 'byte identical')
  }
  const src=inputs[0].d
  const mutated=async(at)=>{const copy=Buffer.from(src);copy[at]^=1;await open('contradictory.bin',copy);await stockGuard();return passport()}
  let p=await mutated(0x8014);assert(!p.sw&&!p.bmw&&p.program.includes('не подтверждён'))
  p=await mutated(0x401c+12);assert(!p.sw&&!p.bmw&&p.program.includes('не подтверждён'))
  p=await mutated(0x4047);assert.equal(p.program,cases[0][4]);assert.equal(p.sw,cases[0][6]);assert.equal(p.bmw,'')
  p=await mutated(0x4758+9);assert.equal(p.program,cases[0][4]);assert.equal(p.bmw,cases[0][7]);assert.equal(p.sw,'')
  const wrong=Buffer.from(src);wrong[0xbff0+9]=0x38
  const rejected=await fetch(url+'/api/open?name=668-unsupported.bin',{method:'POST',headers:{...h,'Content-Type':'application/octet-stream'},body:wrong})
  assert.equal(rejected.status,400);assert.equal((await api('state')).file.block.id,'m52_23')
  console.log('PASS contradictory repeated calibration, program, BMW and Bosch SW fields; 668 signature not broadened')
  if(process.env.PLAYWRIGHT){
   const {chromium}=require(process.env.PLAYWRIGHT),b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:860}}),errors=[]
   p.on('pageerror',e=>errors.push(e.message))
   try{
    await p.goto(url);await p.waitForSelector('#grid td')
    for(const{c,d}of inputs){
     const [name,,id,count,program,hw,sw,bmw]=c
     await p.setInputFiles('#openFile',{name:'ui-'+name,mimeType:'application/octet-stream',buffer:d})
     await p.waitForFunction(n=>fileName.textContent===n&&state.file.source===n&&document.body.dataset.block===block.id,'ui-'+name)
     assert.equal(await p.evaluate(()=>maps.length),count)
     await p.click('[data-page=file]');await p.waitForFunction(x=>passport.innerText.includes(x),program)
     let t=await p.locator('#passport').innerText();for(const v of [program,hw,sw,bmw])if(v)assert(t.includes(v),id+' passport lacks '+v)
     assert(t.includes('не сравнивается'),id+' stock assertion')
     const state=await p.evaluate(()=>api('state'));assert(!state.file.codeIsStock&&state.source==='none')
     await p.click('[data-page=tune]')
     const bad=await p.evaluate(()=>{const out=[];for(const m of maps){pick(m);const cells=[...document.querySelectorAll('#grid td')];if(cells.length!==m.rows*m.cols||cells.some(x=>!x.textContent||/NaN|undefined/.test(x.textContent)))out.push(m.id);if([...document.querySelectorAll('#grid th')].some(x=>/NaN|undefined/.test(x.textContent)))out.push(m.id+' axis')}return out})
     assert.deepEqual(bad,[],id+' map presentation')
     console.log('PASS UI',id,count+' items')
    }
    assert.deepEqual(errors,[]);console.log('PASS no page errors')
   }finally{await b.close()}
  }
  for(const{c,f}of inputs)assert.equal(sha(fs.readFileSync(f)),c[1],'input changed')
 }finally{srv.kill()}
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
