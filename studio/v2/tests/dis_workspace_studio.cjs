// Actual bundled Studio HTML/diagnostic controller, using only a controlled loopback API.
'use strict'
const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('node:fs'),http=require('node:http'),path=require('node:path')
const html=fs.readFileSync(path.join(__dirname,'../Studio.html'),'utf8'),run='a'.repeat(32),key='b'.repeat(32)
let slot=0,requests=[]
const app=http.createServer((req,res)=>{
 const json=v=>{res.setHeader('content-type','application/json');res.end(JSON.stringify(v))}
 if(req.url==='/'){res.setHeader('content-type','text/html;charset=utf-8');return res.end(html.replace('__MOTRONIC_LOCAL__',key))}
 if(req.url==='/api/state')return json({source:'NONE',state:'fixture',run:null,done:true,frame:null,hits:[],history:[],totals:[]})
 if(!['/api/diag/start','/api/diag/state/'+run,'/api/diag/end/'+run].includes(req.url)||req.method!=='POST'||req.headers['x-studio']!==key){res.statusCode=403;return res.end()}
 requests.push(req.url);const opening=req.url.endsWith('start'),closed=req.url.includes('/end/'),tick=2000+(++slot)*1000
 return json({source:'STOCK_B25_DME31_WINDOWS',kind:'DME31_VM',run,status:closed?'CLOSED':opening?'OPENING':'LIVE',nativeCloseTick:closed?99999:null,identity:opening||closed?null:{value:'405 · ТЕСТОВЫЙ ПРОФИЛЬ',modelTick:100,wireLine:4},capabilities:{readDtc:true},dtc:{status:'UNAVAILABLE',reason:'Нет квалифицированной записи в тестовых данных.',records:[]},samples:opening||closed?[]:[{job:'STATUS_MOTORDREHZAHL',run,slot,epoch:1,appliedTick:tick-50,requestTick:tick-30,responseTick:tick,wireLine:7,raw:21,display:'840',unit:'1/min',encoding:'RAW8',fresh:true}]})
})
;(async()=>{await new Promise(r=>app.listen(0,'127.0.0.1',r));let b
try{
 b=await chromium.launch({headless:true,...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{}),args:['--no-sandbox','--disable-dev-shm-usage']})
 const page=await b.newPage({viewport:{width:1440,height:1000},deviceScaleFactor:1});page.setDefaultTimeout(30000);page.setDefaultNavigationTimeout(120000)
 const errors=[];page.on('pageerror',e=>{errors.push(String(e));console.error(e.message)})
 await page.goto('http://127.0.0.1:'+app.address().port,{waitUntil:'domcontentloaded'})
 const maps=page.locator('.engineShell').getByRole('button',{name:'← Карты',exact:true});if(await maps.isVisible())await maps.click()
 await page.getByRole('button',{name:'Диагностика DME31',exact:true}).click()
 const w=page.getByRole('region',{name:'Рабочее место диагностики'}),st=w.getByRole('navigation').getByRole('button')
 await w.waitFor();await page.getByLabel('Блок диагностики').selectOption('405')
 await st.nth(1).click();const snap=async(name)=>{if(process.env.DIS_SCREENSHOT_DIR)await w.screenshot({path:path.join(process.env.DIS_SCREENSHOT_DIR,name)})}
 await snap('motronic-dis-01-short-test.png')
 await w.getByRole('button',{name:'Запустить короткий тест'}).click();await page.getByText('405 · ТЕСТОВЫЙ ПРОФИЛЬ',{exact:true}).first().waitFor()
 await st.nth(2).click();await w.locator('[data-dis-job=FS_LESEN]').click();await w.getByRole('button',{name:'Запросить у VM'}).click()
 await w.locator('[data-job-result=FS_LESEN][data-dis-status=UNAVAILABLE]').waitFor();await snap('motronic-dis-02-faults.png')
 await st.nth(3).click();await w.locator('[data-dis-job=STATUS_MOTORDREHZAHL]').click();await w.getByRole('button',{name:'Запросить у VM'}).click();await w.getByText('840 об/мин',{exact:true}).waitFor();await snap('motronic-dis-03-values.png')
 await page.getByRole('button',{name:'Отключиться',exact:true}).click();await page.getByText('Сеанс закрыт',{exact:true}).waitFor()
 assert.deepEqual(errors,[]);assert(requests.includes('/api/diag/start')&&requests.includes('/api/diag/state/'+run)&&requests.includes('/api/diag/end/'+run));console.log('PASS actual Studio HTML, DIS workflow: short test, DTC UNAVAILABLE, qualified RPM, close. Controlled loopback API; no native worker or ECU. Chromium '+b.version())
}finally{if(b)await b.close();await new Promise(r=>app.close(r))}})().catch(e=>{console.error(e);process.exitCode=1})
