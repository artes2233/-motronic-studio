// AutoTune from a recording made over the factory line of MS40, as on a car: the virtual ECU behind a serial port, injectors 12 % too small, only the ECU's own oxygen sensor.
// The recording alone must say that the fuel map is short by about as much (Linux, no window). Usage: node car_tune40.cjs <worker> [block,...]
const {spawn}=require('child_process'),path=require('path'),fs=require('fs'),os=require('os'),assert=require('assert/strict'),FW=path.join(__dirname,'../../../firmware/blocks/'),wait=t=>new Promise(r=>setTimeout(r,t))
const worker=path.resolve(process.argv[2]||path.join(__dirname,'../../../tools/worker12/worker'))
async function one(id){
  const level=path.join(os.tmpdir(),`motronic_level_${process.pid}_${id}`)
  const br=spawn('python3',[path.join(__dirname,'kw71_bridge.py'),worker,FW+id+'.bin',level,'0'],{env:{...process.env,MOTRONIC_WORKER:'--ms40'}}),q=[],lines=[];let buf='';br.stderr.on('data',d=>console.error(String(d)));br.stdout.on('data',d=>{buf+=d;let i;while((i=buf.indexOf('\n'))>=0){const l=buf.slice(0,i);buf=buf.slice(i+1);q.length?q.shift()(l):lines.push(l)}})
  const line=()=>lines.length?Promise.resolve(lines.shift()):new Promise(r=>q.push(r)),cmd=x=>{br.stdin.write(x+'\n');return line()},port=await line()
  const srv=require('./server.cjs')({MOTRONIC_PORTS:port,MOTRONIC_BREAK:level}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1]
  const api=async(p,b,bin)=>{const r=await fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':bin?'application/octet-stream':'application/json'},body:b===undefined?undefined:bin?b:JSON.stringify(b)}),j=await r.json();if(!r.ok)throw Error(j.error);return j}
  const state=()=>api('state'),until=async(f,t,what)=>{let s;for(const end=Date.now()+t;;){s=await state();if(f(s))return s;if(s.car?.stage==='error'||Date.now()>end)throw Error(`${what}: ${JSON.stringify(s.car)} ${JSON.stringify(s.frame)?.slice(0,300)}`);await wait(200)}}
  const O={auto:false,sensor:'narrow',goal:'tables',pull:true,lock:[],idle:14.7,part:14.7,wot:12.8,step:5,limit:25,lag:1,need:10,minRpm:0,maxRpm:8000,sure:50}
  const drive=async()=>{await api('record?on=true',{});for(const[g,l]of[[0,0],[10,25],[14,45],[18,60],[12,35]]){await cmd('pedal '+g);await wait(800);await cmd('load '+l);await wait(30000)}await cmd('load 0');for(const g of[8,5,3,0]){await cmd('pedal '+g);await wait(2000)} // off the pedal slowly: on a snap the bench of MS40 stalls
    const t=await(await fetch(url+'/api/log.csv',{headers:{'X-Key':key}})).text();await api('record?on=false',{});if(process.env.KEEP)fs.writeFileSync(path.join(process.env.KEEP,'car_'+id+'_'+Date.now()+'.csv'),t);return t}
  // the error the recording finds in the cells it saw, weighted by how sure it is
  const short=x=>{let s=0,w=0;for(const t of x.tables)t.error.forEach((e,i)=>{const k=t.sure?.[i]??0;if(e!==null&&Number.isFinite(e)&&k>0){s+=e*k;w+=k}});return w?s/w:NaN}
  try{
    await api('open?name=x.bin',fs.readFileSync(FW+id+'.bin'),true);await cmd('start');await wait(6000);await api(`car/start?port=${encodeURIComponent(port)}&baud=0`,{});await until(s=>s.car?.stage==='live'&&s.frame?.rpm>600,45000,'wake')
    await wait(20000);const a=await drive(),A=await api('tune/log',{csv:a,name:'a',from:0,to:1e9,options:O}),was=short(A)
    await cmd('injectors 0.88 2.0');await wait(30000);const b=await drive(),B=await api('tune/log',{csv:b,name:'b',from:0,to:1e9,options:O}),now=short(B)
    assert(B.log.used>30,JSON.stringify(B.log));assert(now-was>7&&now-was<18,JSON.stringify({was,now,log:B.log}))
    console.log(`PASS ${id}: over the factory line, ${B.log.used} s of ${B.log.seconds} used at ${B.log.rate} points a second; the maps short by ${was.toFixed(1)} %, with injectors 12 % smaller by ${now.toFixed(1)} %`)
  }finally{srv.kill();br.kill();try{fs.unlinkSync(level)}catch{}}}
;(async()=>{let bad=0;await Promise.all((process.argv[3]||'ms40_0').split(',').map(id=>one(id).catch(e=>{bad++;console.error('FAIL',id,e.message.slice(0,900),e.stack.split('\n').find(l=>/car_tune40/.test(l)))})));process.exit(bad?1:0)})()
