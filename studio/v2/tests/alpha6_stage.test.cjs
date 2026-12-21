'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os')
const {stage}=require('./alpha6_stage.cjs')
test('clean reproducible model-only stage denies stale ticket, dirty destination and missing/mismatched inputs',()=>{
 const real=path.resolve(__dirname,'..'),root=fs.mkdtempSync(path.join(os.tmpdir(),'a6-stage-'))
 try{
  const src=path.join(root,'src');fs.mkdirSync(src)
  const html=fs.readFileSync(path.join(real,'Studio.html'))
  fs.writeFileSync(path.join(src,'Studio.html'),html)
  fs.writeFileSync(path.join(src,'danger.bin'),'never copied')
  const args={kind:'model-only',source:'a'.repeat(40),buildDir:src,out:path.join(root,'out')}
  assert.equal(stage(args).proof,'MODEL_ONLY_NOT_NATIVE')
  assert.deepEqual(fs.readdirSync(args.out).sort(),['MANIFEST.json','Studio.html'])
  stage({...args,out:path.join(root,'out2')})
  assert.deepEqual(fs.readFileSync(path.join(args.out,'MANIFEST.json')),fs.readFileSync(path.join(root,'out2','MANIFEST.json')))
  assert.throws(()=>stage(args),/must not exist/)
  const dest=path.join(root,'blocked')
  assert.throws(()=>stage({...args,kind:'native-private',out:dest}),/build receipt/)
  assert.ok(!fs.existsSync(dest))
  fs.writeFileSync(path.join(src,'Studio.html'),html.toString().replace('__MOTRONIC_LOCAL__','1'.repeat(32)))
  assert.throws(()=>stage({...args,out:dest}),/clean Studio HTML template/)
  assert.ok(!fs.existsSync(dest))
 }finally{fs.rmSync(root,{recursive:true,force:true})}
})
