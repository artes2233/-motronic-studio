// The smaller blocks that have only files here: Motronic 1.7 of M42 and M43, BMS43, BMS46. No program of them lies in the repository, so the test works on files made here: the marks of the program, the lengths of the axes, right checksums, and nothing else.
// With FILES17=<own files, separated by ;> every one of them is opened, edited and compared too.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),path=require('path'),fs=require('fs'),assert=require('assert/strict'),ok=t=>console.log('PASS',t),only=process.argv[2]
const all=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/blocks.json'))).filter(b=>b.proto.kind==='file'&&b.size<524288&&(!only||b.id.startsWith(only))),bin=(name,buffer)=>({name,mimeType:'application/octet-stream',buffer})
const T=Array.from({length:256},(_,i)=>{let v=i;for(let k=0;k<8;k++)v=v&1?v>>>1^0xA001:v>>>1;return v})
const TX=Array.from({length:256},(_,i)=>{let v=i<<8;for(let k=0;k<8;k++)v=v&0x8000?(v<<1^0x1021)&0xFFFF:(v<<1)&0xFFFF;return v}) // CRC-16/XMODEM (Bosch M5.2)
const total=(d,s)=>{let v=s.init||0;for(const[a,b]of s.parts||[[s.a,s.b]])for(let i=a;i<b;i++)v=s.kind==='x'?(v<<8^TX[(v>>8^d[i])&255])&0xFFFF:s.kind==='c'?v>>>8^T[(v^d[i])&255]:v+d[i]&65535;return v}
const fix=(d,k)=>{for(const s of k.sums)s.hi?d.writeUInt16BE(total(d,s),s.at):d.writeUInt16LE(total(d,s),s.at);return d},good=(d,k)=>k.sums.every(s=>(s.hi?d.readUInt16BE(s.at):d.readUInt16LE(s.at))===total(d,s))
const made=k=>{const d=Buffer.alloc(k.size,0x20);for(const x of[...k.sign,...k.shape])Buffer.from(x.hex,'hex').copy(d,x.at)
  for(const m of k.maps)for(const a of m.axes)if(a.at!==undefined)for(let i=0;i<a.raw.length;i++)a.enc==='word'?d.writeUInt16BE(500*(i+1),a.at+2*i):d[a.at+i]=a.enc?10*(i+1):5
  return fix(d,k)}
