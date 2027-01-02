// Exact archived 402 containers, not generated toy images. No bench or transport.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),assert=require('assert/strict'),fs=require('fs'),path=require('path'),crypto=require('crypto'),os=require('os')
const root=process.argv[2]
if(!root)throw Error('Usage: node files402.cjs <archive root>')
const records=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/402_manifest.json')))
const profiles=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/m31_402_blocks.json')))
const sha=d=>crypto.createHash('sha256').update(d).digest('hex')
const sources=records.map(r=>{const full=fs.readFileSync(path.join(root,r.path));assert.equal(sha(full),r.sha);let d=full;if(r.imageSha){assert.equal(full.length,65536);d=full.subarray(0,32768);assert(d.equals(full.subarray(32768)));assert.equal(sha(d),r.imageSha)}return{r,full,d,k:profiles.find(k=>k.id==='402_'+r.sw.slice(-4)+'_'+r.engine.slice(3).toLowerCase())}})
const bin=(name,buffer)=>({name,mimeType:'application/octet-stream',buffer})
const defs={CF:['Обороты, об/мин',40,0,0],D4:['Температура воздуха, °C',.75,-48,1],D5:['Нагрузка D5, усл. ед. (шкала 7098)',.715,0,3],D7:['Температура ОЖ, °C',.75,-48,1],D8:['Напряжение, В',.068,0,2],'21':['Дроссель, °',.5625,0,1]}
const rawAt=(src,a)=>{let v=0,out=[];for(let i=a.raw.length-1;i>=0;i--){v+=src[a.at+i];out.unshift(256-v)}return out}
const scaledAt=(src,a)=>{const v=src[a.at-2].toString(16).toUpperCase().padStart(2,'0'),[label,k,b,dec]=defs[v]||['Дескриптор '+v+', RAW',1,0,0];return{v,label,raw:rawAt(src,a),values:rawAt(src,a).map(x=>+(x*k+b).toFixed(dec))}}
const sum=(d,s)=>d.subarray(s.a,s.b).reduce((a,b)=>a+b,0)&65535
;(async()=>{
 // The UI filename/state publication precedes Projects' asynchronous
 // 400 ms disk flush. Use a test-owned project directory, and check the
 // exact project+file bytes instead of relying on a timer or an old saved timestamp.
 const projectRoot=fs.mkdtempSync(path.join(os.tmpdir(),'m402-file-test-'))
 const srv=require('./server.cjs')({MOTRONIC_PROJECTS:projectRoot}),url=await new Promise((o,reject)=>{srv.stdout.once('data',d=>o(String(d).trim()));srv.once('exit',n=>reject(Error('Headless exited '+n)))})
 const b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:860},acceptDownloads:true}),errors=[];p.on('pageerror',e=>errors.push(e.message))
 let active=null
 // Observe the detached anchor's call without changing its behavior. Chromium
 // does not reliably expose navigation downloads as Playwright request events.
 await p.addInitScript(()=>{window.__m402Exports=0;const click=HTMLAnchorElement.prototype.click;HTMLAnchorElement.prototype.click=function(...args){if(new URL(this.href,location.href).pathname==='/api/save')window.__m402Exports++;return click.apply(this,args)}})
 const fileReady=async({chip=false,exported=null}={})=>{
  const deadline=Date.now()+15000
  while(Date.now()<deadline){
   const view=await p.evaluate(()=>({id:state.file?.project,source:state.file?.source,block:state.file?.block?.id,sourceMode:state.source,saveError:state.file?.saveError,start:calStart,bytes:Array.from(cal??[])}))
   assert.equal(view.id,active.id);assert.equal(view.source,active.name);assert.equal(view.block,active.block);assert.equal(view.sourceMode,'none');assert(!view.saveError,view.saveError)
   assert(Number.isInteger(view.start)&&view.bytes.length>0)
   const dir=path.join(projectRoot,active.id)
   try{
    const card=JSON.parse(fs.readFileSync(path.join(dir,'project.json'),'utf8'))
    assert.equal(card.id,active.id);assert.equal(card.file,active.name);assert.equal(card.block,active.block)
    const original=fs.readFileSync(path.join(dir,'original.bin')),current=fs.readFileSync(path.join(dir,'current.bin'))
    assert(original.equals(active.original),'persisted project original differs')
    if(current.subarray(view.start,view.start+view.bytes.length).equals(Buffer.from(view.bytes))
      &&(!chip||card.points.at(-1)?.kind==='chip')&&(!exported||current.equals(exported)))return
   }catch(e){if(e.code!=='ENOENT')throw e}
   await new Promise(r=>setTimeout(r,40))
  }
  throw Error('Active project did not persist exact '+(chip?'chip history and export':'calibration')+': '+active.name)
 }
 const open=async(n,d,k)=>{
  await p.setInputFiles('#openFile',bin(n,d));await p.waitForFunction(n=>fileName.textContent===n&&state.file?.source===n,n,{timeout:30000})
  assert.equal(await p.evaluate(()=>block.id),k.id)
  const id=await p.evaluate(()=>state.file?.project)
  assert(/^[0-9]{8}-[0-9]{6}-[0-9a-f]{4}$/.test(id),'active project identity required')
  active={id,name:n,block:k.id,original:d.length===65536?d.subarray(0,32768):d}
  await fileReady()
 }
 const save=async()=>{
  await fileReady()
  const before=await p.evaluate(()=>window.__m402Exports)
  let d
  // Still require an actual guarded browser click and download event.
  // There is deliberately no fetch/HTTP fallback or bypass of safety dialogs.
  try{[d]=await Promise.all([p.waitForEvent('download'),p.click('#save')])}
  catch(e){
   const view=await p.evaluate(()=>({anchorCalls:window.__m402Exports,source:state.source,file:state.file?.source,project:state.file?.project,block:state.file?.block?.id,saveError:state.file?.saveError,riskBox:document.getElementById('riskBox')?.open})).catch(()=>null)
   let point;try{point=JSON.parse(fs.readFileSync(path.join(projectRoot,active.id,'project.json'),'utf8')).points.at(-1)?.kind}catch{}
   console.error('Download diagnostics',active.name,{before,view,lastPersistedPoint:point})
   throw e
  }
  assert.equal(await p.evaluate(()=>window.__m402Exports),before+1,'one guarded browser export anchor')
  assert(d.suggestedFilename().endsWith('_edit.bin'),'ordinary browser export filename')
  const data=fs.readFileSync(await d.path())
  await fileReady({chip:true,exported:data})
  return data
 }
 const toast=t=>p.waitForFunction(t=>document.getElementById('toast').textContent.includes(t),t,{timeout:10000})
 try{
  await p.goto(url);await p.waitForSelector('#grid td');await p.waitForFunction(()=>state.source)
  const done=new Set
  for(const {r,full,d,k} of sources){
   const n=path.basename(r.path);await open(n,full,k)
   const pass=await p.evaluate(()=>api('passport'));assert.equal(pass.hw,'0261200402');assert.equal(pass.sw,r.sw);assert.equal(pass.sumsBad,0)
   assert.deepEqual(await p.evaluate(()=>[state.source,state.file.block.bench,state.file.block.diag,state.file.block.carBauds,state.file.block.benchBauds,livePoint()]),['none',false,false,[],[],null])
   assert((await save()).equals(d),n+' normalized 32 KiB unchanged export')
   // Verify real-file axis bytes, names and values for all maps once per profile.
   if(!done.has(k.id)){
    const expected=k.maps.map(m=>({id:m.id,axes:m.axes.map(a=>scaledAt(d,a))}))
    const actual=await p.evaluate(()=>maps.map(m=>({id:m.id,axes:m.axes.map(a=>({v:a.var,label:ax(a).t,raw:a.raw,values:a.raw.map(x=>+ax(a).f(x))}))})))
    assert.deepEqual(actual,expected,k.id+' axes: no cross-family scales')
    const mapsToDraw=new Set(k.maps.filter(m=>m.main).map(m=>m.id))
    for(const m of k.maps)if(m.axes.some(a=>['D4','D2','D3','D6','27','CA','CB'].includes(a.var))&&!mapsToDraw.has(m.id)){mapsToDraw.add(m.id)}
    for(const id of mapsToDraw){
     const m=k.maps.find(m=>m.id===id);const q=await p.evaluate(id=>{pick(maps.find(m=>m.id===id));return{axis:axisX.textContent,headers:[...grid.tHead.rows[0].cells].slice(1).map(x=>+x.textContent),row:[...grid.tBodies[0].rows].map(x=>+x.cells[0].textContent),cells:grid.querySelectorAll('td').length,proof:proof.textContent}},id)
     const ax=m.axes.map(a=>scaledAt(d,a));assert.equal(q.cells,m.rows*m.cols);assert(q.axis.includes(ax[0].label),m.title+' label '+q.axis);assert.deepEqual(q.headers,ax.at(-1).values);if(m.cols>1){assert(q.axis.includes(ax[1].label));assert.deepEqual(q.row,ax[0].values)}
     if(m.main)assert(!q.proof.includes('7951'),q.proof)
    }
    // Five lambda records are known as a group, not individually calibrated.
    // Early and late addresses are different; the extra sixth RAW table
    // must not be accidentally identified with a documented table.
    const shift=['1267357027','1267357098'].includes(r.sw)?0:0x18
    const slots=[[0x7870,6],[0x787e,6],[0x788a,4],[0x7894,4],[0x789e,4]]
    const expectedLambda=slots.map(([a,n],i)=>({addr:a+shift,rows:n,cols:1,title:'Лямбда-регулирование: таблица '+(i+1)+'/5'}))
    assert.deepEqual(await p.evaluate(()=>maps.filter(m=>m.group==='Лямбда-зонд').map(m=>({addr:m.addr,rows:m.rows,cols:m.cols,title:m.title}))),expectedLambda)
    assert(await p.evaluate(()=>maps.find(m=>m.addr===0x78a8+(block.id.includes('_7949_')||block.id.includes('_8599_')?0x18:0))?.group==='Назначение неизвестно'))
    for(const [j,s] of expectedLambda.entries()){
     const m=k.maps.find(m=>m.addr===s.addr)
     assert.equal(m.scale,null);assert.equal(m.axes.length,1);assert.equal(m.axes[0].var,'CF')
     const q=await p.evaluate(id=>{pick(maps.find(m=>m.id===id));setSel(0,0);return{rows:[...grid.querySelectorAll('td')].map(v=>+v.textContent),note:map.note,locked:document.getElementById('cellBar').hidden}},m.id)
     assert.deepEqual(q.rows,[...d.subarray(m.addr,m.addr+m.rows)],m.title+' RAW')
     assert(q.locked);assert(q.note.includes('физические единицы')&&q.note.includes('только просмотр'))
     assert.equal(q.note.includes('+0x18'),shift!==0)
    }
    // Check actual D5 values, not an inherited D5 voltage definition.
    const d5=k.maps.flatMap(m=>m.axes.filter(a=>a.var==='D5'))
    assert.equal(d5.length,14)
    for(const a of d5){const s=scaledAt(d,a);assert(s.label.includes('усл. ед.'));assert(s.values.every((x,i)=>x===+(s.raw[i]*.715).toFixed(3)))}
    const loadMap=k.maps.find(m=>m.addr===0x7264)
    // The user's RAW toggle must expose the original knots and bytes,
    // including D5, rather than only changing the body scale.
    const raw=await p.evaluate(id=>{pick(maps.find(m=>m.id===id));document.getElementById('raw').click();return{label:axisX.textContent,cols:[...grid.tHead.rows[0].cells].slice(1).map(x=>+x.textContent),rows:[...grid.tBodies[0].rows].map(r=>+r.cells[0].textContent),cells:[...grid.querySelectorAll('td')].map(x=>+x.textContent)}},loadMap.id)
    assert(raw.label.includes('Ось D5, RAW')&&raw.label.includes('Ось CF, RAW'))
    assert.deepEqual(raw.cols,rawAt(d,loadMap.axes[1]));assert.deepEqual(raw.rows,rawAt(d,loadMap.axes[0]))
    assert.deepEqual(raw.cells,[...d.subarray(loadMap.addr,loadMap.addr+loadMap.rows*loadMap.cols)])
    const restored=await p.evaluate(()=>{document.getElementById('raw').click();return{label:axisX.textContent,cols:[...grid.tHead.rows[0].cells].slice(1).map(x=>+x.textContent)}})
    assert(restored.label.includes('Нагрузка D5, усл. ед. (шкала 7098)'));assert.deepEqual(restored.cols,scaledAt(d,loadMap.axes[1]).values)
    // A protected, unscaled table cannot be edited from the editor, even by a keyboard shortcut.
    await p.evaluate(()=>{pick(maps.find(m=>m.group==='Лямбда-зонд'));setSel(0,0)})
    assert(await p.evaluate(()=>document.getElementById('cellBar').hidden&&document.getElementById('hint').textContent.includes('только просмотр')))
    await p.keyboard.press('Equal');await p.evaluate(()=>chain);assert.equal(await p.evaluate(()=>fileEdits.textContent),'')
    const blocked=await p.evaluate(async()=>{const a=map.addr,i=a-calStart,v=cal[i],h=x=>x.toString(16).padStart(2,'0');return api('write',{addr:a,expected:h(v),next:h(v^1)}).then(()=>false,()=>true)})
    assert(blocked)
    // Show only provenance actually established by the immutable fingerprint.
    await p.click('[data-page=file]');await p.waitForFunction(()=>passport.innerText.includes('проверенным архивным профилем'));assert(!(await p.locator('#passport').innerText()).includes('стоковый'))
    await p.click('[data-page=tune]')
    done.add(k.id)
   }
   console.log('PASS',k.id,n,full.length,'bytes; checksum + unchanged export')
  }
  assert.equal(done.size,6);assert.equal(sources.length,23)
  // A/B of one checked map in the same 402 profile uses its actual value scale; foreign layout is refused.
  const src=sources.find(x=>x.r.path.endsWith('1748236_E34.BIN')),same=sources.find(x=>x.k.id===src.k.id&&x!==src),foreign=sources.find(x=>x.k.id!==src.k.id)
  assert(src&&same&&foreign&&src.r.imageSha)
  await open('402-source.bin',src.full,src.k)
  const m=src.k.maps.find(m=>m.title==='Зажигание: холостой ход'),test=Buffer.from(src.d),s=src.k.sums[0];test[m.addr]^=1;test.writeUInt16BE(sum(test,s),s.at)
  await p.click('[data-page=file]');await p.setInputFiles('#cmpFile',bin('same-profile-check.bin',test))
  await p.waitForFunction(t=>cmpTable.innerText.includes(t)&&cmpSum.textContent.includes('таблиц 1'),m.title)
  const text=await p.locator('#cmpTable').innerText();assert(text.includes(m.scale.unit),text)
  const show=v=>(v*m.scale.k+m.scale.b).toFixed(m.scale.dec);assert(text.includes(show(test[m.addr])+' → '+show(src.d[m.addr])),text)
  await p.locator('#cmpTable button',{hasText:'Взять оттуда'}).click();await p.waitForFunction(()=>fileEdits.textContent.includes('1'))
  const edited=await save();assert(edited.equals(test),'only selected value and checksum change')
  await p.click('[data-page=tune]');await p.click('#undo');await p.waitForFunction(()=>!fileEdits.textContent);assert((await save()).equals(src.d))
  await p.click('[data-page=file]');await p.setInputFiles('#cmpFile',bin('foreign-profile.bin',foreign.full));await toast('У них разные карты')
  assert.equal(await p.evaluate(()=>block.id),src.k.id)
  // Independently reject the remaining 7027 B25 container (not a new qualified profile).
  const bad=fs.readFileSync(path.join(root,'M3.1 402/M50B25_KAT_MT_0261200402_1738838_E34.BIN'))
  assert.equal(sha(bad),'857b295b1130b61e3b5a95227468959a7740662e0c8dd0cbc17408685714a93c')
  await p.setInputFiles('#openFile',bin('bad-unqualified-402.bin',bad));await toast('пока не знает');assert.equal(await p.evaluate(()=>fileName.textContent),'402-source.bin')
  // A fake 405-style replay track cannot be interpreted as 402 telemetry.
  assert.deepEqual(await p.evaluate(()=>{track({...state,source:'replay',frame:{rpm:2000,track:'00'.repeat(1024)}});return[livePoint(),live===null,liveNow.textContent.includes('стенда нет')||liveNow.textContent.includes('его здесь пока нет')]}),[null,true,true])
  await p.evaluate(()=>track(state))
  assert(await p.evaluate(async()=>api('ecu/start?coolant=80&baud=0',{}).then(()=>false,()=>true)))
  assert.deepEqual(errors,[]);console.log('PASS all 23 qualified archive containers / 6 profiles: same-project disk readiness and guarded real downloads, D5 load reference axes, five lambda RAW tables with exact shape and bytes, read-only tables, A/B, no track or engine; remaining 7027 B25 rejected')
 }catch(e){console.error('FAIL',e);process.exitCode=1}finally{await b.close();srv.kill()}
 process.exit(process.exitCode||0)
})()
