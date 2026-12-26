// The sum of the steps must be the very spark and injection the factory program sent out: 405, 403, 400, with and without Zero Cal, through start, idle, load, full throttle, limiter and overrun.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),assert=require('node:assert/strict'),path=require('path'),ok=s=>console.log('PASS '+s)
;(async()=>{const srv=require('./server.cjs')(),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),b=await chromium.launch({channel:process.env.BROWSER_CHANNEL}),p=await b.newPage({viewport:{width:1366,height:800}}),errors=[];p.on('pageerror',e=>errors.push(e.message))
 const until=(f,a,ms=60000)=>p.waitForFunction(f,a,{timeout:ms})
 try{await p.goto(url);await p.waitForSelector('#grid td')
  for(const[id,baud,cold]of[['7951',0,20],['7951',31250,80],['403',0,80],['400',0,-10]]){
   if(id!=='7951'){await p.setInputFiles('#openFile',path.join(__dirname,'../../../firmware/blocks',id+'.bin'));await until(id=>document.body.dataset.block===id,id)}
   const r=await p.evaluate(async([baud,cold])=>{
    const set=(what,value)=>api('control',{what,value}),sleep=t=>new Promise(o=>setTimeout(o,t)),life=async s=>{const a=(await api('state')).frame?.t||0;while(((await api('state')).frame?.t||0)<a+s)await sleep(60)}
    await api(`ecu/start?coolant=${cold}&baud=${baud}`,{});await set('speed',5);await api('record?on=true',{});await life(12);await set('pedal',18);await set('load',45);await life(8);await set('pedal',100);await set('load',70);await life(8);await set('load',0);await life(4);await set('pedal',0);await life(8)
    const times=(await api('log')).map(r=>r[0]);await api('record?on=false',{});const get=async t=>(await(await fetch('/api/why?t='+t,{headers:{'X-Key':KEY}})).json()),l=[];for(const t of times)l.push(await get(t));await api('ecu/stop',{});return l},[baud,cold])
   const sp=r.filter(x=>x.spark).map(x=>x.spark),fu=r.filter(x=>x.fuel).map(x=>x.fuel),gap=l=>l.filter(s=>s.rows.some(r=>r.k==='gap')).length
   const ds=sp.map(s=>Math.abs(s.rows.reduce((a,r)=>a+(r.d||0),0)-s.value)),df=fu.filter(f=>!f.cut&&!f.rows.some(r=>r.k==='gap')).map(f=>Math.abs(f.rows.reduce((a,r)=>r.x!==undefined&&r.x!==null?a*r.x:a+(r.ms||0),0)-f.value)/f.value)
   assert(sp.length>300&&fu.length>300,`${sp.length} ${fu.length}`);assert(Math.max(...ds)<.01,'spark '+Math.max(...ds))
   const names=new Set([...sp,...fu].flatMap(s=>s.rows.map(r=>r.k+(r.id||''))))
   assert(gap(sp)===0&&gap(fu)===0,`${id}: not understood, spark ${gap(sp)} fuel ${gap(fu)}`);assert(Math.max(...df)<.004,'injection '+Math.max(...df));assert(names.has('map58')&&names.has('map57')&&names.has('map27')&&names.has('cut'),[...names].join())
   ok(`${id}${baud?' Zero Cal':''}: ${sp.length} sparks add up exactly, ${fu.length} injections within ${(Math.max(...df)*100).toFixed(1)} %, nothing left unexplained`)
  }
  // the panel itself: live, a step opens its table on the cells, a moment of the running journal, a moment of the recording, another block
  await p.setInputFiles('#openFile',path.join(__dirname,'../../../firmware/7951/7951.bin'));await until(()=>document.body.dataset.block==='7951');await p.keyboard.press('Control+9');await p.waitForSelector('#whyNote:not([hidden])');assert.match(await p.textContent('#whyNote'),/Запустите мотор на стенде/)
  await p.evaluate(async()=>{await api('ecu/start?coolant=85&baud=0',{});await api('record?on=true',{})});await until(()=>state.frame?.rpm>600&&!state.frame.cranking);await p.evaluate(async()=>{for(const[what,value]of[['pedal',22],['load',60]])await api('control',{what,value})});await p.waitForTimeout(5000)
  const big=()=>p.evaluate(()=>[...document.querySelectorAll('.whyTop strong')].map(x=>parseFloat(x.textContent.replace('−','-').replace(',','.')))),sum=()=>p.evaluate(()=>[...document.querySelectorAll('#whySpark .whyRow output')].reduce((a,x)=>a+parseFloat(x.textContent.replace('−','-').replace(',','.')),0))
  const[deg,ms]=await big();assert(deg>5&&deg<50&&ms>1&&ms<30,deg+' '+ms);assert(Math.abs(await sum()-deg)<.8);ok('the panel shows the spark and the injection of now, the rows add up to the big number')
  await p.locator('#whySpark .whyRow .link').first().click();const chosen=await p.evaluate(()=>({t:map.title,n:(Math.abs(sel.r1-sel.r0)+1)*(Math.abs(sel.c1-sel.c0)+1)}));assert(/^Угол зажигания: (обычная|полный)/.test(chosen.t)&&chosen.n<=4&&chosen.n>1,JSON.stringify(chosen));ok('a step opens its table on the cells the ECU reads')
  const box=await p.locator('#chart').boundingBox();await p.mouse.click(box.x+box.width*.5,box.y+20);await until(()=>/Выбранный момент/.test($('whyWhen').textContent));const held=await big();await p.waitForTimeout(900);assert.deepEqual(await big(),held);await p.click('#whyLive');await until(()=>/Сейчас/.test($('whyWhen').textContent));ok('a click in the running journal holds that moment, the button goes back to now')
  await p.evaluate(()=>api('control',{what:'pedal',value:0}));await p.waitForTimeout(1500);await p.evaluate(()=>api('record?on=false',{}));await until(()=>!journal.live());await p.evaluate(()=>api('ecu/stop',{}));await until(()=>state.source==='none')
  const t=await p.evaluate(()=>{const d=journal.data(),i=d.findIndex(r=>r[5]>20&&r[1]>2500)+20;replay.seek(d[i][0]);return d[i]});await until(()=>/с записи/.test($('whyWhen').textContent)&&!$('whyBox').hidden);await p.waitForTimeout(400);assert(Math.abs((await big())[0]-t[4])<1.6,(await big())+' '+t[4]);ok('a moment of the recording is explained with the engine off')
  await p.evaluate(()=>replay.stop());await p.setInputFiles('#openFile',path.join(__dirname,'../../../firmware/blocks/413.bin'));await until(()=>document.body.dataset.block==='413');await until(()=>/405, 403 и 400/.test($('whyNote').textContent));ok('a block without this explanation says so')
  assert.deepEqual(errors,[])
 }finally{await b.close();srv.kill()}})().catch(e=>{console.error('FAIL',e);process.exit(1)})
