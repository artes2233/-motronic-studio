// File-only regression: a CSV from a different profile or with a different load unit must never be projected onto current calibration.
// These deliberate synthetic CSV fixtures test the view's contract, not ECU or engine behaviour.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),assert=require('assert')
;(async()=>{
 const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise((ok,no)=>{srv.stdout.once('data',d=>ok(String(d).trim()));srv.once('exit',code=>no(Error('server exited '+code)))})
 const b=await chromium.launch(process.env.BROWSER_EXECUTABLE?{executablePath:process.env.BROWSER_EXECUTABLE,args:['--no-sandbox']}:process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{})
 const p=await b.newPage({viewport:{width:1440,height:860}}),errors=[]
 p.on('pageerror',e=>errors.push(e.message))
 const csv=(id,unit)=>['source=VIRTUAL_12MHZ_'+id+' cal=00000000 run=abcdef01','Time_s,RPM,Load_'+unit+',AFR_model,Spark_deg,TPS_pct,Coolant_C,Torque_model_Nm,Battery_V,Knock_deg',...Array.from({length:20},(_,i)=>[i*.2,2200,unit==='mg'?200:4,14.1,24,30,82,30,13.8,1].join(','))].join('\n')
 const until=(f,a)=>p.waitForFunction(f,a,{timeout:10000}),open=async(name,id,unit)=>{if(!await p.evaluate(()=>journal.live()))await p.selectOption('#logA','live');await until(()=>journal.live());await p.setInputFiles('#logFile',{name,mimeType:'text/csv',buffer:Buffer.from(csv(id,unit))});await until(n=>journal.get().id==='file:'+n,name)}
 try{
  await p.goto(url);await until(()=>typeof journal!=='undefined'&&typeof block!=='undefined'&&block.id==='7951'&&state?.file)
  await p.click('[data-page=log]');await p.evaluate(()=>{dock.wide('');dock.wide('log')});await until(()=>document.querySelector('#logA option'))
  await open('match.csv','7951','ms');await p.click('[data-lv=map]');await until(()=>journal.usable().length>0&&[...logGrid.querySelectorAll('td')].some(n=>n.textContent))
  assert(await p.evaluate(()=>state.file.block.id==='7951'&&journal.get().block==='7951'))
  console.log('PASS matched profile and ms log populate existing map cells')
  await open('foreign.csv','ms40_0','mg');await p.waitForTimeout(500)
  assert.equal(await p.evaluate(()=>journal.data().length),20)
  assert.equal(await p.evaluate(()=>journal.usable().length),0,'foreign ECU log exposes current calibration maps')
  await until(()=>!logGrid.querySelector('td')&&logTableInfo.textContent.includes('другого блока'))
  assert(await p.locator('#knockTune').isHidden());console.log('PASS foreign mg log remains available as a recording but has no current-map projection')
  await p.click('[data-lv=time]');await until(()=>document.getElementById('chart').dataset.id==='file:foreign.csv')
  await until(()=>logSide.textContent.includes('другого блока'));const chart=await p.locator('#chart').boundingBox();await p.mouse.move(chart.x+chart.width*.6,chart.y+Math.min(100,chart.height/2));await until(()=>logSide.textContent.includes('На '))
  assert.equal(await p.locator('#logSide button',{hasText:'Показать на карте'}).count(),0)
  assert(await p.locator('#logSide').innerText().then(s=>s.includes('другого блока')))
  console.log('PASS foreign log time cursor remains usable without a current-map button')
  // A chart cursor must not silently enter global replay with a different unit/profile.
  await p.mouse.click(chart.x+chart.width*.6,chart.y+Math.min(100,chart.height/2))
  await until(()=>!replay.on()&&state.source==='none')
  assert(await p.locator('#replay').isHidden())
  assert.equal(await p.evaluate(()=>journal.data().length),20)
  console.log('PASS foreign chart cursor cannot fabricate a global replay frame')

  await open('unit.csv','7951','mg');await p.click('[data-lv=map]');await until(()=>journal.usable().length===0&&!logGrid.querySelector('td')&&logTableInfo.textContent.includes('единицы'))
  assert.equal(await p.evaluate(()=>journal.data().length),20);console.log('PASS same ECU but mismatched load unit is not projected')
  await open('match2.csv','7951','ms');await until(()=>journal.usable().length>0&&[...logGrid.querySelectorAll('td')].some(n=>n.textContent))
  // A comparison with a different ECU but the same units can still be viewed as time data; never on a common calibration map.
  await p.setInputFiles('#logFile',{name:'other_ms.csv',mimeType:'text/csv',buffer:Buffer.from(csv('403','ms'))})
  await until(()=>logB.value==='file:other_ms.csv'&&logTableInfo.textContent.includes('на карту не наложен'))
  assert.equal(await p.locator('#logGrid td small').count(),0)
  await p.selectOption('#logB','file:unit.csv');await until(()=>logB.value==='file:other_ms.csv')
  assert.equal(await p.evaluate(()=>journal.channels().find(x=>x[2]===2)[1]),'мс')
  console.log('PASS second ECU with same units stays out of map comparison; differing units rejected')
  // A grid saved by the user must also clear when switching to another ECU's log in the analysis panel.
  await p.click('[data-page=study]');await p.click('[data-sv=cells]');await until(()=>stGrid.options.length>1)
  await p.selectOption('#stGrid',{index:1});await until(()=>stGrid.value!=='')
  await p.click('[data-page=log]');await open('foreign2.csv','ms40_0','mg')
  assert.equal(await p.evaluate(()=>journal.channels().find(x=>x[2]===2)[1]),'мг/ход')
  await p.click('[data-page=study]');await until(()=>stGrid.options.length===1&&stGrid.value==='')
  await until(()=>stSay.textContent.includes('другого блока'))
  assert.equal(await p.evaluate(()=>state.source),'none');assert.deepEqual(errors,[])
  console.log('PASS analysis clears stale calibration grid and preserves recorded load units')
  console.log('PASS matching profile restores map and no native source is started')
 }finally{await b.close();srv.kill()}
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
