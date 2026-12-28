// Knock on the bench: with bad fuel the factory programs of the 413, the V8 and MS40.1 hold single cylinders back, the window tells how far, a recording lays it on the spark map,
// and after the map got the same the ECU has nothing left to do. The 405 has no sensors: nothing about knock is offered there.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),fs=require('fs'),path=require('path'),assert=require('assert/strict'),shots=process.env.SHOTS,ok=t=>console.log('PASS',t)
;(async()=>{
 const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:860}}),errors=[];p.on('pageerror',e=>errors.push(e.message))
 const root=path.join(__dirname,'../../../firmware/blocks'),only=process.argv.slice(2)
 const run=async()=>{await p.evaluate(()=>go('log'));await p.click('#rec');await p.waitForFunction(()=>state.recording);await p.evaluate(()=>api('control',{what:'drive',value:2}));await p.waitForFunction(()=>state.bench.drive);await p.waitForFunction(()=>!state.bench.drive,null,{timeout:120000});await p.click('#rec');await p.waitForFunction(()=>!state.recording&&logA.value.endsWith('.csv'),null,{timeout:20000});await p.waitForTimeout(500)
  return p.evaluate(async()=>{const r=await fetch('/api/logs/get?name='+encodeURIComponent(logA.value),{headers:{'X-Key':KEY}}),l=(await r.text()).trim().split('\n').slice(1).map(x=>x.split(',')),k=l[0].indexOf('Knock_deg'),c=l[0].indexOf('Knock_cyl'),t=l[0].indexOf('TPS_pct'),v=l[0].indexOf('VANOS'),d=l.slice(1).filter(x=>+x[t]>75&&+x[1]>1500);return{n:d.length,mean:d.reduce((s,x)=>s+ +x[k],0)/d.length,top:Math.max(...d.map(x=>+x[k])),cyl:[...new Set(d.map(x=>x[c]).filter(Boolean))],vanos:[...new Set(d.map(x=>x[v]))].sort()}})}
 try{
  await p.goto(url);await p.waitForSelector('#grid td');await p.waitForFunction(()=>state.source)
  for(const id of only.length?only:['413','484','ms40_1']){
   if(await p.evaluate(()=>state.source!=='none')){await p.click('#stop');await p.waitForFunction(()=>state.source==='none')}
   await p.setInputFiles('#openFile',path.join(root,id+'.bin'));await p.waitForFunction(id=>document.body.dataset.block===id&&state.file.block.id===id,id)
   await p.click('[data-src=bench]');await p.evaluate(()=>{const s=document.getElementById('fwMode');s.value='0'});await p.click('#start');await p.waitForFunction(()=>state.frame?.rpm>600&&!state.frame.start,null,{timeout:60000})
   await p.evaluate(()=>api('bench',{what:'fuel',value:0}));const calm=await run();assert(calm.n>10&&calm.top===0,JSON.stringify(calm))
   await p.evaluate(()=>api('bench',{what:'fuel',value:8}));const hit=await run();assert(hit.top>=3&&hit.mean>1.5&&hit.cyl.length>0,JSON.stringify(hit))
   // the recording on the map, and what the program proposes
   await p.click('[data-lv=map]');await p.selectOption('#logWhat','5');await p.selectOption('#logMap','');await p.waitForTimeout(400);if(shots)await p.screenshot({path:`${shots}/knock_${id}.png`})
   const say=await p.locator('#knockTune').innerText();assert(/Предлагаю убрать/.test(say)&&/полный газ|VANOS/.test(say),say)
   const was=await p.evaluate(()=>cal.slice());await p.click('#knockGo');await p.waitForFunction(()=>document.getElementById('toast').textContent.includes('Угол убран'))
   const ch=await p.evaluate(w=>{const o={};for(const m of maps)for(let i=0;i<cells(m);i++){const a=m.addr-calStart+i*step(m),d=(cal[a]-w[a])*(m.scale?.k||0);if(cal[a]!==w[a]){const q=o[m.title]??={n:0,min:0,max:-99};q.n++;q.min=Math.min(q.min,d);q.max=Math.max(q.max,d)}}return o},was)
   for(const[t,q]of Object.entries(ch))assert(/^Угол зажигания: (обычная езда|полный газ)|^Угол зажигания(, VANOS|$)/.test(t)&&q.min>=-6.01&&q.max<0,JSON.stringify(ch))
   await p.waitForFunction(()=>document.getElementById('knockTune').textContent.includes('уже поправлен'),null,{timeout:8000})
   // two or three times more, as the text says, and the ECU has much less to do
   const start=async()=>{await p.evaluate(()=>go('home'));await p.click('[data-src=bench]');await p.evaluate(()=>{document.getElementById('fwMode').value='0'});await p.click('#start');await p.waitForFunction(()=>state.frame?.rpm>600&&!state.frame.start,null,{timeout:60000})}
   let last=null;for(let i=0;i<4;i++){if(id.startsWith('ms40')){await p.click('#stop');await p.waitForFunction(()=>state.source==='none');await start()} // MS40 lets a remembered knock go by about a degree a second and only where it happened: a fresh memory instead
    last=await run();await p.click('[data-lv=map]');await p.selectOption('#logWhat','5');await p.waitForFunction(()=>/Предлагаю убрать|Отката в записи нет|слишком короткий|дальше программа не предлагает/.test(document.getElementById('knockTune').textContent),null,{timeout:15000});if(last.mean<hit.mean*.35)break
    if(i<3&&await p.locator('#knockGo').count()){await p.click('#knockGo');await p.waitForFunction(()=>document.getElementById('knockTune').textContent.includes('уже поправлен'),null,{timeout:15000})}}
   assert(last.mean<hit.mean*.5,JSON.stringify([hit,last]))
   ok(`${id}: good fuel 0°, bad fuel up to ${hit.top}° (mean ${hit.mean.toFixed(1)}°, cylinders ${hit.cyl.join(' ')}, VANOS ${hit.vanos.join('/')||'-'}), after the correction ${last.mean.toFixed(1)}°; ${Object.entries(ch).map(([t,q])=>`${t.replace('Угол зажигания: ','')} ${q.n} cells to ${q.min}°`).join(', ')}`)
   // the live picture
   await p.evaluate(()=>{go('tune');pick(maps.find(m=>/^Угол зажигания: полный газ|^Угол зажигания, VANOS|^Угол зажигания$/.test(m.title)))});await p.waitForFunction(()=>/Детонации нет|Детонация: ЭБУ/.test(document.getElementById('liveWhy').textContent),null,{timeout:15000});if(shots)await p.screenshot({path:`${shots}/knock_live_${id}.png`})
  }
  if(!only.length){await p.click('#stop');await p.waitForFunction(()=>state.source==='none');await p.setInputFiles('#openFile',path.join(root,'../7951/7951.bin'));await p.waitForFunction(()=>document.body.dataset.block==='7951');const r=await p.evaluate(()=>api('bench',{what:'fuel',value:8}).then(()=>'taken',e=>e.message));assert(r.includes('нет датчиков детонации'),r);ok('405: no knock sensors, and the program says so')}
  assert.deepEqual(errors,[])
 }catch(e){console.log('FAIL',e.message.slice(0,1200),e.stack?.split('\n').slice(1,4).join('\n'));process.exitCode=1}
 finally{await b.close();srv.kill();process.exit(process.exitCode||0)}
})()
