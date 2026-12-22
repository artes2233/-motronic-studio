// Three real-UI scenarios: layout/persistence, workspace state, and one retained diagnostic session.
'use strict'
const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('node:fs'),http=require('node:http'),path=require('node:path')
const html=fs.readFileSync(path.join(__dirname,'../Studio.html'),'utf8'),key='b'.repeat(32),mapsRun='a'.repeat(32),diagRun='d'.repeat(32)
const names={state:'/api/state',diagStart:'/api/diag/start',diagPoll:'/api/diag/state/'+diagRun,diagEnd:'/api/diag/end/'+diagRun}
let maps=false,diag=false,m=0,d=0;const requests=[]
const server=http.createServer((req,res)=>{
 if(req.url==='/'){res.writeHead(200,{'content-type':'text/html;charset=utf-8'});return res.end(html.replace('__MOTRONIC_LOCAL__',key))}
 if(req.method!=='POST'||req.headers['x-studio']!==key){res.writeHead(404);return res.end()}
 requests.push(req.url)
 const reply=o=>{res.writeHead(200,{'content-type':'application/json'});res.end(JSON.stringify(o))}
 if(req.url===names.state){
  const slot=++m,nativeTick=(slot+1)*480000,tick=nativeTick/3*2
  const frame=maps?{slot,nativeTick,tick,rpm:840,pedal:0,load:11,air:20,ect:82,ram:[21,0,0,82,0xdc,6,0,0],
   rpmEvidence:{schema:'studio-v2-b25-cd/v1',source:'STOCK_B25_VM_RAM',run:mapsRun,slot,nativeTick,nativeHz:12000000,address:0xcd,raw:21},
   model:{tpsV:.5,mafV:2,battery:13.8,o2:.45,afr:14.7,spark:10,injector:2,torque:28,idle:25,dwell:2,brakeNm:0,holdRpm:0,fuelCut:false,fan:false,starter:false,running:true}
  }:null
  return reply({source:'B25_VM',run:mapsRun,done:!maps,state:maps?'Тестовый профиль':'Питание выключено',frame,hits:[],history:[],totals:[]})
 }
 const start=req.url===names.diagStart,close=req.url===names.diagEnd
 if(start&&maps||!start&&req.url!==names.diagPoll&&!close||!start&&!diag){res.writeHead(409);return res.end()}
 if(start)diag=true
 if(close)diag=false
 const slot=++d,tick=10000+slot*1000
 return reply({source:'STOCK_B25_DME31_WINDOWS',kind:'DME31_VM',run:diagRun,status:start?'OPENING':close?'CLOSED':'LIVE',nativeCloseTick:close?tick:null,
  identity:start||close?null:{value:'DIS WORKSPACE TEST FIXTURE',modelTick:100,wireLine:4},capabilities:{readDtc:true},
  dtc:{status:'UNAVAILABLE',records:[]},samples:start||close?[]:[{job:'STATUS_MOTORDREHZAHL',run:diagRun,slot,epoch:1,appliedTick:tick-50,requestTick:tick-25,responseTick:tick,wireLine:slot+7,raw:21,
   display:'840',unit:'1/min',encoding:'RAW8',fresh:true}]})
})
;(async()=>{await new Promise(r=>server.listen(0,'127.0.0.1',r));let b
 try{
  b=await chromium.launch({headless:true,...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{}),args:['--no-sandbox','--disable-dev-shm-usage']})
  const p=await b.newPage({viewport:{width:1440,height:950},acceptDownloads:true}),errors=[]
  p.on('pageerror',e=>errors.push(e.message));p.setDefaultTimeout(25000);p.setDefaultNavigationTimeout(120000)
  const url='http://127.0.0.1:'+server.address().port,btn=(x,name)=>x.getByRole('button',{name,exact:true})
  await p.goto(url,{waitUntil:'domcontentloaded'})
  const main=p.locator('main.studioMain'),nav=main.locator('.studioAreaNav'),desk=main.locator('.workspaceDesk'),footer=main.locator('footer')
  const status=s=>footer.locator('[data-source-status="'+s+'"]')
  const col=main.getByRole('separator',{name:'Ширина каталога карт'}),meter=main.getByRole('separator',{name:'Ширина приборов VM'})
  const menu=area=>p.locator('details[data-layout-menu="'+area+'"]')
  async function openMenu(area){
   const x=menu(area);if(await x.getAttribute('open')===null)await x.locator('summary').click()
   return x
  }
  const width=(el)=>el.evaluate(x=>Math.round(x.getBoundingClientRect().width))
  await col.waitFor();assert.equal(await width(desk.locator('aside').first()),272)
  const point=await col.boundingBox();await p.mouse.move(point.x+point.width/2,point.y+60);await p.mouse.down();await p.mouse.move(point.x+point.width/2+64,point.y+60,{steps:7});await p.mouse.up()
  assert.equal(await width(desk.locator('aside').first()),336)
  assert.equal(await col.getAttribute('aria-valuenow'),'336')
  await meter.focus();await meter.press('Shift+ArrowLeft');assert.equal(await width(desk.locator('aside.right')),286)
  assert.equal(await meter.evaluate(x=>x===document.activeElement&&getComputedStyle(x).outlineStyle!=='none'),true)
  let lay=await openMenu('maps')
  await lay.getByLabel('Плотность пространства').selectOption('comfortable')
  await btn(lay,'Сохранить мой вид').click()
  await lay.getByLabel('Вид пространства').selectOption('focus')
  await col.waitFor({state:'hidden'});assert.equal(await desk.locator('aside').first().isVisible(),false)
  await btn(lay,'Стандартная раскладка').click()
  assert.equal(await width(desk.locator('aside').first()),272)
  assert.equal(await main.getAttribute('data-workspace-density'),'compact')
  await btn(lay,'Восстановить мой вид').click();assert.equal(await width(desk.locator('aside').first()),336)
  const raw=await p.evaluate(()=>JSON.parse(localStorage.getItem('motronic.studio.workspaces.v1')))
  assert.equal(raw.zones.maps.current.meters,286)
  assert(!JSON.stringify(raw).includes(mapsRun)&&!JSON.stringify(raw).includes(diagRun))
  await p.reload({waitUntil:'domcontentloaded'});await col.waitFor()
  assert.equal(await width(desk.locator('aside').first()),336);assert.equal(await width(desk.locator('aside.right')),286)
  assert.equal(await main.getAttribute('data-workspace-density'),'comfortable')
  lay=await openMenu('maps')
  const sent=p.waitForEvent('download');await btn(lay,'Экспорт раскладки').click()
  const dl=await sent;assert.equal(dl.suggestedFilename(),'Motronic_Studio_Layout.json')
  const portable=fs.readFileSync(await dl.path(),'utf8')
  assert.equal(JSON.parse(portable).schema,'motronic.studio.workspace-layout')
  assert(!portable.includes(mapsRun)&&!portable.includes(diagRun))
  await btn(lay,'Стандартная раскладка').click();assert.equal(await width(desk.locator('aside').first()),272)
  await lay.locator('input[type=file]').setInputFiles({name:'invalid.json',mimeType:'application/json',buffer:Buffer.from('{"schema":"Studio","run":"invalid"}')})
  await lay.getByText('Это не файл раскладки Motronic Studio.',{exact:true}).waitFor()
  await lay.locator('input[type=file]').setInputFiles({name:dl.suggestedFilename(),mimeType:'application/json',buffer:Buffer.from(portable)})
  await lay.getByText('Раскладки из файла применены.',{exact:true}).waitFor()
  assert.equal(await width(desk.locator('aside').first()),336)
  await lay.getByLabel('Вид пространства').press('Escape')
  await btn(nav,'Журнал · архив').click();await status('ARCHIVE').waitFor()
  lay=await openMenu('logs');await lay.getByLabel('Вид пространства').selectOption('focus')
  await lay.getByLabel('Вид пространства').press('Escape')
  await btn(nav,'Карты').click();assert.equal(await main.getAttribute('data-workspace-view'),'balanced')
  assert.equal(await width(desk.locator('aside').first()),336)
  // Same map observer and in-memory draft across workspace switches.
  maps=true;await status('LIVE').waitFor()
  await desk.locator('.tree button').filter({has:p.getByText('F425',{exact:true})}).click()
  const selected=desk.locator('.tabs .sel button').first();assert.equal(await selected.innerText(),'F425')
  const field=desk.getByLabel('Значение RAW'),before=await field.inputValue();const changed=String(+before===200?201:200)
  await field.fill(changed);await btn(desk,'Применить').click();await desk.locator('.cell.edit').first().waitFor()
  await btn(nav,'Журнал · архив').click();await status('ARCHIVE').waitFor()
  await btn(nav,'Виртуальный стенд').click()
  const engine=p.locator('.engineShell')
  await engine.locator('[data-source-status="LIVE"]').waitFor()
  await btn(engine,'← Карты').click()
  assert.equal(await selected.innerText(),'F425');assert.equal(await field.inputValue(),changed)
  assert.equal(await status('LIVE').locator('code').innerText(),'VM '+mapsRun.slice(0,8))
  // Diagnostics is retained, but its start is mutually exclusive with the map monitor.
  await btn(nav,'Диагностика DME31').click();const dis=p.getByRole('dialog',{name:'Диагностика DME31'})
  await dis.getByLabel('Блок диагностики').selectOption('405')
  assert(await btn(dis,'Короткий тест DME 405').isDisabled())
  await btn(dis,'Свернуть').click();assert.equal(requests.filter(x=>x===names.diagStart).length,0)
  maps=false;await status('OFF').waitFor()
  await btn(nav,'Диагностика DME31').click();await btn(dis,'Короткий тест DME 405').click()
  await dis.getByText('DIS WORKSPACE TEST FIXTURE',{exact:true}).waitFor()
  await btn(dis,'Свернуть').click();await dis.waitFor({state:'hidden'})
  assert(await main.getByRole('button',{name:/Пуск стенда/}).isDisabled())
  await btn(nav,'Журнал · архив').click();await status('ARCHIVE').waitFor()
  assert.equal(requests.filter(x=>x===names.diagEnd).length,0)
  await btn(footer,'Вернуться: DIS · сеанс открыт').click();await dis.getByText('DIS WORKSPACE TEST FIXTURE',{exact:true}).waitFor()
  assert.equal(await p.locator('.studioDiagnosticShade').count(),1)
  assert.equal(requests.filter(x=>x===names.diagStart).length,1)
  assert.equal(requests.filter(x=>x===names.diagEnd).length,0)
  await btn(dis,'Отключиться').click();await dis.getByText('Сеанс закрыт',{exact:true}).waitFor()
  await btn(dis,'Свернуть').click();await status('OFF').waitFor()
  assert.equal(requests.filter(x=>x===names.diagEnd).length,1)
  assert.equal(await footer.locator('[data-diagnostic-workspace]').count(),0)
  await p.setViewportSize({width:780,height:850})
  await col.waitFor({state:'hidden'});await meter.waitFor({state:'hidden'})
  assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
  assert.deepEqual(errors,[])
  console.log('PASS Chromium '+b.version()+': pointer/keyboard, focus/custom/default/reload, per-zone view, archive not LIVE, same map/run/draft, one retained DIS with explicit close, narrow overflow check; loopback fixture only.')
 }finally{if(b)await b.close();await new Promise(r=>server.close(r))}
})().catch(e=>{console.error(e);process.exitCode=1})
