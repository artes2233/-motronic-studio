// 403 and 400 on the bench with Full Online R7: their own program runs, every table can be written over the K-line, the workshop page answers,
// AutoTune finds the injectors, a file saved with Full Online opens again and gives the factory file back.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),{spawn}=require('child_process'),path=require('path'),fs=require('fs'),assert=require('assert/strict'),shots=process.env.SHOTS,ok=t=>console.log('PASS',t)
const root=path.join(__dirname,'../../..'),kits=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/zerocal.json'))),blocks=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/blocks.json')))
const image=id=>fs.readFileSync(path.join(root,id==='7951'?'firmware/7951/7951.bin':`firmware/blocks/${id}.bin`)),bin=(name,buffer)=>({name,mimeType:'application/octet-stream',buffer})
// "node m31.cjs stream": only the edits, while frames run in rows as they do on a car
const stream=process.argv[2]==='stream'
;(async()=>{
 const srv=require('./server.cjs')({MOTRONIC_FAST:'1',...stream?{MOTRONIC_STREAM:'1'}:{}}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim())))
 const b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:860}}),errors=[];p.on('pageerror',e=>errors.push(e.message))
 const get=async e=>{const[d]=await Promise.all([p.waitForEvent('download'),e()]);return{name:d.suggestedFilename(),data:fs.readFileSync(await d.path())}}
 try{
  await p.goto(url);await p.waitForSelector('#grid td')
  for(const id of['403','400','7951'])for(const baud of id==='403'?[31250,2400]:[31250]){
   await p.setInputFiles('#openFile',bin(id+'.bin',image(id)));await p.waitForFunction(id=>document.body.dataset.block===id&&fileName.textContent===id+'.bin',id)
   await p.evaluate(b=>{fwMode.value=b},String(baud));await p.click('[data-src=bench]');await p.click('#start');await p.waitForFunction(()=>state.frame?.t>14&&state.frame.rpm>600,null,{timeout:60000})
   const s=await p.evaluate(()=>state);assert.equal(s.link.mark,{403:'Z403-R7',400:'Z400-R7',7951:'ZCAL-R7'}[id]);assert(Math.abs(s.frame.rpm-s.frame.idleTarget)<120,JSON.stringify([s.frame.rpm,s.frame.idleTarget]));assert.equal(s.frame.resets,0)
   await p.evaluate(()=>pick(maps.find(m=>m.id===25)));await p.waitForFunction(()=>!!livePoint(),null,{timeout:20000}) // the dot sits on the idle fuel table
   if(baud===31250){ // every table of the block: write, read back inside the program, undo
    const r=await p.evaluate(async()=>{const k=maps.find(m=>m.group==='Служебные'&&!m.const);if(k){pick(k);let no='';try{work(v=>v+1)}catch(e){no=e.message}if(!no.includes('служебная'))throw Error('a service table can be changed')}
     let n=0,t=state.frame.t;for(const m of maps.filter(m=>!m.const&&m.id!==2&&!locked(m))){const o=m.addr-calStart,k=Math.min(512,cells(m)*step(m)),old=cal.slice(o,o+k),next=old.map(v=>v^1);takeCal(await api('write',{addr:m.addr,expected:hex(old),next:hex(next)}));takeCal(await api('undo',{}));n++}return[n,(await api('state')).frame.t-t,fileEdits.textContent]})
    assert.equal(r[2],'');ok(`${id}: ${r[0]} tables written over the K-line and put back in ${r[1].toFixed(0)} s of engine time`)}
   const t=await p.evaluate(async()=>{const m=maps.find(m=>m.id===27),o=m.addr-calStart,old=cal.slice(o,o+192),a=(await api('control',{what:'pause',value:1})).frame.t;takeCal(await api('write',{addr:m.addr,expected:hex(old),next:hex(old.map(v=>v+2))}));const b=(await api('state')).frame.t;await api('control',{what:'pause',value:0});takeCal(await api('undo',{}));return b-a});assert(t<(baud===2400?6:2),t);ok(`${id} at ${baud}: idle ${s.frame.rpm.toFixed(0)} for ${s.frame.idleTarget}, the fuel table written and checked in ${t.toFixed(1)} s`)
   await p.click('#stop');await p.waitForFunction(()=>state.source==='none')
  }
  if(stream){assert.deepEqual(errors,[]);await b.close();srv.kill();process.exit(0)}
  // workshop page of a 403
  await p.setInputFiles('#openFile',bin('403.bin',image('403')));await p.waitForFunction(()=>document.body.dataset.block==='403');await p.click('[data-page=diag]');await p.click('#dgIgn');await p.waitForFunction(()=>state.source==='virtual'&&state.frame);
  const ident=await p.evaluate(async()=>(await api('job/1',{})).ident.join(' '));assert(ident.includes('0261200403'),ident)
  for(const[j,what]of[[9,'injector'],[15,'purge valve']]){const r=await p.evaluate(j=>api('job/'+j,{}),j);assert(['OK','ACK'].includes(r.status),what+JSON.stringify(r))}
  const f=await p.evaluate(()=>api('job/7',{}));assert.equal(f.status,'READ',JSON.stringify(f));ok('403 workshop page: '+ident);await p.click('[data-page=tune]');await p.click('#stop');await p.waitForFunction(()=>state.source==='none')
  // AutoTune on the 400, whose tables lie 4 bytes lower
  // its own mixture differs from the target by 3-7 % from point to point, which is also why the named cause is not checked here (tests/tune.cjs does that on 7951): the same run with stock injectors comes first
  await p.setInputFiles('#openFile',bin('400.bin',image('400')));await p.waitForFunction(()=>document.body.dataset.block==='400')
  const find=async flow=>{await p.evaluate(()=>{fwMode.value='31250'});await p.evaluate(v=>api('bench',{what:'injectors',value:v}),flow);await p.click('[data-src=bench]');await p.click('#start');await p.waitForFunction(()=>state.frame?.t>60,null,{timeout:60000})
   await p.evaluate(()=>api('tune/start',{idle:14.7,part:14.7,wot:12.8,auto:false,step:5,limit:25,sensor:'wide',goal:'injectors'}));await p.evaluate(()=>api('control',{what:'drive',value:1}));let c;for(let i=0;i<200;i++){await p.waitForTimeout(500);c=await p.evaluate(()=>api('tune'));if(c.cause&&!(await p.evaluate(()=>state.bench.drive)))break}
   await p.evaluate(()=>api('ecu/stop',{}));await p.waitForFunction(()=>state.source==='none');return c}
  const c0=await find(1),c=await find(1.2);const share=c.overall.factor/c0.overall.factor*1.2;assert(Math.abs(share-1)<.08,JSON.stringify([c0.overall,c.overall]));ok(`400 AutoTune: stock injectors ×${c0.overall.factor.toFixed(3)}, +20% ×${c.overall.factor.toFixed(3)}`);await p.evaluate(()=>api('bench',{what:'injectors',value:1}))
  // a chip image with Full Online
  for(const id of['400','403','7951','413','413m3','404','404ews','484','ms40_0','ms40_1']){
   const k=blocks.find(x=>x.id===id),src=image(id);await p.setInputFiles('#openFile',bin(id+'.bin',src));await p.waitForFunction(id=>document.body.dataset.block===id,id);await p.click('[data-page=file]');await p.waitForFunction(()=>zcBaud.options.length>0&&passport.innerText.includes('Full Online'))
   await p.waitForFunction(n=>zcBaud.options.length===n,new Set(kits.filter(x=>x.block===id).map(x=>x.baud)).size);const z=await get(()=>p.click('#zcGo')),kit=kits.find(x=>x.block===id&&x.patch.every(([a,,n])=>z.data.subarray(a,a+n.length/2).toString('hex')===n));assert(kit,id);assert(z.name.includes('FULL_ONLINE_'+kit.baud),z.name)
   const out=[...z.data.keys()].filter(i=>z.data[i]!==src[i]&&!kit.patch.some(([a,o])=>i>=a&&i<a+o.length/2)&&!k.sums.some(s=>i===s.at||i===s.at+1));assert.deepEqual(out,[],id)
   await p.setInputFiles('#openFile',bin('zc_'+id+'.bin',z.data));await p.waitForFunction(t=>fileName.textContent.startsWith('zc_')&&passport.innerText.includes(t),kit.mark);if(shots&&id==='7951')await p.screenshot({path:shots+'/zc_file.png'})
  }
  ok('Full Online built into ten programs: only its own places change, the result opens again');assert.deepEqual(errors,[])
 }finally{await b.close();srv.kill()}
 process.exit(0)
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
