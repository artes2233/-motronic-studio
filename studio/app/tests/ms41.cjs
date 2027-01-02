// Siemens MS41 and MS41.3, another program for the same box. No program of this block lies in the repository, so the first part works on a file made here: the marks of the program, the lengths and addresses the catalogue asks for, and nothing else.
// With MS41_FILE=<a full 256 KB image of 1429861, its owner's own> and MS41_3_FILE=<the same for MS41.3> the second part starts the bench on it.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),path=require('path'),fs=require('fs'),assert=require('assert/strict'),ok=t=>console.log('PASS',t),shots=process.env.SHOTS
const all=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/blocks.json'))),bin=(name,buffer)=>({name,mimeType:'application/octet-stream',buffer})
const crc=(d,s)=>{let v=d.readUInt16BE(s.seed);for(let i=s.a;i<s.b;i++){v^=d[i];for(let n=0;n<8;n++)v=v&1?v>>>1^0xA001:v>>>1}return v} // CRC-16, bits from the low end, each part has its own first word
const made=k=>{const d=Buffer.alloc(k.size,0x20);if(k.id==='ms41_3')d.write('SHINDE1SS1',0x173B4,'latin1');for(const x of[...k.sign,...k.shape])Buffer.from(x.hex,'hex').copy(d,x.at)
  for(const m of k.maps)for(const a of m.axes)if(a.at!==undefined&&a.enc)for(let i=0;i<a.raw.length;i++)a.enc==='word'?d.writeUInt16LE(500*(i+1),a.at+2*i):d[a.at+i]=10*(i+1)
  for(const s of k.sums)d.writeUInt16LE(crc(d,s),s.at);return d}
