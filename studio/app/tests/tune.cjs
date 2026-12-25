// AutoTune on the bench, faster than real time: finds the cause of the error, fixes injectors, a foreign MAF curve, and works from the stock sensor.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),{spawn}=require('child_process'),path=require('path'),assert=require('assert/strict'),shots=process.env.SHOTS,ok=t=>console.log('PASS',t)
const dll=path.join(__dirname,'../Headless/bin/Release/net8.0/MotronicApp.Headless.dll'),wait=t=>new Promise(r=>setTimeout(r,t))
async function bench(name,parts,opts,runs,check,fw='0'){
 const srv=spawn('dotnet',[dll],{env:{...process.env,MOTRONIC_FAST:'1'}});try{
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
  ()=>bench('injectors +25%, wideband',{injectors:1.25,lambda:1},{goal:'injectors'},2,s=>{assert.equal(s[0].cause,'injectors');assert(Math.abs(s[0].fuel.next-.8)<.03);assert.equal(s[1].cause,'none');assert(err(s[1])<2,err(s[1]))}),
  ()=>bench('MAF with another curve, wideband',{'maf-shape':.15,lambda:1},{goal:'maf'},2,s=>{assert.equal(s[0].cause,'maf');assert(err(s[0])>8);assert(err(s[1])<3,err(s[1]))}),
  ()=>bench('injectors -15%, stock sensor',{injectors:.85},{goal:'injectors',sensor:'narrow'},2,s=>{assert.equal(s[0].cause,'injectors');assert(Math.abs(s[0].fuel.next-1.18)<.04,s[0].fuel.next);assert.equal(s[1].cause,'none')}),
  ()=>bench('injectors +20%, stock sensor over Zero Cal R3 at 14400',{injectors:1.2},{goal:'injectors',sensor:'narrow'},2,s=>{assert.equal(s[0].cause,'injectors');assert(Math.abs(s[1].overall.factor-1)<.04,s[1].overall.factor)},'14400')]
 for(let i=0;i<jobs.length;i+=2)await Promise.all(jobs.slice(i,i+2).map(j=>j()))
 // the page itself
 const srv=spawn('dotnet',[dll],{env:{...process.env,MOTRONIC_FAST:'1'}}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:860}}),errors=[];p.on('pageerror',e=>errors.push(e.message))
 try{const shot=n=>shots&&p.screenshot({path:`${shots}/${n}.png`})
  await p.goto(url);await p.waitForSelector('#grid td');await p.click('[data-src=bench]');await p.selectOption('#fwMode','0');await p.evaluate(()=>api('bench',{what:'maf-shape',value:.15}));await p.evaluate(()=>api('bench',{what:'lambda',value:1}));await p.click('#start');await p.waitForFunction(()=>state.frame?.rpm>600&&!state.frame.start,null,{timeout:30000});await p.click('[data-page=auto]');await p.click('#aGo');await p.click('#drive');await p.waitForFunction(()=>tuneState.cause==='maf'&&!state.bench.drive,null,{timeout:240000});await shot('at_cause')
  await p.click('#aCause button');await p.waitForFunction(()=>!aMaf.hidden);await p.waitForTimeout(400);await shot('at_maf');await p.click('#aApply');await p.waitForFunction(()=>fileEdits.textContent!=='');await p.click('#aRevert');await p.waitForFunction(()=>fileEdits.textContent==='');ok('page: cause offered, one click switches to the MAF curve, apply and revert')
  await p.locator('[name=goal][value=injectors]').click();await p.waitForTimeout(500);await shot('at_inj');await p.setViewportSize({width:1100,height:680});await p.locator('[name=sensor][value=narrow]').click();await p.waitForTimeout(400);assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));await shot('at_small');assert.deepEqual(errors,[])
 }finally{await b.close();srv.kill()}
 process.exit(0)
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
