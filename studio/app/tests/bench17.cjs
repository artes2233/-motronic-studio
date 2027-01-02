// The bench of Motronic 1.3 and 1.7. A file made here has the marks of the program but no program: with it only the way from the window to the emulated processor and back is walked.
// With BENCH17=<own files, separated by ;> every one of them starts, idles, drives, takes an edit while running, is recorded and turned on the dyno.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),path=require('path'),fs=require('fs'),assert=require('assert/strict'),ok=t=>console.log('PASS',t)
const mine=(process.env.BENCH17||'').split(';').filter(Boolean),all=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/blocks.json'))),k=all.find(b=>b.id==='m17_276'),bin=(name,buffer)=>({name,mimeType:'application/octet-stream',buffer})
const toy=number=>{const d=Buffer.alloc(k.size,0x20);for(const x of[...k.sign,...k.shape])Buffer.from(x.hex,'hex').copy(d,x.at);for(const m of k.maps)for(const a of m.axes)if(a.at!==undefined)d.fill(5,a.at,a.at+a.raw.length)
  Buffer.from([...number].reverse().join('')).copy(d,k.sums[0].at-40);let v=k.sums[0].init;for(const[a,b]of k.sums[0].parts)for(let i=a;i<b;i++)v=v+d[i]&0xFFFF;d.writeUInt16BE(v,k.sums[0].at);return d}
