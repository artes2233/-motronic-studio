// Read-only car connection to the frame programs (413, 0800, 404, 484) against the owner's virtual ECUs behind a serial port. Linux only.
// Every byte the program sends is recorded: only A5, ID, READ and telemetry may leave it. Usage: node car_frame.cjs <folder with vm413, vm404 and ms40/>
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),{spawn}=require('child_process'),path=require('path'),fs=require('fs'),os=require('os'),assert=require('assert/strict'),shots=process.env.SHOTS,ok=t=>console.log('PASS',t)
const dir=path.resolve(process.argv[2]),root=path.join(__dirname,'../../..'),J=n=>JSON.parse(fs.readFileSync(path.join(__dirname,'../data/'+n))),blocks=J('blocks.json'),kits=J('zerocal.json')
class Bridge{constructor(exe,baud,image){this.p=spawn('python3',[path.join(__dirname,exe==='ms40'?'ms40_bridge.py':'frame_bridge.py'),path.join(dir,exe),baud,image]);this.p.stderr.on('data',d=>console.error(String(d)));this.q=[];let b='';this.lines=[];this.p.stdout.on('data',d=>{b+=d;let i;while((i=b.indexOf('\n'))>=0){const l=b.slice(0,i).trim();b=b.slice(i+1);this.q.length?this.q.shift()(l):this.lines.push(l)}})}
 line(){return this.lines.length?Promise.resolve(this.lines.shift()):new Promise(r=>this.q.push(r))} cmd(x){this.p.stdin.write(x+'\n');return this.line()}}
