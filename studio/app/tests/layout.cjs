// The frame of the window: source switch, pages that need an engine, map lists, drop-down panels, window sizes.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),{spawn}=require('child_process'),assert=require('assert'),path=require('path'),shots=process.env.SHOTS
;(async()=>{
 const srv=spawn('dotnet',[path.join(__dirname,'../Headless/bin/Release/net8.0/MotronicApp.Headless.dll')]),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim())))
 const b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:860},acceptDownloads:true}),errors=[];p.on('pageerror',e=>errors.push(e.message))
 const ok=t=>console.log('PASS',t),wait=t=>p.waitForTimeout(t),vis=s=>p.locator(s).isVisible(),shot=n=>shots&&p.screenshot({path:`${shots}/${n}.png`})
 const running=()=>p.waitForFunction(()=>state.source==='virtual'&&state.frame?.rpm>600&&!state.frame.start,null,{timeout:30000})
 try{
  await p.goto(url);await p.waitForSelector('#grid td');await p.waitForFunction(()=>state.source)
  assert.deepEqual([await vis('#fileOn'),await vis('#benchOff'),await vis('#carOff'),await vis('#gauges'),await vis('#hw')],[true,false,false,false,false]);ok('a new user starts with the file: no engine controls, no empty gauges');await shot('l_file')
  await p.click('[data-page=auto]');assert(await vis('#noPage')&&!(await vis('#auto')));await shot('l_gate');await p.click('#noPage button');await running();await p.waitForSelector("#auto",{state:"visible"});assert(await vis('#aGo')&&!(await vis('#noPage')));assert.equal(await p.getAttribute('[data-src=bench]','aria-pressed'),'true');ok('a page that needs an engine explains it and starts the bench in one click')
  // lists: working now, favourites
  await p.click('[data-page=tune]');await p.click('[data-list=live]');await wait(1500);const live=await p.evaluate(()=>[mapList.querySelectorAll('.map').length,maps.filter(using).length]);assert(live[0]>10&&live[0]===live[1],live);ok(`list of maps in use: ${live[0]}`);await shot('l_live')
  await p.click('[data-list=fav]');assert.equal(await p.locator('#mapList .map').count(),0);await p.click('#star');await p.evaluate(()=>pick(maps.find(m=>m.id===58)));await p.click('#star');assert.equal(await p.locator('#mapList .map').count(),2)
  await p.reload();await p.waitForSelector('#mapList .map');assert.equal(await p.locator('#mapList .map').count(),2);await p.click('#star');assert.equal(await p.locator('#mapList .map').count(),1);ok('favourites survive a restart');await p.fill('#search','катуш');assert(await p.locator('#mapList .map').count()>0);await p.fill('#search','');await p.click('[data-list=all]')
  await p.waitForFunction(()=>source==='bench'&&state.source==='virtual');assert(await vis('#pedal'));ok('after a reload the running bench is picked up')
  // drop-down panels
  await p.click('#hw summary');assert(await vis('#injectors'));await p.keyboard.press('Escape');assert(!(await vis('#injectors')));await p.click('#timeBox summary');await p.selectOption('#speed','5');await p.click('#mapTitle');assert(!(await vis('#speed')));await wait(600);assert.equal(await p.evaluate(()=>state.bench.speed),5);ok('drop-down panels open, work and close')
  // one row at the usual sizes, never wider than the window; the table keeps its place
  for(const[w,h,rows]of[[1440,860,1],[1326,708,1],[1020,640,2]]){await p.setViewportSize({width:w,height:h});await wait(300);const m=await p.evaluate(()=>[document.documentElement.scrollWidth-innerWidth,document.getElementById('source').offsetHeight,gridWrap.clientHeight]);assert(m[0]<=0&&m[1]<=rows*48+14&&m[2]>=170,[w,m].join());await shot('l_'+w);ok(`${w}×${h}: source bar ${m[1]} px, table ${m[2]} px`)}
  // the switch turns the engine off
  await p.click('[data-src=file]');await p.waitForFunction(()=>state.source==='none');await wait(500);assert.deepEqual([await p.evaluate(()=>source),await vis('#gauges'),await vis('#fileOn')],['file',false,true]);await p.click('[data-src=car]');await p.waitForSelector('#carGo');assert((await p.locator('#carOff').innerText()).includes('Только чтение'));ok('the switch stops the engine and shows the car connection')
  // keyboard: save from anywhere
  const[d]=await Promise.all([p.waitForEvent('download'),p.keyboard.press('Control+s')]);assert(require('fs').statSync(await d.path()).size===32768,d.suggestedFilename());ok('Ctrl+S saves the file for the chip')
  assert.deepEqual(errors,[])
 }finally{await b.close();srv.kill()}
 process.exit(0)
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
