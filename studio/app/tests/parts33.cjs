// Another MAF on the V8 and on 413: the ZL01 in a housing the user measures must give the ECU the same load for the same air as the factory sensor. No injectors in this wizard: these programs have no plain multiplier of the fuel.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),path=require('path'),assert=require('assert/strict'),ids=(process.argv[2]||'404,484,413').split(',')
;(async()=>{
 const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:860}}),errors=[],wait=t=>p.waitForTimeout(t);p.on('pageerror',e=>errors.push(e.message))
 const secs=n=>p.evaluate(async n=>{const t=state.frame.t;while(state.frame.t<t+n)await new Promise(r=>setTimeout(r,30))},n)
 const drive=async()=>{await p.waitForFunction(()=>state.source==='virtual'&&state.frame?.rpm>600&&!state.frame.start,null,{timeout:40000});await secs(6);const o=[];for(const[a,c]of[[0,0],[16,60],[60,260]]){await p.evaluate(([a,c])=>api('control',{what:'pedal',value:a}).then(()=>api('control',{what:'load',value:c})),[a,c]);await secs(7);o.push(await p.evaluate(async()=>{let n=0,r=0,k=0,last=-1;const t=state.frame.t;while(state.frame.t<t+3){const f=state.frame;if(f.t!==last&&f.airGs>1){last=f.t;r+=f.loadMs;k+=f.airGs/f.rpm;n++}await new Promise(x=>setTimeout(x,20))}return r/k}))}
  await p.evaluate(()=>api('control',{what:'pedal',value:0}).then(()=>api('control',{what:'load',value:0})));await p.evaluate(()=>api('ecu/stop',{}));await p.waitForFunction(()=>state.source==='none');return o}
 try{
  await p.goto(url);await p.waitForSelector('#grid td')
  for(const id of ids){
   await p.setInputFiles('#openFile',path.join(__dirname,`../../../firmware/blocks/${id}.bin`));await p.waitForFunction(id=>document.body.dataset.block===id&&block.id===id,id);await p.evaluate(()=>api('bench/sensor',{name:'',curve:null}));await p.evaluate(()=>api('ecu/start?coolant=85&baud=0',{}));const stock=await drive()
   await p.evaluate(()=>{go('tune');pick(maps.find(m=>m.id===1000))});await p.click('#partsGo');assert(!await p.locator('#paInj').isVisible()&&!await p.locator('#paIn').isVisible());await p.selectOption('#paMaf','zl01');assert((await p.locator('#paErr').innerText()).includes('диаметры'),'the housing is asked for, not guessed');await p.fill('#paD2','85')
   assert(await p.evaluate(()=>Math.abs(+paTable.rows[1].cells[4].textContent-11.01*3.6*(85/61)**2)<1));assert.match(await p.locator('#paNotes').innerText(),/нет отдельного множителя топлива/)
   await p.evaluate(async()=>{const c=await api('state');window.wasRevision=c.file.revision});await p.click('#paBench');await p.waitForFunction(()=>state.bench.sensor&&changed(maps.find(m=>m.id===1000))>200);await p.evaluate(()=>api('ecu/start?coolant=85&baud=0',{}));const zl=await drive(),off=zl.map((x,i)=>(x/stock[i]-1)*100)
   for(const[i,x]of off.entries())assert(Math.abs(x)<5,`${id} point ${i}: load for the air ${off.map(x=>x.toFixed(1))} %`)
   await p.evaluate(()=>api('undo',{}).then(takeCal));assert.equal(await p.evaluate(()=>changed(maps.find(m=>m.id===1000))),0);console.log(`PASS ${id}: ZL01 in 85 mm, load for the same air as with the factory sensor: ${off.map(x=>x.toFixed(1)+' %').join(', ')}; one step back takes it out`)}
  assert.deepEqual(errors,[]);process.exitCode=0
 }catch(e){console.error('FAIL',e);process.exitCode=1}finally{await b.close();srv.kill();process.exit()}
})()
