'use strict';
// The public M44 XDF establishes a file-conversion scale, not a measured sensor curve.
const fs=require('fs'),path=require('path'),assert=require('assert/strict'),crypto=require('crypto'),zlib=require('zlib')
const [dir,xdfDir]=process.argv.slice(2),sha=b=>crypto.createHash('sha256').update(b).digest('hex')
assert(dir&&xdfDir,'usage: node m44_maf_reference.cjs <five public inputs> <pinned ECUuntoucher root>')
const xdfSha={
 '23':'28cfd80288d234a6efae84269969ac1967b86efcb1059879f036b562edf3b715',
 '34':'362e787c61a0cb75d91b0f3cc1581834be2bfe0a53b14718069df968b35cc4d3',
 '40':'5accebad1c8737f0f7a2773aab38740d44a9e5e504eff6da66af817bec8a4ba2'
}
const inputs=[
 ['m52_23','23',0,0x89ee,'20698906f7e56833e95459c43a99c2f9c6e92f61335a099b19549ece74fcc672',203],
 ['m52_34','34',0,0x8ad8,'7548921b1a714ce4eacc2c290f49807a07504daa3590755fd972d66fce3dfb1f',232],
 ['m52_40','40',0,0x8ada,'19b41b242d06b37c02afe789bd33407da08c86150bceac993c3e254ffdcbad69',232],
 ['m52_34_cal16','34',0x8000,0x0ad8,'08773f8b02de440e06a3cb911855eb1faa1350176bc847f40ca81119bec2bfb2',232],
 ['m52_40_cal16','40',0x8000,0x0ada,'54dd5a1da947a9850155beadc05b864024f8ec84ef5eb63afa572766bef2a82b',232]
].map(([id,sw,base,addr,hash,n])=>{
 const name='m52_'+sw+(base?'_partial':'')+'.bin',d=fs.readFileSync(path.join(dir,name))
 assert.equal(sha(d),hash);assert.equal(d.length,base?16384:131072)
 assert.equal(sha(d.subarray(addr,addr+512)),'5eabbea8add453c81a56bbaf9982c20deda1afa68eb509b45d4c5ab31a47dbe0')
 const values=Array.from({length:256},(_,i)=>d.readUInt16LE(addr+2*i))
 assert(values.every((v,i)=>!i||v>=values[i-1]));assert.equal(values[0],0);assert.equal(values[255],2390)
 return{id,sw,base,addr,hash,n,name,d,values}
})
for(const c of inputs.filter(c=>c.base))assert(c.d.equals(inputs.find(f=>f.sw===c.sw&&!f.base).d.subarray(0x8000,0xc000)))
const generator=fs.readFileSync(path.join(xdfDir,'tools/build_m52_xdf.py'))
assert.equal(sha(generator),'46f704ac5c1f9567b08f22f9615c2689c8a03d049aea9cfd288e9da75650b0cc')
assert(generator.includes('fmt(i * 5 / 256, 2)')&&generator.includes('fmt(i * 80 / 256, 2)'))
for(const c of inputs.filter(c=>!c.base)){
 const fn=fs.readdirSync(path.join(xdfDir,'xdf')).find(n=>n.startsWith('M5.2_hw'+c.sw+'_')&&n.endsWith('.xdf.gz'))
 const gzip=fs.readFileSync(path.join(xdfDir,'xdf',fn));assert.equal(sha(gzip),xdfSha[c.sw])
 const xml=zlib.gunzipSync(gzip).toString('utf8'),table=[...xml.matchAll(/<XDFTABLE\b[^>]*>[\s\S]*?<\/XDFTABLE>/g)].map(x=>x[0]).find(x=>x.includes('<title>MAF Scaling</title>'))
 assert(table);assert(/<DEFAULTS[^>]*lsbfirst="1"/.test(xml))
 const ax=k=>table.match(new RegExp('<XDFAXIS id="'+k+'"[^>]*>[\\s\\S]*?<\\/XDFAXIS>'))[0],z=ax('z')
 assert.equal(parseInt(z.match(/mmedaddress="(0x[0-9a-f]+)"/i)[1],16)+0x8000,c.addr)
 assert(z.includes('mmedelementsizebits="16"')&&z.includes('mmedrowcount="16"')&&z.includes('mmedcolcount="16"')&&z.includes('<units>kg/h</units>')&&z.includes('equation="x*0.212"'))
 for(const [k,factor] of [['x',5/256],['y',80/256]]){
  const labels=[...ax(k).matchAll(/<LABEL index="(\d+)" value="([\d.]+)"/g)]
  assert.equal(labels.length,16);labels.forEach((v,i)=>{assert.equal(+v[1],i);assert(Math.abs(+v[2]-i*factor)<=.005000001)})
 }
}
const descriptors=require('../data/blocks.json')
for(const id of ['m52_474_30','m52_474_25','m521_467']){
 const m=descriptors.find(x=>x.id===id).maps.find(x=>x.std==='MAF Scaling')
 assert.equal(m.axes[0].k,.312667);assert.equal(m.axes[1].k,.019333);assert(!m.note.includes('b30599e'))
}
const start=async()=>{const srv=require('./server.cjs')();try{
 const url=await new Promise((ok,no)=>{srv.stdout.once('data',d=>ok(String(d).trim()));srv.once('exit',c=>no(Error('Headless exit '+c)))})
 return{srv,url}
}catch(e){srv.kill();throw e}}
;(async()=>{
 const {srv,url}=await start();let browser
 try{
  const key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1]
  const call=(p,b)=>fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':'application/octet-stream'},body:b})
  const api=async(p,b)=>{const r=await call(p,b);if(!r.ok)throw Error(await r.text());return r.json()}
  for(const c of inputs){
   const cal=await api('open?name='+encodeURIComponent(c.name),c.d),cat=await api('catalog'),p=await api('passport'),state=await api('state')
   assert.equal(cal.block,c.id);assert.equal(cat.id,c.id);assert.equal(cat.maps.length,c.n);assert.equal(cat.base,c.base)
   assert.equal(state.source,'none');assert.equal(state.frame,null);assert(!state.file.block.bench&&!state.file.block.diag&&!state.file.block.benchBauds.length&&!state.file.block.carBauds.length)
   assert.equal(state.file.codeIsStock,false);assert.equal(p.sumsBad,0);assert.equal(p.sums,2);assert.equal(!!cat.calibrationOnly,!!c.base)
   const m=cat.maps.find(m=>m.std==='MAF Scaling')
   assert.deepEqual([m.addr,m.rows,m.cols,m.bits,!!m.be,m.scale.k,m.scale.b,m.scale.dec],[c.addr,16,16,16,false,.212,0,2])
   assert.deepEqual(m.axes.map(a=>[a.k,a.b,a.dec,a.raw.length]),[[80/256,0,4,16],[5/256,0,4,16]])
   assert(m.note.includes('не физически измеренная'));assert((Buffer.from(await(await call('save')).arrayBuffer())).equals(c.d))
   console.log('PASS normal API',c.id,'original file, '+c.n+' maps, checksum, source none, export exact')
  }
  // Unknown standalone data may not inherit the exact calibration profile; preserve current file.
  const altered=Buffer.from(inputs[3].d);altered[1234]^=1
  const reject=[altered,Buffer.from(inputs[4].d).swap16(),inputs[0].d.subarray(0x8000,0xc000),Buffer.alloc(16384)]
  for(const d of reject){assert.equal((await call('open?name=wrong.bin',d)).status,400);assert.equal((await api('state')).file.block.id,inputs[4].id)}
  assert((Buffer.from(await(await call('save')).arrayBuffer())).equals(inputs[4].d));console.log('PASS four rejected partial negatives')
  assert(process.env.CHROMIUM_PATH||process.env.BROWSER_CHANNEL,'actual browser required')
  const {chromium}=require(process.env.PLAYWRIGHT||'playwright')
  browser=await chromium.launch({...process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{channel:process.env.BROWSER_CHANNEL},args:['--no-sandbox']})
  const page=await browser.newPage({viewport:{width:1440,height:900},acceptDownloads:true}),errors=[],writes=[]
  page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.method()==='POST'&&!new URL(r.url()).pathname.startsWith('/api/open'))writes.push(r.url())})
  const until=async(fn,arg)=>{const end=Date.now()+35000;while(Date.now()<end){if(await page.evaluate(fn,arg))return;await page.waitForTimeout(80)}throw Error('UI timeout '+fn+' '+errors.join('; '))}
  await page.goto(url);await until(()=>document.querySelectorAll('#grid td').length>0)
  async function open(c){
   const name='ui-'+c.name
   await page.setInputFiles('#openFile',{name,mimeType:'application/octet-stream',buffer:c.d})
   try{await until(([id,n])=>document.body.dataset.block===id&&state.file?.block.id===id&&state.file?.source===n,[c.id,name])}
   catch(e){console.error('open UI actual',await page.evaluate(()=>({block:document.body.dataset.block,name:$('fileName').textContent,source:state.file?.source,fileSource,body:document.body.innerText.slice(-1200)})));throw e}
   await page.click('[data-page=tune]')
  }
  for(const c of inputs){
   await open(c);await page.evaluate(()=>{toPane(0);pick(maps.find(m=>m.std==='MAF Scaling'));if($('raw').checked)$('raw').click()})
   if(await page.evaluate(()=>V.C!==1))await page.click('#mafView [data-long="1"]')
   assert.deepEqual(await page.evaluate(()=>[V.R,V.C]),[256,1]);assert.equal(await page.locator('#grid td').count(),256)
   assert(await page.locator('#m44MafCsv').isVisible());assert(await page.locator('#me72MafCsv').isHidden())
   const actual=await page.evaluate(()=>[...$('grid').querySelectorAll('tbody tr')].map(tr=>[+tr.querySelector('th').textContent,+tr.querySelector('td').textContent]))
   actual.forEach(([v,k],i)=>{assert.equal(v,+(i*5/256).toFixed(4));assert.equal(k,+(c.values[i]*.212).toFixed(2))})
   const plot=await page.evaluate(()=>{const g=$('surface').getContext('2d'),line=g.lineTo,text=g.fillText,labels=[];let n=0;g.lineTo=function(...a){n++;return line.apply(this,a)};g.fillText=function(...a){labels.push(String(a[0]));return text.apply(this,a)};try{surface()}finally{g.lineTo=line;g.fillText=text}return{n,labels}})
   assert(plot.n>=257)
   const legend=page.locator('#m44CurveLegend')
   assert(await legend.isVisible())
   assert.deepEqual(await legend.locator('span').allTextContents(),['ДМРВ M44, кг/ч (XDF)','506.68','0.00','0 В','4.9805 В'])
   assert(await page.evaluate(()=>{const p=$('m44CurveLegend').getBoundingClientRect();return [...$('m44CurveLegend').children].every(e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0&&r.left>=p.left&&r.top>=p.top&&r.right<=p.right&&r.bottom<=p.bottom})}),'all DOM labels must fit in visible plot')
   assert((await page.locator('#surface').getAttribute('aria-label')).includes('4.9805 В'))
   await page.click('#raw');const raw=await page.evaluate(()=>[...$('grid').querySelectorAll('tbody td')].map(td=>+td.textContent));assert.deepEqual(raw,c.values)
   assert.deepEqual(await legend.locator('span').allTextContents(),['ДМРВ M44 RAW','2390','0','0 В','4.9805 В']);await page.click('#raw')
   const [download]=await Promise.all([page.waitForEvent('download'),page.click('#m44MafCsv')])
   const lines=fs.readFileSync(await download.path(),'utf8').trim().split(/\r?\n/)
   assert.equal(lines.length,257);assert.equal(lines[0],'index,voltage_V_XDF,raw_LE16,airflow_kg_h_XDF')
   lines.slice(1).forEach((line,i)=>{const [n,v,r,kg]=line.split(',').map(Number);assert.equal(n,i);assert.equal(v,i*5/256);assert.equal(r,c.values[i]);assert.equal(kg,+(c.values[i]*.212).toFixed(3))})
   if(process.env.M44_PROOF_DIR&&c.id==='m52_40'){
    fs.mkdirSync(process.env.M44_PROOF_DIR,{recursive:true});fs.copyFileSync(await download.path(),path.join(process.env.M44_PROOF_DIR,'M44_MAF_XDF_original.csv'))
    await page.evaluate(async()=>{await document.fonts.ready;surface()})
    await page.screenshot({path:path.join(process.env.M44_PROOF_DIR,'M44_MAF_Studio.png')})
    await page.locator('[data-mod=surface] .draw').screenshot({path:path.join(process.env.M44_PROOF_DIR,'M44_MAF_graph.png')})
   }
   // A chosen physical point survives both views, all stored cells use the same index.
   await page.locator('#grid td[data-r="134"][data-c="0"]').click()
   await page.click('#mafView [data-long=""]');assert.deepEqual(await page.evaluate(()=>[V.R,V.C,V.idx(sel.r1,sel.c1)]),[16,16,134]);assert(await legend.isHidden())
   const compact=await page.evaluate(()=>({headers:[...$('grid').querySelectorAll('thead th[scope=col]')].map(td=>+td.textContent),rows:[...$('grid').querySelectorAll('tbody th[scope=row]')].map(td=>+td.textContent),cells:[...$('grid').querySelectorAll('tbody td')].map(td=>+td.textContent)}))
   assert.deepEqual(compact.headers,Array.from({length:16},(_,i)=>+(i*5/256).toFixed(4)))
   assert.deepEqual(compact.rows,Array.from({length:16},(_,i)=>+(i*80/256).toFixed(4)))
   assert.deepEqual(compact.cells,c.values.map(v=>+(v*.212).toFixed(2)))
   await page.click('#mafView [data-long="1"]');assert.deepEqual(await page.evaluate(()=>[V.R,V.C,V.idx(sel.r1,sel.c1)]),[256,1,134])
   if(c.base){assert(!(await page.locator('#cellBar').isVisible()));assert((await page.locator('#hint').textContent()).includes('Только просмотр'))}
   const [saved]=await Promise.all([page.waitForEvent('download'),page.click('#save')]);assert(fs.readFileSync(await saved.path()).equals(c.d))
   console.log('PASS browser',c.id,'256 physical/RAW cells & axes, CSV, graph, selected index, unchanged download')
  }
  // The actual original 7951 must never expose the new M44 CSV control.
  const original=fs.readFileSync(path.join(__dirname,'../../../firmware/7951/7951.bin'));assert.equal(sha(original),'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822')
  await open({name:'control-7951.bin',id:'7951',d:original});await page.evaluate(()=>{toPane(0);pick(maps.find(m=>m.id===100)||maps[0])})
  assert(await page.locator('#m44MafCsv').isHidden());assert(await page.locator('#m44CurveLegend').isHidden());assert(await page.evaluate(()=>!m44MafCurve(map)))
  assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);console.log('PASS unrelated real ECU control, no page errors, no write/transport/runtime request')
 }finally{if(browser)await browser.close();srv.kill()}
})().catch(e=>{console.error(e);process.exit(1)})
