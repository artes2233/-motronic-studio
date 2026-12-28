// Views of the window (ui/views.js): «Как сейчас», «Плотный», «Понятный», «Крупный», «По шагам», «Светлая мастерская». Switching keeps the file, its edits, the undo and the running engine,
// every control and every panel of every desk stays on the screen, the choice survives a restart and Ctrl+K finds it. SHOTS: a picture of each view.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),assert=require('assert'),shots=process.env.SHOTS
;(async()=>{
 const srv=require('./server.cjs')(),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim())))
 const b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:860}}),errors=[]
 p.on('pageerror',e=>errors.push(e.message));p.on('console',m=>m.type()==='error'&&!/400/.test(m.text())&&errors.push(m.text()))
 const ok=t=>console.log('PASS',t),wait=t=>p.waitForTimeout(t),shot=n=>shots&&p.screenshot({path:`${shots}/${n}.png`})
 const choose=async v=>{await p.click('#viewBox summary');await p.click(`#viewMenu [data-view-kind=${v}]`);await p.keyboard.press('Escape');await wait(250)}
 // the table of «Топливо: обычная езда»: height of a row, where the table starts, how many rows are seen whole
 const table=()=>p.evaluate(()=>{const g=$('grid'),w=$('gridWrap'),W=w.getBoundingClientRect(),rows=[...g.tBodies[0].rows];return{row:rows[0].getBoundingClientRect().height,top:g.getBoundingClientRect().top,seen:rows.filter(r=>{const b=r.getBoundingClientRect();return b.top>=W.top-1&&b.bottom<=W.bottom+1}).length}})
 const want=v=>v==='path'?CONTROLS.filter(s=>!s.startsWith('#desks')&&s!=='#deskAdd').concat('#pathMore summary'):v==='ws'?CONTROLS.filter(s=>!s.startsWith('#desks')&&s!=='#deskAdd').concat('#wsRail [data-job=ws_maps]','#wsEditGo'):CONTROLS
 const ALL=['#open','#save','#findGo','#addBox summary','#viewBox summary','#theme','[data-src=file]','[data-src=bench]','[data-src=car]','#desks [data-desk=maps]','#desks [data-desk=why]','#deskAdd','#stop','#pedal','#hw summary','#rec']
 let CONTROLS=ALL // what the usual view shows now; every other view has to show it too (Открыть is hidden in all of them while the engine runs)
 try{
  await p.goto(url);await p.waitForSelector('#grid td');await p.waitForFunction(()=>state.source)
  assert.equal(await p.evaluate(()=>document.documentElement.dataset.view),undefined);ok('the usual view is the one a new user gets')
  // the engine runs and one cell is edited: all this has to outlive every switch
  await p.click('[data-src=bench]');await p.waitForFunction(()=>source==='bench');await p.click('#start')
  await p.waitForFunction(()=>state.source==='virtual'&&state.frame?.rpm>600&&!state.frame.start,null,{timeout:30000})
  await p.keyboard.press('Control+2');await p.evaluate(()=>pick(maps.find(m=>m.id===27)));await p.click('[data-op=inc]');await p.waitForFunction(()=>fileEdits.textContent.trim()!=='');await wait(300)
  const before=await p.evaluate(()=>({rev:fileEdits.textContent,undo:!$('undo').disabled,map:map.id,name:state.file.name}));assert(before.rev&&before.undo,JSON.stringify(before))
  CONTROLS=[];for(const s of ALL)if(await p.locator(s).first().isVisible())CONTROLS.push(s);assert(CONTROLS.length>=10,CONTROLS.join());const T0=await table();await shot('view_classic')
  for(const v of['dense','guide','big','path','ws','classic']){
   await choose(v);const now=await p.evaluate(()=>({view:document.documentElement.dataset.view,rev:fileEdits.textContent,undo:!$('undo').disabled,map:map.id,name:state.file.name,run:state.source==='virtual'&&state.frame?.rpm>600,wide:document.documentElement.scrollWidth-innerWidth}))
   assert.equal(now.view,v==='classic'?undefined:v);assert.deepEqual([now.rev,now.undo,now.map,now.name],[before.rev,before.undo,before.map,before.name]);assert(now.run,'engine stopped in '+v);assert(now.wide<=0,'wider than the window in '+v)
   for(const s of want(v)){const r=await p.locator(s).first().boundingBox();assert(r&&r.width>8&&r.height>8&&r.x>=0&&r.y>=0&&r.x+r.width<=1441&&r.y+r.height<=861,`${s} out of sight in ${v}: ${JSON.stringify(r)}`)}
   // every panel of every desk can be seen whole
   for(const d of await p.evaluate(()=>dock.desks().map(x=>x.id))){await p.evaluate(d=>dock.use(d),d);await wait(120)
    const bad=await p.evaluate(()=>[...document.querySelectorAll('#dock .grp')].map(g=>g.getBoundingClientRect()).filter(r=>r.width<140||r.height<60||r.right>innerWidth+1||r.bottom>innerHeight+1).length);assert.equal(bad,0,`a panel is cut on the desk ${d} in ${v}`)}
   await p.evaluate(()=>{dock.use(deskMain());pick(maps.find(m=>m.id===27))});await wait(400)
   const T=await table();if(v==='dense'){assert(T.row<T0.row-1,`«Плотный»: rows ${T.row} against ${T0.row}`);assert(T.top<T0.top-4,`«Плотный»: the table starts at ${T.top} against ${T0.top}`);assert(T.seen>=T0.seen,`«Плотный»: ${T.seen} rows seen against ${T0.seen}`)}
   if(v==='big')assert(T.row>=38&&T.row>T0.row+4,`«Крупный»: rows ${T.row} against ${T0.row}`);if(v!=='classic')console.log(`  ${v}: row ${T.row.toFixed(1)} px (as now ${T0.row.toFixed(1)}), table from ${Math.round(T.top)} (${Math.round(T0.top)}), rows seen ${T.seen} (${T0.seen})`)
   if(v!=='classic')await shot('view_'+v);ok(`${v}: same file, same edits, engine running, all controls and panels in sight`)}
  // «По шагам»: every step opens its desk, the file for the chip is the last one
  await choose('path');assert(await p.locator('#pathBar').isVisible());assert.equal(await p.locator('#pathBar .pstep').count(),6)
  for(const d of['start','maps','record','study','mix']){await p.click(`#pathBar [data-step=${d}]`);await wait(150);assert.equal(await p.evaluate(()=>dock.desk()),d);assert.equal(await p.locator(`#pathBar [data-step=${d}]`).getAttribute('aria-current'),'step')}
  assert(await p.locator('#pathBar [data-step=save]').isVisible());assert.equal(await p.locator('#desks').isVisible(),false,'the row of desks gives way to the steps')
  await p.click('#pathMore summary');assert.equal(await p.locator('#pathMore button').count(),await p.evaluate(()=>dock.desks().length));await p.click('#pathMore [data-desk=block]');await wait(150);assert.equal(await p.evaluate(()=>dock.desk()),'block');ok('every desk is in «Все столы»')
  for(const b of await p.locator('#pathBar .pstep:not([data-step=maps]) small').all())assert(await b.evaluate(e=>e.scrollWidth<=e.clientWidth+1),'a step label is cut: '+await b.textContent())
  await p.click('#pathBar [data-step=maps]');await wait(300);await shot('view_path');ok('the steps open their desks')
  await choose('classic');assert.equal(await p.locator('#pathBar').isVisible(),false)
  // «Светлая мастерская»: six jobs in the rail, each opens its own desk, the open block above them, its own look
  await choose('ws');const jobs=['ws_block','ws_maps','ws_rec','ws_tune','ws_diag','ws_file']
  assert(await p.locator('#wsRail').isVisible());assert.equal(await p.locator('#desks').isVisible(),false,'the rail takes the place of the row of desks');assert.equal(await p.evaluate(()=>document.documentElement.dataset.theme),'ivory')
  assert.deepEqual(await p.locator('#wsRail .wsJobs [data-job]').evaluateAll(b=>b.map(x=>x.dataset.job)),jobs);assert.deepEqual(await p.evaluate(()=>dock.desks().map(d=>d.id)),jobs)
  for(const d of jobs){await p.click(`#wsRail [data-job=${d}]`);await wait(200);assert.equal(await p.evaluate(()=>dock.desk()),d);assert.equal(await p.locator(`#wsRail [data-job=${d}]`).getAttribute('aria-current'),'page')
   const bad=await p.evaluate(()=>[...document.querySelectorAll('#dock .grp')].map(g=>g.getBoundingClientRect()).filter(r=>r.width<140||r.height<60||r.left<240||r.right>innerWidth+1||r.bottom>innerHeight+1).length);assert.equal(bad,0,'a panel is cut or under the rail on '+d);await shot(d)}
  assert.match(await p.locator('#wsRail .wsBlock b').textContent(),/0 261 200|MS40/);await p.click('#wsCan summary');assert.equal(await p.locator('#wsCan li').count(),13);assert((await p.locator('#wsCan li:not(.off)').count())>=8,'most works are there for the stock block');await p.click('#wsCan summary')
  await p.keyboard.press('Control+2');await wait(200);assert.equal(await p.evaluate(()=>dock.desk()),'ws_maps','Ctrl+2 is the second job');ok('six jobs open their desks, the block shows what it can do, own look')
  // the jobs are modular: hidden, moved, panels taken off and put back; all of it survives a restart and goes back with one button
  await p.click('#wsEditGo');const box=d=>p.locator(`#wsRail .wsEditing li:has([data-move="${d}-1"]) input`)
  await box('ws_diag').click();await wait(100);assert.equal(await box('ws_diag').isChecked(),false);for(let i=0;i<2;i++){await p.click('#wsRail [data-move="ws_file-1"]');await wait(100)}await p.click('#wsEditGo');await wait(200)
  const now=['ws_block','ws_maps','ws_rec','ws_file','ws_tune'],rail=()=>p.locator('#wsRail .wsJobs [data-job]').evaluateAll(b=>b.map(x=>x.dataset.job))
  assert.deepEqual(await rail(),now,JSON.stringify({errors,store:await p.evaluate(()=>localStorage.getItem('wsJobs')),rail:await p.locator('#wsRail').innerText()}))
  await p.click('#wsRail [data-job=ws_maps]');await wait(200);const full=await p.evaluate(()=>dock.shape());await p.evaluate(()=>dock.close('surface'));await wait(150);const cut=await p.evaluate(()=>dock.shape());assert(!cut.includes('surface')&&full.includes('surface'),cut)
  await p.reload();await p.waitForSelector('#grid td');await p.waitForSelector('#wsRail .wsJobs [data-job]');await wait(300);assert.equal(await p.evaluate(()=>document.documentElement.dataset.view),'ws');assert.deepEqual(await p.locator('#wsRail .wsJobs [data-job]').evaluateAll(b=>b.map(x=>x.dataset.job)),now);await p.click('#wsRail [data-job=ws_maps]');await wait(200);assert.equal(await p.evaluate(()=>dock.shape()),cut);ok('hidden and moved jobs, a panel taken off: all kept after a restart')
  await p.click('#wsEditGo');await p.click('#wsDeskBack');await wait(150);assert.equal(await p.evaluate(()=>dock.shape()),full);await p.click('#wsJobsBack');await wait(150);await p.click('#wsEditGo')
  assert.deepEqual(await p.locator('#wsRail .wsJobs [data-job]').evaluateAll(b=>b.map(x=>x.dataset.job)),jobs);ok('one button puts the jobs back, another the panels of a job')
  await p.click('#wsRail [data-job=ws_maps]');await p.evaluate(()=>pick(maps.find(m=>m.id===27)));await wait(400);await shot('view_ws')
  await choose('classic');assert.equal(await p.locator('#wsRail').isVisible(),false);assert(await p.locator('#desks [data-desk=maps]').isVisible());assert.equal(await p.evaluate(()=>document.documentElement.dataset.theme),'dark');assert(!(await p.evaluate(()=>dock.desks().some(d=>d.id.startsWith('ws_')))),'no jobs among the usual desks')
  await choose('ws');assert.equal(await p.evaluate(()=>dock.desk()),'ws_maps');assert.equal(await p.evaluate(()=>document.documentElement.dataset.theme),'ivory');await choose('classic');ok('the usual view gets its desks and its look back, the new one keeps its own')
  // a smaller window
  await p.setViewportSize({width:1280,height:720});for(const v of['guide','dense','big','path','ws']){await choose(v);const w=await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth);assert(w<=0,v+' at 1280×720');for(const s of want(v)){const r=await p.locator(s).first().boundingBox();assert(r&&r.y+r.height<=721&&r.x+r.width<=1281,`${s} out of sight in ${v} at 1280×720`)}}
  ok('the views fit 1280×720 too');await p.setViewportSize({width:1440,height:860})
  // the choice is kept, Ctrl+K finds the views
  await choose('guide');await p.reload();await p.waitForSelector('#grid td');assert.equal(await p.evaluate(()=>document.documentElement.dataset.view),'guide');await p.waitForFunction(r=>fileEdits.textContent===r,before.rev,{timeout:8000});ok('the view and the edits survive a restart')
  await p.keyboard.press('Control+k');await p.fill('#findText','Вид окна Крупный');await p.keyboard.press('Enter');await wait(250);assert.equal(await p.evaluate(()=>document.documentElement.dataset.view),'big');ok('Ctrl+K switches the view')
  await choose('classic');assert.equal(await p.evaluate(()=>localStorage.getItem('view')),'classic')
  assert.deepEqual(errors,[]);ok('no errors on the page')
 }finally{await b.close();srv.kill()}
 process.exit(0)
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
