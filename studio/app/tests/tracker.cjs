// The working point follows the tables the ECU reads, seen only over the emulated K-line (Full Online R3).
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),{spawn}=require('child_process'),path=require('path'),assert=require('assert/strict'),shots=process.env.SHOTS
;(async()=>{
 const srv=require('./server.cjs')(),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim())))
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
   // the air meter curve, folded and as one column: the cell under the point holds the air the engine takes, soon after the pedal moves
   const air=()=>p.evaluate(()=>{const q=livePoint();return q?[q.mix.reduce((s,[r,c,k])=>s+k*rd(cal,map,V.idx(r,c))/4,0),state.frame.airGs*3.6,V.R,V.C,q.r]:null}),near=()=>p.waitForFunction(()=>{const q=livePoint();if(!q)return false;const v=q.mix.reduce((s,[r,c,k])=>s+k*rd(cal,map,V.idx(r,c))/4,0),a=state.frame.airGs*3.6;return Math.abs(v-a)<Math.max(2,a*.06)},null,{timeout:4000})
   await open(100);for(const[long,R,C]of[['',32,8],['1',256,1]]){await p.click(`#mafView [data-long="${long}"]`);await near();const a=await air();assert(a[2]===R&&a[3]===C,a.join());assert.equal(await p.locator('#grid tbody tr').count(),R)
    await slide('pedal',40);const t0=Date.now();await p.waitForTimeout(1200);await near().catch(async()=>assert.fail('late '+await air()));const b=await air();assert(b[1]>a[1]*1.3&&b[4]>a[4],[a,b].join(' | '));await p.waitForTimeout(500);assert(await p.evaluate(()=>{const t=grid.querySelector(`td[data-r="${Math.round(livePoint().r)}"]`).getBoundingClientRect(),w=gridWrap.getBoundingClientRect();return t.top>=w.top&&t.bottom<=w.bottom}),'out of sight');if(shots)await p.screenshot({path:`${shots}/tr_maf${R}_${baud}.png`});await slide('pedal',15);await p.waitForTimeout(2500)}
   const keep=await p.evaluate(()=>{setSel(77,0);return V.idx(77,0)});await p.click('#mafView [data-long=""]');assert.equal(await p.evaluate(()=>V.idx(sel.r0,sel.c0)),keep);await open(27);assert(await p.locator('#mafView').isHidden());ok('the air meter curve as 32×8 and as 256×1: the point follows the pedal and stays in sight')
   await p.check('#follow');await slide('load',220);await slide('pedal',100);await p.waitForFunction(()=>map.id===26,null,{timeout:8000});ok('follow: full throttle opens the full-throttle table')
   await slide('pedal',0);await slide('load',0);await p.waitForFunction(()=>map.id===25,null,{timeout:15000});await p.uncheck('#follow');ok('follow: back to the idle table')
   const t=Date.now();await open(58);await p.focus('#gridWrap');await p.keyboard.press('Control+a');await p.keyboard.press('+');await p.waitForFunction(()=>fileEdits.textContent!=='');assert(Date.now()-t<6000);await p.click('#undo');await p.waitForFunction(()=>fileEdits.textContent==='');ok('192 cells written over the line and undone, first write '+(Date.now()-t)+' ms');await open(27)
   await p.click('#stop');await p.waitForFunction(()=>state.source==='none')
  }
  // spark: the map and the plug side by side, and the reason while the catalyst is being heated
  await p.click('[data-src=bench]');await p.selectOption('#fwMode','31250');await p.click('#start');await p.waitForFunction(()=>state.frame?.rpm>600&&!state.frame.start,null,{timeout:30000});await p.waitForTimeout(5000);await slide('pedal',9);await slide('load',14);await open(58);await p.waitForTimeout(4000);const why=await p.locator('#liveWhy').innerText(),dg=why.match(/По карте ([\d,]+)°, искра ([\d,]+)°/).slice(1).map(x=>+x.replace(',','.'));assert(dg[0]-dg[1]>8&&/Прогрев катализатора.*ещё \d+ с/.test(why),why);await open(27);await p.waitForTimeout(500);assert(await p.locator('#liveWhy').isHidden());console.log('PASS spark on the map '+dg[0]+', on the plug '+dg[1]+', the reason is named');await p.click('#stop');await p.waitForFunction(()=>state.source==='none')
  await p.click('#swap');assert.equal(await p.locator('#grid tr').count(),13);await p.click('#swap');assert.equal(await p.locator('#grid tr').count(),17);assert.equal(await p.locator('#grid tr').nth(1).locator('th').textContent(),'800');console.log('PASS axes: speed down, load to the right, swap button');assert.deepEqual(errors,[])
 }finally{await b.close();srv.kill()}
 process.exit(0)
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
