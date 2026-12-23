'use strict';
// Opt-in for a freshly launched trusted Windows StudioHost in an isolated bench only.
// Verifies virtual observations, not real engine behavior. No writes, transport or physical connection.
const assert=require('node:assert/strict'),fs=require('node:fs/promises')
const {Receipt}=require('./native_acceptance_receipt.cjs')
const hz=12000000, delay=ms=>new Promise(r=>setTimeout(r,ms))
const permitted=/^(?:state|startfrost|start|(?:crank|stop)\/[a-f0-9]{32}|inputs\/[a-f0-9]{32}\/0\/(?:11|28)\/20\/0)$/
const csvNumber=(v,label)=>{assert.ok(v!==''&&Number.isFinite(+v),'missing '+label);return +v}
function inspectCsv(content,run,check){
 const [header,...lines]=content.trim().split(/\r?\n/),keys=header.replace(/^\ufeff/,'').split(',')
 const required=['run_id','slot','tick','model_rpm','pedal_pct','manual_load_pct','air_C','model_ect_C','RAM_CD_decimal','model_starter','model_holdRpm']
 assert.ok(required.every(k=>keys.includes(k)),'incomplete VM CSV')
 const rows=lines.map(r=>{const a=r.split(',');assert.equal(a.length,keys.length);return Object.fromEntries(keys.map((k,i)=>[k,a[i]]))})
 assert.ok(rows.length>=2&&rows.every((r,i)=>r.run_id===run&&(!i||+r.slot>+rows[i-1].slot)),'foreign run or unordered CSV')
 for(const r of rows)for(const k of required.slice(1))csvNumber(r[k],k)
 assert.ok(rows.some(check),'export does not show applied inputs')
 return {rows:rows.length,firstSlot:+rows[0].slot,lastSlot:+rows.at(-1).slot}
}
async function main(){
 assert.equal(process.platform,'win32','NOT_RUN: requires trusted Windows StudioHost')
 const host=process.argv[2]??''
 assert.match(host,/^http:\/\/127\.0\.0\.1:[1-9][0-9]{0,4}\/$/,'Pass a trusted native StudioHost bound to loopback')
 const {chromium}=require('playwright-core'),browser=await chromium.launch({channel:'msedge',headless:true})
 let active=null,pending=Promise.resolve(),failure=null,startedStop=false,idle=false,stopButton
 const incidents=[],seenStart=[],ctx=await browser.newContext({acceptDownloads:true,viewport:{width:1440,height:960}})
 try{
  await ctx.route('**/*',route=>{
   const req=route.request(),u=new URL(req.url())
   if(u.origin!==new URL(host).origin||req.method()==='POST'&&(!u.pathname.startsWith('/api/')||!permitted.test(u.pathname.slice(5))))return route.abort()
   return route.continue()
  })
  const page=await ctx.newPage()
  const engine=page.locator('.engineShell'),b=name=>engine.getByRole('button',{name,exact:true})
  stopButton=b('Стоп')
  page.on('pageerror',e=>incidents.push(e.message))
  page.on('response',resp=>{
   const req=resp.request(),url=new URL(resp.url())
   if(req.method()!=='POST'||!url.pathname.startsWith('/api/'))return
   const op=url.pathname.slice(5),session=active,offRequested=startedStop
   pending=pending.then(async()=>{
    assert.match(op,permitted,'unexpected operation')
    assert.ok(resp.ok(),'native request failed: '+op)
    const v=await resp.json()
    if(!session){assert.equal(v.run,null,'launch a fresh StudioHost first');idle=true;return}
    if(op==='startfrost'||op==='start'){seenStart.push(op);session.opened=true}
    if(!session.opened||session.receipt.off)return
    assert.ok(!v.done||offRequested,'native run ended unexpectedly')
    const old=session.receipt.last;session.receipt.update(v)
    const f=session.receipt.last
    if(f&&f!==old){
     if(session.cold&&v.prestart?.phase==='APPLIED_AT_REST'){
      assert.equal(v.prestart.run,v.run);assert.equal(v.prestart.slot,f.slot)
      assert.equal(v.prestart.requestedCoolantC,-20);assert.equal(v.prestart.requestedIntakeC,-20)
      assert.equal(f.ect,-20);assert.equal(f.air,-20);assert.equal(f.rpm,0)
      assert.equal(f.rpmEvidence.raw,0);assert.equal(f.model.starter,false);session.atRest=true
     }
     assert.equal(f.model.holdRpm,0,'an imposed RPM target invalidates this test');assert.equal(f.pedal,0)
     session.rows.push({slot:f.slot,at:f.nativeTick,rpm:f.rpm,cd:f.rpmEvidence.raw*40,
      starter:f.model.starter,running:f.model.running,brake:f.model.brakeNm,load:f.load})
    }
   }).catch(e=>{failure??=e})
  })
  const until=async(pred,label,ms=25000)=>{
   for(const end=Date.now()+ms;Date.now()<end;){await pending;if(failure)throw failure;if(await pred())return;await delay(70)}
   throw Error('Timeout: '+label)
  }
  await page.goto(host)
  await until(()=>idle,'fresh host')
  await page.getByRole('button',{name:'Виртуальный стенд',exact:true}).click()
  const starter=engine.getByRole('button',{name:/^↻ Стартер/})
  const open=(cold,prior)=>{startedStop=false;return active={cold,receipt:new Receipt(prior),rows:[],opened:false,atRest:false}}
  const stop=async()=>{
   startedStop=true
   await stopButton.click()
   await until(()=>!!active.receipt.off,'worker OFF receipt')
   await until(async()=>await engine.locator('[data-id="ecu-rpm"] b').innerText()==='—','clear RPM in UI')
   return active.receipt.off
  }
  const save=async (session,check)=>{
   const [dl]=await Promise.all([page.waitForEvent('download'),b('↓ CSV').click()])
   assert.equal(dl.suggestedFilename(),'VM_'+session.receipt.run+'.csv')
   return inspectCsv(await fs.readFile(await dl.path(),'utf8'),session.receipt.run,check)
  }
  const cold=open(true,null)
  await engine.getByLabel('Мороз (лаборатория)',{exact:true}).check()
  await b('Подготовить мороз').click()
  await until(()=>cold.atRest,'both −20 °C and native CD=0 in own settled window')
  await starter.click()
  await until(()=>cold.rows.some(r=>r.starter&&r.cd>0),'stock CD indicates crank')
  const crankFirst=cold.rows.find(r=>r.starter&&r.cd>0)
  await until(()=>cold.rows.at(-1).at-crankFirst.at>=5*hz,'five virtual seconds after crank',45000)
  const post=cold.rows.filter(r=>r.at>=crankFirst.at+2*hz&&!r.starter&&r.running&&r.cd>500)
  const coldRunning=post.length>=3&&post.at(-1).at-post[0].at>=2*hz
  const coldExport=await save(cold,q=>+q.air_C===-20&&+q.model_holdRpm===0&&+q.model_starter===1&&+q.RAM_CD_decimal>0)
  const coldOff=await stop()
  const warm=open(false,cold.receipt.run)
  await engine.getByLabel('Мороз (лаборатория)',{exact:true}).uncheck()
  await b('Пуск стенда').click()
  await until(()=>warm.rows.length>0,'normal warm VM window')
  await starter.click()
  await until(()=>{
   const steady=warm.rows.filter(r=>r.running&&r.cd>500&&!r.starter)
   const tail=steady.slice(-8).map(r=>r.rpm)
   return steady.length>8&&steady.at(-1).at-steady[0].at>=2*hz&&Math.max(...tail)-Math.min(...tail)<25
  },'warm established idle',45000)
  const rail=engine.getByRole('slider',{name:'Нагрузка стенда',exact:true})
  const input=async n=>rail.evaluate((el,value)=>{
   assertNever(el.disabled)
   Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(el,''+value)
   el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}))
   function assertNever(x){if(x)throw Error('input disabled')}
  },n)
  const before=warm.rows.at(-1);await input(28)
  await until(()=>warm.rows.some(r=>r.slot>before.slot&&r.load===28),'28% applied before observing response')
  await until(()=>warm.rows.filter(r=>r.slot>before.slot&&r.load===28).length>=8,'loaded sample window')
  const loaded=warm.rows.filter(r=>r.slot>before.slot&&r.load===28)
  const step=loaded.find(r=>r.brake>before.brake&&r.rpm<before.rpm)??null
  assert.ok(step,'model RPM/brake response to the applied load was not observed')
  await input(11)
  await until(()=>warm.rows.some(r=>r.slot>loaded.at(-1).slot&&r.load===11),'load return applied')
  const warmExport=await save(warm,q=>+q.manual_load_pct===28&&+q.model_holdRpm===0&&+q.pedal_pct===0)
  const warmOff=await stop()
  assert.deepEqual(seenStart,['startfrost','start']);assert.deepEqual(incidents,[])
  console.log(JSON.stringify({status:coldRunning?'PASS_VIRTUAL_ONLY':'COLD_CATCH_UNCONFIRMED',proof:'trusted Windows StudioHost, qualified virtual CD, model dynamics; never hardware',
   cold:{atRest:true,modelCrankRpm:crankFirst.rpm,cdCrankRpm:crankFirst.cd,coldRunning,coldExport,offNativeTick:coldOff},
   load:{before,applied:step,warmExport,offNativeTick:warmOff}}))
  if(!coldRunning)process.exitCode=2
 }finally{
  if(stopButton&&await stopButton.isEnabled().catch(()=>false))await stopButton.click({timeout:1500}).catch(()=>{})
  await browser.close()
 }
}
if(require.main===module)main().catch(e=>{console.error(e.message);process.exitCode=1})
module.exports={inspectCsv}
