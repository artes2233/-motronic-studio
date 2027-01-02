// The workshop page in a real browser: every one of the 34 DME31 functions against the 7951 code on the bench.
// Usage: node diag.cjs   (SHOTS=<folder> saves screenshots). No COM port is opened.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),{spawn}=require('child_process'),path=require('path'),assert=require('assert/strict')
const ok=t=>console.log('PASS',t),shots=process.env.SHOTS
;(async()=>{
 const srv=require('./server.cjs')(),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim())))
 const b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:860}}),errors=[];p.on('pageerror',e=>errors.push(e.message));p.on('console',m=>m.type()==='error'&&errors.push(m.text()))
 const wait=t=>p.waitForTimeout(t),shot=n=>shots&&p.screenshot({path:`${shots}/${n}.png`}),panel=async n=>{await p.click(`[data-panel=${n}]`);await wait(60)}
 const idle=()=>p.waitForFunction(()=>diagInfo.textContent!=='Опрашиваю ЭБУ…'&&![...document.querySelectorAll('#toast.show')].length,null,{timeout:60000}),press=async l=>{await (typeof l==='string'?p.locator(l):l).click();await wait(60);await idle()}
 const row=n=>p.locator(`#jobs [data-job="${n}"]`),answer=n=>row(n).locator('xpath=ancestor::tr/td[last()]').textContent(),frame=()=>p.evaluate(()=>state.frame),done={}
 const run=async n=>{const btn=row(n);await btn.click();if(n===8||n===32)await btn.click();await wait(80);await idle();return done[n]=await answer(n)}
 try{
  await p.goto(url);await p.waitForSelector('#grid td');await p.click('[data-page=diag]');await shot('dg_off')
  // Full Online owns the line: the page says so and offers the way out
  await p.click('[data-src=bench]');await p.selectOption('#fwMode','14400');await p.click('#start');await p.waitForFunction(()=>state.link&&state.frame?.rpm>500,null,{timeout:30000});assert((await p.locator('#dgWhy').textContent()).includes('Full Online'));await shot('dg_zc')
  await p.click('#dgIgn');await p.waitForFunction(()=>state.source==='virtual'&&!state.link&&state.frame&&state.frame.rpm<1);ok('Full Online hands the line over: ignition off and on, stock program')
  await p.click('[data-panel=ident]');await p.locator('#diagPanel button.primary').click();await idle();const id=await p.locator('#identTable').innerText();assert(id.includes('0261200405')&&id.includes('1267357951')&&id.includes('1740352'),id);await shot('dg_ident');ok('ident '+id.replace(/\s+/g,' '))
  // engine off: everything a workshop does with the ignition on
  await panel('all');for(const n of[1,2,3,4,5,6,7,18,19,20,21,22,23,24,25,26,27,28,29,34]){const a=await run(n);assert(a&&!a.includes('Нет ответа')&&!a.includes('отказал'),n+': '+a+' '+await p.locator('#toast').textContent())}
  const outs={};for(let n=9;n<=17;n++){const was=(await frame()).out;const a=await run(n);assert(!a.includes('отказал')&&!a.includes('Нет ответа'),n+': '+a);const seen=[];for(let i=0;i<14;i++){await wait(110);seen.push((await frame()).out)}outs[n]={was,seen}}
  const mask={9:254,10:239,11:251,12:223,13:253,14:247};for(const n in mask){const o=outs[n];assert.equal(o.seen.at(-1)[3],o.was[3]+1);assert.equal(o.seen.at(-1)[4],mask[n],'injector '+(n-8))}ok('six injector tests: exactly one pulse each, each on its own output')
  const set=(n,i)=>[...new Set(outs[n].seen.map(o=>o[i]))].sort((a,b)=>a-b);assert.deepEqual(set(15,1),[0,255]);assert.deepEqual(set(16,0),[10,90]);assert.deepEqual(set(17,2),[0,1]);ok('purge valve, idle valve (10/90 %) and lambda heater really switch')
  await shot('dg_all');await p.waitForFunction(()=>state.diag,null,{timeout:5000});await wait(4000);assert.equal(await p.evaluate(()=>state.diag),true);ok('session stays open like with DIS')
  done[30]=await run(30);assert(done[30].includes('вариант с лямбда-зондом'));ok('CO is refused by the stock lambda version, with the reason')
  await run(33);await p.waitForFunction(()=>!state.diag,null,{timeout:5000});ok('session closed by function 33')
  await panel('parts');await press(p.locator('#actuators [data-job="16"]'));await wait(700);await shot('dg_parts')
  // memory
  await panel('memory');await p.selectOption('#memKind','4');await p.fill('#memAddr','F0FC');await p.fill('#memLen','16');await press(p.locator('#diagPanel button.primary'));const mem=await p.locator('#memOut').textContent()+' | '+await p.locator('#toast').textContent();assert(mem.includes('CD 10 05 08 0A 0C'),mem);await p.selectOption('#memKind','3');await p.fill('#memAddr','4642');await p.fill('#memLen','2');await press(p.locator('#diagPanel button.primary'));assert((await p.locator('#memOut').textContent()).startsWith('Адрес 4642:'));ok('memory read, external RAM by its real address')
  // engine running: live data, refusals, CO without lambda sensor
  await p.click('#dgCrank');await p.waitForFunction(()=>state.frame.rpm>600&&!state.frame.start,null,{timeout:30000});await wait(4000)
  await panel('live');await wait(7000);const live=await p.locator('#live').innerText(),rpm=parseFloat(live.match(/Обороты\s+(\d+)/)?.[1]);assert(Math.abs(rpm-(await frame()).rpm)<150&&!live.includes('нет ответа')&&!live.includes('—'),live);await shot('dg_live');ok('live readings '+live.replace(/\s+/g,' ').slice(0,120))
  await panel('inputs');await press(p.locator('#diagPanel button.primary'));assert((await p.locator('#inputs').innerText()).match(/холостой ход\)\s+да/));ok('inputs: idle switch seen')
  await panel('all');assert((await run(9)).includes('заглушите мотор'));ok('actuator test refused with the engine running')
  await panel('co');await p.click('#coWhy button');await p.waitForFunction(()=>!coTools.hidden);await press(p.locator('#coTools button.primary'));assert((await p.locator('#coRes').textContent()).includes('Поправка 0, свободно ячеек 49'))
  await p.click('#hw summary');await p.click('#lambda');await wait(6000);const afr=(await frame()).wide;await p.evaluate(()=>{coVal.value=144;coVal.dispatchEvent(new Event('input'))});await press(p.locator('#coTools button',{hasText:'Применить'}));done[31]=await p.locator('#coRes').textContent();assert(done[31].includes('принята'),done[31]);await wait(6000);const rich=(await frame()).wide;assert(rich<afr-.3,`${afr} -> ${rich}`);await shot('dg_co');ok(`CO +16: idle mixture ${afr.toFixed(1)} -> ${rich.toFixed(1)}`)
  await p.click('#dgKill');await wait(2500);await p.click('#coBurn');await p.click('#coBurn');await idle();done[32]=await p.locator('#coRes').textContent();assert(done[32].includes('напряжение программирования'),done[32]);ok('CO programming attempted by the ECU, cell not burnt without programming voltage')
  await p.click('#coWhy button');await wait(300);assert.equal(await p.locator('#fileEdits').textContent(),'');await p.click('#hw summary');await p.click('#lambda');await p.keyboard.press('Escape')
  // faults: unplugged and plugged back
  await panel('breaks');await p.check('#brk-tps');await p.click('#dgCrank');await p.waitForFunction(()=>state.frame.rpm>600,null,{timeout:30000});await wait(9000);await panel('faults');await press('#check');let f=await p.locator('#dtc').innerText();assert(f.includes('Датчик положения дросселя')&&f.includes('есть сейчас')&&f.includes('об/мин'),f);await shot('dg_faults')
  await panel('breaks');await p.uncheck('#brk-tps');await wait(7000);await panel('faults');await press('#check');f=await p.locator('#dtc').innerText();assert(f.includes('была раньше'),f)
  await p.click('#clearDtc');await p.click('#clearDtc');await wait(80);await idle();done[8]='ok';assert(!(await p.locator('#dtc').innerText()).includes('дросселя'));ok('fault: present, then stored, then erased')
  // only a list read to its end may say "no faults": the same page with answers that were cut, refused or of an unknown kind
  let told;await p.route('**/api/job/7*',r=>r.fulfill({json:{id:7,status:told[0],raw:'status='+told[0]+told[1],ident:[],owner:new URL(r.request().url()).searchParams.get('owner')}}))
  for(const[t,none]of[[['READ',' payload='],1],[['READ',' payload=00 raw=03'],1],[['READ',' payload=0c2110'],0],[['READ',' payload=0c21102030ff'],0],[['READ',''],0],[['UNAVAILABLE',' reason=INCOMPLETE payload_so_far=0c21102030'],0],[['UNAVAILABLE',''],0],[['NAK_0x0A',' raw=04010a03'],0]]){
   told=t;await press('#check');const a=await p.locator('#dtc').innerText();assert(none?a.includes('Ошибок нет: ЭБУ ответил'):a.includes('Это не значит, что ошибок нет')&&!a.includes('память пуста'),t+' → '+a)}
  await p.unroute('**/api/job/7*');ok('an answer that is cut, refused or unknown is never shown as "no faults"')
  await p.route('**/api/job/27*',r=>r.fulfill({json:{id:27,status:'READ',raw:'status=READ S_LL=1 S_VL=0',ident:[],owner:new URL(r.request().url()).searchParams.get('owner')}}));await panel('inputs');await press(p.locator('#diagPanel button.primary'));const said=await p.locator('#inputs').innerText();assert(/холостой ход\)\s+да/.test(said)&&/Полный газ\s+нет/.test(said)&&/кондиционера\s+ЭБУ не сообщил/.test(said),said);await p.unroute('**/api/job/27*');ok('an input the ECU did not name is not shown as "no"')
  const missing=[...Array(34).keys()].map(i=>i+1).filter(n=>!done[n]);assert.deepEqual(missing,[]);ok('all 34 functions exercised');await p.click('#wireBox summary');await shot('dg_wire')
  for(const w of[1100])await p.setViewportSize({width:w,height:680});await p.click('#theme');await p.click('#looks [data-theme=light]');await p.keyboard.press('Escape');await wait(300);assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));await shot('dg_small');assert.equal((await frame()).resets>=0,true);assert.deepEqual(errors.filter(e=>!e.includes('400')),[]);ok('no page errors')
 }finally{await b.close();srv.kill()}
 process.exit(0)
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
