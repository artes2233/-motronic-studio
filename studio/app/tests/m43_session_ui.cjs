// Real browser + ordinary virtual engine, exact pinned archive inputs. No new ECU transport or synthetic frame.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),fs=require('fs'),assert=require('assert/strict')
const [early,...late]=process.argv.slice(2)
;(async()=>{
 const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise((o,j)=>{srv.stdout.once('data',d=>o(String(d).trim()));srv.once('exit',c=>j(Error('server '+c)));srv.once('error',j)})
 const browser=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];p.on('pageerror',e=>errors.push(e.message))
 // Poll without page-side eval; keep the application's strict CSP enabled.
 const until=async(fn,arg)=>{const end=Date.now()+60000;do{if(await p.evaluate(fn,arg))return;await new Promise(r=>setTimeout(r,40))}while(Date.now()<end);throw Error('Browser condition timed out: '+String(fn))}
 const open=async(path,name,id)=>{await p.setInputFiles('#openFile',{name,mimeType:'application/octet-stream',buffer:fs.readFileSync(path)});await until(([n,i])=>state.file?.source===n&&block.id===i&&state.file.block.id===i,[name,id])}
 const engine=()=>p.evaluate(()=>go('engine'))
 const noFrame=()=>until(()=>document.querySelector('#m43Session')?.dataset.status==='UNAVAILABLE'&&!document.querySelector('#m43Session').hidden&&document.querySelector('#m43Session').dataset.run===''&&document.querySelector('#m43-ecuRpm').textContent==='—'&&document.querySelector('#m43-rpm').textContent==='—')
 try{
   await p.goto(url);await p.waitForSelector('#grid td')
   await open(early,'7982.std','m17_277_7982')
   await engine();await noFrame()
   assert(await p.evaluate(()=>document.querySelector('.engineWrap').hidden))
   await p.evaluate(()=>{setSource('bench');go('home')});await p.click('#start')
   await until(()=>state.source==='virtual'&&state.frame?.rpm>500&&!state.frame.start)
   await engine()
   await until(()=>document.querySelector('#m43Session')?.dataset.status==='LIVE'&&document.querySelector('#m43Session').dataset.run===state.run&&document.querySelector('#m43Session').dataset.seq===String(state.seq))
   const reading=await p.evaluate(()=>({status:document.querySelector('#m43Session').dataset.status,run:document.querySelector('#m43Session').dataset.run,frame:state.frame,model:document.querySelector('#m43-rpm').textContent,ecu:document.querySelector('#m43-ecuRpm').textContent,seq:Number(document.querySelector('#m43Session').dataset.seq),currentSeq:state.seq,gauge:document.querySelector('.g b')?.textContent}))
   assert.equal(reading.status,'LIVE');assert(reading.run);assert(Number.parseInt(reading.model)>500&&Number.parseInt(reading.ecu)>0)
   // At an accepted same-sequence snapshot the two values and the shared gauge agree.
   await until(()=>{const q=document.querySelector('#m43Session'),f=state.frame;
     return q?.dataset.seq===String(state.seq)&&q.dataset.run===state.run&&document.querySelector('#m43-rpm').textContent===f.rpm.toFixed(0)+' об/мин'&&document.querySelector('#m43-ecuRpm').textContent===f.ecuRpm.toFixed(0)+' об/мин'&&document.querySelector('.g b')?.textContent===f.rpm.toFixed(0)})
   console.log('PASS ordinary early 277 frame, M43-only panel, shared run and gauge (model/ECU):',reading.model,reading.ecu)
   await p.evaluate(()=>api('record?on=true',{}));await until(()=>state.recording&&state.logCount>2)
   await p.click('#stop');await until(()=>state.source==='none'&&!state.frame&&!state.recording)
   await noFrame();assert(await p.evaluate(()=>roll.length===0&&document.querySelector('#rec').disabled))
   console.log('PASS record and stop; live UI cleared')
   for(let i=0;i<late.length;i++){
     await open(late[i],'late-'+i+'.bin','m17_660')
     await engine();await noFrame()
     const q=await p.evaluate(()=>({bench:state.file.block.bench,source:state.source,frame:state.frame,diag:state.file.block.diag,tune:state.file.block.tune,car:state.file.block.carBauds,rec:document.querySelector('#rec').disabled,gate:[gateOf('diag')?.[0],gateOf('auto')?.[0]],rows:['m43-ecuRpm','m43-rpm','m43-tps','m43-ect','m43-afr'].map(id=>document.getElementById(id).textContent)}))
     assert.deepEqual(q,{bench:false,source:'none',frame:null,diag:false,tune:null,car:[],rec:true,gate:['Диагностика: UNAVAILABLE','Автонастройка: UNAVAILABLE'],rows:['—','—','—','—','—']})
     assert(await p.evaluate(()=>Array.from(document.querySelectorAll('[data-src=bench]')).every(b=>b.disabled)))
     assert(await p.evaluate(()=>document.querySelector('.engineWrap').hidden&&roll.length===0))
     console.log('PASS late original image',i,'UNAVAILABLE, no former ECU/model data, no start/record')
   }
   // Switch back to the normal stock 405 page after a four-cylinder file.
   await open(process.env.M43_STOCK_405,'7951-test.bin','7951')
   await p.evaluate(()=>setSource('bench'));await engine();await until(()=>document.querySelector('#m43Session').hidden&&!document.querySelector('.engineWrap').hidden)
   assert.deepEqual(errors,[]);console.log('PASS M50 panel restored when opening exact stock 405')
 }finally{await browser.close();srv.kill()}
})().catch(e=>{console.error(e);process.exit(1)})
