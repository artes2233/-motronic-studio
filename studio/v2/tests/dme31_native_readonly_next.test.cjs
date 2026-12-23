'use strict'
// Source/contract audit only. No guest, transport, serial backend, replay-as-live or hardware.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),test=require('node:test')
const ts=require('../editor/node_modules/typescript')
const read=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8')
const catalog=JSON.parse(read('data/dme31-jobs.json'))
const missing=['STATUS_GESCHWINDIGKEIT','STATUS_DIGITAL']
const names=['STATUS_MOTORDREHZAHL','STATUS_MOTORTEMPERATUR','STATUS_AN_LUFTTEMPERATUR','STATUS_LMM_VOLT',
 'STATUS_DKP_VOLT','STATUS_UBATT','STATUS_ZUENDWINKEL','STATUS_L_SONDE']
const cached={}
function load(id){
 if(cached[id])return cached[id]
 const js=ts.transpileModule(read('editor/src/'+id+'.ts'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText
 const exports=cached[id]={};new Function('exports','require',js)(exports,ref=>load(ref.replace(/^\.\//,'')));return exports
}
const {disNativeRead,disCurrentReport,discoverDisJobs}=load('dme31Jobs')
const {namedJob}=load('dme31Data')
const run='a'.repeat(32),rpm=names[0]
const sample={job:rpm,run,slot:2,epoch:1,appliedTick:130,requestTick:150,responseTick:170,wireLine:4,raw:21,encoding:'RAW8',display:'840',unit:'1/min',fresh:true}
const fresh={run,source:'STOCK_B25_DME31_WINDOWS',kind:'DME31_VM',status:'LIVE',
 identity:{value:'405 POSITIVE CONTROL',modelTick:100,wireLine:1},samples:[sample]}
test('exact stock B25, normal DIOLUM and eight host channels agree; UI also qualifies load separately',()=>{
 const domain=read('host/Domain.cs')
 const windows=read('host/Dme31WinSession.cs')
 const pin=(id,text)=>new RegExp('\\b'+id+'="([a-f0-9]{64})"').exec(text)?.[1]
 assert.equal(pin('B25',domain),'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822')
 assert.equal(pin('B25',domain),catalog.sourceHashes.rom)
 assert.equal(pin('Mask',domain),catalog.sourceHashes.mask)
 assert.equal(pin('Prg',domain),'e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b')
 assert.equal(pin('Prg',domain),catalog.sourceHashes.normal)
 assert.notEqual(pin('Prg',domain),catalog.sourceHashes.ratio)
 assert.match(windows,/fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60/)
 const channels=[...read('host/NamedDiagChannels.cs').matchAll(/new Channel\("(STATUS_[A-Z0-9_]+)"/g)].map(x=>x[1])
 assert.deepEqual(channels,names)
 assert.deepEqual(catalog.jobs.map(r=>r.name).filter(n=>namedJob(n)).sort(),[...names,'STATUS_LAST'].sort())
 assert.ok(missing.every(n=>!namedJob(n)&&!windows.includes(n)))
 const dispatch=read('host/Studio.cs').split(' string[] fields=op.Split')[0]
 assert.ok(missing.every(n=>!dispatch.includes(n)))
})
test('a valid same-run control is read, but unknown job identities cannot become fresh native evidence',()=>{
 assert.equal(disNativeRead(rpm,fresh,run,null).status,'READ')
 assert.equal(disCurrentReport(fresh,run,1).samples.length,1)
 for(const id of missing){
  const bogus={...fresh,samples:[sample,{...sample,job:id,slot:3,requestTick:180,responseTick:200,wireLine:5}]}
  assert.equal(disNativeRead(id,fresh,run,null),null,id)
  assert.equal(disNativeRead(id,bogus,run,null),null,id)
  assert.equal(disCurrentReport(bogus,run,1),null,id)
 }
})
test('archive/model routes stay separate and load stays blocked without qualified capability',()=>{
 const context={linked:true,selected:true,run,busy:false,training:false,engineModel:null}
 const jobs=discoverDisJobs(catalog,context)
 const rows=missing.map(id=>jobs.find(j=>j.id===id))
 assert.deepEqual(rows.map(j=>[j.kind,j.available]),[['ARCHIVE',true],['MODEL',false]])
 assert.ok(rows.every(j=>j.kind!=='NATIVE_VM'))
 const load=jobs.find(j=>j.id==='STATUS_LAST')
 assert.equal(load.kind,'BLOCKED');assert.equal(load.available,false)
 assert.equal(disNativeRead('STATUS_LAST',fresh,run,null),null)
 const p=catalog.jobs.find(j=>j.name===missing[0]).archiveEvidence[0]
 assert.equal(p.raw,19)
 assert.equal(p.control_raw,0)
 assert.equal(p.reply_tick,91140932)
})
