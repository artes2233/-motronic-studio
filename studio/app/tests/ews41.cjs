// The immobiliser switched off in the file, MS41 and MS41.3. With the EWS module silent the starter turns and the engine does not start; with one byte of the file changed the same engine starts; the
// change goes back with undo, and the saved file differs in that byte and its checksum only. MS41_FILE and MS41_3_FILE are the owner's own full files of 256 KB, without them nothing is run.
const fs=require('fs'),assert=require('assert/strict'),ok=t=>console.log('PASS',t),wait=t=>new Promise(r=>setTimeout(r,t)),k=JSON.parse(fs.readFileSync(require('path').join(__dirname,'../data/blocks.json')))
async function one(id,file){
  const srv=require('./server.cjs')({MOTRONIC_FAST:'1'});try{
  const url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1],head={'X-Key':key,'Content-Type':'application/json'}
  const api=async(p,b,bin)=>{const r=await fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:bin?{...head,'Content-Type':'application/octet-stream'}:head,body:b===undefined?undefined:bin?b:JSON.stringify(b)}),j=await r.json();if(!r.ok)throw Error(j.error);return j},save=async()=>Buffer.from(await(await fetch(url+'/api/save',{headers:head})).arrayBuffer())
  // the speed the engine reaches: 8 s of its own time after the starter
  const run=async()=>{await api('ecu/start?coolant=85&baud=0',{});let top=0,from=null;for(;;){await wait(60);const s=await api('state');if(s.error)throw Error(s.error);if(!s.frame)continue;from??=s.frame.t;top=Math.max(top,s.frame.rpm);if(s.frame.t-from>8)break}await api('ecu/stop',{});while((await api('state')).source!=='none')await wait(40);return Math.round(top)}
  const src=fs.readFileSync(file);src[0x14008]&=0x7F;let c=await api('open?name=x.bin',src,true);assert.deepEqual(c.ews.off,false);const start=await save(),fine=await run();assert(fine>600,'with the module '+fine)
  await api('bench',{what:'ews',value:1});const stuck=await run();assert(stuck<400,'without the module '+stuck);c=await api('ews?off=true',{});assert.equal(c.ews.off,true);const off=await run();assert(off>600,'switched off '+off)
  const now=await save(),sums=k.find(b=>b.id===id).sums,diff=[];for(let i=0;i<now.length;i++)if(now[i]!==start[i])diff.push(i);assert(diff.includes(0x14008)&&diff.length<=3&&diff.every(i=>i===0x14008||sums.some(s=>i===s.at||i===s.at+1)),diff.map(i=>i.toString(16)).join())
  c=await api('undo',{});assert.equal(c.ews.off,false);assert((await save()).equals(start));ok(`${id}: EWS silent: ${stuck} rpm, only the starter; one byte changed: ${off} rpm, with the module ${fine}; undone it is the old file`)
  }finally{srv.kill()}}
;(async()=>{let bad=0;await Promise.all([['ms41',process.env.MS41_FILE],['ms41_3',process.env.MS41_3_FILE]].map(([id,f])=>f?one(id,f).catch(e=>{bad++;console.error('FAIL',id,e.message)}):console.log('SKIP',id,'no file')));process.exit(bad)})()
