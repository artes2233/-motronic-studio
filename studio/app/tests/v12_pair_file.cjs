// Independent V12 file inventory uses normal RAW API, not a model or ECU session.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),fs=require('fs'),assert=require('assert/strict'),crypto=require('crypto')
const sha=d=>crypto.createHash('sha256').update(d).digest('hex')
;(async()=>{
 const eml=fs.readFileSync(process.argv[2]),dme=fs.readFileSync(process.argv[3]),other=fs.readFileSync(process.argv[4])
 assert.equal(sha(eml),'b83c1ac95daab21272f8cfdf8b0133c75ec2471c72b9c47c90eff5a5ac1120d0')
 assert.equal(sha(dme),'e439262406b3764b6643ce2406c563f9edc75fe97098dbf89c9ada8309a0b2b1')
 const srv=require('./server.cjs')(),url=await new Promise((resolve,reject)=>{srv.stdout.once('data',d=>resolve(String(d).trim()));srv.once('error',reject);srv.once('exit',c=>reject(Error('server '+c)))})
 const b=await chromium.launch(process.env.BROWSER_EXECUTABLE?{executablePath:process.env.BROWSER_EXECUTABLE}:{}),p=await b.newPage({viewport:{width:1440,height:900},acceptDownloads:true}),errors=[],requests=[]
 p.on('pageerror',e=>errors.push(e.message));p.on('request',r=>{if(r.method()==='POST'&&r.url().includes('/api/'))requests.push(new URL(r.url()).pathname)})
 const until=async(fn,label)=>{for(let i=0;i<100;i++){if(await fn())return;await new Promise(resolve=>setTimeout(resolve,50))}throw Error('Timed out: '+label+'; page errors: '+errors.join('; '))}
 const open=async(id,name,buffer)=>{await p.setInputFiles('#v12_'+id+'_file',{name,mimeType:'application/octet-stream',buffer});await until(async()=> (await p.locator('#v12_'+id+'_info').textContent()).includes(buffer.length===32768?sha(buffer):'WRONG_SIZE'),id+' inspect')}
 const info=id=>p.locator('#v12_'+id+'_info').innerText()
 const status=()=>p.locator('#v12PairStatus').innerText()
 const save=async(id,bytes)=>{const [dl]=await Promise.all([p.waitForEvent('download'),p.click('#v12_'+id+'_save')]);assert.deepEqual(fs.readFileSync(await dl.path()),bytes)}
 try{
  await p.goto(url);await p.waitForSelector('#grid td');await p.click('[data-page=file]');await p.waitForSelector('#v12PairPanel')
  const before=await p.evaluate(()=>api('state'));requests.length=0
  assert((await status()).includes('INCOMPLETE'))
  await open('bank1','352_bank1.bin',dme)
  assert((await info('bank1')).includes('SUPPORTED_V12_LAYOUT'));assert((await info('bank1')).includes('USER_ASSIGNED_NOT_VERIFIED'));assert((await status()).includes('INCOMPLETE'))
  await open('bank2','352_bank2.bin',dme);assert((await status()).includes('IDENTICAL_IMAGES'));assert((await status()).includes('не доказательство наличия двух блоков'))
  assert((await info('bank2')).includes('m17_352'));assert((await info('bank2')).includes('PASS (1/1)'))
  await save('bank1',dme);await save('bank2',dme)
  await open('eml','1403274.bin',eml);assert((await info('eml')).includes('EXACT_AUXILIARY_ARCHIVE'));assert((await p.locator('#v12PairEmlStatus').innerText()).includes('физическая связь с DME не подтверждена'));await save('eml',eml)
  console.log('PASS files independently assigned, two exact images identical but no physical pairing, EML separate, exact exports')
  // Same filename/size, or EML in a DME slot, cannot qualify as a V12 DME.
  const blank=Buffer.alloc(32768,0x6b)
  await open('bank2','352_bank2.bin',blank);assert((await info('bank2')).includes('NOT_QUALIFIED'));assert((await status()).includes('NOT_COMPARABLE'));await save('bank2',blank)
  await open('bank2','352_bank2.bin',eml);assert((await info('bank2')).includes('NOT_QUALIFIED'));assert((await status()).includes('NOT_COMPARABLE'))
  await open('bank2','352_bank2.bin',other);assert((await info('bank2')).includes('NOT_QUALIFIED'));assert((await status()).includes('NOT_COMPARABLE'))
  await open('bank2','short.bin',dme.subarray(0,32767));assert((await info('bank2')).includes('WRONG_SIZE'));assert(await p.locator('#v12_bank2_save').isDisabled());assert((await status()).includes('NOT_COMPARABLE'))
  await open('eml','not_eml.bin',dme);assert((await info('eml')).includes('NOT_QUALIFIED'));assert((await p.locator('#v12PairEmlStatus').innerText()).includes('EML: UNAVAILABLE'))
  // In-flight inspection cannot repopulate a slot after clear.
  let release,intercepted=false
  await p.route('**/api/raw/inspect',async route=>{intercepted=true;await new Promise(resolve=>release=resolve);await route.continue()})
  await p.setInputFiles('#v12_bank2_file',{name:'late.bin',mimeType:'application/octet-stream',buffer:dme})
  await until(()=>intercepted,'intercept pending RAW request')
  await p.click('#v12_bank2_clear');const late=p.waitForResponse(r=>r.url().includes('/api/raw/inspect'));release();await late
  await p.unroute('**/api/raw/inspect');await new Promise(resolve=>setTimeout(resolve,150))
  assert.equal(await p.locator('#v12_bank2_info').textContent(),'');assert(await p.locator('#v12_bank2_save').isDisabled());assert((await status()).includes('INCOMPLETE'))
  await p.click('#v12PairClear');assert((await status()).includes('INCOMPLETE'));for(const id of ['bank1','bank2','eml'])assert(await p.locator('#v12_'+id+'_save').isDisabled())
  const after=await p.evaluate(()=>api('state'))
  for(const key of ['source','file','frame'])assert.deepEqual(after[key],before[key])
  assert(requests.length>=7);assert(requests.every(x=>x==='/api/raw/inspect'),requests.join(','))
  assert.deepEqual(errors,[]);console.log('PASS unknown/foreign/EML/wrong length inputs denied, clear resets, active project/owner/frame unchanged, only RAW POST')
 }finally{await b.close();srv.kill()}
})().catch(e=>{console.error(e);process.exit(1)})
