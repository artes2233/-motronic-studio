// The correction by the oxygen sensor comes over Full Online from the frame programs: 413, the M3 and the V8, the ones with EWS too. Without it a recording from the car is no good for the tuning.
// No window: the server, the owner's virtual ECU behind a pseudo-terminal (tests/frame_bridge.py), its loop held lean so that the correction runs into its limit. Linux only.
// Usage: node car_corr.cjs <folder with vm413 and vm404> [block:baud,...]
const {spawn}=require('child_process'),path=require('path'),fs=require('fs'),os=require('os'),assert=require('assert/strict'),wait=t=>new Promise(r=>setTimeout(r,t))
const dir=path.resolve(process.argv[2]),root=path.join(__dirname,'../../..'),J=n=>JSON.parse(fs.readFileSync(path.join(__dirname,'../data/'+n))),blocks=J('blocks.json'),kits=J('zerocal.json')
const chip=(id,baud)=>{const d=fs.readFileSync(path.join(root,`firmware/blocks/${id}.bin`)),f=path.join(os.tmpdir(),`corr_${id}_${baud}.bin`);for(const[a,,n]of kits.find(k=>k.block===id&&k.baud===baud).patch)Buffer.from(n,'hex').copy(d,a);fs.writeFileSync(f,d);return f}
class Bridge{constructor(exe,baud,image){this.p=spawn('python3',[path.join(__dirname,'frame_bridge.py'),path.join(dir,exe),baud,image]);this.p.stderr.on('data',d=>console.error(String(d)));this.q=[];this.lines=[];let b='';this.p.stdout.on('data',d=>{b+=d;let i;while((i=b.indexOf('\n'))>=0){const l=b.slice(0,i).trim();b=b.slice(i+1);this.q.length?this.q.shift()(l):this.lines.push(l)}})}
 line(){return this.lines.length?Promise.resolve(this.lines.shift()):new Promise(r=>this.q.push(r))} cmd(x){this.p.stdin.write(x+'\n');return this.line()}}
;(async()=>{
 let bad=0
 for(const[id,baud]of(process.argv[3]||'484:31250,404ews:10400,404:18750,413:31250').split(',').map(x=>x.split(':'))){
  const k=blocks.find(b=>b.id===id),v8=k.proto.tele==='404',br=new Bridge(v8?'vm404':'vm413',baud,chip(id,+baud)),port=await br.line()
  const srv=require('./server.cjs')({MOTRONIC_PORTS:port}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1]
  const api=async(p,b,bin)=>{const r=await fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':bin?'application/octet-stream':'application/json'},body:b===undefined?undefined:bin?b:JSON.stringify(b)}),j=await r.json();if(!r.ok)throw Error(j.error);return j}
  try{
   await api('open?name=x.bin',fs.readFileSync(path.join(root,`firmware/blocks/${id}.bin`)),true);await api(`car/start?port=${encodeURIComponent(port)}&baud=${baud}`,{})
   for(const end=Date.now()+150000;;){const s=await api('state');if(s.car?.stage==='live'&&s.frame)break;if(s.car?.error||s.error)throw Error(s.car?.error||s.error);assert(Date.now()<end,'no link');await wait(300)}
   if(v8)await br.cmd('vm w 1630 1c 16');await br.cmd('vm rpm 250');await wait(1500);await br.cmd('vm ramp 850 500');await wait(1500);await br.cmd('vm adc 2 400');await br.cmd('vm adc 0 500');await br.cmd('vm ramp 2500 500')
   // the virtual 404 never closes its loop, its words stay at 8000
   let f;for(const end=Date.now()+40000;;){f=(await api('state')).frame;if(f?.rpm>2300&&(id==='404'?f.listens===false&&Number.isFinite(f.corr):f.listens===true&&Number.isFinite(f.corr)&&Math.abs(f.corr)>1))break;assert(Date.now()<end,'no correction: '+JSON.stringify({rpm:f?.rpm,corr:f?.corr,listens:f?.listens}));await wait(300)}
   // the same number stands in the RAM of the virtual ECU: the bank words as the program keeps them
   // the correction moves while the frame travels: the RAM is read before and after the frame, and the frame must lie between the two
   const at=id==='413'||k.proto.tele==='413'?0x155E:id==='404'?0x1572:0x16FC,n=k.proto.tele==='413'?2:4,read=async()=>{const h=await br.cmd(`vm r ${at.toString(16)} ${n}`),w=i=>parseInt(h.slice(i*4+2,i*4+4)+h.slice(i*4,i*4+2),16);return((n===4?(w(0)+w(1))/2:w(0))-0x8000)/655.36}
   let ram,ram2,hit=false;for(let i=0;i<6&&!hit;i++){ram=await read();f=(await api('state')).frame;ram2=await read();hit=f.corr>=Math.min(ram,ram2)-1.5&&f.corr<=Math.max(ram,ram2)+1.5;if(!hit)await wait(200)}
   assert(hit,`${f.corr} on the wire, ${ram} to ${ram2} in the RAM`)
   // and it goes into the recording, the column the tuning takes the fuel from
   await api('record?on=true',{});await wait(5000);const csv=await(await fetch(url+'/api/log.csv',{headers:{'X-Key':key}})).text();await api('record?on=false',{});const L=csv.trim().split('\n'),c=L[1].split(',').indexOf('Fuel_corr_pct'),v=L.slice(2).map(r=>r.split(',')[c]).filter(x=>x!==''&&x!=='NaN')
   assert(c>0&&v.length>=3&&v.every(x=>Number.isFinite(+x)&&Math.abs(+x)<=40)&&Math.abs(+v[0]-f.corr)<4,`Fuel_corr_pct: ${[...new Set(v)].slice(0,12)} of ${L.length-2} rows, ${f.corr} live`)
   console.log(`PASS ${id} at ${baud}: the loop is ${f.listens?'closed':'open'}, the correction ${f.corr.toFixed(1)} % comes over the wire (${ram.toFixed(1)} % in the RAM)`)
  }catch(e){bad++;console.error('FAIL',id,e.message)}finally{srv.kill();br.p.kill()}}
 process.exit(bad?1:0)})()
