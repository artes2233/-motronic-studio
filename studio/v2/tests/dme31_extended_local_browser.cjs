'use strict'
// Tests the actual Studio workstation with a local model-only fixture. No diagnostic request is expected.
const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('node:fs'),http=require('node:http')
const html=fs.readFileSync('Studio.html','utf8'),run='3'.repeat(32),key='f'.repeat(32)
let model=false,slot=0
const visits=[]
const fixture={'mafV':1.2,'tpsV':.5,'battery':13.3,'o2':.5,'afr':14.7,'spark':10,'injector':2,'torque':30,'idle':60,'dwell':3,
 'brakeNm':36.4,'holdRpm':0,'fuelCut':false,'fan':true,'starter':false,'running':true}
const srv=http.createServer((req,res)=>{
 visits.push(req.url)
 if(req.url==='/'){res.setHeader('content-type','text/html; charset=utf-8');return res.end(html.replace('__MOTRONIC_LOCAL__',key))}
 if(req.url!=='/api/state'){res.statusCode=404;return res.end()}
 slot++
 const frame=model?{slot,tick:(slot+1)*320000,rpm:880,ect:80,pedal:0,load:12,air:20,model:fixture,ram:Array(8).fill(0)}:null
 res.setHeader('content-type','application/json')
 res.end(JSON.stringify({frame,run:model?run:null,source:model?'B25_VM':'NONE',done:!model,state:'FIXTURE',hits:[],history:[],totals:[]}))
})
async function main(){
 let browser
 try{
  await new Promise(r=>srv.listen(0,'127.0.0.1',r))
  browser=await chromium.launch(process.env.STUDIO_BROWSER?{executablePath:process.env.STUDIO_BROWSER,headless:true}:{channel:'msedge',headless:true})
  const p=await browser.newPage({viewport:{width:1310,height:920}})
  const errors=[];p.on('pageerror',e=>errors.push(String(e)))
  await p.goto('http://127.0.0.1:'+srv.address().port)
  const maps=p.locator('.engineShell').getByRole('button',{name:'← Карты',exact:true});if(await maps.isVisible())await maps.click()
  await p.getByRole('button',{name:'Диагностика DME31',exact:true}).click()
  const desk=p.getByRole('region',{name:'Рабочее место диагностики'}),input=desk.getByLabel('Поиск по всем функциям')
  const action=desk.locator('.disCard button.disRun')
  async function pick(id){
   await input.fill(id)
   await desk.locator('[data-dis-job="'+id+'"]').click()
   return action
  }
  async function act(id,kind,pattern){
   await (await pick(id)).click()
   const result=desk.locator('[data-job-result="'+id+'"][data-dis-kind="'+kind+'"][data-dis-status="OK"]')
   await result.waitFor()
   const txt=await result.innerText()
   assert.match(txt,pattern,id)
   if(kind!=='NATIVE_VM')assert.doesNotMatch(txt,/Ответ виртуального ЭБУ/)
   return txt
  }
  assert.equal(await (await pick('RAM_LESEN')).isEnabled(),false)
  assert.equal(await (await pick('STATUS_DIGITAL')).isEnabled(),false)
  assert.equal(await (await pick('STATUS_LAST')).isEnabled(),false)
  await act('STATUS_GESCHWINDIGKEIT','ARCHIVE',/RAW8\s+19[\s\S]*Контроль · RAW8\s+0/)
  await desk.getByRole('button',{name:'Учебный стенд',exact:true}).click()
  await act('RAM_LESEN','SIMULATED',/Учебных записей неисправностей\s+1/)
  await act('ROM_LESEN','SIMULATED',/DIS-TEACH-01[\s\S]*44 49 53 01/)
  await act('ADC_LESEN','SIMULATED',/ДМРВ · RAW\s+142[\s\S]*ДПДЗ · RAW\s+38[\s\S]*лямбда · RAW\s+257/)
  for(const id of [...Array.from({length:6},(_,i)=>'STEUERN_EV_'+(i+1)),'STEUERN_TEV','STEUERN_LL_STELLER','STEUERN_LSH'])
   await act(id,'SIMULATED',/0 → 1 → 0/)
  await act('FS_LOESCHEN','SIMULATED',/Учебных записей до\s+1[\s\S]*Учебных записей после\s+0/)
  await act('RAM_LESEN','SIMULATED',/Полных проверок приводов\s+9[\s\S]*Учебных записей неисправностей\s+0/)
  assert.equal(await (await pick('CO_ABGLEICH_PROGRAMMIEREN')).isEnabled(),false)
  assert.equal(await (await pick('CO_ABGLEICH_VERSTELLEN')).isEnabled(),false)
  await act('UPROG_EIN','SIMULATED',/Учебный допуск\s+открыт/)
  await act('CO_ABGLEICH_LESEN','SIMULATED',/Сохранено \(условная шкала\)\s+0/)
  const change=await pick('CO_ABGLEICH_VERSTELLEN'),value=desk.getByLabel('Условное CO (учебное)')
  await value.fill('21')
  assert.equal(await change.isEnabled(),false)
  await value.fill('7')
  await act('CO_ABGLEICH_VERSTELLEN','SIMULATED',/Сохранено \(условная шкала\)\s+0[\s\S]*Черновик \(условная шкала\)\s+7/)
  assert.equal(await p.evaluate(()=>localStorage.getItem('motronic-studio.dis.teaching-co.v1')),null)
  await act('CO_ABGLEICH_PROGRAMMIEREN','SIMULATED',/Сохранено \(условная шкала\)\s+7[\s\S]*Черновик \(условная шкала\)\s+нет/)
  await act('CO_ABGLEICH_LESEN','SIMULATED',/Сохранено \(условная шкала\)\s+7/)
  await pick('CO_ABGLEICH_VERSTELLEN');await value.fill('8')
  await act('CO_ABGLEICH_VERSTELLEN','SIMULATED',/Черновик \(условная шкала\)\s+8/)
  await act('UPROG_AUS','SIMULATED',/Учебный допуск\s+закрыт[\s\S]*Сохранено \(условная шкала\)\s+7[\s\S]*Черновик \(условная шкала\)\s+нет/)
  assert.equal(await (await pick('CO_ABGLEICH_PROGRAMMIEREN')).isEnabled(),false)
  await desk.getByRole('button',{name:'Выйти из учебного стенда',exact:true}).click()
  await desk.getByRole('button',{name:'Учебный стенд',exact:true}).click()
  await act('CO_ABGLEICH_LESEN','SIMULATED',/Сохранено \(условная шкала\)\s+7/)
  await desk.getByRole('button',{name:'Выйти из учебного стенда',exact:true}).click()
  assert.equal(await p.evaluate(()=>localStorage.getItem('motronic-studio.dis.teaching-co.v1')),'7')
  model=true
  assert.match(await act('STATUS_DIGITAL','MODEL',/Вентилятор модели\s+да/),/Такт модели/)
  assert.equal(await (await pick('STATUS_LAST')).isEnabled(),false)
  const separate=desk.getByRole('region',{name:'Отдельно: нагрузка модели'})
  await separate.getByText('36.40 Н·м',{exact:true}).waitFor()
  assert.match(await separate.innerText(),/НЕ ОТВЕТ ЭБУ[\s\S]*12\.0 %[\s\S]*36\.40 Н·м/)
  assert.equal(await desk.locator('[data-dis-job="STATUS_LAST"]').getAttribute('data-dis-kind'),'BLOCKED')
  model=false
  await separate.getByText('Нет свежего кадра нагрузки модели.',{exact:true}).waitFor()
  assert.equal(await desk.locator('[data-job-result="STATUS_LAST"]').count(),0)
  assert.ok(visits.filter(s=>s.startsWith('/api/')).every(s=>s==='/api/state'),visits.join(', '))
  assert.deepEqual(errors,[])
  console.log('PASS Chromium: all 18 local exercises, separately labeled model/archive routes, persistent exercise only, invalid guards, model absence, no diagnostic traffic.')
 }finally{if(browser)await browser.close();await new Promise(r=>srv.close(r))}
}
main().catch(ex=>{console.error(ex);process.exitCode=1})
