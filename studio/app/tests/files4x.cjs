// Siemens MS43 (seven programs) and MS42 (two): files only, no bench. No program of these blocks lies in the repository, so the test works on a file made here: the marks of the program, the lengths of the axes, the places counted by each checksum, and nothing else.
// With FILES4X=<own full files, separated by ;> every one of them is opened, edited and compared too.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),path=require('path'),fs=require('fs'),assert=require('assert/strict'),ok=t=>console.log('PASS',t),only=process.argv[2]
const all=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/blocks.json'))),bin=(name,buffer)=>({name,mimeType:'application/octet-stream',buffer})
const T=Array.from({length:256},(_,i)=>{let v=i;for(let k=0;k<8;k++)v=v&1?v>>>1^0xA001:v>>>1;return v})
const total=(d,s)=>{let v=s.init;for(const[a,b]of s.parts)if(s.kind==='w')for(let i=a;i<b;i+=2)v=(v+d.readUInt16LE(i))>>>0;else for(let i=a;i<b;i++)v=v>>>8^T[(v^d[i])&255];return v},wide=s=>s.kind==='w'?4:2
const fix=(d,k)=>{for(const s of k.sums)d.writeUIntLE(total(d,s),s.at,wide(s));return d},good=(d,k)=>k.sums.every(s=>d.readUIntLE(s.at,wide(s))===total(d,s))
const made=k=>{const d=Buffer.alloc(k.size,0x20);for(const x of[...k.sign,...k.shape,{at:k.part.at[0][0]+k.part.sign,hex:k.part.hex}])Buffer.from(x.hex,'hex').copy(d,x.at)
  for(const m of k.maps)for(const a of m.axes)if(a.at!==undefined)for(let i=0;i<a.raw.length;i++)a.enc==='word'?d.writeUInt16LE(500*(i+1),a.at+2*i):d[a.at+i]=10*(i+1)
  {const m=k.maps.find(m=>m.title.startsWith('Характеристика ДМРВ'));for(let i=0;i<256;i++)d.writeUInt16LE(i*200,m.addr+2*i)}return fix(d,k)}
