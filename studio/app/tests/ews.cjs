// EWS (immobiliser) delete, files only. No MS43/MS42 program is in the repository, so the test
// builds a toy file with the known stock EWS bytes in place, deletes EWS through the program, and
// checks: the right bytes change, the Siemens CRC16s are redone, nothing else moves, it is idempotent,
// a wrong file is refused, and a block with no worked-out method says so.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),path=require('path'),fs=require('fs'),assert=require('assert/strict'),ok=t=>console.log('PASS',t)
const all=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/blocks.json'))),bin=(name,buffer)=>({name,mimeType:'application/octet-stream',buffer})
const T=Array.from({length:256},(_,i)=>{let v=i;for(let k=0;k<8;k++)v=v&1?v>>>1^0xA001:v>>>1;return v})
const total=(d,s)=>{let v=s.init;for(const[a,b]of s.parts)if(s.kind==='w')for(let i=a;i<b;i+=2)v=(v+d.readUInt16LE(i))>>>0;else for(let i=a;i<b;i++)v=v>>>8^T[(v^d[i])&255];return v},wide=s=>s.kind==='w'?4:2
const fix=(d,k)=>{for(const s of k.sums)d.writeUIntLE(total(d,s),s.at,wide(s));return d},good=(d,k)=>k.sums.every(s=>d.readUIntLE(s.at,wide(s))===total(d,s))
const sumBytes=k=>new Set(k.sums.flatMap(s=>[...Array(wide(s)).keys()].map(i=>s.at+i)))
const made=k=>{const d=Buffer.alloc(k.size,0x20);for(const x of[...k.sign,...k.shape,{at:k.part.at[0][0]+k.part.sign,hex:k.part.hex}])Buffer.from(x.hex,'hex').copy(d,x.at)
  {const m=k.maps.find(m=>m.title.startsWith('Характеристика ДМРВ'));if(m)for(let i=0;i<256;i++)d.writeUInt16LE(i*200,m.addr+2*i)}return d}
// the known stock bytes the delete expects, per program (from GT-Drones/ECUuntoucher)
const WAS={ms43:[[0x600D8,'DA0A6CDD','DA0DF83B'],[0x53BF8,'0000FFFFFFFFFFFF','DA0AE4FC0E1ADB00'],[0x70A6E,'02','00']],ms42:[[0x283BA,'889088608A0E02F0EA00','DA07C859FE0E2E0FDB00']]}
const place=(d,id)=>{for(const[at,h]of WAS[id])Buffer.from(h,'hex').copy(d,at);return d}

async function one(p,put,evalFetch,id){
  const k=all.find(b=>b.id===id),toy=fix(place(made(k),id),k),places=sumBytes(k)
  await put('stock.bin',toy);await p.waitForFunction(id=>document.body.dataset.block===id,id)
  let x=await p.evaluate(()=>api('ews'));assert(x.known&&x.canApply&&!x.applied&&!x.mismatch,'known, stock, can apply: '+JSON.stringify(x))
  assert(x.edits.every(e=>e.state==='сток'),JSON.stringify(x.edits))
  const out=await evalFetch('/api/save/ews');assert(Array.isArray(out),'download: '+JSON.stringify(out));const d=Buffer.from(out)
  assert(good(d,k),'checksums redone')
  // only the EWS offsets (and checksum stores) differ from the toy
  const diff=[];for(let i=0;i<d.length;i++)if(d[i]!==toy[i]&&!places.has(i))diff.push(i)
  const want=WAS[id].flatMap(([at,w,nw])=>[...Array(w.length/2).keys()].filter(j=>w.substr(j*2,2)!==nw.substr(j*2,2)).map(j=>at+j))
  assert.deepEqual(diff.sort((a,b)=>a-b),want.sort((a,b)=>a-b),'changed bytes = EWS offsets only; got '+diff.map(x=>x.toString(16)))
  // re-open the patched file: already off, nothing more to apply
  await put('off.bin',d);await p.waitForFunction(()=>state.file.source==='off.bin')
  x=await p.evaluate(()=>api('ews'));assert(x.known&&x.applied&&!x.mismatch,'idempotent: '+JSON.stringify(x))
  // a wrong file (one stock byte flipped) is refused, nothing written
  const bad=Buffer.from(toy);bad[WAS[id][0][0]]^=0x55;fix(bad,k);await put('bad.bin',bad);await p.waitForFunction(()=>state.file.source==='bad.bin')
  x=await p.evaluate(()=>api('ews'));assert(x.known&&!x.canApply&&x.mismatch,'wrong file flagged: '+JSON.stringify(x))
  const err=await evalFetch('/api/save/ews');assert(err&&err.err>=400,'wrong file refused: '+JSON.stringify(err))
  ok(`${id}: EWS off changes ${want.length} bytes + checksums, idempotent, wrong file refused`)
}
;(async()=>{
  const srv=require('./server.cjs')(),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage(),errors=[]
  p.on('pageerror',e=>errors.push(e.message))
  const put=(name,d)=>p.setInputFiles('#openFile',bin(name,d))
  const evalFetch=u=>p.evaluate(async u=>{const r=await fetch(u+'?k='+KEY);if(!r.ok)return{err:r.status};return[...new Uint8Array(await r.arrayBuffer())]},u)
  try{
    await p.goto(url);await p.waitForSelector('#grid td')
    for(const id of['ms43','ms42'])await one(p,put,evalFetch,id)
    // a block with no worked-out method says so plainly
    await put('404.bin',fs.readFileSync(path.join(__dirname,'../../../firmware/blocks/404.bin')));await p.waitForFunction(()=>block.id==='404')
    const x=await p.evaluate(()=>api('ews'));assert(!x.known&&/нет|разбираю/i.test(x.message),'no-method message: '+JSON.stringify(x));ok('block without a worked-out delete: honest message')
    assert.deepEqual(errors,[]);process.exitCode=0
  }catch(e){console.error('FAIL',e);process.exitCode=1}finally{await b.close();srv.kill();process.exit()}
})()