;(async()=>{
 const srv=require('./server.cjs')(),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:860}}),errors=[];p.on('pageerror',e=>errors.push(e.message))
 const until=(f,a)=>p.waitForFunction(f,a,{timeout:30000}),toast=t=>until(t=>document.getElementById('toast').textContent.includes(t),t),put=(n,d)=>p.setInputFiles('#openFile',bin(n,d))
 const save=async(b='#save')=>{const[d]=await Promise.all([p.waitForEvent('download'),p.click(b)]);return fs.readFileSync(await d.path())}
 const open=async(k,name,d)=>{await put(name,d);await until(n=>fileName.textContent===n&&document.body.dataset.block===block.id&&state.file.source===n,name);assert.equal(await p.evaluate(()=>block.id),k.id)}
 const edit=async(k,src,name)=>{ // one cell and the checksum over it change in the file, nothing else; undone it is the old file
  await open(k,name,src);const places=new Set(k.sums.flatMap(s=>[s.at,s.at+1])),two=m=>m.bits===16
  for(const m of[k.maps.find(m=>m.rows>1&&m.cols>1),k.maps.find(m=>m.title.startsWith('Отсечка')),k.maps.filter(m=>m.rows>1).at(-1)]){
   await p.evaluate(id=>pick(maps.find(m=>m.id===id)),m.id);await p.click('[data-op=inc]');await until(()=>fileEdits.textContent.includes('1'));const d=await save(),diff=[];for(let i=0;i<d.length;i++)if(d[i]!==src[i]&&!places.has(i))diff.push(i)
   assert(diff.length>0&&diff.every(i=>i>=m.addr&&i<m.addr+(two(m)?2:1)),k.id+' '+m.title+' '+diff);assert(good(d,k));await p.click('#undo');await until(()=>!fileEdits.textContent);assert((await save()).equals(fix(Buffer.from(src),k)))}}
 try{
  await p.goto(url);await p.waitForSelector('#grid td');assert(all.length)
  for(const k of all){const toy=made(k);await edit(k,toy,k.id+'.bin')
   const bad=await p.evaluate(()=>{const out=[];for(const m of maps){openGroups.clear();pick(m);const t=[...document.querySelectorAll('#grid td')];if(t.length!==m.rows*m.cols||t.some(x=>!/\d/.test(x.textContent)||/NaN|Infinity/.test(x.textContent)))out.push(m.id+' '+m.title);if([...document.querySelectorAll('#grid th')].some(x=>/NaN|undefined/.test(x.textContent)))out.push('axis '+m.id)}return out});assert.deepEqual(bad,[])
   assert(await p.evaluate(()=>{pick(maps.find(m=>m.title.startsWith('Топливо: обычная езда')));return /Обороты, об\/мин/.test($('axisX').textContent)&&/Нагрузка/.test($('axisX').textContent)}),'the axes have names')
   {const m=k.maps.find(m=>m.title.startsWith('Угол зажигания: обычная езда')||m.title.startsWith('Угол зажигания'));await p.fill('#search',m.std);assert(await p.evaluate(t=>[...mapList.querySelectorAll('.map')].some(b=>b.textContent.startsWith(t)),m.title.split(' (')[0]),m.std);await p.fill('#search','')}
   {const d=Buffer.from(toy);d[k.shape[0].at+(k.shape[0].hex.length>2?1:0)]^=0x55;await put('x.bin',d);await toast('по другим адресам')}
   {const d=Buffer.from(toy);d[k.sign[0].at]^=0x55;await put('x.bin',d);await toast(k.size===262144?'Из блоков на 256 КБ':'программа пока не знает')}
   {const d=Buffer.from(toy).swap16();await put('turned.bin',d);await toast('переставлены соседние байты')}
   const was=Buffer.from(toy);was[k.maps.find(m=>m.rows>1).addr]^=1;fix(was,k);await p.click('[data-page=file]');await p.setInputFiles('#cmpFile',bin('was.bin',was));await until(()=>/таблиц 1, констант 0/.test(cmpSum.textContent));await p.click('[data-page=tune]')
   assert.deepEqual(await p.evaluate(async()=>{const b=state.file.block,no=async f=>{try{await f();return'works'}catch(e){return'no'}};return[b.bench,b.diag,b.carBauds.length,b.benchBauds.length,await no(()=>api('ecu/start?coolant=80&baud=0',{})),await no(()=>api('car/start?port=COM1&baud=0',{}))]}),[false,false,0,0,'no','no'])
   for(const[at,len]of k.windows||[]){ // the settings alone are a block of their own
    const id=k.id+'_'+at.toString(16).padStart(4,'0'),cut=toy.subarray(at,at+len),s=k.sums[0],m=k.maps.find(m=>m.rows>1);await put(id+'.bin',cut);await until(n=>fileName.textContent===n,id+'.bin');assert.equal(await p.evaluate(()=>block.id),id)
    await p.evaluate(id=>pick(maps.find(m=>m.id===id)),m.id);await p.click('[data-op=inc]');await until(()=>fileEdits.textContent.includes('1'));const d=await save(),whole=Buffer.from(toy);d.copy(whole,at);const diff=[];for(let i=0;i<whole.length;i++)if(whole[i]!==toy[i])diff.push(i);assert(diff.filter(i=>i!==s.at&&i!==s.at+1).every(i=>i>=m.addr&&i<m.addr+m.bits/8)&&diff.length>1,String(diff));assert.equal(whole.readUInt16BE(s.at),total(whole,s))}
   ok(`${k.id}: ${k.maps.length} tables, an edit changes one cell and the right checksum, other programs are refused, files compared, no way to a real ECU`)
   for(const f of(process.env.FILES17||'').split(';').filter(Boolean)){const d=fs.readFileSync(f);if(d.length!==k.size||path.basename(f).startsWith('part')||!k.sign.every(s=>d.subarray(s.at,s.at+s.hex.length/2).equals(Buffer.from(s.hex,'hex'))))continue;await edit(k,d,path.basename(f));const w=await p.evaluate(()=>api('passport'));assert.deepEqual([w.code,w.sumsBad],[0,0]);ok('own file '+path.basename(f))}}
  assert.deepEqual(errors,[]);process.exitCode=0
 }catch(e){console.error(e);process.exitCode=1}finally{await b.close();srv.kill();process.exit()}
})()
