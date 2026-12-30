// Every supported ECU program: recognised by itself, all tables drawn, an edit saved with the right checksum, the layout guarded.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),{spawn}=require('child_process'),path=require('path'),fs=require('fs'),assert=require('assert/strict'),shots=process.env.SHOTS,ok=t=>console.log('PASS',t)
const root=path.join(__dirname,'../../..'),blocks=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/blocks.json')))
const image=b=>fs.readFileSync(path.join(root,b.id==='7951'?'firmware/7951/7951.bin':`firmware/blocks/${b.id}.bin`)),bin=(name,buffer)=>({name,mimeType:'application/octet-stream',buffer})
const total=(d,s)=>d.subarray(s.a,s.b).reduce((x,y)=>x+y,0)&65535,stored=(d,s)=>s.hi?d.readUInt16BE(s.at):d.readUInt16LE(s.at)
;(async()=>{
 const srv=require('./server.cjs')(),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim())))
 const b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:860}}),errors=[];p.on('pageerror',e=>errors.push(e.message))
 const toast=t=>p.waitForFunction(t=>document.getElementById('toast').textContent.includes(t),t),open=async(name,d)=>{await p.setInputFiles('#openFile',bin(name,d));await p.waitForFunction(n=>fileName.textContent===n,name)}
 const save=async()=>{const[d]=await Promise.all([p.waitForEvent('download'),p.click('#save')]);return fs.readFileSync(await d.path())}
 try{
  await p.goto(url);await p.waitForSelector('#grid td')
  for(const k of blocks.slice(1).concat(blocks[0])){if(k.id.startsWith('ms41')||k.proto.kind==='file')continue // no image of these may lie here, see ms41.cjs and files4x.cjs
    const src=image(k);await open(k.id+'.bin',src);await p.waitForFunction(id=>document.body.dataset.block===id,k.id)
    // every table and constant is drawn with finite numbers and ordered axes
    const bad=await p.evaluate(()=>{const out=[];for(const m of maps){pick(m);const t=[...document.querySelectorAll('#grid td')];if(t.length!==m.rows*m.cols||t.some(x=>!/\d/.test(x.textContent)||x.textContent.includes('NaN')))out.push(m.id+' '+m.title);if([...document.querySelectorAll('#grid th')].some(x=>/NaN|undefined/.test(x.textContent)))out.push('axis '+m.id)}return out})
    assert.deepEqual(bad,[],k.id)
    // breakpoints on the screen are the ones in the catalogue made from the same image
    const axes=await p.evaluate(()=>maps.map(m=>m.axes.map(a=>a.raw.join())+'|'+m.axes.map(a=>a.var)));assert.deepEqual(axes,k.maps.map(m=>m.axes.map(a=>a.raw.join())+'|'+m.axes.map(a=>a.var)),k.id)
    // edit the first fuel table, undo, redo, save: only the cell and the checksums change
    await p.evaluate(()=>pick(maps[0]));if(shots&&['413','ms40_0','404'].includes(k.id))await p.screenshot({path:`${shots}/block_${k.id}.png`})
    await p.click('[data-op=inc]');await p.waitForFunction(()=>fileEdits.textContent.includes('1'));const d=await save(),m=k.maps[0],diff=[];assert.equal(d.length,k.size)
    for(let i=0;i<d.length;i++)if(d[i]!==src[i]&&!k.sums.some(s=>i===s.at||i===s.at+1))diff.push(i);assert.deepEqual(diff,[m.addr],k.id)
    for(const s of k.sums)assert.equal(stored(d,s),total(d,s),k.id+' checksum')
    // Siemens: numbers with a sign and temperature codes go both ways, in the unit the user sees
    if(k.id.startsWith('ms40')){
      const put=(t,v)=>p.evaluate(async([t,v])=>{pick(maps.find(m=>m.title===t));setValue.value=v;OPS.set();await chain;const i=map.addr-calStart,r=[cal[i],cell(map)];await api('undo',{});takeCal(await api('cal'));return r;function cell(m){return show(m,rd(cal,m,0),0)}},[t,v])
      assert.deepEqual(await put('Подстройка: воздух холостого хода','-1,1'),[252,'-1.1'],k.id);assert.deepEqual(await put('Угол зажигания: поправка цилиндра 3','-3'),[248,'-3.0'],k.id);assert.deepEqual(await put('Угол зажигания: поправка цилиндра 3','1,5'),[4,'1.5'],k.id)
      const[raw,seen]=await put('Детонация: слушать, если мотор теплее','60');assert(raw>90&&raw<100&&seen==='60',raw+' '+seen);assert(!k.maps.some(m=>/^Таблица \d/.test(m.title)),'a table without a name')
    }
    await p.click('[data-page=file]');await p.waitForSelector('#cmpTable tr');const t=await p.locator('#cmpTable').innerText();assert(t.includes(m.title),t);assert((await p.locator('#cmpSum').innerText()).includes(k.maps[0].cols*k.maps[0].rows>1?'таблиц 1, констант 0':''),k.id)
    await p.waitForFunction(t=>document.getElementById('passport').innerText.includes(t),k.title);if(shots&&k.id==='413')await p.screenshot({path:shots+'/block_file.png'})
    await p.click('[data-page=tune]');await p.click('#undo');await p.waitForFunction(()=>!fileEdits.textContent)
    // every block has its bench now; the page of the engine asks to start it (for a V8 it says that there is no drawing)
    await p.waitForFunction(id=>state.file.block.id===id,k.id);await p.click('[data-page=engine]');const files=await p.evaluate(()=>[document.querySelector('[data-src=bench]').disabled,dock.gates.engine.hidden,/пока нет стенда/.test(dock.gates.engine.innerText),engine.hidden]);assert.deepEqual(files,[false,false,false,true],k.id);await p.click('[data-page=tune]')
    console.log('PASS',k.id.padEnd(9),k.title,'-',k.maps.length,'maps, edit, checksum, comparison')
  }
  // a file of another ECU is not compared cell by cell, a moved table is refused, an unknown file too
  await p.click('[data-page=file]');await p.setInputFiles('#cmpFile',bin('m3.bin',image(blocks.find(k=>k.id==='413m3'))));await toast('У них разные карты')
  const k=blocks.find(k=>k.id==='413'),moved=Buffer.from(image(k));moved[k.maps[0].axes[0].at-1]++;await p.setInputFiles('#openFile',bin('moved.bin',moved));await toast('по другим адресам')
  await p.setInputFiles('#openFile',bin('zero.bin',Buffer.alloc(65536)));await toast('пока не знает');assert.equal(await p.locator('#fileName').innerText(),'7951.bin');ok('foreign, moved and unknown files are refused, the project stays')
  // a chip updated through the diagnostic plug: a second record names new constants, a new copy of a table and a new list; the app must work with these and not with the old ones
  const u=blocks.find(k=>k.id==='413_609'),chip=Buffer.from(image(u)),rec=0xFE14,free=0xF7A8,t0=chip.readUInt16LE(u.dir+0x68),n=12,list=chip.subarray(u.dir,u.end+2) // table 0068, the first fuel of a cold start
  chip.copy(chip,free,0xE002,0xE10A);chip.copy(chip,free+0x108,0xE10A,0xE292);const own=free+0x108+0x188;chip.copy(chip,own,t0,t0+n);Buffer.from(list).copy(chip,own+n);const dir=own+n,end=dir+list.length;chip.writeUInt16LE(dir,dir);chip.writeUInt16LE(own,dir+0x68)
  chip.copy(chip,rec-16,0xFE24,0xFE34);[free,free+0x108,0xE292,dir,end].forEach((v,i)=>chip.writeUInt16BE(v,rec-32+2*i));chip.fill(0,rec-22,rec-16);chip.writeUInt16BE(chip.subarray(0xE002,end-2).reduce((a,b)=>a+b,0)&65535,end-2)
  await open('plain609.bin',image(u));await open('updated.bin',chip);const w=await p.evaluate(()=>[block.moved,maps.find(m=>m.id===104).addr,maps.find(m=>m.id===1001).addr,maps[0].addr]);assert.deepEqual(w,[[104],own+7,free+0x30,u.maps[0].addr],JSON.stringify(w))
  await p.click('[data-page=tune]');await p.evaluate(()=>pick(maps.find(m=>m.id===104)));await p.click('[data-op=inc]');await p.waitForFunction(()=>fileEdits.textContent.includes('1'));const g=await save(),was=u.maps.find(m=>m.id===104).addr;assert.equal(g[own+7],chip[own+7]+1);assert(g.subarray(was,was+5).equals(chip.subarray(was,was+5)))
  assert.equal(g.readUInt16BE(end-2),g.subarray(0xE002,end-2).reduce((a,b)=>a+b,0)&65535);await p.click('[data-page=file]');await p.waitForFunction(()=>passport.innerText.includes('Обновление BMW'));await p.setInputFiles('#cmpFile',bin('plain.bin',image(u)));await p.waitForFunction(()=>/таблиц 1, констант 0/.test(cmpSum.textContent));await open('again609.bin',image(u));assert.equal(await p.evaluate(()=>maps.find(m=>m.id===104).addr),was);await open('updated2.bin',chip);assert.equal(await p.evaluate(()=>maps.find(m=>m.id===104).addr),own+7);await p.click('[data-page=tune]')
  chip.writeUInt16BE(0x1234,rec-26);await p.setInputFiles('#openFile',bin('broken.bin',chip));await toast('испорчена');ok('a chip with a dealer update: the tables the ECU really reads are shown, edited and summed')
  // 7951 edited in its last table (next to the map directory) opens again
  const e=Buffer.from(image(blocks[0]));const last=blocks[0].maps.find(m=>m.id===99);e[last.addr]^=1;await open('last.bin',e);ok('7951 with an edited last table opens')
  // 27C512 whose halves differ only in stray bytes past the checksum is one firmware, a changed table makes two
  const h=image(blocks.find(k=>k.id==='403')),two=Buffer.concat([h,h]);two[0x799D]^=0x11;two[0x799E]^=0x68;await open('halves.bin',two);assert.equal(await p.evaluate(()=>document.body.dataset.block),'403')
  const other=Buffer.concat([h,h]);other[0x8000+0x7445]^=8;await p.setInputFiles('#openFile',bin('other.bin',other));await toast('две разные прошивки');assert.equal(await p.locator('#fileName').innerText(),'halves.bin');ok('64 KB: stray bytes are let through, two calibrations are not')
  assert.deepEqual(errors,[])
 }finally{await b.close();srv.kill()}
 process.exit(0)
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