const partOf=d=>Buffer.concat([d.subarray(0x14000,0x18000),d.subarray(0x10000,0x12000)]) // the calibration alone, as the tools for MS41 pass it
async function one(id,file){
 const k=all.find(b=>b.id===id)
 const srv=require('./server.cjs')(),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:860}}),errors=[];p.on('pageerror',e=>errors.push(e.message))
 const wait=t=>p.waitForTimeout(t),until=(f,a,ms=90000)=>p.waitForFunction(f,a,{timeout:ms}),toast=t=>until(t=>document.getElementById('toast').textContent.includes(t),t),shot=n=>shots&&p.screenshot({path:`${shots}/${n}_${id}.png`})
 const open=async(name,d)=>{await p.setInputFiles('#openFile',bin(name,d));await until(n=>fileName.textContent===n&&document.body.dataset.block===block.id&&state.file?.source===n,name);assert.equal(await p.evaluate(()=>block.id),id)},save=async(b='#save')=>{const[d]=await Promise.all([p.waitForEvent('download'),p.click(b)]);return fs.readFileSync(await d.path())}
 const check=async(src,name)=>{ // every table is drawn, one cell and its own checksum change in the file, nothing else
  await open(name,src);const bad=await p.evaluate(()=>{const out=[];for(const m of maps){pick(m);const t=[...document.querySelectorAll('#grid td')];if(t.length!==m.rows*m.cols||t.some(x=>!/\d/.test(x.textContent)||x.textContent.includes('NaN')))out.push(m.id+' '+m.title);if([...document.querySelectorAll('#grid th')].some(x=>/NaN|undefined/.test(x.textContent)))out.push('axis '+m.id)}return out});assert.deepEqual(bad,[])
  for(const m of[k.maps[0],k.maps.find(m=>m.title==='Холостой ход: обороты')]){ // MS41.3 keeps its bigger tables where no checksum looks
  await p.evaluate(id=>pick(maps.find(m=>m.id===id)),m.id);await p.click('[data-op=inc]');await until(()=>fileEdits.textContent.includes('1'));const d=await save(),sum=k.sums.filter(s=>m.addr>=s.a&&m.addr<s.b);assert.equal(sum.length,id==='ms41_3'&&m===k.maps[0]?0:1);assert.equal(d.length,k.size)
  const diff=[];for(let i=0;i<d.length;i++)if(d[i]!==src[i]&&!sum.some(s=>i===s.at||i===s.at+1))diff.push(i);assert.deepEqual(diff,[m.addr]);for(const s of k.sums)assert.equal(d.readUInt16LE(s.at),crc(d,s),s.at.toString(16));await p.click('#undo');await until(()=>!fileEdits.textContent);assert((await save()).equals(src))}}
 try{
  await p.goto(url);await p.waitForSelector('#grid td');const toy=made(k),part=partOf(toy);await p.setInputFiles('#openFile',bin('p.bin',part));await toast('самой программы блока в нём нет');await check(toy,'made.bin');ok(`${k.maps.length} tables, an edit changes one cell and one of ${k.sums.length} checksums, undone it is the old file`)
  for(const[at,why]of[[k.shape[0].at,'по другим адресам'],[k.sign[0].at,'программа пока не знает']]){const d=Buffer.from(toy);d[at]^=0x55;await p.setInputFiles('#openFile',bin('x.bin',d));await toast(why)}
  await p.setInputFiles('#openFile',bin('x.bin',toy.subarray(0,200000)));await toast('Нужен файл прошивки');ok('a moved table, another program and another size are refused')
  // the calibration alone: it goes into the full file opened before, and comes out as it was
  part.writeUInt16LE(part.readUInt16LE(k.maps[0].addr>=0x14000?k.maps[0].addr-0x14000:0)+7,k.maps[0].addr-0x14000);const whole=Buffer.from(toy);part.copy(whole,0x14000,0,0x4000);part.copy(whole,0x10000,0x4000);for(const s of k.sums)whole.writeUInt16LE(crc(whole,s),s.at)
  await open('part.bin',partOf(whole));assert((await save()).equals(whole));await p.click('[data-page=file]');assert((await save('#partGo')).equals(partOf(whole)));assert.equal((await p.evaluate(()=>api('passport'))).sumsBad,0);await p.setInputFiles('#cmpFile',bin('was.bin',partOf(toy)));await until(()=>/таблиц 1, констант 0/.test(cmpSum.textContent));await p.click('[data-page=tune]');ok('settings alone, 24 KB: refused without a full file, then opened, compared and saved')
  // an S52 is chosen by hand, only here; a curve of the air meter that falls is named when the file is opened
  assert.equal(await p.evaluate(async()=>{apply(await api('bench',{what:'litres',value:3.2}));return[state.bench.litres,[...litres.options].filter(o=>!o.hidden).map(o=>o.value)].join()}),'3.2,0,2.5,2,2.8,3.2');await p.evaluate(async()=>apply(await api('bench',{what:'litres',value:0})))
  {const m=k.maps.find(m=>m.title==='Характеристика ДМРВ'),d=Buffer.from(toy);for(let i=0;i<256;i++)d.writeUInt16LE((i*40>>8>>2)<<8|(i*40&255)>>2,m.addr+2*i);for(const s of k.sums)d.writeUInt16LE(crc(d,s),s.at);await p.setInputFiles('#openFile',bin('torn.bin',d));await toast('Похоже, файл испорчен');for(let i=0;i<256;i++)d.writeUInt16LE(i*10,m.addr+2*i);for(const s of k.sums)d.writeUInt16LE(crc(d,s),s.at);await open('sound.bin',d);assert.equal(await p.evaluate(()=>meterFalls(orig)),0);await p.setInputFiles('#openFile',bin('own.bin',toy));await until(()=>fileName.textContent==='own.bin')};ok('an S52 by hand, a torn curve of the air meter is named')
  // the fault page: ten bytes a fault, the list as the program on the bench gave it with the throttle sensor unplugged; the answers are put in here, the engine stands
  {const card=await p.evaluate(async()=>{
    // A labelled response-format fixture: no backend diagnostic request is
    // forwarded, no engine or transport started. The production owner guard
    // still applies to the synthetic connection and its matching/stale replies.
    const real=window.fetch,original=await api('state'),owner='fixture-ms41-dtc-owner'
    const mock={...original,source:'virtual',diagOwner:owner,diag:true,frame:null,paused:true};let wrong=true,sent=0
    const json=x=>Promise.resolve(new Response(JSON.stringify(x),{headers:{'Content-Type':'application/json'}}))
    window.fetch=(u,o)=>{
      if(/api\/state(?:\?|$)/.test(u))return json(mock)
      if(/api\/job\//.test(u)){
        sent++;const q=new URL(u,location.href)
        if(!q.pathname.endsWith('/7')||q.searchParams.get('owner')!==owner)throw Error('unexpected diagnostic fixture request')
        return json({id:7,status:'READ',raw:'status=READ payload=0c7101281c14b3ff0000419801281704b5880000fa210128000000000000 raw=a003',ident:[],owner:wrong?'stale-fixture-owner':owner})
      }
      return real(u,o)
    }
    const wait=async f=>{for(let i=0;i<80;i++){if(f())return;await new Promise(r=>setTimeout(r,50))}throw Error('diagnostic fixture timeout')}
    try{
      apply(mock);go('diag');document.querySelector('[data-panel=faults]').click()
      $('check').click();await wait(()=>$('diagInfo').textContent.includes('Ответ другого сеанса'))
      const stale=document.querySelectorAll('#dtc .fault').length
      wrong=false;$('check').click();await wait(()=>document.querySelectorAll('#dtc .fault').length===3)
      const jobs=[...document.querySelectorAll('#diagMenu button')].filter(b=>b.dataset.panel&&!b.hidden).map(b=>b.dataset.panel)
      const t=[...document.querySelectorAll('#dtc .fault')].map(x=>x.textContent)
      document.querySelector('[data-panel=parts]').click();const parts=document.querySelectorAll('#actuators tr').length
      for(const n of jobs)document.querySelector('[data-panel='+n+']').click()
      return{t,jobs,parts,stale,sent}
    }finally{
      window.fetch=real
      // The last mocked polling response can still be in flight. A real,
      // same-value offline bench setting advances the server sequence so no
      // fixture state can be applied after the actual disconnected state.
      const restored=await api('bench',{what:'litres',value:original.bench.litres})
      if(restored.source!=='none'||restored.diagOwner||restored.seq<=mock.seq)throw Error('fixture cleanup did not restore disconnected backend')
      apply(restored)
      await wait(()=>state.source==='none'&&!state.diagOwner&&state.seq>=restored.seq)
    }
  })
   assert.equal(card.stale,0);assert.equal(card.sent,2);assert.match(card.t[0],/Датчик положения дросселяесть сейчас.*напряжение выше.*обороты 896 об\/мин, нагрузка 109 мг, двигатель 86 °C, дроссель 4\.97 В.*Код 12, P0121/);assert.match(card.t[1],/Датчик распредвалабыла раньше.*неправдоподобен.*P0340/);assert.match(card.t[2],/Вентиляция бака/);assert(!card.jobs.includes('co')&&card.jobs.includes('parts'),card.jobs.join());assert.equal(card.parts,id==='ms41_3'?16:11);await p.click('[data-page=tune]');ok('the fault page names what the program stored, and has the outputs of this block')}
  await until(()=>state.source==='none'&&!state.diagOwner)
  assert.deepEqual(await p.evaluate(()=>[cmpStock.hidden,gateOf('auto')?.[0],gateOf('diag'),trimGateFor.f()?.[0]]),[true,'Нужен работающий двигатель или готовая запись',null,`Для ${k.title} такого нет`]);ok('what is not made for this block yet says so')
  // the page of the tuning with answers put in here: three tables with their percents, the curve of the meter in its own units, one number for the injectors
  {const got=await p.evaluate(async()=>{const real=window.fetch,set=tuneSet(),m=id=>maps.find(x=>x.id===id),base=Math.min(...set.map(t=>m(t.id).addr)),meter=m(20000+0x2B4A),raw=[...Array(256).keys()].map(i=>rd(cal,meter,i));let goal='tables'
    const T=t=>{const n=cells(m(t.id)),f=v=>Array(n).fill(v);return{id:t.id,name:t.name,start:m(t.id).addr-base,error:f(8),data:f(1),sure:f(90),pm:f(1),visits:f(3),time:f(2),noise:f(1),weak:f(''),was:[...Array(n).keys()].map(i=>rd(cal,m(t.id),i))}}
    const gate=gateOf;gateOf=()=>null;const next=async g=>{goal=g;await new Promise(r=>setTimeout(r,400));await auto()};window.fetch=(u,o)=>/api\/tune(\?|$)/.test(u)?Promise.resolve(new Response(JSON.stringify({on:true,status:'',alarm:'',accepted:9,skipped:0,ready:5,changed:false,cause:'',collecting:true,options:{idle:14.7,part:14.7,wot:12.8,auto:false,step:5,limit:25,sensor:'wide',goal,sure:50},overall:{factor:.8,spread:.01,points:9,pm:.5,sure:99},fuel:{now:1,was:1,next:.8},goals:state.file.block.goals,maf:{error:Array(17).fill(3),data:Array(17).fill(1),sure:Array(17).fill(90),was:raw,now:raw,next:raw},tables:set.map(T)}),{headers:{'Content-Type':'application/json'}})):real(u,o)
    go('auto');const out={goals:state.file.block.goals,names:set.map(t=>t.name),tabs:[]};for(const t of set){tab=t.id;await auto();out.tabs.push([document.querySelectorAll('#aGrid td').length,cells(m(t.id)),/NaN|undefined/.test(aGrid.textContent)])}
    gateKey='';pageGate();await next('maf');out.curve=aCurve.width>0&&!aMaf.hidden;await next('injectors');out.inj=aInjBox.textContent;out.help=aHelp.textContent;window.fetch=real;gateOf=gate;gateKey='';tab=set[0].id;return out})
   assert.deepEqual([got.goals.join(),got.names.join()],['tables,maf,injectors','Топливо,Добавка при VANOS,Полный газ']);for(const[a,b,bad]of got.tabs)assert(a===b&&!bad,JSON.stringify(got.tabs));assert(got.curve&&/0\.800/.test(got.inj)&&!/NaN|undefined/.test(got.inj+got.help),JSON.stringify([got.curve,got.inj,got.help]));await p.click('[data-page=tune]');ok('the page of the tuning: three tables, the meter, one number for the injectors')}
  if(!file){console.log('SKIP the bench: its file is not given');assert.deepEqual(errors,[]);return}
  // ---- the owner's own program on the bench
  const src=fs.readFileSync(file);await check(src,'own.bin');const pass=await p.evaluate(()=>api('passport'));assert.equal(pass.sumsBad,0);assert.equal(pass.code,0);ok('own file: the program is known, all checksums right')
  const knob=(id,v)=>p.evaluate(([id,v])=>{$(id).value=v;$(id).dispatchEvent(new Event('input'))},[id,v]),mean=k=>p.evaluate(async k=>{let s=0;for(let i=0;i<20;i++){s+=state.frame[k];await new Promise(r=>setTimeout(r,60))}return s/20},k)
  await p.click('[data-page=tune]');await p.click('[data-src=bench]');await until(()=>/M52 с VANOS, 2,[058] л/.test(linkInfo.textContent));await p.click('#timeBox summary');await p.selectOption('#speed','2');await p.click('#start');await until(()=>state.frame?.rpm>600);await wait(4000)
  const aim=await p.evaluate(()=>state.frame.idleTarget),rpm=await mean('rpm');assert(Math.abs(rpm-aim)<80,rpm+' '+aim);const names=await p.evaluate(()=>maps.filter(using).map(m=>m.title));for(const n of['Топливо: время впрыска','Угол зажигания: холостой ход','Холостой ход: обороты','Характеристика ДМРВ'])assert(names.includes(n),n);assert(!names.includes('Угол зажигания: обычная езда'));ok(`idle ${rpm.toFixed(0)} rpm, wanted ${aim}; ${names.length} tables are being read, the right ones among them`)
  await p.evaluate(()=>pick(maps.find(m=>m.title==='Холостой ход: обороты')));await p.focus('#gridWrap');await p.keyboard.press('Control+a');await p.fill('#setValue','1000');await p.press('#setValue','Enter');await until(()=>state.frame.idleTarget===1000);await wait(5000);const up=await mean('rpm');assert(Math.abs(up-1000)<80,String(up));await p.click('#undo');await until(a=>Math.abs(state.frame.idleTarget-a)<20,aim);ok(`idle speed 1000 written on the running engine: ${up.toFixed(0)} rpm, and taken back`)
  await knob('pedal',30);await wait(700);await knob('load',70);await until(()=>state.frame.rpm>1500&&using(maps.find(m=>m.title==='Угол зажигания: обычная езда')));await wait(2500);await p.evaluate(()=>pick(maps.find(m=>m.title==='Угол зажигания: обычная езда')));await wait(600)
  const at=await p.evaluate(()=>[livePoint(),V.row.raw,V.col.raw,state.frame.rpm,state.frame.loadMs,map.axes[1].k]);const near=(l,x)=>{const i=Math.min(l.length-2,Math.floor(x));return l[i]+(l[i+1]-l[i])*(x-i)};assert(at[0]);assert(Math.abs(near(at[1],at[0].r)-at[3])<250,JSON.stringify(at));assert(Math.abs(near(at[2],at[0].c)*at[5]-at[4])<25,JSON.stringify(at));await shot('drive');ok('the live point stands at the speed and the load of the engine')
  await p.click('[data-page=engine]');await until(()=>document.querySelectorAll('.chip').length>10);await wait(800);const chips=await p.evaluate(()=>[...document.querySelectorAll('.chip')].map(c=>c.getAttribute('aria-label')).join('|'));assert(!/NaN|undefined/.test(chips),chips);assert(/Датчик ОЖ: \d+ °C/.test(chips),chips);await shot('engine');ok('engine page: '+chips.split('|').slice(0,6).join(', '))
  await p.evaluate(()=>api('record?on=true',{}));await wait(3000);const csv=await p.evaluate(async()=>{const t=await(await fetch('/api/log.csv',{headers:{'X-Key':KEY}})).text();await api('record?on=false',{});return t});assert(/Load_mg/.test(csv));await p.click('#stop');await until(()=>state.source==='none');ok('a recording with the load in milligrams')
  // played back, the point stands at the speed of the recording with every picture of the screen
  await p.setInputFiles('#logFile',{name:'ride.csv',mimeType:'text/csv',buffer:Buffer.from(csv)});await wait(1000);await p.click('[data-page=tune]');await p.evaluate(()=>{pick(maps.find(m=>m.title==='Топливо: время впрыска'));rpPlay.click()});await until(()=>state.source==='replay');let near_=0
  for(let i=0;i<8;i++){await wait(230);const q=await p.evaluate(()=>[livePoint(),V.row.raw,state.frame?.rpm,state.source]);assert.equal(q[3],'replay');if(q[0]&&Math.abs(near(q[1],q[0].r)-q[2])<120)near_++}assert(near_>=6,'points at their place: '+near_);ok('the recording played back')
  assert.deepEqual(errors,[]);ok('no page errors')
 }finally{await b.close();srv.kill()}
}
(async()=>{for(const[id,f]of[['ms41',process.env.MS41_FILE],['ms41_3',process.env.MS41_3_FILE]]){console.log(id);await one(id,f)}})().catch(e=>{console.error('FAIL',e);process.exit(1)})
