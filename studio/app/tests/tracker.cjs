// The working point follows the tables the ECU reads, seen only over the emulated K-line (Zero Cal R3).
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),{spawn}=require('child_process'),path=require('path'),assert=require('assert/strict'),shots=process.env.SHOTS
;(async()=>{
 const srv=spawn('dotnet',[path.join(__dirname,'../Headless/bin/Release/net8.0/MotronicApp.Headless.dll')]),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim())))
 const b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:860}}),errors=[];p.on('pageerror',e=>errors.push(e.message))
 const slide=(i,v)=>p.evaluate(([i,v])=>{const e=document.getElementById(i);e.value=v;e.dispatchEvent(new Event('input'))},[i,v]),dot=()=>p.evaluate(()=>!!livePoint()),open=id=>p.evaluate(id=>pick(maps.find(m=>m.id===id)),id),shown=()=>p.evaluate(()=>map.id)
 try{
  await p.goto(url);await p.waitForSelector('#grid td')
  for(const baud of['2400','14400']){const ok=t=>console.log('PASS',baud,t)
   await p.click('[data-src=bench]');await p.selectOption('#fwMode',baud);await p.click('#start');await p.waitForFunction(()=>state.frame?.rpm>600&&!state.frame.start,null,{timeout:30000});await p.waitForTimeout(3000)
   await open(27);await p.waitForTimeout(500);assert(!(await dot()));assert((await p.locator('#liveNow').textContent()).includes('не читает'));if(shots)await p.screenshot({path:`${shots}/tr_idle_${baud}.png`})
   await open(25);await p.waitForTimeout(500);assert(await dot());ok('idle: dot on the idle table, none on the cruise table')
   await slide('pedal',15);await slide('load',50);await p.waitForFunction(()=>!livePoint(),null,{timeout:8000});await open(27);await p.waitForTimeout(500);assert(await dot());ok('cruise: the dot moved to the cruise table')
   if(shots)await p.screenshot({path:`${shots}/tr_part_${baud}.png`})
   await p.check('#follow');await slide('load',220);await slide('pedal',100);await p.waitForFunction(()=>map.id===26,null,{timeout:8000});ok('follow: full throttle opens the full-throttle table')
   await slide('pedal',0);await slide('load',0);await p.waitForFunction(()=>map.id===25,null,{timeout:15000});await p.uncheck('#follow');ok('follow: back to the idle table')
   const t=Date.now();await open(58);await p.focus('#gridWrap');await p.keyboard.press('Control+a');await p.keyboard.press('+');await p.waitForFunction(()=>fileEdits.textContent!=='');assert(Date.now()-t<6000);await p.click('#undo');await p.waitForFunction(()=>fileEdits.textContent==='');ok('192 cells written over the line and undone, first write '+(Date.now()-t)+' ms');await open(27)
   await p.click('#stop');await p.waitForFunction(()=>state.source==='none')
  }
  await p.click('#swap');assert.equal(await p.locator('#grid tr').count(),13);await p.click('#swap');assert.equal(await p.locator('#grid tr').count(),17);assert.equal(await p.locator('#grid tr').nth(1).locator('th').textContent(),'800');console.log('PASS axes: speed down, load to the right, swap button');assert.deepEqual(errors,[])
 }finally{await b.close();srv.kill()}
 process.exit(0)
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
