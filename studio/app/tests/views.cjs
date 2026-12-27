// Views of the window (ui/views.js): «Как сейчас», «Плотный», «Понятный», «Крупный», «По шагам». Switching keeps the file, its edits, the undo and the running engine,
// every control and every panel of every desk stays on the screen, the choice survives a restart and Ctrl+K finds it. SHOTS: a picture of each view.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),assert=require('assert'),shots=process.env.SHOTS
;(async()=>{
 const srv=require('./server.cjs')(),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim())))
 const b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:860}}),errors=[]
 p.on('pageerror',e=>errors.push(e.message));p.on('console',m=>m.type()==='error'&&!/400/.test(m.text())&&errors.push(m.text()))
 const ok=t=>console.log('PASS',t),wait=t=>p.waitForTimeout(t),shot=n=>shots&&p.screenshot({path:`${shots}/${n}.png`})
 const choose=async v=>{await p.click('#viewBox summary');await p.click(`#viewMenu [data-view-kind=${v}]`);await p.keyboard.press('Escape');await wait(250)}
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
  CONTROLS=[];for(const s of ALL)if(await p.locator(s).first().isVisible())CONTROLS.push(s);assert(CONTROLS.length>=10,CONTROLS.join());await shot('view_classic')
  for(const v of['dense','guide','big','path','classic']){
   await choose(v);const now=await p.evaluate(()=>({view:document.documentElement.dataset.view,rev:fileEdits.textContent,undo:!$('undo').disabled,map:map.id,name:state.file.name,run:state.source==='virtual'&&state.frame?.rpm>600,wide:document.documentElement.scrollWidth-innerWidth}))
   assert.equal(now.view,v==='classic'?undefined:v);assert.deepEqual([now.rev,now.undo,now.map,now.name],[before.rev,before.undo,before.map,before.name]);assert(now.run,'engine stopped in '+v);assert(now.wide<=0,'wider than the window in '+v)
   for(const s of CONTROLS){const r=await p.locator(s).first().boundingBox();assert(r&&r.width>8&&r.height>8&&r.x>=0&&r.y>=0&&r.x+r.width<=1441&&r.y+r.height<=861,`${s} out of sight in ${v}: ${JSON.stringify(r)}`)}
   // every panel of every desk can be seen whole
   for(const d of await p.evaluate(()=>dock.desks().map(x=>x.id))){await p.evaluate(d=>dock.use(d),d);await wait(120)
    const bad=await p.evaluate(()=>[...document.querySelectorAll('#dock .grp')].map(g=>g.getBoundingClientRect()).filter(r=>r.width<140||r.height<60||r.right>innerWidth+1||r.bottom>innerHeight+1).length);assert.equal(bad,0,`a panel is cut on the desk ${d} in ${v}`)}
   await p.evaluate(()=>dock.use('maps'));await wait(200);if(v!=='classic')await shot('view_'+v);ok(`${v}: same file, same edits, engine running, all controls and panels in sight`)}
  // «По шагам»: every step opens its desk, the file for the chip is the last one
  await choose('path');assert(await p.locator('#pathBar').isVisible());assert.equal(await p.locator('#pathBar .pstep').count(),6)
  for(const d of['start','maps','record','study','mix']){await p.click(`#pathBar [data-step=${d}]`);await wait(150);assert.equal(await p.evaluate(()=>dock.desk()),d);assert.equal(await p.locator(`#pathBar [data-step=${d}]`).getAttribute('aria-current'),'step')}
  assert(await p.locator('#pathBar [data-step=save]').isVisible());await p.click('#pathBar [data-step=maps]');await wait(300);await shot('view_path');ok('the steps open their desks')
  await choose('classic');assert.equal(await p.locator('#pathBar').isVisible(),false)
  // a smaller window
  await p.setViewportSize({width:1280,height:720});for(const v of['guide','dense','big','path']){await choose(v);const w=await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth);assert(w<=0,v+' at 1280×720');for(const s of CONTROLS){const r=await p.locator(s).first().boundingBox();assert(r&&r.y+r.height<=721&&r.x+r.width<=1281,`${s} out of sight in ${v} at 1280×720`)}}
  ok('the views fit 1280×720 too');await p.setViewportSize({width:1440,height:860})
  // the choice is kept, Ctrl+K finds the views
  await choose('guide');await p.reload();await p.waitForSelector('#grid td');assert.equal(await p.evaluate(()=>document.documentElement.dataset.view),'guide');await p.waitForFunction(r=>fileEdits.textContent===r,before.rev,{timeout:8000});ok('the view and the edits survive a restart')
  await p.keyboard.press('Control+k');await p.fill('#findText','Вид окна Крупный');await p.keyboard.press('Enter');await wait(250);assert.equal(await p.evaluate(()=>document.documentElement.dataset.view),'big');ok('Ctrl+K switches the view')
  await choose('classic');assert.equal(await p.evaluate(()=>localStorage.getItem('view')),'classic')
  assert.deepEqual(errors,[]);ok('no errors on the page')
 }finally{await b.close();srv.kill()}
 process.exit(0)
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
