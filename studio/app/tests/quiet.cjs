// The quiet window: what is not needed now is not shown. Tools for cells come with a selection, an empty journal offers three ways to a recording, the buttons of a panel wait for the mouse,
// and no desk of any view grows back to a wall of buttons: they are counted. SHOTS: a picture of every step.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),assert=require('assert/strict'),shots=process.env.SHOTS
;(async()=>{
 const srv=require('./server.cjs')(),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim())))
 const b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1366,height:768}}),errors=[];p.on('pageerror',e=>errors.push(e.message))
 const ok=t=>console.log('PASS',t),wait=t=>p.waitForTimeout(t),vis=s=>p.locator(s).first().isVisible(),hit=(s,o)=>p.locator(s).first().click(o),td=(r,c)=>`#grid td[data-r="${r}"][data-c="${c}"]`,cell=(r,c)=>p.locator(td(r,c)).textContent(),shot=n=>shots&&p.screenshot({path:`${shots}/quiet_${n}.png`})
 // what the user can press at this moment: on the screen, not under something else, not see-through
 const count=()=>p.evaluate(()=>[...document.querySelectorAll('button,select,input,summary,a[href]')].filter(e=>{const r=e.getBoundingClientRect(),s=getComputedStyle(e);if(r.width<2||r.height<2||r.bottom<0||r.top>innerHeight||r.right<0||r.left>innerWidth||s.visibility!=='visible'||+s.opacity===0)return false
  const t=document.elementFromPoint(Math.min(innerWidth-1,Math.max(0,r.left+r.width/2)),Math.min(innerHeight-1,Math.max(0,r.top+r.height/2)));return!!t&&(e===t||e.contains(t)||t.contains(e))}).length)
 try{
  await p.goto(url);await p.waitForSelector('#grid td');await p.waitForFunction(()=>state.source);await p.evaluate(()=>pick(maps.find(m=>m.id===27)));await p.mouse.move(700,765);await wait(300)
  // a map only opened
  assert.deepEqual([await vis('#cellBar'),await vis('#hint'),await vis('#undo'),await vis('#listMode'),await vis('#follow')],[false,true,false,false,false]);const y0=(await p.locator('#grid').boundingBox()).height
  await hit(td(3,3));assert.deepEqual([await vis('#cellBar'),await vis('#hint'),await vis('#cellBar [data-op=smooth]'),await vis('#cellSet')],[true,false,false,false]);assert.equal(await p.locator('#cellCount').textContent(),'1 ячейка');assert.equal((await p.locator('#grid').boundingBox()).height,y0,'the table does not move when the tools come')
  await hit(td(5,4),{modifiers:['Shift']});assert.equal(await p.locator('#cellCount').textContent(),'6 ячеек');assert(await vis('#cellBar [data-op=smooth]'));await p.locator('#setValue').fill('5%');assert(await vis('#cellSet'));const was=+(await cell(4,4));await hit('#cellSet');await p.waitForFunction(()=>fileEdits.textContent.includes('6'));assert(+(await cell(4,4))>was);await p.waitForSelector('#undo',{state:'visible'});await shot('sel')
  await hit('#cellMore summary');await hit('#cellMore [data-op=revert]');await p.waitForFunction(()=>!fileEdits.textContent);assert.equal(await vis('#cellMore [data-op=revert]'),false);ok('tools come with a selection, the table stays where it was, the menu closes after a choice')
  // the right button: inside the selection it stays, outside it moves
  await hit(td(4,3),{button:'right'});assert(await vis('#cellMenu'));assert.equal(await p.evaluate(()=>[sel.r0,sel.c0,sel.r1,sel.c1].join()),'3,3,5,4');await shot('menu');await p.locator('#cellMenu button',{hasText:'Увеличить'}).click();await p.waitForFunction(()=>fileEdits.textContent.includes('6'));assert.equal(await vis('#cellMenu'),false)
  await hit(td(9,9),{button:'right'});assert.equal(await p.evaluate(()=>[sel.r0,sel.c0,sel.r1,sel.c1].join()),'9,9,9,9');assert.equal(await p.locator('#cellMenu button',{hasText:'Сгладить'}).count(),0);await p.keyboard.press('Escape');assert.equal(await vis('#cellMenu'),false);await p.keyboard.press('+');await p.waitForFunction(()=>fileEdits.textContent.includes('7'));ok('the same tools under the right button, the keys work as before')
  // another map: its tools wait again, a map come back to keeps its cells
  await p.evaluate(()=>pick(maps.find(m=>m.id===58)));assert.equal(await vis('#cellBar'),false);await p.evaluate(()=>pick(maps.find(m=>m.id===27)));assert(await vis('#cellBar'))
  // how a table is shown: chosen in one menu, seen and taken back without it
  await hit('#mapMore summary');await p.locator('#diff').click();await p.keyboard.press('Escape');assert(await vis('#axisOn button'));await hit('#axisOn button');assert.equal(await vis('#axisOn button'),false);assert.equal(await p.evaluate(()=>diffMode),false);ok('the switched-on difference is seen and goes with one click')
  // the buttons of a panel
  const see=id=>p.evaluate(id=>+getComputedStyle(document.querySelector(`.grp:has([data-tab=${id}]) .pbar>button`)).opacity,id);await p.locator('#cellInfo').hover();await wait(60);assert.equal(await see('cell'),1);assert.equal(await see('surface'),0);await p.locator('[data-tab=surface]').dblclick();assert.equal(await p.locator('.pbar>button.back').count(),1);await p.mouse.move(700,765);await wait(60);assert.equal(await see('surface'),1,'the way back from a full panel is always seen');await hit('.pbar>button.back')
  // one menu for the window, its panels and its colours
  await hit('#viewBox summary');for(const[t,s]of[['addMenu','[data-add=log]'],['lookMenu','#looks .look'],['viewMenu','[data-view-kind=dense]']]){await hit(`[data-vt=${t}]`);assert(await vis(s),t)}await p.keyboard.press('Escape');ok('buttons of a panel come under the mouse; one menu for the window, the panels and the colours')
  // an empty journal and an empty analysis
  await hit('[data-part=record]');await wait(500);assert.deepEqual(await p.locator('#log button:visible').allTextContents(),['Открыть запись…','Запустить стенд','Подключить машину']);await shot('empty');await hit('#deskSubs [data-desk=study]');await wait(500);assert.equal(await p.locator('#study button:visible').count(),0)
  // no desk of any view is a wall of buttons
  await p.mouse.move(700,765);for(const v of['dense','guide','big','path','ws','classic']){await p.evaluate(v=>viewSet(v),v);await wait(250);const n=[];for(const d of await p.evaluate(()=>dock.desks().map(d=>d.id))){await p.evaluate(d=>dock.use(d),d);await wait(300);n.push([d,await count()])}
   const top=n.reduce((a,x)=>x[1]>a[1]?x:a);assert(top[1]<=60,v+' '+n.join(' '));console.log(`  ${v}: ${n.map(x=>x.join(' ')).join(', ')}`)}ok('every desk of the six views: at most 60 things to press at 1366×768')
  // started from the empty journal; the menus lie over the charts
  await p.evaluate(()=>dock.use('record'));await wait(400);await p.locator('#logNone button',{hasText:'Запустить стенд'}).click();await p.waitForFunction(()=>state.frame?.rpm>600,null,{timeout:40000});await wait(600);assert(await vis('#rec')&&!(await vis('#logNone')));const few=await p.locator('#logCh button:visible').count();await hit('#logChAll');const all=await p.locator('#logCh button:visible').count();assert(all>few,few+' '+all);await hit('#logChAll')
  await hit('#rec');await wait(2500);await hit('#rec');await p.waitForFunction(()=>logA.value!=='live');await hit('#logDo summary');const over=await p.evaluate(()=>{const r=csv.getBoundingClientRect();return document.elementFromPoint(r.left+r.width/2,r.top+r.height/2)===csv});assert(over,'a menu is under the chart');await shot('do');await p.keyboard.press('Escape');ok('the bench starts from the empty journal, what to do with a recording lies in one menu over the chart')
  assert.deepEqual(errors,[]);ok('no page errors')
 }catch(e){await p.screenshot({path:'/tmp/quiet_fail.png'}).catch(()=>{});console.error('FAIL',e);process.exitCode=1}finally{await b.close();srv.kill()}
})()
