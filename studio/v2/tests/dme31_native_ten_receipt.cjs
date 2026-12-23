'use strict'
// Offline receipt checker for already returned Studio DME31 views.
// This file has no acquisition, device, process, VM, or diagnostic request code.
const fs=require('node:fs')
const source='STOCK_B25_DME31_WINDOWS',kind='DME31_VM'
const uint=n=>Number.isSafeInteger(n)&&n>=0
const endpoints=Object.freeze({
 STATUS_MOTORDREHZAHL:[255,'1/min'],STATUS_MOTORTEMPERATUR:[1023,'Grad C'],
 STATUS_AN_LUFTTEMPERATUR:[1023,'Grad C'],STATUS_LMM_VOLT:[1023,'V'],
 STATUS_DKP_VOLT:[1023,'V'],STATUS_UBATT:[1023,'V'],
 STATUS_ZUENDWINKEL:[255,'Grad KW'],STATUS_L_SONDE:[1023,'V']
})
const names=['IDENT',...Object.keys(endpoints),'FS_LESEN']
const output=(status,reason,results=new Map())=>({status,reason,
  jobs:names.map(job=>({job,...(results.get(job)??{status:'NO_DATA'})})),
  scope:'OFFLINE_CONTRACT_ONLY__NOT_NATIVE_EXECUTION'})
function review(views,closing){
 if(!Array.isArray(views)||!views.length)return output('NO_ADMITTED_RUN','Нет принятых ответов одного штатного сеанса.')
 if(views.length>512)return output('REJECTED','Превышен допустимый объём истории.')
 const run=views[0]?.run
 if(typeof run!=='string'||!/^[a-f0-9]{32}$/.test(run))return output('REJECTED','Неверный run.')
 const scoped=v=>v?.run===run&&v.kind===kind&&v.source===source
 if(views.some(v=>!scoped(v)||!['IDENTIFIED','LIVE'].includes(v.status)))
  return output('REJECTED','Смешаны источники или сеансы; закрытые/неполные ответы не допускаются в observations.')
 let id=null,epoch=null,watermark=0
 const results=new Map()
 for(const v of views){
  const i=v.identity
  if(!i||typeof i.value!=='string'||!i.value.trim()||i.value.length>240||!uint(i.modelTick)||!uint(i.wireLine)||i.wireLine<=0)
   return output('REJECTED','Идентификация не подтверждена.')
  if(id&&(i.value!==id.value||i.modelTick!==id.modelTick||i.wireLine!==id.wireLine))
   return output('REJECTED','В доказательстве сменилась идентификация сеанса.')
  id=i
  results.set('IDENT',{status:'READ',tick:i.modelTick})
  watermark=Math.max(watermark,i.modelTick)
  if(v.status==='IDENTIFIED')continue
  if(!Array.isArray(v.samples)||v.samples.length>8)return output('REJECTED','Неверный набор именованных каналов.')
  const seen=new Set()
  for(const s of v.samples){
   const job=s?.job,rule=Object.hasOwn(endpoints,job)?endpoints[job]:null
   if(!rule||seen.has(job)||s.run!==run||!uint(s.epoch)||s.epoch===0)
    return output('REJECTED','Неизвестный/повторный канал, чужой run или неустановленная эпоха.')
   seen.add(job)
   if(epoch!==null&&s.epoch!==epoch)return output('REJECTED','Именованные ответы принадлежат разным эпохам.')
   epoch??=s.epoch
   if(s.fresh!==true)continue
   const [max,unit]=rule
   if(![s.raw,s.slot,s.appliedTick,s.requestTick,s.responseTick,s.wireLine].every(uint)||
    s.raw>max||s.unit!==unit||s.encoding!==(max===255?'RAW8':'RAW10')||
    typeof s.display!=='string'||!s.display.trim()||!Number.isFinite(Number(s.display))||
    (job==='STATUS_MOTORDREHZAHL'&&Number(s.display)!==s.raw*40)||
    s.appliedTick>=s.requestTick||s.requestTick>=s.responseTick||
    s.appliedTick+640000<s.requestTick||s.responseTick<=i.modelTick||s.wireLine<=i.wireLine)
     return output('REJECTED','Нарушена форма, шкала или причинный порядок именованного ответа.')
   const old=results.get(job)
   if(old&&old.tick>s.responseTick)return output('REJECTED','Получен старый такт после нового для того же канала.')
   if(old&&old.tick===s.responseTick&&(old.raw!==s.raw||old.display!==s.display))
    return output('REJECTED','Противоречивый повтор уже наблюдавшегося ответа.')
   results.set(job,{status:'READ',tick:s.responseTick,raw:s.raw,display:s.display,unit})
   watermark=Math.max(watermark,s.responseTick)
  }
  const d=v.dtc
  if(v.capabilities?.readDtc!==true||!d||!['READ','VERIFIED_EMPTY'].includes(d.status))continue
  if(epoch===null||d.run!==run||d.epoch!==epoch||d.readId!==run+':'+epoch||!uint(d.responseTick)||d.responseTick<=i.modelTick||
   !Array.isArray(d.records)||d.records.length>256)
   return output('REJECTED','Память ошибок не завершена или не относится к той же эпохе.')
  const validRecord=r=>{
   if(!r||typeof r.raw!=='string'||!uint(r.code)||r.code>255)return false
   const bytes=r.raw.trim().replace(/\s+/g,'')
   return /^[0-9a-fA-F]{10}$/.test(bytes)&&parseInt(bytes.slice(0,2),16)===r.code
  }
  if(d.status==='VERIFIED_EMPTY'?d.records.length!==0:!d.records.length||!d.records.every(validRecord))
   return output('REJECTED','Неполная или противоречивая квитанция чтения памяти ошибок.')
  const old=results.get('FS_LESEN')
  if(old&&old.tick!==d.responseTick)return output('REJECTED','Несколько несовпадающих подтверждений автоматического чтения.')
  const mark=JSON.stringify(d.records)
  if(old&&(old.status!==d.status||old.mark!==mark))return output('REJECTED','Противоречивый повтор памяти ошибок.')
  results.set('FS_LESEN',{status:d.status,tick:d.responseTick,records:d.records.length,mark})
  watermark=Math.max(watermark,d.responseTick)
 }
 if(results.has('FS_LESEN'))delete results.get('FS_LESEN').mark
 if(!scoped(closing)||closing.status!=='CLOSED'||!uint(closing.nativeCloseTick)||closing.nativeCloseTick<=watermark)
  return output('INCOMPLETE','Нет подтверждённого штатного закрытия после ответов этого run.',results)
 if(results.size!==names.length)return output('INCOMPLETE','Не все десять ответов доступны в одной эпохе.',results)
 return output('RECEIPT_CONTRACT_COMPLETE','Проверена форма переданного свидетельства. Это не запуск и не подтверждение подлинности источника.',results)
}
if(require.main===module){
 let result
 try{
  if(process.argv.length===2)result=review()
  else{
   const path=process.argv[2]
   if(process.argv.length!==3||!fs.statSync(path).isFile()||fs.statSync(path).size>2_000_000)throw Error('invalid input')
   const input=JSON.parse(fs.readFileSync(path,'utf8'))
   result=review(input.views,input.closing)
  }
 }catch{result=output('REJECTED','Некорректный вход файла квитанции.')}
 console.log(JSON.stringify(result,null,2))
 if(result.status!=='RECEIPT_CONTRACT_COMPLETE')process.exitCode=2
}
module.exports={review,endpoints}
