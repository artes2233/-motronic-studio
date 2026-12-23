'use strict';
// Actual HTML app entry. Cross-check every rendered byte/axis against an independent
// indexed stock fixture. No device, native host, or mutation; tracking is tested separately.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {pathToFileURL}=require('node:url'),{chromium}=require('playwright-core');
const dir=path.resolve(__dirname,'..');
const fixture=path.join(dir,'../windows/v1.3.6/tests/fixtures/data');
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const mapBlob=fs.readFileSync(path.join(fixture,'tracker/body-index.csv'));
const fieldBlob=fs.readFileSync(path.join(fixture,'stock-scalars.json'));
assert.equal(sha(mapBlob),'3d8a00616bd202a1b2e58a2dd391fd4af7468f7692c60862712d479833c82736');
assert.equal(sha(fieldBlob),'19b5805252ebe3491e7d6e89827d3aba4b2b7dc68b78307f3c177fb913a2749c');
const maps=mapBlob.toString().trim().split(/\r?\n/).slice(1).map(l=>{
 const [head,axes]=l.split('"');
 const [i,tag,ptr,start,end,rows,cols,w,count,digest]=head.split(',');
 return {i:+i,tag,start:parseInt(start,16),end:parseInt(end,16),rows:+rows,cols:+cols,digest,
  axes:axes.split(';').map(s=>{const [code,values]=s.trim().split(':');return {code,values:values.split(',').map(Number)};})};
});
const fields=JSON.parse(fieldBlob).entries.map(s=>({addr:s.cpu_address_hex,width:s.width_bytes,raw:s.variants.b25.raw_bits_unsigned}));
const asc=a=>a.slice().sort(),hex=n=>n.toString(16).toUpperCase();
assert.equal(maps.length,99);assert.equal(fields.length,51);
(async()=>{
 const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{channel:'msedge'})});
 try{
  const p=await browser.newPage({viewport:{width:1440,height:900}}),errors=[],remote=[];
  const b=name=>p.getByRole('button',{name,exact:true});
  p.on('pageerror',e=>errors.push(e.message));p.on('request',r=>{if(/^https?:/.test(r.url()))remote.push(r.url())});
  p.setDefaultTimeout(14000);
  await p.goto(pathToFileURL(process.env.STUDIO_HTML||path.join(dir,'Studio.html')).href);
  await b('← Карты').click();await b('Таблица').click();
  const editor=p.locator('.maps-editor'),pageTree=p.locator('.tree'),scale=p.getByLabel('Шкала карты',{exact:true});
  assert.equal(await editor.locator('.maps-origin').textContent(),'Сток B25');
  assert.deepEqual(asc(await pageTree.locator('button code').allTextContents()),asc(maps.map(m=>m.tag)));
  await scale.selectOption('raw');
  const open=async tag=>pageTree.locator('button').filter({has:p.getByText(tag,{exact:true})}).click();
  const rendered=()=>editor.evaluate(e=>({
    selected:e.querySelector('.tabs .sel button')?.textContent,origin:e.querySelector('.maps-origin')?.textContent,
    unit:e.querySelector('.maps-units-chip')?.textContent,
    row:[...e.querySelectorAll('[role=rowheader]')].map(x=>x.textContent),
    col:[...e.querySelectorAll('[role=columnheader]')].slice(1).map(x=>x.textContent),
    body:[...e.querySelectorAll('[role=gridcell]')].map(x=>({v:+x.textContent,a:x.title.split(' ·')[0]})),
    origins:e.querySelectorAll('.cell.lit,.archivePin,[data-testid=map-operating-head]').length,
  }));
  let byteCount=0,confirmedCd=0;
  for(const m of maps){
   await open(m.tag);const r=await rendered();
   assert.equal(r.selected,m.tag,'selected map');assert.equal(r.origin,'Сток B25',m.tag+' source');assert.equal(r.unit,'RAW');
   assert.deepEqual(r.row,m.axes[0].values.map(String),m.tag+' Y RAW');
   assert.deepEqual(r.col,m.axes.length===2?m.axes[1].values.map(String):['RAW'],m.tag+' X RAW');
   assert.equal(r.body.length,m.rows*m.cols);assert.equal(r.body.length,m.end-m.start);
   assert.ok(r.body.every((c,i)=>c.a==='CPU '+hex(m.start+i)&&Number.isInteger(c.v)&&c.v>=0&&c.v<=255),m.tag+' body/addresses');
   assert.equal(sha(Buffer.from(r.body.map(c=>c.v))),m.digest,m.tag+' independent body hash');
   assert.equal(r.origins,0,m.tag+' offline does not manufacture trace');
   byteCount+=r.body.length;
   if(m.axes.some(a=>a.code==='CD')){
    await scale.selectOption('verified');const physical=await rendered();
    assert.deepEqual(physical.row,m.axes[0].values.map(x=>String(x*(m.axes[0].code==='CD'?40:1))));
    assert.deepEqual(physical.col,m.axes.length===2?m.axes[1].values.map(x=>String(x*(m.axes[1].code==='CD'?40:1))):['RAW']);
    assert.equal(physical.unit,'RAW');assert.deepEqual(physical.body,r.body);confirmedCd++;
    await scale.selectOption('raw');
   }
  }
  assert.equal(byteCount,1565);assert.ok(confirmedCd>0);
  // One test import validates actual display math; it never promotes an XDF equation to a stock unit.
  await open('F0FC');const m=maps.find(x=>x.tag==='F0FC'),raw=(await rendered()).body[0].v;
  const chooser=p.waitForEvent('filechooser');
  await b('Импорт XDF').click();
  const xml='<XDFFORMAT><XDFHEADER><BASEOFFSET offset="0"/></XDFHEADER><XDFTABLE><title>Fixture F0FC</title><XDFAXIS id="z"><EMBEDDEDDATA mmedaddress="'+(m.start-32768)+'" mmedrowcount="'+m.rows+'" mmedcolcount="'+m.cols+'" mmedelementsizebits="8"/><units>ratio</units><decimalpl>3</decimalpl><MATH equation="X/128"><VAR id="X"/></MATH></XDFAXIS></XDFTABLE></XDFFORMAT>';
  await (await chooser).setFiles({name:'CatalogFixture.xdf',mimeType:'text/xml',buffer:Buffer.from(xml)});
  await p.getByText(/Шкала XDF, не подтверждена ЭБУ: X\/128/).waitFor();
  assert.equal(await scale.inputValue(),'xdf-file');
  assert.equal(await editor.getByRole('gridcell').first().textContent(),(raw/128).toFixed(3));
  assert.equal(await editor.locator('.maps-units-chip').textContent(),'ratio');
  await scale.selectOption('raw');assert.equal((await rendered()).body[0].v,raw);
  // Fields are widths and stock scalar values, not editable map cells.
  await b('Поля').click();
  const actual=await pageTree.locator('button').evaluateAll(bs=>bs.map(z=>({addr:z.querySelector('code').textContent,
    width:Number(z.title.match(/ · (\d+) Б$/)?.[1]),raw:+z.querySelector('small').textContent})));
  assert.deepEqual(actual,fields);
  for(const f of fields.filter((v,i)=>fields.findIndex(a=>a.width===v.width)===i)){
   await open(f.addr);const lab=p.locator('.dialog .preview');
   await lab.waitFor();assert.ok((await lab.locator('strong').textContent()).endsWith('CPU '+f.addr));
   assert.ok((await lab.locator('code').allTextContents()).includes((f.width===1?'U8 ':'LE16 ')+f.raw));
   await b('Закрыть ×').click();
  }
  await p.getByRole('complementary',{name:'Каталог калибровок'}).getByRole('button',{name:'Карты',exact:true}).click();await p.getByRole('button',{name:/ДМРВ · 256×1/}).click();
  const maf=p.getByRole('region',{name:'Таблица ДМРВ B25'});await maf.waitFor();
  assert.match(await maf.locator('p').textContent(),/не кг\/ч.*только просмотр/);
  const b25=Buffer.from(await p.evaluate(()=>window.MO.bin),'base64');
  assert.equal(sha(b25),'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822');
  const lut=await maf.locator('tbody tr').evaluateAll(rr=>rr.map(r=>[...r.cells].map(c=>c.textContent)));
  assert.equal(lut.length,256);
  for(const [j,[i,a,adc,volts,code]] of lut.entries()){
   assert.equal(+i,j);assert.equal(a,hex(0xebfc+j*2));assert.equal(adc,(j*4)+'–'+(j*4+3));
   const v=volts.split('–').map(Number);
   assert.equal(v.length,2);
   assert.ok(v.every((z,k)=>Math.abs(z-(1.899+.003175*(j*4+k*3)))<=.00051),'DME31 display voltage '+j);
   assert.equal(+code,b25.readUInt16LE(0x6bfc+j*2),'stock LUT u16 '+j);
  }
  assert.equal(await maf.getByRole('button',{name:'Применить',exact:true}).count(),0);
  await maf.getByRole('slider',{name:'Проверочный код ADC0'}).fill('1023');
  assert.equal(await maf.getByTestId('maf-preview').getAttribute('data-index'),'255');
  await maf.getByRole('button',{name:'← Карты',exact:true}).click();
  assert.equal((await rendered()).selected,'F0FC');
  assert.match(await editor.locator('.trackingBar').innerText(),/Нет свежих данных VM/);
  assert.deepEqual(errors,[]);assert.deepEqual(remote,[]);
  console.log(JSON.stringify({scope:'Chromium standalone Alpha 6 editor; no native frames',browser:browser.version(),maps:maps.length,bytes:byteCount,fields:fields.length,mafRows:lut.length,cdAxisMaps:confirmedCd,xdf:'HYPOTHESIS_ONLY',passed:true}));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
