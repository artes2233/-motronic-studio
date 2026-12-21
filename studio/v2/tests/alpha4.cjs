const {chromium}=require('playwright-core'),fs=require('node:fs'),url=require('node:url'),path=require('node:path'),assert=require('node:assert/strict')
;(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true})
 try{
 const p=await browser.newPage({viewport:{width:1440,height:900}})
 const errors=[]
 p.on('pageerror',e=>errors.push(String(e)))
 await p.goto(url.pathToFileURL(path.resolve('Studio.html')).href)
 const b=name=>p.getByRole('button',{name,exact:true})
 await b('Звук: выкл.').click()
 await b('Звук: вкл.').waitFor()
 await p.locator('.engineShell').getByRole('button',{name:/^50\s*%$/}).click()
 await p.waitForTimeout(2500)
 await p.screenshot({path:'Engine.png'})
 await b('Звук: вкл.').click()
 await b('Звук: выкл.').waitFor()
 await b('← Карты').click()
 await b('Диагностика DME31').click()
 await b('Архив DME31').click()
 await p.locator('.disValues button').first().click()
 await p.screenshot({path:'Archive.png'})
 assert.deepEqual(errors,[])
 const html=fs.readFileSync('Studio.html','utf8')
 const code=html.slice(html.indexOf('<script>')+8,html.lastIndexOf('</script>'))
 await p.addScriptTag({content:code.replace("load('src/App')})();","window.loadForTest=load})();")})
 const pcm=await p.evaluate(async()=>{
  const {EngineSound}=window.loadForTest('src/engineSound')
  const rate=24000,ctx=new OfflineAudioContext(1,rate*9,rate),a=new EngineSound(ctx)
  function frame(t){
   const u=Math.min(1,Math.max(0,(t-1.4)/3.5)),v=Math.min(1,Math.max(0,(t-5.6)/2.2))
   const rpm=850+4250*(u-v)+8*Math.sin(t*13),pedal=t<1.4?0:t<4.9?15+75*u:t<5.6?65:0
   a.update({rpm,pedal,model:{torque:24+pedal*2.2,running:true,fuelCut:v>0&&v<.9}},t<8.65,70)
  }
  frame(0)
  const stops=Array.from({length:223},(_,i)=>ctx.suspend((i+1)*.04))
  const rendering=ctx.startRendering()
  for(const [i,p] of stops.entries()){await p;frame((i+1)*.04);await ctx.resume()}
  const data=(await rendering).getChannelData(0)
  if(!data.every(v=>Number.isFinite(v)&&Math.abs(v)<1))throw Error('invalid PCM')
  return Array.from(data,v=>Math.round(v*32767))
 })
 const rms=(start,end)=>Math.sqrt(pcm.slice(24000*start,24000*end).reduce((s,x)=>s+x*x,0)/((end-start)*24000))
 const levels=[rms(.4,1.2),rms(4.9,5.5),rms(6.2,7),rms(8.9,9)]
 console.log('PCM RMS idle, power, overrun, stop',levels)
 assert.ok(levels[0]>50&&levels[1]>levels[0]&&levels[2]<levels[1]&&levels[3]<5)
 const wave=Buffer.alloc(44+pcm.length*2)
 wave.write('RIFF');wave.writeUInt32LE(wave.length-8,4);wave.write('WAVEfmt ',8)
 wave.writeUInt32LE(16,16);wave.writeUInt16LE(1,20);wave.writeUInt16LE(1,22);wave.writeUInt32LE(24000,24)
 wave.writeUInt32LE(48000,28);wave.writeUInt16LE(2,32);wave.writeUInt16LE(16,34);wave.write('data',36)
 wave.writeUInt32LE(pcm.length*2,40);pcm.forEach((v,i)=>wave.writeInt16LE(v,44+2*i))
 fs.writeFileSync('Alpha4_Sound.wav',wave)
 console.log('PASS real Edge Web Audio and offline editor')
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