async function one(id){
 const k=all.find(b=>b.id===id),srv=require('./server.cjs')(),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:860}}),errors=[];p.on('pageerror',e=>errors.push(e.message))
 const until=(f,a)=>p.waitForFunction(f,a,{timeout:30000}),toast=t=>until(t=>document.getElementById('toast').textContent.includes(t),t),put=(n,d)=>p.setInputFiles('#openFile',bin(n,d))
 const open=async(name,d)=>{await put(name,d);await until(n=>fileName.textContent===n&&document.body.dataset.block===block.id&&state.file?.source===n,name);assert.equal(await p.evaluate(()=>block.id),id)},save=async(b='#save')=>{const[d]=await Promise.all([p.waitForEvent('download'),p.click(b)]);return fs.readFileSync(await d.path())}
 const edit=async(src,name)=>{ // one cell and the checksums over it change in the file, nothing else; undone it is the old file
  await open(name,src);const places=new Set(k.sums.flatMap(s=>[...Array(wide(s)).keys()].map(i=>s.at+i)))
  for(const m of[k.maps[0],k.maps.find(m=>m.title.startsWith('Отсечка: мягкая')),k.maps.find(m=>!m.const&&m.addr>=k.sums[0].parts.at(-1)[0]&&k.sums[0].kind==='w')||k.maps[3]]){
   await p.evaluate(id=>pick(maps.find(m=>m.id===id)),m.id);await p.click('[data-op=inc]');await until(()=>fileEdits.textContent.includes('1'));const d=await save(),diff=[];for(let i=0;i<d.length;i++)if(d[i]!==src[i]&&!places.has(i))diff.push(i)
   assert.deepEqual(diff,[m.addr]);assert(good(d,k));assert(!d.equals(src));await p.click('#undo');await until(()=>!fileEdits.textContent);assert((await save()).equals(good(src,k)?src:fix(Buffer.from(src),k)))}}
 try{
  await p.goto(url);await p.waitForSelector('#grid td');const toy=made(k),part=toy.subarray(k.part.at[0][0],k.part.at[0][0]+k.part.at[0][1])
  await put('p.bin',part);await toast('самой программы блока в нём нет');await edit(toy,'made.bin');ok(`${id}: ${k.maps.length} tables, an edit changes one cell and the right ones of ${k.sums.length} checksums`)
  const bad=[];for(let from=0;from<k.maps.length;from+=250)bad.push(...await p.evaluate(from=>{const out=[];for(const m of maps.slice(from,from+250)){openGroups.clear();pick(m);const t=[...document.querySelectorAll('#grid td')];if(t.length!==m.rows*m.cols||t.some(x=>!/\d/.test(x.textContent)||x.textContent.includes('NaN')))out.push(m.id+' '+m.title);if([...document.querySelectorAll('#grid th')].some(x=>/NaN|undefined/.test(x.textContent)))out.push('axis '+m.id)}return out},from));assert.deepEqual(bad,[]);ok('every table is drawn')
  // the maker's own label stands behind the Russian name, both find the table
  for(const t of['ip_iga_ron_98_pl_ivvt','бензин 98']){await p.fill('#search',t);await until(()=>mapList.querySelectorAll('.map').length>0);assert(await p.evaluate(()=>[...mapList.querySelectorAll('.map')].some(b=>/^Угол зажигания: обычная езда, бензин 98 \(ip_iga_ron_98_pl_ivvt__n__maf\)/.test(b.textContent))),t)}await p.fill('#search','');ok('found by either name')
  for(const[at,why]of[[k.shape[0].at,'по другим адресам'],[k.sign[0].at,'Из блоков на 512 КБ']]){const d=Buffer.from(toy);d[at]^=0x55;await put('x.bin',d);await toast(why)}
  await put('x.bin',toy.subarray(0,300000));await toast('256 или 512');ok('a moved table, another program and another size are refused')
  // the settings alone go into the full file opened before and come out as they were
  const whole=Buffer.from(toy);whole.writeUInt16LE(whole.readUInt16LE(k.maps[0].addr)+7,k.maps[0].addr);fix(whole,k);const cut=whole.subarray(k.part.at[0][0],k.part.at[0][0]+k.part.at[0][1]);await open('part.bin',cut);assert((await save()).equals(whole));await p.click('[data-page=file]');assert((await save('#partGo')).equals(cut))
  assert.equal((await p.evaluate(()=>api('passport'))).sumsBad,0);await p.setInputFiles('#cmpFile',bin('was.bin',part));await until(()=>/таблиц 1, констант 0/.test(cmpSum.textContent));await p.click('[data-page=tune]');ok('settings alone: refused without a full file, then opened, compared and saved')
  // files only: no bench, no link, no diagnostics; MS42 and MS43 with the whole file run on the table, without an engine, for the workshop functions (tests/table43.cjs)
  const table=k.size===524288&&/^ms4[23]/.test(k.id)
  assert.deepEqual(await p.evaluate(async t=>{const b=state.file.block,no=async f=>{try{await f();return'works'}catch(e){return e.message}};const r=[b.bench,b.diag,b.carBauds.length,b.benchBauds.length,t?'works':await no(()=>api('ecu/start?coolant=80&baud=0',{})),(await no(()=>api('car/start?port=COM1&baud=0',{})))!=='works'];return r},table),[table,table,0,0,table?'works':`Для ${k.title} стенда ещё нет.`,true]);ok(table?'on the table only, no way to a real ECU':'no bench and no way to a real ECU')
  for(const f of(process.env.FILES4X||'').split(';').filter(Boolean)){const d=fs.readFileSync(f);if(!k.sign.every(s=>d.subarray(s.at,s.at+s.hex.length/2).equals(Buffer.from(s.hex,'hex'))))continue;await edit(d,path.basename(f));assert.equal((await p.evaluate(()=>api('passport'))).code||0,0);ok('own file '+path.basename(f))}
  assert.deepEqual(errors,[])
 }finally{await b.close();srv.kill()}
}
(async()=>{for(const id of all.filter(b=>b.proto.kind==='file'&&/^ms4[23]/.test(b.id)).map(b=>b.id))if(!only||only===id)await one(id);process.exit(0)})().catch(e=>{console.error(e);process.exit(1)})
