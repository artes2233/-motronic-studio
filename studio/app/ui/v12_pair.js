'use strict';(()=>{
// Three independent, explicitly user-assigned files. No project/session or ECU control.
const ids=['bank1','bank2','eml'],supported=new Set(['m17_352','m171_069'])
const slots=Object.fromEntries(ids.map(id=>[id,{epoch:0,data:null,name:'',report:null,error:'',pending:false}]))
const node=(id,part)=>$('v12_'+id+'_'+part)
const row=(key,value)=>el('tr',{},el('td',{textContent:key}),el('td',{textContent:value}))
function qualify(id,r){
  if(!r)return false
  return id==='eml'
    ?r.recognition==='EXACT_AUXILIARY_ARCHIVE'&&r.auxiliary?.kind==='EML'&&!r.detected&&r.auxiliary.nativeStatus==='UNAVAILABLE'
    :r.recognition==='SUPPORTED_LAYOUT'&&supported.has(r.detected?.id)&&!r.auxiliary&&r.integrity==='PASS'&&r.totalSums>0&&r.validSums===r.totalSums
}
function renderSlot(id){
  const s=slots[id],r=s.report,ok=qualify(id,r)
  node(id,'name').textContent=s.name||'Файл не выбран'
  const details=s.pending?[['Статус','ANALYZING']]:s.error?[['Статус',s.error]]:r?[
    ['Статус',ok?(id==='eml'?'EXACT_AUXILIARY_ARCHIVE':'SUPPORTED_V12_LAYOUT'):'NOT_QUALIFIED'],
    ['Размер',r.size+' Б'],['SHA-256',r.sha256],
    ['Профиль',r.detected?.id||r.auxiliary?.kind||'UNKNOWN'],
    ['Bosch / ПО',r.headerHardware||r.auxiliary?.hardware||'UNKNOWN'],
    ['ПО / BMW',r.headerSoftware||r.auxiliary?.bmw||'UNKNOWN'],
    ['Контрольные суммы',r.integrity+(r.totalSums!==null?' ('+r.validSums+'/'+r.totalSums+')':'')],
    ['Справочный образ',r.reference],
    ['Привязка',id==='eml'?'Отдельный файл; связь с DME неизвестна':'USER_ASSIGNED_NOT_VERIFIED'],
    ['Нативный статус','NOT_RUN']
  ]:[]
  node(id,'info').replaceChildren(...details.map(([k,v])=>row(k,v)))
  node(id,'save').disabled=!s.data
  node(id,'clear').disabled=!s.name&&!s.data&&!s.pending
}
function render(){
  ids.forEach(renderSlot)
  const a=slots.bank1,b=slots.bank2
  let status='INCOMPLETE',detail='Выберите два отдельных файла DME.'
  if(a.pending||b.pending){status='ANALYZING';detail='Анализ файлов ещё идёт.'}
  else if(a.name&&b.name){
    if(!qualify('bank1',a.report)||!qualify('bank2',b.report)){
      status='NOT_COMPARABLE';detail='Оба файла должны однозначно соответствовать поддерживаемым раскладкам V12 и иметь сходящиеся суммы.'
    }else if(a.report.detected.id!==b.report.detected.id){
      status='INCOMPATIBLE_LAYOUTS';detail='Разные профили DME; побайтное сравнение не выполняется.'
    }else{
      let diff=0
      const x=new Uint8Array(a.data),y=new Uint8Array(b.data)
      if(x.length===y.length){
        for(let i=0;i<x.length;i++)if(x[i]!==y[i])diff++
        status=diff===0?'IDENTICAL_IMAGES':'SAME_LAYOUT_DIFFERENT_BYTES'
        detail=diff===0?'Два файла побайтно одинаковы. Это может быть одна и та же копия, не доказательство наличия двух блоков.':
          'Отличающихся байтов: '+diff+' из '+x.length+'. Это сырое сравнение файлов, не подтверждение совместимости калибровок или пары физических DME.'
      }else{status='NOT_COMPARABLE';detail='Размеры образов различаются.'}
    }
  }
  $('v12PairStatus').textContent=status+' — '+detail
  $('v12PairEmlStatus').textContent=qualify('eml',slots.eml.report)?
    'EML: EXACT_AUXILIARY_ARCHIVE; отдельный образ, физическая связь с DME не подтверждена.':'EML: UNAVAILABLE; не подтверждён отдельный образ.'
}
function clear(id){
  const s=slots[id]
  s.epoch++;s.data=null;s.name='';s.report=null;s.error='';s.pending=false
  node(id,'file').value='';render()
}
async function open(id,file){
  clear(id);if(!file)return
  const s=slots[id],token=s.epoch;s.name=file.name
  if(file.size!==32768){s.error='WRONG_SIZE — ожидается ровно 32 КиБ';render();return}
  s.pending=true;render()
  try{
    const data=await file.arrayBuffer();if(token!==s.epoch)return
    s.data=data
    const r=await api('raw/inspect',data,true)
    if(token!==s.epoch)return
    if(!r.readOnly||r.canExecute||r.canWrite||r.canTransport||r.selection!=='AUTO'||r.size!==data.byteLength){
      s.error='INVALID_RAW_CONTRACT';s.report=null
    }else s.report=r
  }catch(e){if(token===s.epoch)s.error='INSPECTION_ERROR — '+String(e.message||e)}
  finally{if(token===s.epoch){s.pending=false;render()}}
}
for(const id of ids){
  node(id,'open').onclick=()=>node(id,'file').click()
  node(id,'file').onchange=e=>{const file=e.target.files[0];e.target.value='';void open(id,file)}
  node(id,'clear').onclick=()=>clear(id)
  node(id,'save').onclick=()=>{
    const s=slots[id];if(!s.data)return
    const url=URL.createObjectURL(new Blob([s.data],{type:'application/octet-stream'}))
    el('a',{href:url,download:'v12_'+id+'_original_'+s.name}).click()
    setTimeout(()=>URL.revokeObjectURL(url),1000)
  }
}
$('v12PairClear').onclick=()=>ids.forEach(clear)
render()
})()
