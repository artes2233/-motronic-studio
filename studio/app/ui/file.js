'use strict';(()=>{
// Passport of the opened image and a comparison table by table, as in DME Analyzer and DME Toolbox.
let other=null,compareSeq=0,passportSeq=0
// Token is scoped to the selected file/project as well as the most recent request.
const captureComparison=()=>({owner:fileOpenEpoch,seq:++compareSeq})
const currentComparison=t=>!!t&&t.owner===fileOpenEpoch&&t.seq===compareSeq
compareFileReset=()=>{compareSeq++;passportSeq++;other=null;const select=$('cmpWith'),wasOther=select.value==='other';select.querySelector('[value=other]')?.remove();if(wasOther)select.value='orig'}

const target=()=>({orig:['открытого файла',orig],stock:['образца',stockCal],other:[other?.name,other?.cal]})[$('cmpWith').value]
const sumLen=s=>({w:4,z:4,q:4,m:8,o:8})[s.kind]||2 // bytes of a stored checksum
const cellsOf=(d,m)=>[...Array(cells(m)).keys()].map(i=>rd(d,m,i))
/** Values, breakpoints and everything the catalogue does not know, each counted once. */
function compare(a,b){
  const seen=new Uint8Array(a.length),rows=[]
  for(const m of[...maps].sort((x,y)=>!!x.const-!!y.const||x.id-y.id)){
    if(block.sums.some(s=>m.addr>=s.at&&m.addr<s.at+sumLen(s)))continue // a checksum is no edit
    let bytes=0,axes=false;const look=(at,n,ax)=>{for(let i=at-calStart,e=i+n;i<e;i++){if(a[i]!==b[i]){if(ax)axes=true;if(!seen[i])bytes++}seen[i]=1}}
    for(const[at,n]of axisBytes(m))look(at,n,true)
    look(m.addr,cells(m)*step(m),false)
    if(!bytes)continue
    const A=cellsOf(a,m),B=cellsOf(b,m),D=A.map((v,i)=>[+show(m,v,i)-+show(m,B[i],i),i]).filter((x,i)=>A[i]!==B[i]),top=D.reduce((x,y)=>Math.abs(y[0])>Math.abs(x[0])?y:x,[0,0])
    rows.push({m,n:D.length,axes,mean:D.length?D.reduce((s,x)=>s+x[0],0)/D.length:0,top,A,B})
  }
  for(const s of block.sums)for(let k=0;k<sumLen(s);k++)if(s.at+k>=calStart&&s.at+k-calStart<a.length)seen[s.at+k-calStart]=1 // checksums are recalculated on saving
  let rest=0;for(let i=0;i<a.length;i++)if(!seen[i]&&a[i]!==b[i])rest++
  return{rows,rest}
}
const sign=(v,d)=>(v>0?'+':'')+v.toFixed(d)
const takeAllowed=m=>!block.referenceOnly&&(!block.mapEditOnly||block.editRanges?.some(([a,n])=>m.addr>=a&&m.addr+cells(m)*step(m)<=a+n))
async function take(m,from){ // limited profiles only copy documented table values, never axes
  if(!takeAllowed(m))throw Error('Эта карта только для просмотра.')
  const parts=[...(block.mapEditOnly?[]:axisBytes(m)),[m.addr,cells(m)*step(m)]].sort((x,y)=>x[0]-y[0]),runs=[]
  for(const[at,n]of parts){const l=runs[runs.length-1];if(l&&l[0]+l[1]===at)l[1]+=n;else runs.push([at,n])} // an axis right in front of its table goes in the same step
  for(const[at,n]of runs)for(let i=at-calStart,b=i+n;i<b;i+=512){const j=Math.min(b,i+512),x=cal.slice(i,j),y=from.slice(i,j);if(x.some((v,k)=>v!==y[k]))takeCal(await api('write',{addr:calStart+i,expected:hex(x),next:hex(y)}))}
  toast('Взято из '+target()[0]+': '+m.title)
}
function compared(){
  const owner=fileOpenEpoch,[name,b]=target(),{rows,rest}=compare(cal,b),kinds=rows.filter(r=>r.m.rows*r.m.cols>1).length
  $('cmpSum').textContent=rows.length||rest?`Отличий от ${name}: таблиц ${kinds}, констант ${rows.length-kinds}${rest?`, байт с неизвестным назначением ${rest}`:''}${other&&$('cmpWith').value==='other'&&other.passport.code?`. Код программы там не стоковый: ${other.passport.code} байт`:''}.`:`Калибровки такие же, как у ${name}.`
  $('cmpTable').replaceChildren(...rows.length?[el('tr',{},...['Карта','Ячеек','В среднем','Сильнее всего: там → здесь',''].map((t,i)=>el('th',{textContent:t,className:i>0&&i<4?'n':''}))),...rows.map(({m,n,axes,mean,top,A,B})=>{
    const s=scaleOf(m,top[1]),one=cells(m)===1,d=Math.max(s.dec,1)
    return el('tr',{},el('td',{},el('button',{className:'link',textContent:m.title,onclick:()=>{pick(m);go('tune')}}),...axes?[el('div',{className:'warnText',textContent:n?'Отличаются и точки осей':'Отличаются только точки осей'})]:[]),el('td',{className:'n',textContent:one||!n?'':n}),el('td',{className:'n',textContent:one||!n?'':sign(mean,d)+' '+s.unit}),el('td',{className:'n',textContent:n?`${show(m,B[top[1]],top[1])} → ${show(m,A[top[1]],top[1])} ${s.unit}`:''}),el('td',{},el('button',{textContent:'Взять оттуда',disabled:!takeAllowed(m),title:takeAllowed(m)?'Заменить эту карту значениями из '+name:'Только просмотр',onclick:act(()=>{if(owner!==fileOpenEpoch||target()[1]!==b)throw Error('Сравнение уже изменилось.');return take(m,b)})})))})]:[])
}
async function passport(){
  const owner=fileOpenEpoch,ticket=++passportSeq,x=await api('passport')
  if(owner!==fileOpenEpoch||ticket!==passportSeq)return
  const ok=x.sums>0&&!x.sumsBad,sum=!x.sums?'не квалифицирована; экспорт без пересчёта':!ok?x.sums>1?`не сходится: ${x.sumsBad} из ${x.sums}. При сохранении программа исправит`:`в файле ${x.sumStored}, по содержимому ${x.sumReal}. При сохранении программа её исправит`:x.sums>1?`все ${x.sums} сходятся`:x.sumReal+', сходится'
  const code=x.referenceExact?'точное архивное совпадение; заводское происхождение не доказано':x.calibrationOnly?`Отсутствует: это только ${x.imageBytes/1024} КБ калибровок, не полный файл`:block.id.startsWith('402_')?'неизменяемые области совпали с проверенным архивным профилем; заводское происхождение не доказано':(block.id.startsWith('m11_6c_')||block.id.startsWith('m1x_arc_')||block.id==='m17_277_7982'||block.id==='m17_277b')?'точное архивное совпадение; заводское происхождение не доказано':x.code===null?x.codeKnown&&x.file?'отличается от заводского':'не сравнивается: заводского образца этой программы нет':!x.code?`стоковый ${block.id==='7951'?'7951':x.program}`:`отличается от образца: ${x.code} байт`+(x.zcBaud?', не считая Full Online':'')
  $('passport').replaceChildren(...[['Файл',fileSource],['Блок',x.block+', '+x.engine],['Программа',x.program],...x.v12?[['Архитектура V12','Два независимых DME: цилиндры '+x.v12.banks.map(b=>b[0]+'–'+b.at(-1)).join(' / ')+', отдельный EML'],['Открытый файл','Один образ DME; принадлежность банку неизвестна'],['Нативный стенд V12','NOT_RUN; второй DME и EML не подключены']]:[],...x.hw?[['Номер Bosch',x.hw],['Программа Bosch',x.sw],['База BMW',x.bmw]]:[],...x.full?[['Номер ZB',x.zb||'—'],['Номер TYP',x.typ||'—'],['Номер программы BMW',x.swNr||'—'],['AM-код',x.am||'—']]:[],
    ...x.full||x.vin?[['VIN',x.vin&&x.vin!=='WBA0000000AA00000'?x.vin:'не вписан']]:[],...x.full?[['Номер дилера',x.dealer||'—'],['Поправка CO',x.co===null?'нет':String(x.co)]]:[],
    ...x.update?[['Обновление BMW',`есть, таблиц перенесено: ${x.update}. Программа показывает и правит те, с которыми ЭБУ работает`]]:[],...x.file?[]:[['Full Online',!x.zc?'нет':x.zc+(x.zcBaud?`, ${x.zcBaud} бод`:', скорость неизвестна')]],['Контрольная сумма',x.checksumEvidence==='PARTIAL_CHECKSUM_EVIDENCE'?sum+' (только CRC-32/MPEG-2 калибровки; MO3/RSA не квалифицированы)':x.calibrationOnly?sum+' (только калибровки)':sum],...meterFalls(orig)>2?[['Кривая ДМРВ',`испорчена: проваливается в ${meterFalls(orig)} местах. Не записывайте файл в блок`]]:[],['Код программы',code],...block.caution?[['Подпись',block.caution]]:[]].map(([a,b])=>el('tr',{},el('td',{textContent:a}),el('td',{textContent:b,className:a==='Контрольная сумма'?ok&&x.checksumEvidence!=='PARTIAL_CHECKSUM_EVIDENCE'?'good':'warnText':''}))))
  $('partSave').hidden=!x.part;$('partGo').textContent=`Сохранить только настройки, ${x.part} КБ`;$('partGo').title={24:'Как их читают и пишут MS41 Quickflash и похожие программы: 14000–17FFF, затем 10000–11FFF полного файла',32:'48000–4FFFF полного файла, так их передают программы для MS42',64:'70000–7FFFF полного файла, так их передают программы для MS43'}[x.part]||'';$('zcSave').hidden=$('zcNote').hidden=!x.zcBauds.length;$('zcSpeed').hidden=x.zcBauds.length<2;$('zcBaud').replaceChildren(...x.zcBauds.map(b=>el('option',{value:b,textContent:b})))
}
fileShown=()=>{compared();act(passport)()}
function compareWith(r,name,label,t){
  if(!currentComparison(t))return false
  if((r.block!==undefined&&(r.block!==block.id||r.layout!==block.dir))||typeof r.data!=='string'||r.data.length!==cal.length*2||!/^[0-9a-f]+$/i.test(r.data))throw Error('Раскладка сравниваемого файла не совпадает.')
  other={name,block:block.id,cal:bytes(r.data),passport:r.passport||{}};let o=$('cmpWith').querySelector('[value=other]');if(!o)$('cmpWith').append(o=el('option',{value:'other'}));o.textContent=label;$('cmpWith').value='other';compared();return true
}
window.compareWith=(...a)=>{if(compareWith(...a))$('cmpSum').scrollIntoView({block:'nearest'})}
window.compareWith.capture=captureComparison
base=()=>{const[n,c]=target();return[{orig:'открытым файлом',stock:'образцом'}[$('cmpWith').value]||$('cmpWith').selectedOptions[0].textContent,c&&c.length===cal.length?c:null]}
$('cmpShow').onclick=()=>{const{rows}=compare(cal,target()[1]);const m=rows.find(r=>r.m===mainMap())?.m||rows.find(r=>cells(r.m)>1)?.m||rows[0]?.m;$('diff').checked=true;$('diff').onchange({target:$('diff')});if(m)pick(m);go('tune')}
compareCar=async()=>{const t=captureComparison(),r=await api('car/cal');if(!currentComparison(t))return;go('file');compareWith(r,'ЭБУ в машине','ЭБУ в машине',t)}
$('zcGo').onclick=act(async()=>{await api('zerocal?baud='+$('zcBaud').value);guard(()=>save(+$('zcBaud').value))})
$('originalGo').onclick=()=>{el('a',{href:'/api/save/original?k='+KEY,download:''}).click();toast('Исходный образ проекта сохранён без пересчёта контрольных сумм.')}
$('partGo').onclick=()=>guard(()=>{el('a',{href:'/api/save/part?k='+KEY,download:''}).click();toast('Настройки с пересчитанными суммами сохранены в «Загрузки».')})
$('cmpWith').onchange=()=>{compareSeq++;compared()};$('cmpOpen').onclick=()=>$('cmpFile').click()
$('cmpFile').onchange=act(async e=>{const f=e.target.files[0];e.target.value='';if(!f)return;if(f.size>1048576)throw Error('Файл больше 1 МБ, это не прошивка такого блока.');const t=captureComparison(),d=await f.arrayBuffer();if(!currentComparison(t))return;compareWith(await api('other?name='+encodeURIComponent(f.name),d,true),'файла '+f.name,'файлом '+f.name,t)})
})()

