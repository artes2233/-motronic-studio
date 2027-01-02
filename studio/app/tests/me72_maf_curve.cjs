'use strict';
// Pinned, read-only MLHFM acceptance. No worker/transport/write calls.
const fs=require('fs'),assert=require('assert/strict'),crypto=require('crypto'),path=require('path')
const [dir,xdfPath]=process.argv.slice(2),sha=d=>crypto.createHash('sha256').update(d).digest('hex')
const sources=[
 ['0261204620_368125_Stok.BIN','0b568f466e5084cf382bc9c84cf88bf68673e67f435481af6f54ed114ba60e07','me72_6901'],
 ['0261207106_368125_Stok.bin','0154403f8f9a3d55cf411a0daaa2652e6676906f809f2413aa98e0ac9193017b','me72_6901'],
 ['0261204620_350516_Stok.bin','34b2c339f6dbc2aeefa3ce369c44c6fd3beb5209932d0722483cf5099cf01f21','me72_0057']]
const files=sources.map(([name,expected,id])=>{const d=fs.readFileSync(path.join(dir,name));assert.equal(d.length,524288);assert.equal(sha(d),expected);return{name,d,id}})
const xdf=fs.readFileSync(xdfPath)
assert.equal(crypto.createHash('sha1').update(Buffer.concat([Buffer.from('blob '+xdf.length+'\0'),xdf])).digest('hex'),'75ee4b8d237cc4a17bc01faf577ab7f0142663cc')
const table=[...xdf.toString().matchAll(/<XDFTABLE\b[^>]*>[\s\S]*?<\/XDFTABLE>/g)].map(x=>x[0]).find(x=>x.includes('<title>MLHFM - Linearization of the hot-film tension</title>'))
assert(table)
const y=table.match(/<XDFAXIS id="y"[^>]*>[\s\S]*?<\/XDFAXIS>/)[0],z=table.match(/<XDFAXIS id="z"[^>]*>[\s\S]*?<\/XDFAXIS>/)[0]
assert(z.includes('mmedaddress="0x32B2"')&&z.includes('mmedelementsizebits="16"')&&z.includes('mmedrowcount="512"')&&z.includes('0.100000 * X')&&z.includes('<units>kg/h</units>'))
const labels=[...y.matchAll(/<LABEL index="(\d+)" value="([0-9.]+)"\s*\/>/g)]
assert.equal(labels.length,512);labels.forEach((x,i)=>{assert.equal(+x[1],i);assert(Math.abs(+x[2]-i*5/512)<=.000051)})
assert(files[0].d.subarray(0x132b2,0x136b2).equals(files[1].d.subarray(0x132b2,0x136b2)))
const curve=d=>Array.from({length:512},(_,i)=>d.readUInt16LE((d.length===524288?0x132b2:0x32b2)+2*i))
const negativeAxes=d=>{const a=Array.from({length:8},(_,i)=>d.readUInt16LE(0x1b754+2*i)),b=Array.from({length:8},(_,i)=>d.readUInt16LE(0x1b7d6+2*i));assert(a.some(x=>x*.024414>100));assert(b.some((x,i)=>i&&x<b[i-1]))}
for(const f of files.slice(0,2)){const a=curve(f.d);assert(a.every((x,i)=>!i||x>=a[i-1]));assert.equal(f.d.readUInt16LE(0x1425a),2000);negativeAxes(f.d)}
const start=async()=>{const srv=require('./server.cjs')();try{const url=await new Promise((r,j)=>{srv.stdout.once('data',b=>r(String(b).trim()));srv.once('error',j);srv.once('exit',c=>j(Error('server '+c)))});return{srv,url}}catch(e){srv.kill();throw e}}
;(async()=>{
 const {srv,url}=await start();let browser
 try{
  const html=await(await fetch(url)).text(),key=html.match(/studio-key" content="([^"]+)/)[1]
  const call=(p,b)=>fetch(new URL('/api/'+p,url),{method:b?'POST':'GET',headers:{'X-Key':key,'Content-Type':'application/octet-stream'},body:b})
  const api=async(p,b)=>{const r=await call(p,b);assert(r.ok,await r.clone().text());return r.json()}
  const cases=[...files,{name:'6901-calibration.bin',d:files[0].d.subarray(0x10000,0x20000),id:'me72_6901_10000'}]
  for(const f of cases){
   await api('open?name='+encodeURIComponent(f.name),f.d)
   const state=await api('state'),cat=await api('catalog'),pass=await api('passport')
   assert.equal(state.file.block.id,f.id);assert.equal(state.source,'none');assert.equal(state.frame,null);assert(!state.file.block.bench&&!state.file.block.diag);assert.equal(pass.sums,6);assert.equal(pass.sumsBad,0)
   const m=cat.maps.find(m=>m.std==='MLHFM');assert.deepEqual([m.rows,m.cols,m.bits,m.scale.k,m.scale.unit],[32,16,16,.1,'кг/ч'])
   if(f.id!=='me72_0057'){assert.equal(m.addr,f.d.length===524288?0x132b2:0x32b2);const a=cat.maps.find(m=>m.std==='KFMLDMX');assert(a.axes.every(x=>x.at===undefined),'disproved XDF axes stay generic')}
   const saved=await call('save');assert(saved.ok);assert(Buffer.from(await saved.arrayBuffer()).equals(f.d))
  }
  console.log('PASS normal API, both exact 6901 full files + derived window + 0057 negative profile, 6 checksum regions, exact unchanged exports; disproved axes remain generic')
  const {chromium}=require(process.env.PLAYWRIGHT||'playwright')
  browser=await chromium.launch(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{})
  const p=await browser.newPage({viewport:{width:1440,height:900},acceptDownloads:true}),errors=[],mutations=[]
  p.on('pageerror',e=>errors.push(e.message));p.on('request',r=>{if(r.method()==='POST'&&!new URL(r.url()).pathname.startsWith('/api/open'))mutations.push(r.url())})
  const until=async(fn,arg)=>{const end=Date.now()+30000;while(Date.now()<end){if(await p.evaluate(fn,arg))return;await p.waitForTimeout(80)}throw Error('UI timeout '+fn+' '+errors.join('; '))}
  await p.goto(url);await until(()=>document.querySelectorAll('#grid td').length>0)
  for(const f of cases){
   await p.setInputFiles('#openFile',{name:f.name,mimeType:'application/octet-stream',buffer:f.d});await until(id=>document.body.dataset.block===id,f.id)
   await p.click('[data-page=tune]')
   await p.evaluate(()=>{toPane(0);pick(maps.find(m=>m.std==='MLHFM'));if($('raw').checked)$('raw').click()})
   if(f.id==='me72_0057'){assert(await p.locator('#mafView').isHidden());assert(await p.locator('#me72MafCsv').isHidden());assert.deepEqual(await p.evaluate(()=>[V.R,V.C]),[32,16]);continue}
   if(await p.evaluate(()=>V.C!==1))await p.click('#mafView [data-long="1"]')
   assert.deepEqual(await p.evaluate(()=>[V.R,V.C]),[512,1]);assert.equal(await p.locator('#grid tbody tr').count(),512)
   const got=await p.evaluate(()=>[...$('grid').querySelectorAll('tbody tr')].map(tr=>[+tr.querySelector('th').textContent,+tr.querySelector('td').textContent]))
   const values=curve(f.d);got.forEach(([v,k],i)=>{assert.equal(v,+(i*5/512).toFixed(4));assert.equal(k,+(values[i]*.1).toFixed(1))})
   const [download]=await Promise.all([p.waitForEvent('download'),p.click('#me72MafCsv')])
   const lines=fs.readFileSync(await download.path(),'utf8').trim().split(/\r?\n/)
   assert.equal(lines[0],'index,voltage_V,raw_LE16,MLHFM_kg_h_before_MLOFS')
   assert.equal(lines.length,513);lines.slice(1).forEach((line,i)=>{const [n,v,raw,kg]=line.split(',').map(Number);assert.equal(n,i);assert(Math.abs(v-i*5/512)<1e-8);assert.equal(raw,values[i]);assert.equal(kg,+(values[i]*.1).toFixed(1))})
   const plot=await p.evaluate(()=>{const c=$('surface'),g=c.getContext('2d'),line=g.lineTo,text=g.fillText,labels=[];let n=0;g.lineTo=function(...a){n++;return line.apply(this,a)};g.fillText=function(...a){labels.push(String(a[0]));return text.apply(this,a)};try{surface()}finally{g.lineTo=line;g.fillText=text}return{n,labels,w:c.clientWidth,h:c.clientHeight}})
   assert(plot.w>50&&plot.h>50);assert(plot.n>=513);assert(plot.labels.includes('0 В')&&plot.labels.includes('4.9902 В')&&plot.labels.includes('MLHFM, кг/ч до MLOFS'))
   if(process.env.ME72_PROOF_DIR&&f.name==='0261204620_368125_Stok.BIN'){
    fs.mkdirSync(process.env.ME72_PROOF_DIR,{recursive:true})
    fs.copyFileSync(await download.path(),path.join(process.env.ME72_PROOF_DIR,'ME72_6901_MLHFM_original.csv'))
    await p.screenshot({path:path.join(process.env.ME72_PROOF_DIR,'ME72_6901_MLHFM_Studio.png')})
    await p.locator('#surface').screenshot({path:path.join(process.env.ME72_PROOF_DIR,'ME72_6901_MLHFM_graph.png')})
   }
   await p.click('#mafView [data-long=""]');assert.deepEqual(await p.evaluate(()=>[V.R,V.C]),[32,16]);assert.equal(await p.locator('#grid td').count(),512)
   await p.click('#mafView [data-long="1"]');assert.deepEqual(await p.evaluate(()=>[V.R,V.C]),[512,1])
   console.log('PASS browser '+f.id+': 512 physical labels/values, CSV exact original, real 512-point graph, same compact map')
  }
  assert.deepEqual(errors,[]);assert.deepEqual(mutations,[]);console.log('PASS 0057 remains old view, no write/transport/runtime request')
 }finally{if(browser)await browser.close();srv.kill()}
})().catch(e=>{console.error(e);process.exit(1)})
