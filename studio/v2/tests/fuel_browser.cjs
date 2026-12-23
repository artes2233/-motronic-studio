const assert=require('node:assert/strict'),http=require('node:http'),fs=require('node:fs'),url=require('node:url'),path=require('node:path')
const {chromium}=require('playwright-core')
;(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true})
 const p=await browser.newPage({viewport:{width:1366,height:800},acceptDownloads:true})
 const errors=[];p.on('pageerror',e=>errors.push(String(e)))
 const b=name=>p.getByRole('button',{name,exact:true})
 const data=JSON.parse(fs.readFileSync('synthetic-fuel.json','utf8')),ticket='4'.repeat(32)
 let started=false,reports=0
 const server=http.createServer((req,res)=>{
  if(req.url==='/'){res.setHeader('Content-Type','text/html; charset=UTF-8');return res.end(fs.readFileSync('Studio.html','utf8').replace('__MOTRONIC_LOCAL__',ticket))}
  if(req.method!=='POST'||req.headers['x-studio']!==ticket){res.statusCode=403;return res.end()}
  if(req.url==='/api/startpair')started=true
  if(req.url==='/api/report/'+data.run){reports++;return res.end(JSON.stringify(data))}
  res.end(JSON.stringify({run:started?data.run:null,source:'B25_VM',frame:null,done:true,pair:started?{...data,rows:[]}:null,hits:[],history:[],totals:[],state:'SYNTHETIC'}))
 })
 try{
  await p.goto(url.pathToFileURL(path.resolve('Studio.html')).href)
  await b('← Карты').click();await b('ECU Explorer').click();await b('Карта → мотор').click()
  assert.equal(await b('Запустить две VM · +8 RAW').isEnabled(),false)
  await b('Проверить модель').click()
  await p.getByText('Расчёт модели',{exact:true}).waitFor()
  await p.screenshot({path:'Trial.png'})
  for(const fmt of ['JSON','CSV']){
   const [dl]=await Promise.all([p.waitForEvent('download'),p.locator('.fuelLab').getByRole('button',{name:'↓ '+fmt,exact:true}).click()])
   const payload=fs.readFileSync(await dl.path(),'utf8').trim()
   if(fmt==='JSON')assert.equal(JSON.parse(payload).source,'MODEL')
   else assert.equal(payload.split('\n').length,351)
  }
  await p.getByLabel('Шаг модели').selectOption('0')
  await b('Проверить модель').click()
  await p.getByText('Контроль без изменения',{exact:true}).waitFor()
  await new Promise(ok=>server.listen(0,'127.0.0.1',ok))
  await p.goto('http://127.0.0.1:'+server.address().port)
  await b('ECU Explorer').click();await b('Карта → мотор').click();await b('Запустить две VM · +8 RAW').click()
  await p.getByText('Выход изменился и вернулся',{exact:true}).waitFor()
  assert.ok(reports>0)
  assert.deepEqual(errors,[])
  console.log('PASS Edge fuel panel: model, sham, JSON, CSV and synthetic host report via localhost')
 }finally{await browser.close();if(server.listening)server.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
