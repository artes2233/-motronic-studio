// Car connection against the virtual ECU behind a serial port (Linux). Every byte the program sends is recorded:
// only A5 and well-formed read commands may leave it. Usage: node car.cjs <worker>. No real COM port is opened.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),{spawn}=require('child_process'),path=require('path'),fs=require('fs'),assert=require('assert/strict'),shots=process.env.SHOTS,ok=t=>console.log('PASS',t)
const worker=path.resolve(process.argv[2]||path.join(__dirname,'../../../tools/worker12/worker.bin'))
class Bridge{constructor(baud,image){this.p=spawn('python3',[path.join(__dirname,'kline_bridge.py'),worker,baud,image]);this.p.stderr.on('data',d=>console.error(String(d)));this.q=[];let b='';this.lines=[];this.p.stdout.on('data',d=>{b+=d;let i;while((i=b.indexOf('\n'))>=0){const l=b.slice(0,i);b=b.slice(i+1);this.q.length?this.q.shift()(l):this.lines.push(l)}})}
 line(){return this.lines.length?Promise.resolve(this.lines.shift()):new Promise(r=>this.q.push(r))} cmd(x){this.p.stdin.write(x+'\n');return this.line()}}
function onlyReads(hex){const b=Buffer.from(hex,'hex');let i=0,n=0;while(i<b.length){if(b[i]===0xA5){i++;continue}/* C 03 n: send n frames. No other C may ever leave: they switch the maps or clear memory */if(b[i]===0x43){assert(b[i+1]===3&&b[i+2]>0&&b[i+3]===(0x43^3^b[i+2]),'forbidden C: '+b.subarray(i,i+4).toString('hex'));i+=4;n++;continue}assert.equal(b[i],0x52,'forbidden byte at '+i+': '+b.subarray(i,i+6).toString('hex'));assert.equal(b[i]^b[i+1]^b[i+2]^b[i+3],b[i+4]);i+=5;n++}return n}
;(async()=>{
 // R3 chips of the 405 from the repository, R4 to R6 built from the patches the program itself carries
 const kits=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/zerocal.json')))
 const chip=(id,baud,rev)=>{const d=fs.readFileSync(path.join(__dirname,`../../../firmware/${id==='7951'?'7951':'blocks'}/${id}.bin`)),f=path.join(require('os').tmpdir(),`car_${id}_${rev}_${baud}.bin`);for(const[a,,n]of kits.find(k=>k.block===id&&k.baud===baud&&k.rev===rev&&k.patch.every(([a,o])=>d.subarray(a,a+o.length/2).toString('hex')===o)).patch)Buffer.from(n,'hex').copy(d,a);fs.writeFileSync(f,d);return f}
 const all=[[2400,'7951','R3'],[14400,'7951','R3'],[31250,'7951','R5'],[14400,'403','R4'],[31250,'400','R4'],[31250,'403','R5'],[2400,'400','R5'],[31250,'7951','R6'],[14400,'403','R6'],[2400,'400','R6']],only=process.argv[3]?.split(',')
 for(const[baud,id,rev]of all.filter((_,i)=>!only||only.includes(String(i)))){
  const br=new Bridge(baud,rev==='R3'?`zero_cal_r3/7951_ZERO_CAL_R3_${baud}.bin`:chip(id,baud,rev)),port=await br.line(),st=new Bridge(baud,'7951.bin'),stock=await st.line()
  const srv=require('./server.cjs')({MOTRONIC_PORTS:port+','+stock}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim())))
  const b=await chromium.launch(),p=await b.newPage({viewport:{width:1440,height:860},acceptDownloads:true}),errors=[];p.on('pageerror',e=>errors.push(e.message));const wait=t=>p.waitForTimeout(t)
  try{
   await p.goto(url);await p.waitForSelector('#grid td');await p.click('[data-src=car]');await p.waitForFunction(()=>carPort.options.length===2);if(shots)await p.screenshot({path:`${shots}/car_off.png`})
   if(baud===2400){ // a stock ECU: the program must say so and write nothing; then a dead line
    await p.selectOption('#carPort',stock);await p.selectOption('#carBaud','2400');await p.click('#carGo');await p.waitForFunction(()=>carErr.textContent.includes('ЭБУ не ответил'),null,{timeout:30000});onlyReads(await st.cmd('sent'));ok('stock chip: adapter fine, ECU silent, reason shown');if(shots)await p.screenshot({path:`${shots}/car_err.png`})
    await st.cmd('echo 0');await st.cmd('off');await p.click('#carGo');await p.waitForFunction(()=>carErr.textContent.includes('тишина'),null,{timeout:20000}).catch(async e=>{console.log(await p.evaluate(()=>[carErr.textContent,JSON.stringify(state.car),state.source,toast.textContent]));throw e});ok('dead line is told apart from a silent ECU')
   }
   await p.selectOption('#carPort',port);await p.selectOption('#carBaud',String(baud))
   if(id!=='7951'){ // the project is still 7951: another ECU is recognised and left alone
    await p.click('#carGo');await p.waitForFunction(()=>carErr.textContent.includes('не та прошивка'),null,{timeout:30000});onlyReads(await br.cmd('sent'));ok(`${id}: `+await p.locator('#carErr').innerText())
    await p.setInputFiles('#openFile',path.join(__dirname,`../../../firmware/blocks/${id}.bin`));await p.waitForFunction(id=>document.body.dataset.block===id,id)}
   const t=Date.now();await p.click('#carGo');await p.waitForFunction(()=>state.car?.stage==='read'&&state.car.progress>.2,null,{timeout:30000});if(shots)await p.screenshot({path:`${shots}/car_read.png`})
   await p.waitForFunction(()=>state.car?.stage==='live'&&state.frame,null,{timeout:90000});assert.equal(await p.evaluate(()=>state.car.differs),0);ok(`${id} ${rev} ${baud}: online and all tables read in ${((Date.now()-t)/1000).toFixed(0)} s, equal to stock`)
   const f0=await p.evaluate(()=>state.frame);assert(f0.rpm===0&&f0.ect>75&&f0.vbat==='NaN',JSON.stringify(f0));await br.cmd('start');await p.waitForFunction(()=>state.frame?.rpm>600,null,{timeout:30000});await wait(6000);await br.cmd('pedal 15');await br.cmd('load 50');await wait(7000)
   await p.evaluate(()=>pick(maps.find(m=>m.id===27)));await wait(1500);assert(await p.evaluate(()=>!!livePoint()));const f=await p.evaluate(()=>state.frame);assert(f.rpm>1000&&f.tps>12&&f.ect>75&&typeof f.ign==='number'&&f.wide==='NaN',JSON.stringify(f));ok(`${baud}: live point on the right table, ${f.rpm} rpm, spark ${f.ign}°, ${(await p.evaluate(()=>state.link.rate))} updates/s`);if(shots)await p.screenshot({path:`${shots}/car_live_${baud}.png`})
   // the air meter curve: the ECU keeps only the air flow, the cell is found by it, and it follows the pedal without the old delay of several seconds
   const cell=()=>p.evaluate(()=>{const q=livePoint();return q?+(q.r*8+q.c).toFixed(2):null});await p.evaluate(()=>pick(maps.find(m=>m.id===100)));await wait(800);const c0=await cell();await br.cmd('pedal 40');await wait(baud>2400?1800:3200);const c1=await cell();await br.cmd('pedal 15');await wait(7000);assert(c0>20&&c1>c0+15,`air meter point ${c0} ${c1}`);ok(`${baud}: the point on the air meter curve went from cell ${c0} to ${c1} with the pedal`);await p.evaluate(()=>pick(maps.find(m=>m.id===27)))
   // an edit changes the project only
   await p.focus('#gridWrap');await p.keyboard.press('+');await p.waitForFunction(()=>fileEdits.textContent!=='');await wait(1500);assert.equal(await p.evaluate(()=>state.car.differs),1);await p.click('#carCmp');await p.waitForFunction(()=>cmpSum.textContent.includes('таблиц 1'));if(shots)await p.screenshot({path:`${shots}/car_cmp.png`});ok(`${baud}: an edit stays in the project`)
   // ignition gone and back
   await br.cmd('off');await p.waitForFunction(()=>carText.textContent.includes('замолчал'),null,{timeout:20000});await br.cmd('on');await p.waitForFunction(()=>state.car.stage==='live'&&state.frame,null,{timeout:30000});ok(`${baud}: lost and found again`)
   await p.click('[data-page=log]');await p.click('#rec');await wait(4000);await p.click('#rec');await wait(600);const[csv]=await Promise.all([p.waitForEvent('download'),p.click('#csv')]);const rows=fs.readFileSync(await csv.path(),'utf8').trim().split('\n');assert(rows[0].includes('CAR_ZERO_CAL_KLINE_'+id)&&rows.length>8,rows.length)
   {const h=rows[1].split(','),d=rows.slice(2).map(l=>l.split(',')),col=n=>d.map(r=>r[h.indexOf(n)]),T=col('Time_s').map(Number),st=T.slice(1).map((x,i)=>x-T[i]),rate=(T.length-1)/(T.at(-1)-T[0]),want={2400:{R3:2.5,R5:6,R6:8},14400:{R3:14,R4:28,R6:48},31250:{R4:55,R5:75,R6:85}}[baud][rev]
    assert(st.every(x=>x>0),'time runs back');assert(rate>=want,`${rate} rows a second, wanted ${want}`);const full=n=>col(n).filter(x=>x!=='').length/d.length,has=['RPM','Load_ms','TPS_pct','FuelWord','Air_kgh','MAF_adc','Spark_deg'].map(n=>[n,+full(n).toFixed(2)]);assert(has.every(x=>x[1]>(rev==='R3'&&baud===2400?.4:.9)),JSON.stringify(has));ok(`${id} ${rev} ${baud}: ${rate.toFixed(1)} rows a second in the recording, each with speed, load, throttle, injection, air, its code and spark`)}
   const[rep]=await Promise.all([p.waitForEvent('download'),p.click('#carReport')]);const text=fs.readFileSync(await rep.path(),'utf8');assert(text.includes('0 байт, запись выключена')&&text.includes('Обрывов связи: 1')&&/Отличий от образца \(.*\): 0/.test(text),text);if(baud===2400)console.log(text.replace(/^/gm,'    '));
   await p.click('#carStop');await p.waitForFunction(()=>state.source==='none');const n=onlyReads(await br.cmd('sent'));ok(`${baud}: ${n} commands on the wire, every one a read`);assert.deepEqual(errors,[])
  }finally{await b.close();srv.kill();br.p.kill();st.p.kill()}
 }
 process.exit(0)
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