function onlyReads(hex){const b=Buffer.from(hex,'hex');let i=0,n=0;while(i<b.length){if(b[i]===0xA5){i++;continue}const len=b[i+1];assert(b[i]===0x3C&&[1,2,6].includes(b[i+2]),'forbidden bytes at '+i+': '+b.subarray(i,i+8).toString('hex'));i+=len+4;n++}return n}
const chip=(id,baud)=>{const src=path.join(root,`firmware/blocks/${id}.bin`);if(id==='413_0800'&&baud===2400)return src;const d=fs.readFileSync(src),f=path.join(os.tmpdir(),`frame_${id}_${baud}.bin`);for(const[a,,n]of kits.find(k=>k.block===id&&k.baud===baud).patch)Buffer.from(n,'hex').copy(d,a);fs.writeFileSync(f,d);return f}
;(async()=>{
 const runs=(process.argv[3]||'413:31250,404:18750,404ews:10400,484:31250,413m3:10400,413_0800:2400,ms40_0:31250,ms40_1:10400').split(',').map(x=>x.split(':'))
 for(const[id,baud]of runs){
  const k=blocks.find(b=>b.id===id),v4=k.proto.tele==='404',ms=k.proto.tele==='ms40',br=new Bridge(ms?'ms40':v4?'vm404':'vm413',baud,chip(id,+baud)),port=await br.line()
  const srv=require('./server.cjs')({MOTRONIC_PORTS:port}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim())))
  const b=await chromium.launch(),p=await b.newPage({viewport:{width:1440,height:860},acceptDownloads:true}),errors=[];p.on('pageerror',e=>errors.push(e.message));const wait=t=>p.waitForTimeout(t)
  try{
   await p.goto(url);await p.waitForSelector('#grid td');await p.setInputFiles('#openFile',path.join(root,`firmware/blocks/${id}.bin`));await p.click('[data-src=car]');await p.waitForFunction(id=>document.body.dataset.block===id&&state.file.block.id===id&&!carOff.hidden&&carPort.options.length===1&&carPort.value,id)
   assert.equal(await p.evaluate(()=>document.querySelector('[data-src=bench]').disabled),false);await p.selectOption('#carBaud',baud);let t=Date.now();await p.click('#carGo');await p.waitForFunction(()=>state.car?.stage==='live'&&state.frame||carErr.textContent,null,{timeout:120000});assert.equal(await p.locator('#carErr').innerText(),'')
   assert.equal(await p.evaluate(()=>state.car.differs),0);ok(`${id} at ${baud}: ${await p.evaluate(()=>state.car.mark)}, all maps read in ${((Date.now()-t)/1000).toFixed(0)} s, equal to the file`)
   // engine: idle, then part load. The dot must stand on a table whose rule says it works, at the speed of the engine
   if(ms){await br.cmd('vm rpm 2500 150');await p.waitForFunction(()=>state.frame?.rpm>2300,null,{timeout:30000});await wait(1500)
    const s=await p.evaluate(()=>{pick(maps[0]);const q=livePoint();return{title:map.title,on:using(map),row:q&&V.row.raw[Math.round(q.r)]*32,rpm:state.frame.rpm,f:state.frame,rate:state.link.rate}});assert(s.on&&Math.abs(s.rpm-2500)<40&&s.row===2496,JSON.stringify(s));
    // the owner's virtual box: 150 units of air, both sensors at code 64 (75-80 degrees), 15.4 V
    const g=s.f;assert(Math.abs(g.airGs*3.6-37.5)<.3&&Math.abs(g.loadMs-83.3)<1.5&&g.fuelWord>1000&&g.ect>74&&g.ect<81&&g.iat===g.ect&&Math.abs(g.vbat-15.4)<.06&&g.ign>-20&&g.ign<60,JSON.stringify(g));if(shots)await p.screenshot({path:`${shots}/frame_${id}.png`});ok(`${id}: ${s.title}, ${s.rpm} rpm, ${s.rate} updates/s`)
    await p.click('#carStop');await p.waitForFunction(()=>state.source==='none');const m=k.maps[0],c=k.proto.chunks.find(([a,b])=>m.addr>=a&&m.addr<b),at=c[2]+m.addr-c[0]+20,r=await br.cmd('ask '+Buffer.from([3,at&255,at>>8,77]).toString('hex'));assert(r.includes('c3028300'),r)
    await p.click('#carGo');await p.waitForFunction(()=>state.car?.stage==='live'&&state.frame,null,{timeout:120000});assert.equal(await p.evaluate(()=>state.car.differs),1);await p.click('#carCmp');await p.waitForFunction(()=>cmpSum.textContent.includes('таблиц 1, констант 0'));ok(`${id}: a table edited in the RAM of the ECU is found`)
    await p.click('#carStop');await p.waitForFunction(()=>state.source==='none');ok(`${id}: ${onlyReads(await br.cmd('sent'))} commands on the wire, every one a question`);assert.deepEqual(errors,[]);continue}
   if(v4)await br.cmd('vm w 1630 1c 16');await br.cmd('vm rpm 250');await wait(1500);await br.cmd('vm ramp 850 500');await wait(1500);await br.cmd('vm adc 2 400');await br.cmd('vm adc 0 500');await br.cmd('vm ramp 2500 500');await p.waitForFunction(()=>state.frame?.rpm>2300,null,{timeout:30000});await wait(2500)
   const main=v4?62:98,s=await p.evaluate(i=>{const v=maps.find(m=>m.id===i),w=maps.find(m=>m.id===i+2);pick(using(v)?v:w);const q=livePoint();return{on:using(map),title:map.title,row:q&&V.row.raw[Math.floor(q.r)]*40,next:q&&V.row.raw[Math.min(V.R-1,Math.floor(q.r)+1)]*40,f:state.frame,rate:state.link.rate}},main)
   assert(s.on&&s.row<=2500&&s.next>=2440,JSON.stringify(s));await p.waitForFunction(n=>Array.isArray(state.frame.knock)&&state.frame.knock.length===n&&state.frame.knock.every(v=>v>=0&&v<40),k.proto.knock[2],{timeout:10000}); // the retard of every cylinder comes over the same wire
   assert(Math.abs(s.f.rpm-2500)<30&&s.f.loadMs>2&&s.f.ign>-10&&s.f.ign<50&&s.f.ect>75,JSON.stringify(s.f));await wait(400);if(shots)await p.screenshot({path:`${shots}/frame_${id}.png`});ok(`${id}: ${s.title}, ${s.f.rpm.toFixed(0)} rpm, load ${s.f.loadMs.toFixed(2)}, spark ${s.f.ign}°, ${s.rate} updates/s`)
   const cell=await p.evaluate(()=>{pick(maps.find(m=>m.title==='Характеристика ДМРВ'));const q=livePoint();return q&&q.r*8+q.c});assert.equal(cell,125);ok(`${id}: sensor code 500, the point stands on cell 125 of the air meter curve`)
   await p.click('#carStop');await p.waitForFunction(()=>state.source==='none')
   // somebody moved a table into RAM and changed a cell there: the program must see what the engine runs on
   const m=k.maps.find(m=>m.id===main),d=fs.readFileSync(path.join(root,`firmware/blocks/${id}.bin`)),n=parseInt(m.no,16),h=x=>[x&255,x>>8],at=d.readUInt16LE(k.dir+n),size=m.addr+m.rows*m.cols-at,win=k.proto.start
   const ask=async(...p)=>{const r=await br.cmd('ask '+Buffer.from(p).toString('hex'));assert(r.includes(`c302${(p[0]|128).toString(16)}00`),r)}
   if(+baud>9000){await ask(7,2);await ask(4,...h(win),...h(at),...h(size));await ask(3,...h(win+size-5),d[at+size-5]+3);await ask(5,...h(n),...h(win));await wait(1500)
    await p.click('#carGo');await p.waitForFunction(()=>state.car?.stage==='live'&&state.frame,null,{timeout:120000});assert.equal(await p.evaluate(()=>state.car.differs),1);await p.click('#carCmp');await p.waitForFunction(()=>cmpSum.textContent.includes('таблиц 1, констант 0'));ok(`${id}: a table edited in the RAM of the ECU is found`)
    const[rep]=await Promise.all([p.waitForEvent('download'),p.click('#carReport')]);assert(fs.readFileSync(await rep.path(),'utf8').includes('0 байт, запись выключена'));await p.click('#carStop');await p.waitForFunction(()=>state.source==='none')}
   ok(`${id}: ${onlyReads(await br.cmd('sent'))} commands on the wire, every one a question`);assert.deepEqual(errors,[])
  }finally{await b.close();srv.kill();br.p.kill()}
 }
 process.exit(0)
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
