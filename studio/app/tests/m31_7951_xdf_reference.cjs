'use strict'
// Actual stock BIN and the pinned project XDFs. Only the normal offline file
// entry point is used. No ECU/transport requests or calibration writes.
const fs=require('fs'),crypto=require('crypto'),assert=require('assert/strict'),path=require('path')
const root=path.resolve(__dirname,'../../..')
const romPath=path.join(root,'firmware/7951/7951.bin'),rom=fs.readFileSync(romPath)
const sha=b=>crypto.createHash('sha256').update(b).digest('hex')
const file=(p,hash)=>{const b=fs.readFileSync(path.join(root,p));assert.equal(sha(b),hash);return b.toString('utf8')}
const ROM_SHA='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
assert.equal(rom.length,32768);assert.equal(sha(rom),ROM_SHA)
const xdf=file('calibration/xdf/7951_B25_STUDIO_99_MAPS.xdf','0bf3a075332709ca03ae19d7b460416e5970c87a1dc5e9408249df3729170b26')
const mafXdf=file('calibration/xdf/7951_B25_MAF_IDLE_INSPECT.xdf','bf82484278d00fcc5205f6358d06d900e530878e5240d4b399382efe45fab8d6')
const tables=xml=>[...xml.matchAll(/<XDFTABLE\b[^>]*>[\s\S]*?<\/XDFTABLE>/g)].map(x=>x[0])
const axis=(xml,k)=>xml.match(new RegExp('<XDFAXIS id="'+k+'"[^>]*>[\\s\\S]*?<\\/XDFAXIS>'))[0]
const attr=(xml,k)=>xml.match(new RegExp(k+'="([^"]+)"'))[1]
const labels=xml=>[...xml.matchAll(/<LABEL index="(\d+)" value="([^"]+)"\s*\/>/g)].map((m,i)=>{assert.equal(+m[1],i);return +m[2]})
const expect=new Map()
for(const t of tables(xdf)){
 const z=axis(t,'z'),a=parseInt(attr(z,'mmedaddress'),16),r=+attr(z,'mmedrowcount'),c=+attr(z,'mmedcolcount')
 assert.equal(+attr(z,'mmedelementsizebits'),8);assert(z.includes('<units>RAW</units>'));assert(z.includes('equation="X*1+0"'))
 const y=labels(axis(t,'y')),x=labels(axis(t,'x'));assert.equal(y.length,r);assert.equal(x.length,c)
 assert(!expect.has(a));expect.set(a,{r,c,axes:c>1?[y,x]:[y]})
}
assert.equal(expect.size,99)
const mt=tables(mafXdf).find(t=>t.includes('MAF transfer lookup (EBFC)')),mz=axis(mt,'z')
assert.equal(parseInt(attr(mz,'mmedaddress'),16),0x6BFC);assert.equal(+attr(mz,'mmedelementsizebits'),16)
assert.deepEqual(labels(axis(mt,'x')),Array.from({length:256},(_,i)=>i));assert(mz.includes('<units>RAW</units>'))
const it=tables(mafXdf).find(t=>t.includes('Idle-speed comparison')),iz=axis(it,'z')
assert.equal(parseInt(attr(iz,'mmedaddress'),16),0x7802);assert(iz.includes('equation="X*10"')&&iz.includes('<units>rpm</units>'))
assert.deepEqual(labels(axis(it,'x')),[24,51,104,171])
assert.deepEqual(Array.from(rom.subarray(0x7802,0x7806),x=>x*10),[960,840,680,660])
const constants=fs.readFileSync(path.join(root,'docs/verification/b25_7951_constants.csv'),'utf8').replace(/^\uFEFF/,'').trim().split(/\r?\n/).slice(1).map(l=>{
 const [id,cpu,bin,rawBytes,w,order,raw]=l.split(';');const a=parseInt(bin,16),bits=+w*8,n=+raw
 assert.equal(rom.subarray(a,a+bits/8).toString('hex'),rawBytes)
 assert.equal(bits===16?rom.readUInt16LE(a):rom[a],n)
 return {id:+id===1?102:+id===2?101:200+(+id),a,bits,n}
})
assert.equal(constants.length,51)
const maf=Array.from({length:256},(_,i)=>rom.readUInt16LE(0x6BFC+2*i))
assert.deepEqual([maf[0],maf[255],maf.filter(x=>x%4).length],[18,3691,189])
assert(maf.every((v,i)=>!i||v>=maf[i-1]))
const start=async()=>{const srv=require('./server.cjs')();try{const url=await new Promise((r,j)=>{srv.stdout.once('data',b=>r(String(b).trim()));srv.once('error',j);srv.once('exit',c=>j(Error('server '+c)));setTimeout(()=>j(Error('server startup timeout')),30000).unref()});return{srv,url}}catch(e){srv.kill();throw e}}
;(async()=>{
 const {srv,url}=await start();let browser
 try{
  const html=await(await fetch(url)).text(),key=html.match(/studio-key" content="([^"]+)/)[1]
  const call=(p,b)=>fetch(new URL('/api/'+p,url),{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':'application/octet-stream'},body:b})
  const api=async(p,b)=>{const r=await call(p,b);assert(r.ok,await r.clone().text());return r.json()}
  await api('open?name=7951.bin',rom)
  const state=await api('state'),cat=await api('catalog'),pass=await api('passport'),cal=await api('cal'),data=Buffer.from(cal.data,'hex')
  assert.equal(state.file.block.id,'7951');assert.equal(state.source,'none');assert.equal(state.frame,null);assert.equal(pass.sw,'1267357951');assert.equal(pass.sumsBad,0)
  const maps=cat.maps.filter(m=>m.id>=1&&m.id<=99).sort((a,b)=>a.id-b.id)
  assert.equal(maps.length,99)
  let nodes=0,axes=0,body=0
  for(const m of maps){
   const x=expect.get(m.addr);assert(x,m.id);assert.deepEqual([m.rows,m.cols,m.bits],[x.r,x.c,8]);assert.equal(m.axes.length,x.axes.length)
   let at=m.addr-m.axes.reduce((n,a)=>n+a.raw.length+2,0)
   for(const [i,a] of m.axes.entries()){
    assert.equal(a.at,at+2);assert.equal(a.var,rom[at].toString(16).toUpperCase().padStart(2,'0'));assert.equal(rom[at+1],x.axes[i].length)
    let sum=0;const raw=[];for(let k=x.axes[i].length-1;k>=0;k--){sum+=rom[at+2+k];raw.unshift((256-sum)&255)}
    assert.deepEqual(raw,x.axes[i]);assert.deepEqual(a.raw,raw);nodes+=raw.length;axes++;at+=2+raw.length
   }
   assert.equal(at,m.addr);const n=x.r*x.c;assert(data.subarray(m.addr-cal.start,m.addr-cal.start+n).equals(rom.subarray(m.addr,m.addr+n)));body+=n
  }
  assert.deepEqual([axes,nodes,body],[125,699,1565])
  for(const e of constants){const m=cat.maps.find(m=>m.id===e.id);assert.deepEqual([m.addr,m.bits,m.rows,m.cols],[e.a,e.bits,1,1]);assert(data.subarray(e.a-cal.start,e.a-cal.start+e.bits/8).equals(rom.subarray(e.a,e.a+e.bits/8)))}
  assert.equal(cat.maps.find(m=>m.id===245).scale,null)
  const mm=cat.maps.find(m=>m.id===100);assert.deepEqual([mm.addr,mm.rows,mm.cols,mm.bits,mm.scale.k],[0x6BFC,32,8,16,.25])
  const saved=await call('save');assert(saved.ok);assert(Buffer.from(await saved.arrayBuffer()).equals(rom))
  console.log('PASS actual API: pinned 7951, 99/99 XDF tables, 125 axes/699 exact RAW knots, 1565 body cells, 51/51 constants, 256 MAF words, checksum, byte-exact export')
  const {chromium}=require(process.env.PLAYWRIGHT||'playwright')
  browser=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{})
  const p=await browser.newPage({viewport:{width:1440,height:900},acceptDownloads:true}),errors=[],forbidden=[]
  p.on('pageerror',e=>errors.push(e.message))
  p.on('request',r=>{const u=new URL(r.url());if(r.method()!=='GET'&&/^\/api\/(?:write(?:\/|$)|patch(?:\/|$)|bench(?:\/|$)|ecu(?:\/|$)|car(?:\/|$)|diag(?:\/|$)|job(?:\/|$))/.test(u.pathname))forbidden.push(r.url())})
  const until=async(fn,arg)=>{const end=Date.now()+30000;while(Date.now()<end){if(await p.evaluate(fn,arg))return;await p.waitForTimeout(80)}throw Error('timeout '+fn+' '+errors.join('; '))}
  await p.goto(url);await until(()=>document.querySelectorAll('#grid td').length>0)
  await p.setInputFiles('#openFile',romPath);await until(()=>document.body.dataset.block==='7951'&&$('fileName').textContent==='7951.bin')
  await p.click('[data-page=tune]')
  const readGrid=()=>p.evaluate(()=>({values:[...$('grid').querySelectorAll('td')].map(t=>+t.textContent),cols:[...$('grid').querySelectorAll('th[scope=col]')].map(t=>+t.textContent),rows:[...$('grid').querySelectorAll('th[scope=row]')].map(t=>+t.textContent),tips:[...$('grid').querySelectorAll('th[scope=col],th[scope=row]')].map(t=>t.title),note:$('mapNote').title,axis:$('axisX').textContent}))
  const select=async(id,raw,flip)=>p.evaluate(({id,raw,flip})=>{toPane(0);if(swapped!==flip)$('swap').click();pick(maps.find(m=>m.id===id));if($('raw').checked!==raw)$('raw').click()},{id,raw,flip})
  let n=0,rawKnots=0,constantsSeen=0
  // Only rendering/view state changes; no cell write is requested. Test both
  // axis orientations including descending D2 rows. Source/orientation are
  // computed from independent pinned XDF + ROM, not UI matrix helpers.
  for(const m of maps){
   const x=expect.get(m.addr)
   for(const flip of (x.c>1?[false,true]:[false])){
    await select(m.id,true,flip);const g=await readGrid()
    const two=x.c>1,col=two?flip?0:1:0,row=two?flip?1:0:null,up=two&&m.axes[row].var==='D2'
    const xx=x.axes[col],yy=two?(up?[...x.axes[row]].reverse():x.axes[row]):[0]
    assert.deepEqual(g.cols,xx,'cols '+m.id);assert.deepEqual(g.rows,yy,'rows '+m.id)
    const values=[]
    for(let r=0;r<yy.length;r++)for(let c=0;c<xx.length;c++){
     const rr=up?yy.length-1-r:r
     values.push(rom[m.addr+(!two?c:flip?c*x.c+rr:rr*x.c+c)])
    }
    assert.deepEqual(g.values,values,'cells '+m.id);assert.match(g.axis,/RAW/);assert.match(g.note,/оси совпадают с заводским файлом/);assert.match(g.note,/Физическая шкала — отдельно/)
    assert(g.tips.filter(Boolean).length===xx.length+(two?yy.length:0));n+=values.length;rawKnots+=xx.length+(two?yy.length:0)
    // Physical RPM axis independently qualified by DME31 RAW8 × 40.
    await p.evaluate(()=>{$('raw').click()});const phys=await readGrid()
    if(m.axes[col].var==='CD')assert.deepEqual(phys.cols,xx.map(x=>40*x),'CD cols '+m.id)
    if(two&&m.axes[row].var==='CD')assert.deepEqual(phys.rows,yy.map(x=>40*x),'CD rows '+m.id)
    assert.equal(phys.values.length,values.length)
   }
  }
  for(const e of constants){await select(e.id,true,false);const g=await readGrid();assert.deepEqual(g.values,[e.n]);if(e.id===207||e.id===208)assert.match(g.note,/не является измеренным процентом топлива/);else assert.match(g.note,/51 позиции KB44/);constantsSeen++}
  assert.equal(constantsSeen,51)
  await select(87,false,false);let idle=await readGrid();assert.deepEqual(idle.values,[960,840,680,660]);assert.match(idle.note,/порог сравнения ×10 об\/мин, не заданный ХХ/)
  await select(3,false,false);idle=await readGrid();assert.deepEqual(idle.values,[920,800,640,640])
  await select(91,false,false);idle=await readGrid();assert.deepEqual(idle.values,[1200,900,900,700]);assert.match(idle.note,/Не путать с порогом №87/)
  await select(100,false,false)
  if(await p.evaluate(()=>V.C!==1))await p.click('#mafView [data-long="1"]')
  let g=await readGrid()
  assert.equal(g.rows.length,256);assert.deepEqual(g.values,maf.map(x=>x/4))
  assert.deepEqual(g.rows,Array.from({length:256},(_,i)=>+(1.899+4*i*.003175).toFixed(2)))
  assert.match(g.note,/не измеренная кривая Bosch 011\/B25/);assert.match(g.axis,/оценка RAW\/4/)
  const plot=()=>p.evaluate(()=>{const c=$('surface'),g=c.getContext('2d'),line=g.lineTo;let n=0;g.lineTo=function(...a){n++;return line.apply(this,a)};try{surface()}finally{g.lineTo=line}const l=$('m50CurveLegend');return{n,labels:[...l.children].map(e=>e.textContent),visible:!l.hidden,w:c.clientWidth,h:c.clientHeight}})
  let q=await plot();assert(q.w>50&&q.h>50&&q.n>=257&&q.visible);assert(q.labels.includes('ДМРВ, кг/ч (оценка)')&&q.labels.includes('1.90 В ≈')&&q.labels.includes('5.14 В ≈'))
  await p.evaluate(()=>{$('raw').click()});g=await readGrid();assert.deepEqual(g.rows,Array.from({length:256},(_,i)=>i));assert.deepEqual(g.values,maf);q=await plot();assert(q.labels.includes('0 RAW')&&q.labels.includes('255 RAW')&&q.labels.includes('ДМРВ RAW16'))
  await p.click('#mafView [data-long=""]');g=await readGrid();assert.deepEqual(g.rows,Array.from({length:32},(_,i)=>8*i));assert.deepEqual(g.cols,[0,1,2,3,4,5,6,7]);assert.deepEqual(g.values,maf)
  const [download]=await Promise.all([p.waitForEvent('download'),p.click('#m50MafCsv')]);const csv=fs.readFileSync(await download.path(),'utf8').trim().split(/\r?\n/)
  assert.equal(csv[0],'index,adc10_lower_code,factory_input_voltage_V_estimate,raw_LE16,estimated_kg_h_raw_div4');assert.equal(csv.length,257)
  csv.slice(1).forEach((l,i)=>{const [index,adc,volts,raw,flow]=l.split(',').map(Number);assert.deepEqual([index,adc,raw,flow],[i,4*i,maf[i],maf[i]/4]);assert(Math.abs(volts-(1.899+4*i*.003175))<1e-8)})
  await p.click('#mafView [data-long="1"]');await p.evaluate(()=>{$('raw').click()})
  if(process.env.M50_PROOF_DIR){const d=process.env.M50_PROOF_DIR;fs.mkdirSync(d,{recursive:true});fs.copyFileSync(await download.path(),path.join(d,'7951_MAF_opened_file_curve.csv'));await p.screenshot({path:path.join(d,'7951_MAF_readable.png')});await p.locator('#surface').locator('..').screenshot({path:path.join(d,'7951_MAF_graph.png')})}
  const [binary]=await Promise.all([p.waitForEvent('download'),p.click('#save')]);assert(fs.readFileSync(await binary.path()).equals(rom))
  console.log('PASS real browser:',n,'RAW body cells,',rawKnots,'RAW axis labels across both orientations, physical CD axes, 51 constants, MAF 256x1/32x8, labelled graph and CSV, exact save')
  // Different exact stock family is not silently promoted into 7951's XDF
  // scope. Existing 403 display rules remain intact.
  await p.setInputFiles('#openFile',path.join(root,'firmware/blocks/403.bin'));await until(()=>document.body.dataset.block==='403')
  await select(27,true,false);g=await readGrid();assert(!g.note.includes('XDF 7951 (RAW)'));assert.equal(await p.locator('#m50MafCsv').isHidden(),true)
  assert(!g.axis.includes('Ось CD, RAW'))
  await p.evaluate(()=>{pick(maps.find(m=>m.id===100));if($('raw').checked)$('raw').click()})
  assert(await p.locator('#m50MafCsv').isHidden());assert(await p.locator('#m50CurveLegend').isHidden());assert(!((await readGrid()).note.includes('не измеренная кривая Bosch 011/B25')))
  assert.equal(await p.evaluate(()=>state.source),'none');assert.deepEqual(errors,[]);assert.deepEqual(forbidden,[])
  assert.equal(sha(fs.readFileSync(romPath)),ROM_SHA)
  console.log('PASS 403 remains unchanged, no page error, no ECU/transport/write request, ROM SHA unchanged')
 }finally{if(browser)await browser.close();srv.kill()}
})().catch(e=>{console.error(e);process.exit(1)})
