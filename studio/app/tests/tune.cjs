// AutoTune on the bench, faster than real time: finds the cause of the error, fixes injectors, a foreign MAF curve, and works from the stock sensor.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),{spawn}=require('child_process'),path=require('path'),assert=require('assert/strict'),shots=process.env.SHOTS,ok=t=>console.log('PASS',t)
const dll=path.join(__dirname,'../Headless/bin/Release/net8.0/MotronicApp.Headless.dll'),wait=t=>new Promise(r=>setTimeout(r,t))
async function bench(name,parts,opts,runs,check,fw='0'){
 const srv=require('./server.cjs')({MOTRONIC_FAST:'1'});try{
  const url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1]
  const api=async(p,b)=>{const r=await fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':'application/json'},body:b===undefined?undefined:JSON.stringify(b)}),j=await r.json();if(!r.ok)throw Error(j.error);return j}
  for(const[what,value]of Object.entries(parts))await api('bench',{what,value})
  await api('ecu/start?coolant=82&baud='+fw,{});for(;;){await wait(200);const s=await api('state');if(s.error)throw Error(s.error);if(s.frame?.rpm>600&&!s.frame.start)break}await wait(1500)
  await api('tune/start',{idle:14.7,part:14.7,wot:12.8,auto:false,step:5,limit:25,...opts});const seen=[]
  for(let k=0;k<runs;k++){await api('control',{what:'drive',value:1});do await wait(300);while((await api('state')).bench.drive);const t=await api('tune');seen.push(t);if(k<runs-1&&t.ready){await api('tune/apply',{});await wait(1200)}}
  const s=await api('state');assert.equal(s.frame.resets,0);check(seen);const last=seen.at(-1);await api('tune/revert',{});assert.equal((await api('tune')).changed,false)
  ok(`${name}: cause "${seen[0].cause}", error ${((seen[0].overall.factor-1)*100).toFixed(1)}% ±${(seen[0].overall.spread*100).toFixed(1)} -> ${((last.overall.factor-1)*100).toFixed(1)}% ±${(last.overall.spread*100).toFixed(1)}`)
 }finally{srv.kill()}}
