'use strict';
// Private staging only. No upload, archive, launch or registry access.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),cp=require('node:child_process')
const assert=require('node:assert/strict')
const sha=b=>crypto.createHash('sha256').update(b).digest('hex')
const pins=Object.freeze({
 'runtime-win/7951.bin':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
 'runtime-win/mask.bin':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
 'runtime-win/normal_dme31.json':'fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60',
 'runtime-win/stand_zero.boot.csv':'416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83',
 'data/tracker/body-index.csv':'3d8a00616bd202a1b2e58a2dd391fd4af7468f7692c60862712d479833c82736',
})
const caps={'Studio.html':8e6,'MotronicStudio2.exe':8e6,'runtime-win/MotronicMapWorker12B25.exe':8e6,
 'runtime-win/7951.bin':32768,'runtime-win/mask.bin':8192,'runtime-win/normal_dme31.json':30000,
 'runtime-win/stand_zero.boot.csv':4096,'data/tracker/body-index.csv':64000,'data/catalog.json':500e3,
 'data/historic_b25_labels.json':300e3,'data/stock-scalars.json':400e3}
function read(root,relative,limit){
 let p=root
 for(const item of relative.split('/')){
  p=path.join(p,item);assert.ok(!fs.lstatSync(p).isSymbolicLink(),'Symlink refused: '+relative)
 }
 const meta=fs.statSync(p);assert.ok(meta.isFile()&&meta.size>0&&meta.size<=limit,'File rejected: '+relative)
 return fs.readFileSync(p)
}
function stage({kind,source,buildDir,out,receipt}){
 assert.ok(['model-only','native-private'].includes(kind),'package kind')
 assert.match(source,/^[a-f0-9]{40}$/,'exact source SHA')
 const b=fs.realpathSync(buildDir),dest=path.resolve(out)
 assert.ok(!fs.existsSync(dest),'destination must not exist')
 assert.equal(fs.realpathSync(path.dirname(dest)),path.dirname(dest),'normal destination parent')
 const files={}
 function copy(name,expected){
  const bytes=read(b,name,caps[name]);const digest=sha(bytes)
  if(expected)assert.equal(digest,expected,'Wrong pinned bytes: '+name)
  files[name]=bytes;return bytes
 }
 const html=copy('Studio.html',kind==='native-private'?receipt?.html:undefined).toString('utf8')
 assert.ok(html.includes('window.STUDIO_KEY="__MOTRONIC_LOCAL__"'),'not a clean Studio HTML template')
 const payload=JSON.parse(html.match(/window\.MO=(.*?);window\.STUDIO_KEY=/s)?.[1]??'null')
 assert.ok(payload&&Array.isArray(payload.maps)&&payload.maps.length===99,'missing embedded catalogue')
 assert.equal(sha(Buffer.from(payload.bin,'base64')),pins['runtime-win/7951.bin'],'wrong embedded ROM')
 if(kind==='native-private'){
  assert.ok(receipt?.source===source&&receipt?.kind==='native-production'&&receipt?.clockHz===12000000&&receipt?.b25Compatible===true&&receipt?.actuatorReceipts===true&&receipt?.synthetic===false&&receipt?.pipeTest===false,'trusted matching Windows build receipt required')
  for(const k of ['host','worker','html'])assert.match(receipt[k]??'',/^[a-f0-9]{64}$/,'build receipt '+k)
  for(const [key,hash] of [['MotronicStudio2.exe',receipt.host],['runtime-win/MotronicMapWorker12B25.exe',receipt.worker]]){
   const bin=copy(key,hash);const pe=bin.length>=64?bin.readUInt32LE(60):0
   assert.ok(bin.toString('ascii',0,2)==='MZ'&&pe>=64&&pe+6<=bin.length&&bin.readUInt32LE(pe)===0x4550&&bin.readUInt16LE(pe+4)===0x8664,'Windows x64 PE required: '+key)
  }
  for(const [key,hash] of Object.entries(pins))copy(key,hash)
  for(const key of ['data/catalog.json','data/historic_b25_labels.json','data/stock-scalars.json'])JSON.parse(copy(key).toString('utf8'))
 }
 const manifest={format:'alpha6-private-stage/v1',kind,source,proof:kind==='model-only'?'MODEL_ONLY_NOT_NATIVE':'FILES_STAGED_NOT_A_NATIVE_RUN',
  files:Object.fromEntries(Object.keys(files).sort().map(name=>[name,{bytes:files[name].length,sha256:sha(files[name])}]))}
 // Validate the entire whitelist before making a single final staged file.
 fs.mkdirSync(dest)
 for(const name of Object.keys(files).sort()){const output=path.join(dest,name);fs.mkdirSync(path.dirname(output),{recursive:true});fs.writeFileSync(output,files[name],{flag:'wx'})}
 fs.writeFileSync(path.join(dest,'MANIFEST.json'),JSON.stringify(manifest,null,2)+'\n',{flag:'wx'})
 return manifest
}
if(require.main===module){
 try{
  const [kind,buildDir,out,receiptPath]=process.argv.slice(2)
  const source=cp.execFileSync('git',['-C',buildDir,'rev-parse','HEAD'],{encoding:'utf8'}).trim()
  const manifest=stage({kind,buildDir,out,source,receipt:receiptPath?JSON.parse(fs.readFileSync(receiptPath,'utf8')):undefined})
  console.log(JSON.stringify({kind:manifest.kind,proof:manifest.proof,source,files:Object.keys(manifest.files).length}))
 }catch(e){console.error('BLOCKED: '+e.message);process.exitCode=2}
}
module.exports={stage}
