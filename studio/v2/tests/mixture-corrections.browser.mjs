import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {createRequire} from 'node:module'
import {resolve} from 'node:path'
import {pathToFileURL} from 'node:url'
import {scenario} from '../offline/autotune/demo-input.mjs'

const require=createRequire(import.meta.url)
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright')
const target=process.argv[2]?pathToFileURL(resolve(process.argv[2])):new URL('../Studio.html',import.meta.url)
const browser=await chromium.launch({executablePath:process.env.CHROMIUM_EXECUTABLE||undefined,headless:true})
try{
 const page=await browser.newPage({viewport:{width:1440,height:900},acceptDownloads:true})
 const errors=[],requests=[]
 page.on('pageerror',e=>errors.push(e.message))
 page.on('request',r=>{if(/^https?:/.test(r.url()))requests.push([r.method(),r.url()])})
 await page.goto(target.href)
 // The actual autonomous entry point opens the engine pane first.
 await page.getByRole('button',{name:'← Карты',exact:true}).click()
 const launch=page.getByRole('button',{name:'Поправки по смеси',exact:true})
 await launch.click()
 const modal=page.getByRole('dialog',{name:'Поправки по смеси'})
 await modal.getByText('Нет данных',{exact:true}).waitFor()
 assert.ok(!(await modal.getByRole('button',{name:'Экспорт JSON'}).count()))
 assert.ok(await modal.getByRole('button',{name:'Очистить',exact:true}).isDisabled())
 const sampleEvent=page.waitForEvent('download')
 await modal.getByRole('button',{name:'Скачать пример JSON',exact:true}).click()
 const sample=await sampleEvent
 assert.equal(sample.suggestedFilename(),'mixture-example-virtual.json')
 assert.deepEqual(JSON.parse(await readFile(await sample.path(),'utf8')),scenario())

 await modal.getByRole('button',{name:'Демонстрация',exact:true}).click()
 await modal.getByText('13 принято · 6 отброшено').waitFor()
 const low=modal.getByRole('row').filter({has:page.getByRole('rowheader',{name:'1800/low'})})
 const mid=modal.getByRole('row').filter({has:page.getByRole('rowheader',{name:'2800/mid'})})
 const high=modal.getByRole('row').filter({has:page.getByRole('rowheader',{name:'3400/high'})})
 assert.match(await low.innerText(),/Модель.*1,05.*\+5%/s)
 assert.match(await mid.innerText(),/0,86.*0,9.*-4,44%/s)
 assert.match(await high.innerText(),/Мало независимых замеров/)
 await modal.getByText('Почему отброшено: 6 зам.').click()
 await modal.getByRole('listitem').filter({hasText:'Прогрев'}).waitFor()
 await modal.getByRole('listitem').filter({hasText:'Переходный режим'}).waitFor()
 await modal.getByRole('listitem').filter({hasText:'Нет широкополосных данных'}).waitFor()

 await modal.getByRole('combobox',{name:'Единица смеси'}).selectOption('AFR')
 await modal.getByRole('columnheader',{name:'Факт · AFR'}).waitFor()
 assert.match(await low.innerText(),/15,435/)
 await modal.getByRole('combobox',{name:'Единица смеси'}).selectOption('lambda')

 await modal.getByRole('button',{name:'Выбрать с поправками'}).click()
 await modal.getByText('Выбрано: 2',{exact:true}).waitFor()
 assert.ok(await modal.getByRole('checkbox',{name:'Выбрать 1800/low'}).isChecked())
 assert.ok(await modal.getByRole('checkbox',{name:'Выбрать 2800/mid'}).isChecked())
 const exportReport=async format=>{
  const dl=page.waitForEvent('download')
  await modal.getByRole('button',{name:'Экспорт '+format.toUpperCase(),exact:true}).click()
  const res=await dl
  assert.equal(res.suggestedFilename(),'mixture-review.'+format)
  return await readFile(await res.path(),'utf8')
 }
 const json=JSON.parse(await exportReport('json'))
 assert.equal(json.applied,false)
 assert.equal(json.mode,'OFFLINE_REVIEW')
 assert.equal(json.controlMap.id,'demo-m50-reference-v1')
 assert.deepEqual(json.cells.map(x=>x.cell),['1800/low','2800/mid'])
 assert.ok(json.cells.every(row=>!('address' in row)&&!('rawByte' in row)))
 const csv=(await exportReport('csv')).trim().split(/\r?\n/)
 assert.equal(csv.length,3)
 assert.match(csv[0],/observed_lambda,target_lambda,observed_afr,target_afr/)
 assert.match(csv[1],/,"1800\/low","SYNTHETIC_WIDEBAND",1\.05,1,15\.435/)
 assert.match(csv[2],/,"2800\/mid"/)
 if(process.env.MIXTURE_SCREENSHOT)await page.screenshot({path:process.env.MIXTURE_SCREENSHOT})
 await modal.getByRole('button',{name:'Снять выбор'}).click()
 await modal.getByText('Выбрано: 0',{exact:true}).waitFor()
 assert.ok(await modal.getByRole('button',{name:'Экспорт CSV'}).isDisabled())
 await modal.getByRole('checkbox',{name:'Выбрать 3400/high'}).check()
 assert.equal(JSON.parse(await exportReport('json')).cells[0].correctionPct,null)

 // Import through the actual button and system chooser, not by injecting application state.
 const choose=async (name,body)=>{
  const chooser=page.waitForEvent('filechooser')
  await modal.getByRole('button',{name:'Открыть архив JSON',exact:true}).click()
  await (await chooser).setFiles({name,mimeType:'application/json',buffer:Buffer.from(body,'utf8')})
 }
 const x=scenario()
 x.targets.mapId='=control'
 x.targets.label='<b>Проверочная карта</b>'
 x.targets.unit='AFR'
 for(const key of Object.keys(x.targets.cells))x.targets.cells[key]*=x.stoichAfr
 for(const m of x.measurements)if(m.source==='SYNTHETIC_WIDEBAND'){
  m.source='WIDEBAND_ARCHIVE';m.value*=x.stoichAfr;m.unit='AFR'
 }
 await choose('wideband.archive.json',JSON.stringify(x))
 await modal.getByText('wideband.archive.json',{exact:true}).waitFor()
 await modal.getByText('<b>Проверочная карта</b>',{exact:true}).waitFor()
 assert.match(await low.innerText(),/Архив ШДК/)
 await modal.getByRole('checkbox',{name:'Выбрать 1800/low'}).check()
 assert.match(await exportReport('csv'),/,"'=control","1800\/low"/)

 const noData=scenario()
 noData.measurements=noData.measurements.filter(row=>row.source==='OEM_NARROWBAND')
 await choose('no-wideband.json',JSON.stringify(noData))
 await modal.getByText('Нет подходящих данных.',{exact:false}).waitFor()
 assert.match(await high.innerText(),/Нет подходящих замеров/)
 assert.ok(await modal.getByRole('button',{name:'Выбрать с поправками'}).isDisabled())

 await choose('invalid.json','{')
 await modal.getByRole('alert').filter({hasText:'Не удалось прочитать JSON'}).waitFor()
 await modal.getByText('Нет данных',{exact:true}).waitFor()
 assert.ok(!(await modal.getByRole('button',{name:'Экспорт CSV'}).count()))
 const bad=scenario();delete bad.targets.mapId
 await choose('no-control-map.json',JSON.stringify(bad))
 await modal.getByRole('alert').filter({hasText:'Идентификатор контрольной карты'}).waitFor()
 const mixed=scenario();mixed.measurements[0].runId='other'
 await choose('mixed.json',JSON.stringify(mixed))
 await modal.getByRole('alert').filter({hasText:'разным прогонам'}).waitFor()

 await modal.getByRole('button',{name:'Очистить',exact:true}).click()
 assert.ok(!(await modal.getByRole('alert').count()))
 await modal.getByRole('button',{name:'Закрыть ×',exact:true}).click()
 await modal.waitFor({state:'hidden'})
 await launch.click()
 await modal.getByText('Нет данных',{exact:true}).waitFor()
 await page.keyboard.press('Escape')
 await modal.waitFor({state:'hidden'})
 assert.deepEqual(errors,[])
 assert.deepEqual(requests,[])
 console.log('Chromium '+browser.version()+': Studio.html → UI + synthetic demo 13/6 + AFR file import + no-data/errors + selection + verified JSON/CSV downloads + no HTTP or page errors: PASS')
}finally{await browser.close()}