const err=t=>Math.max(...t.maf.error.filter((e,i)=>t.maf.data[i]>=1).map(Math.abs))
;(async()=>{
 const jobs=[
  ()=>bench('injectors +25%, wideband',{injectors:1.25,lambda:1},{goal:'injectors'},2,s=>{assert.equal(s[0].cause,'injectors');assert(Math.abs(s[0].fuel.next-.8)<.03);assert.equal(s[1].cause,'none');assert(err(s[1])<2.7,err(s[1]))}),
  ()=>bench('MAF with another curve, wideband',{'maf-shape':.15,lambda:1},{goal:'maf'},2,s=>{assert.equal(s[0].cause,'maf');assert(err(s[0])>8);assert(err(s[1])<3,err(s[1]))}),
  ()=>bench('injectors -15%, stock sensor',{injectors:.85},{goal:'injectors',sensor:'narrow'},2,s=>{assert.equal(s[0].cause,'injectors');assert(Math.abs(s[0].fuel.next-1.18)<.04,s[0].fuel.next);assert.equal(s[1].cause,'none')}),
  ()=>bench('injectors +20%, stock sensor over Full Online R3 at 14400',{injectors:1.2},{goal:'injectors',sensor:'narrow'},2,s=>{assert.equal(s[0].cause,'injectors');assert(Math.abs(s[1].overall.factor-1)<.04,s[1].overall.factor)},'14400')]
 for(let i=0;i<jobs.length;i+=2)await Promise.all(jobs.slice(i,i+2).map(j=>j()))
 // full-throttle pulls: the table is spoiled by 8 %, three pulls must find it although the gas reaches the sensor late; locked cells stay, a half is a half
 {const srv=require('./server.cjs')({MOTRONIC_FAST:'1'});try{
  const url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1]
  const api=async(p,b)=>{const r=await fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':'application/json'},body:b===undefined?undefined:JSON.stringify(b)}),j=await r.json();if(!r.ok)throw Error(j.error);return j}
  const ms=(await api('catalog')).maps,m=ms.find(x=>x.id===26),off=m.addr-Math.min(...ms.filter(x=>[25,26,27].includes(x.id)).map(x=>x.addr)),read=async()=>{const c=await api('cal');return[...Buffer.from(c.data,'hex').subarray(m.addr-c.start,m.addr-c.start+16)]}
  const was=await read(),bad=was.map((v,i)=>Math.round(v*(1+.08*Math.sin(i*1.1))));await api('write',{addr:m.addr,expected:Buffer.from(was).toString('hex'),next:Buffer.from(bad).toString('hex')})
  await api('bench',{what:'lambda',value:1});await api('ecu/start?coolant=82&baud=31250',{});for(;;){await wait(200);const s=await api('state');if(s.frame?.rpm>600&&!s.frame.start)break}await wait(800)
  const go=async(value,o)=>{await api('tune/start',{idle:14.7,part:14.7,wot:12.8,auto:false,step:5,limit:25,...o});await api('control',{what:'drive',value});do await wait(200);while((await api('state')).bench.drive);const t=await api('tune');return{t,T:t.tables.find(x=>x.id===26)}}
  const full=x=>x.T.data.map((d,i)=>d>=1?i:-1).filter(i=>i>=0),need=x=>full(x).map(i=>bad[i]*(1+x.T.error[i]/100)*m.scale.k)
  const off0=await go(2,{pull:false}),slow=await go(1,{}),pull=await go(2,{}),truth=need(slow).reduce((a,b)=>a+b)/need(slow).length,worst=Math.max(...need(pull).map(x=>Math.abs(x/truth-1)))
  assert(full(pull).length>=9,'cells '+full(pull).length);assert(full(off0).length<4,'without pulls '+full(off0).length);assert(worst<.045,'worst '+worst);ok(`full-throttle pulls: ${full(pull).length} cells, at most ${(worst*100).toFixed(1)}% from a steady measurement (the table was off by 8%)`)
  const c=full(pull),keep=c[2];await api('tune/lock',[off+keep]);await api('tune/apply?part=0.5',{});const half=await read();assert.equal(half[keep],bad[keep]);for(const i of c)if(i!==keep&&Math.abs(pull.T.error[i])>3)assert(Math.abs((half[i]/bad[i]-1)*100-pull.T.error[i]/2)<1.2,[i,half[i],bad[i],pull.T.error[i]].join());ok('a half is written, the locked cell stays')
 }finally{srv.kill()}}
 // the page itself
 const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:860}}),errors=[];p.on('pageerror',e=>errors.push(e.message))
 try{const shot=n=>shots&&p.screenshot({path:`${shots}/${n}.png`})
  await p.goto(url);await p.waitForSelector('#grid td');await p.click('[data-src=bench]');await p.selectOption('#fwMode','0');await p.evaluate(()=>api('bench',{what:'maf-shape',value:.15}));await p.evaluate(()=>api('bench',{what:'lambda',value:1}));await p.click('#start');await p.waitForFunction(()=>state.frame?.rpm>600&&!state.frame.start,null,{timeout:30000});await p.click('[data-page=auto]');await p.click('#aGo');await p.click('#drive');await p.waitForFunction(()=>tuneState.cause==='maf'&&!state.bench.drive,null,{timeout:240000});await shot('at_cause')
  await p.click('#aCause button');await p.waitForFunction(()=>!aMaf.hidden);await p.waitForTimeout(400);await shot('at_maf');await p.click('#aApply');await p.waitForFunction(()=>fileEdits.textContent!=='');await p.click('#aRevert');await p.waitForFunction(()=>fileEdits.textContent==='');ok('page: cause offered, one click switches to the MAF curve, apply and revert')
  await p.locator('[name=goal][value=tables]').click();await p.waitForTimeout(300);await p.locator('#aGrid td').nth(3).dblclick();await p.waitForFunction(()=>document.querySelectorAll('#aGrid td.locked').length===1);await p.locator('.autoTabs [data-t="26"]').click();await p.click('#aGo');await p.click('#aPulls');await p.waitForFunction(()=>/Разгон/.test(aStatus.textContent),null,{timeout:20000});await p.waitForFunction(()=>!state.bench.drive,null,{timeout:60000});await p.waitForTimeout(300);await shot('at_pull');assert(await p.evaluate(()=>tuneState.tables.find(t=>t.id===26).data.filter(x=>x>=1).length>=9));ok('page: lock by a click, pulls by a button');await p.click('#aGo');await p.waitForFunction(()=>!tuneState.on);await p.locator('[name=goal][value=injectors]').click();await p.waitForTimeout(500);await shot('at_inj');await p.setViewportSize({width:1100,height:680});await p.locator('[name=sensor][value=narrow]').click();await p.waitForTimeout(400);assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));await shot('at_small');assert.deepEqual(errors,[])
 }finally{await b.close();srv.kill()}
 process.exit(0)
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
