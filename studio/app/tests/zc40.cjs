// The owner's Full Online of MS40.0 and MS40.1 on the bench, without a window (Core/FrameBench.cs). At each of its speeds: the engine runs, an edit of a map
// that the Full Online keeps in RAM goes over the emulated K-line, is read back and acts at once, undo takes it back, a table the Full Online reads from the chip is refused
// with the reason. Then the addition for another air meter together with the Full Online, and a file with the addition at its old place.
// Bench only: FrameBench is made by the virtual ECU alone. Usage: node zc40.cjs [block,...] [baud,...]
const fs=require('fs'),path=require('path'),assert=require('assert/strict'),wait=t=>new Promise(r=>setTimeout(r,t)),root=path.join(__dirname,'../../..')
// A slow-poll stress run must still use all model frames from the recording.
const pollMs=Number(process.env.ZC40_POLL_MS??20);assert(Number.isFinite(pollMs)&&pollMs>=0&&pollMs<=2000,'invalid ZC40_POLL_MS')
const SITE={ms40_0:{call:0x592F,now:0xC600,old:0xBC00},ms40_1:{call:0x5BC8,now:0xC580,old:0xC800}},ROOM=0x80+34
async function one(id,bauds){
  const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1]
  const api=async(p,b,bin)=>{const r=await fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':bin?'application/octet-stream':'application/json'},body:b===undefined?undefined:bin?b:JSON.stringify(b)}),j=await r.json();if(!r.ok)throw Error(j.error);return j}
  const time=async()=>(await api('state')).frame?.t??0,secs=async n=>{const t=await time();while(await time()<t+n)await wait(20)},knob=(what,value)=>api('control',{what,value})
  const save=async()=>Buffer.from(await(await fetch(url+'/api/save',{headers:{'X-Key':key}})).arrayBuffer())
  // Capture the actual server-side recording, not a sparse sample of /state replies. At full speed
  // the old 25 replies could cover anything from 3 to 15 simulated seconds and miss entire lambda swings.
  // Keep the existing instantaneous model AFR (not delayed lambda AFR), injection and return thresholds.
  const look=async()=>{await secs(2);const duration=12,before=await api('state'),rec=await api('record?on=true',{}),wall=Date.now()+90000
    assert.equal(rec.source,'virtual');assert.equal(rec.run,before.run);assert(rec.recording&&rec.run&&rec.frame&&before.frame,'no active recording');const end=rec.frame.t+duration+.2
    try{for(;;){assert(Date.now()<wall,'observation timed out');const s=await api('state');assert.equal(s.source,'virtual');assert.equal(s.run,rec.run);assert(s.recording&&!s.error,'recording stopped: '+s.error);if(s.frame.t>=end)break;await wait(pollMs)}}finally{await api('record?on=false',{})}
    const r=await fetch(url+'/api/log.csv',{headers:{'X-Key':key}});assert(r.ok,'no recording');const lines=(await r.text()).trim().split(/\r?\n/),h=lines[1].split(',');assert(lines[0].startsWith('source=VIRTUAL_12MHZ_'+id+' ')&&lines[0].split(' ').includes('run='+rec.run),'recording source '+lines[0])
    const cols=Object.fromEntries(['Time_s','RPM','Load_mg','FuelWord','FuelCut','ECU_restarts','Model_AFR_instant','Model_Air_gs','Model_Pedal_pct','Model_Brake_Nm'].map(k=>{const i=h.indexOf(k);assert(i>=0,k+' not recorded');return[k,i]}))
    const frames=lines.slice(2).map(line=>{const d=line.split(',');return Object.fromEntries(Object.entries(cols).map(([k,i])=>{assert(d[i]!==''&&Number.isFinite(+d[i]),'missing '+k);return[k,+d[i]]}))});assert(frames.length>=149,'insufficient recording frames')
    const t=frames[0].Time_s,endT=t+duration,o={word:0,afr:0,rpm:0,seen:0,per:0};let total=0,n=0,maxGap=0;assert(t>=before.frame.t-.001&&t-rec.frame.t<=.09,'recording starts late or before the current measurement');assert(frames.at(-1).Time_s>=endT,'recording ends early')
    for(let i=0;i+1<frames.length&&frames[i].Time_s<endT;i++){const f=frames[i],next=frames[i+1],gap=next.Time_s-f.Time_s;assert(gap>0&&gap<=.09,'missing or unordered model frame: '+gap);assert.equal(f.ECU_restarts,0);assert.equal(f.FuelCut,0);assert.equal(f.Model_Pedal_pct,14);assert.equal(f.Model_Brake_Nm,45);assert(f.RPM>600&&f.Model_Air_gs>0&&f.FuelWord>0&&f.Model_AFR_instant>0,'engine not running in the observation window');maxGap=Math.max(maxGap,gap);const dt=Math.min(next.Time_s,endT)-f.Time_s,a=f.Model_Air_gs/f.RPM;o.word+=f.FuelWord*dt;o.afr+=f.Model_AFR_instant*dt;o.rpm+=f.RPM*dt;o.seen+=f.Load_mg/a*dt;o.per+=f.FuelWord/a*dt;total+=dt;n++}
    assert(n>=149&&Math.abs(total-duration)<.001,`incomplete observation: ${n} frames, ${total} s`);for(const k in o)o[k]/=total;console.log('WINDOW',id,JSON.stringify({from:t,seconds:total,n,maxGap,...o}));return o}
  const start=async baud=>{await api(`ecu/start?coolant=85&baud=${baud}`,{});for(const end=Date.now()+60000;;){await wait(60);const s=await api('state');if(s.error)throw Error(s.error);if(s.frame?.rpm>600&&!s.frame.start)return s;assert(Date.now()<end,'the engine does not start')}}
  const stop=async()=>{await api('ecu/stop',{});while((await api('state')).source!=='none')await wait(50)}
  const loaded=async()=>{await secs(8);await knob('pedal',14);await secs(1);await knob('load',45);await secs(10)}
  try{
    await api('open?name=x.bin',fs.readFileSync(path.join(root,`firmware/blocks/${id}.bin`)),true);const file=await save(),c0=await api('cal'),cal=Buffer.from(c0.data,'hex'),at=c0.start
    const cat=JSON.parse(Buffer.from(await(await fetch(url+'/api/catalog',{headers:{'X-Key':key}})).arrayBuffer())),chunks=cat.proto.chunks,inRam=a=>chunks.some(([x,y])=>a>=x&&a<y)
    const m=cat.maps.find(x=>x.title==='Топливо: время впрыска'),out=cat.maps.find(x=>!inRam(x.addr));assert(inRam(m.addr)&&out,'a map in RAM and one in the chip')
    const n=m.rows*m.cols*2,o=m.addr-at,old=cal.subarray(o,o+n),more=Buffer.from(old);for(let i=0;i<n;i+=2)more.writeUInt16LE(Math.min(65535,Math.round(old.readUInt16LE(i)*1.1)),i)
    const said=[]
    for(const baud of bauds){
      const s=await start(baud);assert.match(s.link.mark,id==='ms40_0'?/ZCAL400/:/ZCAL401/);await loaded();const a=await look()
      const t0=Date.now();await api('patch',[{addr:m.addr,expected:old.toString('hex'),next:more.toString('hex')}]);const ms=Date.now()-t0,b=await look();await api('undo',{});const c=await look()
      const r=(a.afr+c.afr)/2/b.afr,w=b.word/((a.word+c.word)/2);assert((r>1.03||w>1.03)&&r<1.13,`${baud}: AFR ${a.afr} -> ${b.afr} -> ${c.afr}, injection ×${w}`);assert(Math.abs(c.per/a.per-1)<.04,`back ${a.per} ${c.per}, injection ${a.word} ${c.word} at ${a.rpm} ${c.rpm} rpm`) // against the air of a stroke: the speed still creeps under the brake
      const oo=out.addr-at;await assert.rejects(api('patch',[{addr:out.addr,expected:cal.subarray(oo,oo+1).toString('hex'),next:Buffer.from([cal[oo]^1]).toString('hex')}]),/в ОЗУ её нет/)
      await assert.rejects(api('trim',(await api('state')).trimZero),/заводской программе/);assert((await save()).equals(file),'the file is as it was')
      await knob('load',0);await knob('pedal',0);await stop();said.push(`${baud}: «${m.title}» ×1.1 in ${ms} ms, mixture ×${r.toFixed(3)}`)
    }
    // the addition for another air meter and the Full Online in one image: a sensor 20 % low with the table at 1.25 against the stock sensor, both on the Full Online
    const baud=bauds[bauds.length-1],S=SITE[id],load=async maf=>{await api('bench',{what:'maf-scale',value:maf});const s=await start(baud);assert(s.link?.mark);await loaded();const v=await look();await knob('load',0);await knob('pedal',0);await stop();return v}
    const a=await load(1);let k=await api('air40',{k:Array(17).fill(1.25)});assert(k.air40.on);const img=await save();assert(img.subarray(S.now,S.now+ROOM).some(x=>x!==0xff)&&img.subarray(S.old,S.old+ROOM).every(x=>x===0xff),'the addition at its new place')
    const p=await load(.8),off=Math.abs(p.seen/a.seen-1)*100;assert(off<2.5,`load ${a.seen} ${p.seen}`)
    // a file of before Dec 29: the addition at the place the Full Online takes. It is read, the Full Online is made with it moved, the next change moves it in the file.
    const was=Buffer.from(img);was.copy(was,S.old,S.now,S.now+ROOM);was.fill(0xff,S.now,S.now+ROOM);const rel=S.old-(S.call+3);was[S.call+1]=rel&255;was[S.call+2]=rel>>8&255
    // the table address inside the code moves with it
    for(let i=S.old;i<S.old+0x80-1;i++){const w=was[i]|was[i+1]<<8;if(w===S.now+0x80||w===S.now+0x82){const v=w-S.now+S.old;was[i]=v&255;was[i+1]=v>>8}}
    await api('open?name=old.bin',was,true);k=await api('cal');assert(k.air40.on&&k.air40.k.every(x=>x===1.25),'the old place is read: '+JSON.stringify(k.air40))
    const q=await load(.8);assert(Math.abs(q.seen/a.seen-1)*100<2.5,`old place, load ${a.seen} ${q.seen}`);assert((await save()).equals(was),'starting the Full Online leaves the file as it is')
    k=await api('air40',{k:Array(17).fill(1.2)});const moved=await save();assert(k.air40.on&&moved.subarray(S.old,S.old+ROOM).every(x=>x===0xff)&&moved.subarray(S.now,S.now+ROOM).some(x=>x!==0xff),'the next change moves it')
    await api('bench',{what:'maf-scale',value:1})
    console.log(`PASS ${id}: ${said.join('; ')}; a table in the chip is refused; with the addition at 1.25 and a sensor 20 % low the load is ${off.toFixed(1)} % off the stock sensor, on the Full Online; a file with the addition at the old place runs and is moved`)
  }finally{srv.kill()}}
;(async()=>{const ids=(process.argv[2]||'ms40_0,ms40_1').split(','),bauds=(process.argv[3]||'10400,31250,37500').split(',').map(Number);let bad=0;for(const id of ids)await one(id,bauds).catch(e=>{bad++;console.error('FAIL',id,e.message.slice(0,900),e.stack.split('\n').find(l=>/zc40/.test(l)))});process.exit(bad?1:0)})()
