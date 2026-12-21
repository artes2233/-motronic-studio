const assert=require('node:assert/strict'),fs=require('node:fs'),url=require('node:url'),path=require('node:path')
const {chromium}=require('playwright-core')
;(async()=>{
 const browser=await chromium.launch(process.env.STUDIO_BROWSER?{executablePath:process.env.STUDIO_BROWSER,headless:true}:{channel:'msedge',headless:true})
 try{
  const page=await browser.newPage({acceptDownloads:true}),errs=[]
  page.on('pageerror',e=>errs.push(String(e)))
  page.on('dialog',d=>d.accept())
  await page.goto(url.pathToFileURL(path.resolve('Studio.html')).href)
  await page.getByRole('button',{name:'← Карты',exact:true}).click()
  const scales=page.getByLabel('Шкала карты')
  const m=await page.evaluate(()=>window.MO.maps.find(x=>x.tag==='F0FC'))
  const cell=page.locator('[role=gridcell]').first()
  const tooltip=await cell.getAttribute('title')
  const raw=Number(tooltip.match(/RAW (\d+)/)[1])
  const table=(eq,width=8,rows=m.rows,unit='ratio')=>'<XDFTABLE><title>Карта теста XDF</title><XDFAXIS id="z"><EMBEDDEDDATA mmedaddress="'+m.dataAddr+'" mmedrowcount="'+rows+'" mmedcolcount="'+m.cols+'" mmedelementsizebits="'+width+'"/><units>'+unit+'</units><decimalpl>3</decimalpl><MATH equation="'+eq+'"><VAR id="X"/></MATH></XDFAXIS></XDFTABLE>'
  const xdf=async data=>{
   const chooser=page.waitForEvent('filechooser')
   await page.getByRole('button',{name:'Импорт XDF',exact:true}).click()
   await (await chooser).setFiles({name:'Fixture_B25.xdf',mimeType:'text/xml',buffer:Buffer.from(data)})
  }
  const wrap=(body,offset=0,defaults='')=>'<XDFFORMAT><XDFHEADER><BASEOFFSET offset="'+offset+'"/>'+defaults+'</XDFHEADER>'+body+'</XDFFORMAT>'
  await xdf(wrap(table('X/128')))
  await page.getByText('XDF: совпало карт 1 · импортировано шкал 1',{exact:true}).waitFor()
  assert.equal(await scales.inputValue(),'xdf-file')
  assert.match(await cell.getAttribute('title'),new RegExp('RAW '+raw+' · '+(raw/128).toFixed(3)+' ratio'))
  await scales.selectOption('raw')
  assert.equal(await cell.getAttribute('title'),tooltip)
  await xdf(wrap(table('1/(X/128)*14.7',8,m.rows,'у.е.')))
  await page.getByText(/Шкала XDF, не подтверждена ЭБУ: 1\/\(X\/128\)\*14.7/).waitFor()
  assert.match(await cell.getAttribute('title'),new RegExp('RAW '+raw+' · '+(14.7*128/raw).toFixed(3)))
  const dl=page.waitForEvent('download')
  await page.getByRole('button',{name:/^Сохранить/}).click()
  const project=JSON.parse(fs.readFileSync(await (await dl).path(),'utf8'))
  assert.equal(project.book.xdf[m.index].equation,'1/(X/128)*14.7')
  assert.equal(project.book.xdf[m.index].source,'Fixture_B25.xdf')
  const pick=page.waitForEvent('filechooser')
  await page.getByRole('button',{name:'Открыть',exact:true}).click()
  await (await pick).setFiles({name:'Fixture.studio.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(project))})
  await page.getByText('Открыт проект B25 • Fixture.studio.json',{exact:true}).waitFor()
  assert.equal(await scales.inputValue(),'xdf-file')
  await xdf(wrap(table('X/128')+table('X-128')))
  await page.getByText('XDF: совпало карт 1 · импортировано шкал 0',{exact:true}).waitFor()
  assert.equal(await scales.locator('option[value=xdf-file]').count(),0)
  await xdf(wrap(table('alert(X)')))
  await page.getByText('XDF: совпало карт 1 · импортировано шкал 0',{exact:true}).waitFor()
  assert.equal(await scales.locator('option[value=xdf-file]').count(),0)
  for(const bad of [
   wrap(table('X/128'),0,'<DEFAULTS signed="1" float="0"/>'),
   wrap(table('X/128'),0,'<DEFAULTS signed="0" float="1"/>'),
   wrap(table('X/128'),0,'<DEFAULTS signed="0" float="0"/><DEFAULTS signed="0" float="0"/>'),
   wrap(table('X/128').replace('<VAR id="X"/>','<VAR id="X" address="1234"/>')),
   wrap(table('X/128').replace('</XDFAXIS>','<MATH equation="X"/></XDFAXIS>')),
  ]){
   await xdf(wrap(table('X/128'),0,'<DEFAULTS signed="0" float="0"/>'));
   await page.getByText('XDF: совпало карт 1 · импортировано шкал 1',{exact:true}).waitFor();
   await xdf(bad);
   await page.getByText('XDF: совпало карт 1 · импортировано шкал 0',{exact:true}).waitFor();
   assert.equal(await scales.locator('option[value=xdf-file]').count(),0);
   await scales.selectOption('raw');
   assert.equal(await cell.getAttribute('title'),tooltip);
  }
  await xdf(wrap(table('X/128',8,m.rows+1)))
  await page.getByText('Нет совпадений адреса и геометрии B25',{exact:true}).waitFor()
  assert.deepEqual(errs,[])
  console.log('PASS actual Chromium XDF import: linear/nonlinear, RAW invariant, project roundtrip, mismatch/ambiguous/unsupported safe')
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