// Independent raw image viewer; neither current project nor regular import is touched.
;(()=>{
  let data=null,name='',offset=0,epoch=0
  const controls=()=>{const has=data!==null;$('rawExport').disabled=!has;$('rawClose').disabled=!has;$('rawProfile').disabled=!has;$('rawPrev').disabled=!has||offset===0;$('rawNext').disabled=!has||offset+256>=data.byteLength}
  function paint(){
    if(data===null){$('rawHex').textContent='';$('rawOffset').textContent='—';controls();return}
    const slab=new Uint8Array(data,offset,Math.min(256,data.byteLength-offset))
    const fmt=x=>x.toString(16).toUpperCase().padStart(2,'0')
    $('rawHex').textContent=Array.from({length:Math.ceil(slab.length/16)},(_,i)=>
      (offset+i*16).toString(16).toUpperCase().padStart(8,'0')+'  '+Array.from(slab.slice(i*16,i*16+16),fmt).join(' ')).join('\n')
    $('rawOffset').textContent=slab.length?('0x'+offset.toString(16).toUpperCase()+' / '+data.byteLength+' Б'):'0 Б'
    controls()
  }
  function clear(){epoch++;data=null;name='';offset=0;$('rawName').textContent='';$('rawInfo').replaceChildren();$('rawProfile').replaceChildren(el('option',{value:'',textContent:'Авто / неизвестно'}));paint()}
  async function inspect(){
    if(data===null)return
    const id=++epoch,snapshot=data,selected=$('rawProfile').value
    $('rawInfo').replaceChildren();$('rawName').textContent=name+' — анализ…'
    const r=await api('raw/inspect'+(selected?'?profile='+encodeURIComponent(selected):''),snapshot,true)
    if(id!==epoch||data!==snapshot)return
    if(r.canExecute||r.canWrite||r.canTransport||!r.readOnly)throw Error('Неверный RAW контракт.')
    $('rawName').textContent=name+' — только чтение'
    $('rawProfile').replaceChildren(el('option',{value:'',textContent:'Авто / неизвестно'}),...r.candidates.map(p=>el('option',{value:p.id,textContent:p.title+' ['+p.id+']'})))
    if(selected)$('rawProfile').value=selected
    const p=r.detected||r.selected
    const rows=[['Размер',r.size+' Б'],['SHA-256',r.sha256],['Формат',r.format],['Раскладка',r.recognition],
      ['Распознанный профиль DME',r.detected?.title||'UNKNOWN'],...(r.auxiliary?[['Отдельный модуль',r.auxiliary.manufacturer+' '+r.auxiliary.kind+' (не DME)'],['Номер Bosch',r.auxiliary.hardware],['Номер BMW',r.auxiliary.bmw],['Идентификатор в архиве',r.auxiliary.rawIdentifier],['Архитектура по ISA',r.auxiliary.architecture],['Плата модуля',r.auxiliary.board],['Происхождение образа','Точное архивное совпадение; заводское происхождение не подтверждено'],['Нативный EML',r.auxiliary.nativeStatus]]:[]),...(r.headerHardware?[['Номер Bosch (заголовок)',r.headerHardware],['ПО (заголовок)',r.headerSoftware],['BMW (заголовок)',r.headerBmw||'—']]:[]),['Выбор профиля',r.selection],['Семейство (кандидат)',p?.family||'UNKNOWN'],
      ['CPU (кандидат)',p?.cpu||'UNKNOWN'],['Плата',p?.board||'UNKNOWN'],
      ['Контрольная сумма',r.integrity+(r.totalSums!==null?' ('+r.validSums+'/'+r.totalSums+')':'')],['Справочный образ',r.reference],
      ['Запуск / запись / транспорт','NOT_AVAILABLE — RAW только чтение']]
    $('rawInfo').replaceChildren(...rows.map(([k,v])=>el('tr',{},el('td',{textContent:k}),el('td',{textContent:v}))))
    paint()
  }
  $('rawOpen').onclick=()=>$('rawFile').click()
  $('rawClose').onclick=clear
  $('rawFile').onchange=act(async e=>{
    const f=e.target.files[0];e.target.value='';if(!f)return
    clear();if(f.size>16*1024*1024)throw Error('RAW: максимум 16 МиБ.')
    const id=epoch,snapshot=await f.arrayBuffer();if(id!==epoch)return
    data=snapshot;name=f.name;paint();await inspect()
  })
  $('rawProfile').onchange=act(inspect)
  $('rawPrev').onclick=()=>{offset=Math.max(0,offset-256);paint()}
  $('rawNext').onclick=()=>{if(data!==null&&offset+256<data.byteLength){offset+=256;paint()}}
  $('rawExport').onclick=()=>{if(data===null)return;const url=URL.createObjectURL(new Blob([data],{type:'application/octet-stream'}));el('a',{href:url,download:'raw_original_'+name}).click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
})()