;(async()=>{
 const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:860}}),errors=[];p.on('pageerror',e=>errors.push(e.message))
 const until=(f,a,t=40000)=>p.waitForFunction(f,a,{timeout:t}),open=async(name,d)=>{await p.setInputFiles('#openFile',bin(name,d));await until(n=>state.file?.source===n&&block.id===state.file.block.id&&document.body.dataset.block===block.id,name)}
 const start=t=>p.evaluate(async t=>{setSource('bench');await api('ecu/start?coolant='+t+'&baud=0',{})},t),stop=()=>p.evaluate(()=>api('ecu/stop',{})),ctl=(what,value)=>p.evaluate(([what,value])=>api('control',{what,value}),[what,value])
 const later=async s=>{const t=await p.evaluate(()=>state.frame.t);await until(t=>state.frame?.t>t,t+s)}
 try{
  await p.goto(url);await p.waitForSelector('#grid td')
  for(const[n,l]of[['0261203276',1.6],['0261203277',1.8]]){
   await open(n+'.bin',toy(n));assert.deepEqual(await p.evaluate(()=>[state.file.block.bench,state.file.block.tune?.length>0,state.file.block.diag,state.file.engine,state.file.block.carBauds.length]),[true,true,true,l,1]);await start(20);await until(()=>state.frame?.t>1)
   assert.deepEqual(await p.evaluate(()=>[state.frame.cells.length,state.frame.uses.length,state.frame.vanos]),[512,Math.ceil(k.maps.length/4),null]);await stop();await until(()=>state.source==='none')}
  ok('the number in the file chooses the engine, the bench answers with the cells of the processor')
  assert(await p.evaluate(async()=>{for(const[w,v]of[['litres',2.5]])try{await bench(w,v);return false}catch(e){return /по прошивке/.test(e.message)}}));await p.evaluate(()=>go('engine'));await until(()=>/рядной шестёрки/.test(dock.gates.engine.textContent));await p.click('[data-page=tune]')
  assert(!/Стенда для этого блока/.test(await p.evaluate(()=>fileOn.textContent)));ok('what this bench has not is said')
  // the workshop page: its own list of outputs and readings, its own names of faults. The answers are put in by hand here; those of the real programs are in tests/diag17.cjs
  await open('0261203276.bin',toy('0261203276'));await p.click('[data-page=diag]');await p.click('#dgIgn');await until(()=>state.source==='virtual');await p.click('#diagMenu [data-panel=parts]')
  assert.deepEqual(await p.evaluate(()=>[...document.querySelectorAll('#actuators b')].map(x=>x.textContent)),['Форсунки 1 и 3 цилиндров','Форсунки 2 и 4 цилиндров','Клапан вентиляции бака','Клапан холостого хода','Подогрев лямбда-зонда','Муфта компрессора кондиционера'])
  assert(await p.evaluate(()=>document.querySelector('#diagMenu [data-panel=co]').hidden));await p.route('**/api/job/7',r=>r.fulfill({contentType:'application/json',body:JSON.stringify({id:7,status:'READ',raw:'status=READ payload=4e711d5e32c9911421320f51145e32 raw=03010903',ident:[]})}))
  await p.click('#diagMenu [data-panel=faults]');await p.click('#check');await until(()=>document.querySelectorAll('#dtc .fault').length===3);const cards=await p.evaluate(()=>[...document.querySelectorAll('#dtc .fault')].map(x=>x.textContent))
  assert.match(cards[0],/^Датчик температуры двигателя.*есть сейчас.*обороты 1160 об.мин, воздух 28 °C/);assert.match(cards[1],/^Лямбда-регулирование на пределе.*была раньше.*нагрузка 33 из 255/);assert.match(cards[2],/описания BMW расходятся.*ЭБУ её ещё проверяет/)
  await p.unroute('**/api/job/7');await p.click('#diagMenu [data-panel=memory]');assert.equal(await p.evaluate(()=>memLen.max+' '+memLen.value),'12 12');await p.click('#diagMenu [data-panel=all]');assert.equal(await p.evaluate(()=>document.querySelectorAll('#jobs tr').length),25);await stop();await until(()=>state.source==='none');await p.click('[data-page=tune]');ok('the workshop page shows what these blocks have')
  for(const f of mine){const name=path.basename(f),say=t=>`${name}: ${t}`
   await open(name,fs.readFileSync(f));await start(85);await until(()=>state.frame?.rpm>500&&!state.frame.start);await later(20)
   const idle=await p.evaluate(()=>({rpm:state.frame.rpm,wide:state.frame.wide,model:state.file.engine}));assert(idle.rpm>600&&idle.rpm<1250,say('idle '+idle.rpm));assert(idle.wide>13&&idle.wide<16.5,say('idle AFR '+idle.wide))
   // a map in work shows it, and the cell it works in
   assert(await p.evaluate(()=>{const m=maps.find(m=>m.title.startsWith('Топливо: холостой ход')&&live?.has(m.id))||maps.find(m=>m.title.startsWith('Угол зажигания: холостой ход')&&live?.has(m.id));if(!m)return false;pick(m);const q=livePoint();return!!q&&Number.isFinite(q.r)&&Number.isFinite(q.c)}),say('idle map'))
   await p.evaluate(()=>api('record?on=true',{}));await ctl('pedal',30);await ctl('load',60);await later(15)
   const drive=await p.evaluate(()=>({rpm:state.frame.rpm,wide:state.frame.wide,tab:maps.filter(m=>live?.has(m.id)&&/^(Топливо|Угол зажигания): обычная езда/.test(m.title)).map(m=>m.title)}));assert(drive.rpm>900&&drive.wide>11.5&&drive.wide<19/* the factory tables have lean dips, see below */,say(JSON.stringify(drive)))
   assert(drive.tab.some(t=>t.startsWith('Топливо'))&&drive.tab.some(t=>t.startsWith('Угол')),say('maps in work '+drive.tab))
   // an edit of every spark map in work, 6 degrees later, reaches the running program
   const spark=()=>p.evaluate(()=>state.frame.ign),was=await spark();await p.evaluate(async()=>{const h=a=>[...a].map(x=>x.toString(16).padStart(2,'0')).join('');await api('patch',maps.filter(m=>/^Угол зажигания: (обычная езда|полный газ)/.test(m.title)).map(m=>{const a=m.addr-calStart,o=cal.slice(a,a+cells(m));return{addr:m.addr,expected:h(o),next:h(o.map(x=>Math.max(0,x-8)))}}))})
   await later(6);const now=await spark();assert(was-now>3&&was-now<9,say(`spark ${was} -> ${now}`));await p.evaluate(()=>undo.click());await later(3)
   const csv=await p.evaluate(async()=>{await api('record?on=false',{});const l=await api('logs');return(await fetch('/api/logs/get?name='+encodeURIComponent(l[0]),{headers:{'X-Key':KEY}})).text()});assert(csv.split('\n')[1].startsWith('Time_s,RPM,Load_raw,'),say('log'))
   await stop();await until(()=>state.source==='none')
   // the factory fuel tables answer the unevenness of the real air flap, which the bench does not have: dips under 2500 and near 4000 are theirs
   await p.evaluate(()=>api('pull?road=true',{}));await until(()=>state.bench.pull&&!state.bench.pull.running,null,90000);const run=await p.evaluate(async()=>{const v=await api('pull');return{e:state.bench.pull.error,f:v.factory,r:v.runs[0]}});assert.equal(run.e,'');const top=Math.max(...run.r.rows.map(r=>r.nm)),kw=Math.max(...run.r.rows.map(r=>r.nm*r.rpm/9549))
   assert(Math.abs(top/run.f.nm-1)<.1&&Math.abs(kw/run.f.kw-1)<.12,say(`dyno ${top} Nm ${kw.toFixed(0)} kW against ${run.f.nm} and ${run.f.kw}`));assert(run.r.limit>5900&&run.r.limit<6900,say('limit '+run.r.limit))
   assert(run.r.rows.every(r=>r.duty>5&&r.duty<100&&r.ms>1&&r.ms<15),say('injection'))
   ok(say(`${idle.model} l, idle ${idle.rpm.toFixed(0)}, dyno ${top} Nm and ${kw.toFixed(0)} kW (BMW ${run.f.nm} and ${run.f.kw}), cut at ${run.r.limit}`))}
  assert.deepEqual(errors,[])
 }finally{await b.close();srv.kill()}
})().catch(e=>{console.error(e);process.exit(1)})
