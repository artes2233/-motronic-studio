// Pinned public research images only; no ECU execution, diagnostics, transport or writes.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto')
const dir=path.resolve(process.argv[2]||'.')
const tag='BMS46_Q28G_THERMAL_EVIDENCE'
const cases=[
 ['q28g-full.bin','d3c3abb5236240906a9d8851b31802e0751c233ebe0bba58d2c51f66e137679d','bms46_f000',0,247,2,true,'01119700F000Q28G'],
 ['q28g-8000.bin','cf291dd1b497fdc55fbe165327680d34d75debf86134242e7d98b354c504885f','bms46_f000_8000',0x8000,247,1,true,'01119700F000Q28G'],
 ['q28g-8010.bin','709a4c3e15ea865d6d597a507e894a8d337c5efa0e47ee065dbaf168dbdfbe4b','bms46_f000_8010',0x8010,247,1,true,'01119700F000Q28G'],
 ['q2ag-full.bin','a7b193f322a4749848ca1af35ecc684cf2a94d906d2b14d0c6453f0b3453a37d','bms46_f000',0,247,2,false,'01119700F000Q2AG'],
 ['d100-8000.bin','59dcde4f32786248d86b4765657c46d234fd6ae93a6f436ffad8edfe7fc0aaa0','bms46_d100_8000',0x8000,209,1,false,'01119700D100Q21F']
]
const labels=new Map([
 [0x8225,'Термостат: порог высокой температуры ОЖ и цель'],
 [0x8226,'Термостат: цель запроса, кондиционер обнаружен'],
 [0x8227,'Термостат: цель запроса, кондиционер не обнаружен'],
 [0x8270,'Термостат: порог запроса по дросселю (RAW)'],
 [0x81E2,'Вентилятор: множитель запроса по скорости']
])
const sha=d=>crypto.createHash('sha256').update(d).digest('hex')
const files=cases.map(c=>({c,d:fs.readFileSync(path.join(dir,c[0]))}));for(const {c,d} of files)assert.equal(sha(d),c[1])
const fullBase=require('../data/blocks.json').find(x=>x.id==='bms46_f000')
function layoutMaps(offset){
 return fullBase.maps.map(m=>({...m,addr:m.addr-offset,axes:m.axes.map(a=>a.at===undefined?{...a}:{...a,at:a.at-offset})}))
}
function compareMaps(cat,offset,qualified){
 const before=layoutMaps(offset),maps=structuredClone(cat.maps)
 assert.equal(maps.length,before.length)
 let n=0
 for(let i=0;i<maps.length;i++){
  let m=maps[i],old=before[i],title=labels.get(m.addr+offset)
  if(title&&qualified){
   assert.equal(m.title,title);assert(m.note.includes('Q28G')&&m.note.includes('9fefaad'))
   n++;m.title=old.title;m.note=old.note
  }
  assert.deepEqual(m,old,'map changed outside title/note: '+m.id)
 }
 assert.equal(n,qualified?5:0)
}
;(async()=>{
 const srv=require('./server.cjs')()
 try{
  const url=await new Promise((ok,no)=>{srv.stdout.once('data',d=>ok(String(d).trim()));srv.once('exit',n=>no(Error('Exit '+n)))})
  const key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1],headers={'X-Key':key}
  const get=async route=>{const r=await fetch(url+'/api/'+route,{headers});if(!r.ok)throw Error(await r.text());return r.json()}
  const open=(d,name)=>fetch(url+'/api/open?name='+encodeURIComponent(name),{method:'POST',headers:{...headers,'Content-Type':'application/octet-stream'},body:d})
  // Alternate identical layout ID with different exact image; the same ID must not retain stale evidence.
  for(const i of [3,0,3,1,2,4,0]){
   const {c,d}=files[i],[name,hash,id,offset,count,sums,qualified,program]=c
   const r=await open(d,'renamed-'+name);assert(r.ok,await r.text())
   const cal=await get('cal'),cat=await get('catalog'),s=await get('state'),p=await get('passport')
   assert.equal(cat.id,id);assert.equal(s.file.block.id,id);assert.equal(cat.maps.length,count);assert.equal(cat.base,offset)
   assert.equal(p.program,program);assert.equal(p.sums,sums);assert.equal(p.sumsBad,0)
   assert.equal(cat.catalogVariant??null,qualified?tag:null);assert.equal(cal.catalogVariant??null,qualified?tag:null)
   assert.equal(s.source,'none');assert.equal(s.frame,null);assert.equal(s.file.codeIsStock,false)
   assert(!s.file.block.bench&&!s.file.block.diag&&!s.file.block.full&&!s.file.block.carBauds.length&&!s.file.block.benchBauds.length)
   if(id.startsWith('bms46_f000'))compareMaps(cat,offset,qualified)
   const out=await fetch(url+'/api/save',{headers});assert(out.ok);assert(Buffer.from(await out.arrayBuffer()).equals(d));assert.equal(sha(fs.readFileSync(path.join(dir,name))),hash)
   console.log('PASS',name,'profile',id,qualified?'5 exact corrections':'generic metadata','byte-identical export')
  }
  // Deliberately inconsistent image: matching filename/identifier and map layout alone are insufficient.
  const changed=Buffer.from(files[0].d);changed[0x8225]^=1
  const r=await open(changed,'01119700F000Q28G.bin')
  if(r.ok){
   const cat=await get('catalog');assert.equal(cat.catalogVariant??null,null);compareMaps(cat,0,false)
   assert.equal((await get('cal')).catalogVariant??null,null)
  }else{
   assert.equal(r.status,400);assert.equal((await get('catalog')).catalogVariant,tag)
  }
  console.log('PASS altered Q28G withheld evidence (rejected or generic), source file untouched')
  if(process.env.PLAYWRIGHT){
   const {chromium}=require(process.env.PLAYWRIGHT),b=await chromium.launch(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']}:{args:['--no-sandbox']}),p=await b.newPage({viewport:{width:1440,height:900}}),errors=[]
   p.on('pageerror',e=>errors.push(e.message))
   try{
    await p.goto(url);await p.waitForSelector('#grid td')
    for(const i of [3,0,3,1,2,4,0]){
     const {c,d}=files[i],name='ui-'+c[0],qualified=c[6]
     await p.setInputFiles('#openFile',{name,mimeType:'application/octet-stream',buffer:d})
     let opened=false;for(let k=0;k<150;k++){if(await p.evaluate(n=>document.getElementById('fileName').textContent===n&&state.file.source===n,name)){opened=true;break}await new Promise(r=>setTimeout(r,100))}assert(opened,'file UI did not update '+name)
     assert.equal(await p.evaluate(()=>block.catalogVariant??null),qualified?tag:null)
     if(qualified){
      for(const [a,title] of labels){
       const actual=await p.evaluate(a=>{const m=maps.find(m=>m.addr+block.base===a);pick(m);return [m.title,document.getElementById('mapNote').textContent,document.querySelectorAll('#grid td').length]},a)
       assert.equal(actual[0],title);assert(actual[1].includes('Q28G'));assert.equal(actual[2],a===0x8270?6:a===0x81e2?4:1)
      }
     }else if(c[2]==='bms46_f000'){
      assert(await p.evaluate(()=>!maps.find(m=>m.addr===0x8225).title.includes('порог высокой температуры')))
     }
     console.log('PASS UI',name,'catalog variant',qualified?tag:'generic')
    }
    assert.deepEqual(errors,[]);console.log('PASS browser same-layout transitions and no page errors')
   }finally{await b.close()}
  }
 }finally{srv.kill()}
})().catch(e=>{console.error('FAIL',e);process.exitCode=1})
