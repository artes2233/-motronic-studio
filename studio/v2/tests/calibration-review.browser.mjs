import assert from 'node:assert/strict'
import {createRequire} from 'node:module'
import {readFile} from 'node:fs/promises'
const require=createRequire(import.meta.url)
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright')
const browser=await chromium.launch({executablePath:process.env.CHROMIUM_EXECUTABLE||undefined,headless:true})
const testAsset=new URL('../runtime-win/7951.bin',import.meta.url)
const original=await readFile(testAsset)
const pin='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
function item(adr,rows=4,cols=1,bits=8,eq='X*10',unit='rpm',flags=0,major=0){
 return `<XDFTABLE><XDFAXIS id="z"><EMBEDDEDDATA mmedaddress="${adr}" mmedrowcount="${rows}" mmedcolcount="${cols}" mmedelementsizebits="${bits}" mmedtypeflags="${flags}" mmedmajorstridebits="${major}"/><units>${unit}</units><MATH equation="${eq}"><VAR id="X"/></MATH></XDFAXIS></XDFTABLE>`
}
function xml(rows,options={}){
 return `<XDFFORMAT><XDFHEADER><MOTRONICPROFILE sha256="${options.sha??pin}"/><BASEOFFSET offset="${options.offset??0}" subtract="${options.sub??0}"/><REGION startaddress="${options.start??0}" size="${options.length??32768}"/></XDFHEADER>${rows}</XDFFORMAT>`
}
try{
 const page=await browser.newPage({viewport:{width:1536,height:950}})
 page.setDefaultTimeout(60000)
 const errors=[],requests=[]
 page.on('pageerror',e=>errors.push(e.message))
 page.on('request',r=>{if(/^https?:/.test(r.url()))requests.push(r.url())})
 await page.goto(new URL('../Studio.html',import.meta.url).href)
 await page.getByRole('button',{name:'← Карты',exact:true}).click()
 await page.getByRole('button',{name:'ECU Explorer',exact:true}).click();await page.getByRole('button',{name:'Калибровки A/B',exact:true}).click()
 const d=page.getByRole('dialog',{name:'Калибровки A/B',exact:true})
 await d.getByText('Выберите оба BIN для сравнения').waitFor()
 const open=async (button,name,content,type)=>{
  const chooser=page.waitForEvent('filechooser')
  await d.getByRole('button',{name:button,exact:true}).click()
  await (await chooser).setFiles({name,mimeType:type,buffer:typeof content==='string'?Buffer.from(content):content})
  if(!name.startsWith('invalid-'))await d.getByText(name,{exact:true}).waitFor()
 }
 const xdf=async (name,content)=>open('Открыть XDF',name,content,'text/xml')
 const bin=async (side,name,buf)=>open('Открыть BIN '+side,name,buf,'application/octet-stream')
 const tab=async name=>d.getByRole('button',{name,exact:true}).click()
 const cell=i=>d.getByRole('row').filter({has:page.getByRole('button',{name:'Ячейка '+i,exact:true})})
 const find=async tag=>{
  await d.getByRole('searchbox',{name:'Поиск в каталоге'}).fill(tag)
  await d.getByRole('button',{name:new RegExp('^'+tag+' ')}).click()
 }
 await tab('Тестовые образцы')
 await d.getByText('960 об/мин',{exact:true}).first().waitFor()
 assert.match(await cell(4).innerText(),/660 об\/мин.*700 об\/мин.*\+40 об\/мин/s)
 assert.equal(await d.getByRole('list',{name:'Структурный каталог B25'}).getByRole('listitem').count(),99)
 if(process.env.CALIBRATION_SCREENSHOT)await page.screenshot({path:process.env.CALIBRATION_SCREENSHOT})
 await d.getByRole('button',{name:'Ячейка 4',exact:true}).click()
 const edit=async value=>{
  await d.getByRole('textbox',{name:'RAW черновика'}).fill(value)
  await tab('Изменить черновик')
 }
 await edit('256')
 await d.getByRole('alert').filter({hasText:'Вне диапазона'}).waitFor()
 await edit('73')
 await cell(4).getByText('730 об/мин',{exact:true}).waitFor()
 assert.match(await cell(4).innerText(),/660 об\/мин.*700 об\/мин.*\+40 об\/мин.*730 об\/мин/s)
 await tab('Отменить правку')
 await d.getByText('Черновик: 0 яч.',{exact:true}).waitFor()
 assert.match(await cell(4).innerText(),/660 об\/мин.*700 об\/мин.*\+40 об\/мин/s)
 await edit('74');await tab('Сбросить черновик')
 await d.getByText('Черновик: 0 яч.',{exact:true}).waitFor()
 assert.match(await cell(4).innerText(),/700 об\/мин/s)

 await find('EF24')
 assert.match(await cell(1).innerText(),/920 об\/мин.*1000 об\/мин.*\+80 об\/мин/s)
 await d.getByText(/Порог сравнения, не целевые обороты/).waitFor()
 await find('F0FC');await d.getByText(/CD × 40 · об\/мин/).waitFor()
 await find('EF6A');await d.getByText('RAW · физическая формула не подтверждена.',{exact:true}).waitFor()
 await tab('Поля · 51')
 assert.equal(await d.getByRole('list',{name:'Структурный каталог B25'}).getByRole('listitem').count(),51)
 assert.equal(await d.getByRole('button',{name:'Изменить черновик'}).count(),0)
 await tab('ДМРВ · 256×1')
 await d.getByText(/шкала расхода воздуха неизвестна/).waitFor()
 assert.match(await cell(1).innerText(),/6BFC · ADC 0…3.*18.*18/s)
 await tab('Следующие ячейки');await tab('Следующие ячейки')
 assert.match(await cell(256).innerText(),/6DFA · ADC 1020…1023.*3691.*3692.*\+1/s)
 await tab('RAW-различия')
 await d.getByText(/6DFA–6DFB/).waitFor()

 // Actual local BINs, not the in-process demo.
 await bin('A','stock-a.bin',original)
 const changed=Buffer.from(original);changed[0x7805]=68
 await bin('B','local-b.bin',changed);await tab('Карты · 99');await find('F7FC')
 await xdf('exact-file.xdf',xml(item('0x7802')))
 assert.match(await cell(4).innerText(),/660 об\/мин.*680 об\/мин.*\+20 об\/мин/s)
 await xdf('known-7951-example.xdf',await readFile(new URL('./fixtures/calibration-review/known-7951-example.xdf',import.meta.url),'utf8'))
 assert.match(await cell(4).innerText(),/660 об\/мин.*680 об\/мин.*\+20 об\/мин/s)
 await tab('ДМРВ · 256×1');await d.getByText(/256×1 LE16 подтверждено/).waitFor()
 if(process.env.CALIBRATION_ARCHIVE_XDF){
  await xdf('архив-м31.xdf',await readFile(process.env.CALIBRATION_ARCHIVE_XDF,'utf8'))
  await d.getByText(/256×1 LE16 подтверждено/).waitFor()
  await tab('Карты · 99');await find('EF6A')
  await d.getByText('RAW · физическая формула не подтверждена.',{exact:true}).waitFor()
 }
 await tab('Карты · 99');await find('F7FC')
 await xdf('linear-vector.xdf',xml(item('0x7802',1,4)))
 await d.getByText(/нормализован без перестановки/).waitFor()
 assert.match(await cell(4).innerText(),/660 об\/мин.*680 об\/мин.*\+20 об\/мин/s)
 await xdf('wrong-shape.xdf',xml(item('0x7802',2,2)))
 await d.getByText(/адрес, форма, диапазон или разрядность не совпали/).waitFor()
 await xdf('overlap.xdf',xml(item('0x7802')+item('0x7804',2)))
 await d.getByText('RAW · перекрывающиеся определения XDF.',{exact:true}).waitFor()
 assert.equal(await d.getByRole('button',{name:'Изменить черновик'}).count(),0)
 await xdf('bad-width.xdf',xml(item('0x7802',2,1,16)))
 await d.getByText(/адрес, форма, диапазон или разрядность не совпали/).waitFor()
 await xdf('outside-region.xdf',xml(item('0x7802'),{length:'0x7000'}))
 await d.getByText(/адрес, форма, диапазон или разрядность не совпали/).waitFor()
 await xdf('not-packed.xdf',xml(item('0x7802',4,1,8,'X*10','rpm',0,16)))
 await d.getByText(/неплотную раскладку/).waitFor()
 await xdf('wrong-formula.xdf',xml(item('0x7802',4,1,8,'X*40')))
 await d.getByText(/формула или единица XDF расходится/).waitFor()
 assert.match(await cell(4).innerText(),/66\s+68\s+\+2/)
 await xdf('wrong-unit.xdf',xml(item('0x7802',4,1,8,'X*10','ms')))
 await d.getByText(/формула или единица XDF расходится/).waitFor()
 await xdf('invalid-profile.xdf',xml(item('0x7802'),{sha:'unknown'}))
 await d.getByRole('alert').filter({hasText:'несовместимый профиль'}).waitFor()
 await xdf('invalid-dtd.xdf','<!DOCTYPE XDFFORMAT [<!ENTITY q "no">]>'+xml(item('0x7802')))
 await d.getByRole('alert').filter({hasText:'DTD/ENTITY'}).waitFor()
 const foreign=Buffer.from(original);foreign[0]^=0xff
 await bin('B','non-b25.bin',foreign)
 await d.getByText(/Профили не совпали/).waitFor()
 assert.equal(await d.getByRole('table',{name:'Ячейки A/B'}).count(),0)
 await tab('RAW-различия')
 const row=d.getByRole('row').filter({has:page.getByRole('rowheader',{name:'0000',exact:true})})
 const h=x=>x.toString(16).toUpperCase().padStart(2,'0')
 assert.match(await row.innerText(),new RegExp('0000\\s+'+h(original[0])+'\\s+'+h(foreign[0])))
 const bytes=await readFile(testAsset);assert.deepEqual(bytes,original)
 assert.deepEqual(errors,[]);assert.deepEqual(requests,[])
 console.log('Chromium '+browser.version()+': 99 maps / 51 fields, idle ×10, separate threshold ×40, CD axis, MAF 256 LE16 RAW, real file imports, address/width/range/conflict refusals, exact RAW diff, undo local only, no HTTP/errors: PASS')
}finally{await browser.close()}
