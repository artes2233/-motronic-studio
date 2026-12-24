'use strict';(()=>{
// Passport of the opened image and a comparison table by table, as in DME Analyzer and DME Toolbox.
let other=null
const target=()=>({orig:['открытого файла',orig],stock:['стока 7951',stockCal],other:[other?.name,other?.cal]})[$('cmpWith').value]
const cellsOf=(d,m)=>[...Array(cells(m)).keys()].map(i=>rd(d,m,i))
/** Values, breakpoints and everything the catalogue does not know, each counted once. */
function compare(a,b){
  const seen=new Uint8Array(a.length),rows=[]
  for(const m of[...maps].sort((x,y)=>(x.id>100)-(y.id>100)||x.id-y.id)){
    const o=m.addr-calStart,h=headLen(m),size=cells(m)*step(m);let bytes=0,axes=false
    for(let i=o-h;i<o+size;i++){if(a[i]!==b[i]){if(i<o)axes=true;if(!seen[i])bytes++}seen[i]=1}
    if(!bytes)continue
    const A=cellsOf(a,m),B=cellsOf(b,m),D=A.map((v,i)=>[+show(m,v,i)-+show(m,B[i],i),i]).filter((x,i)=>A[i]!==B[i]),top=D.reduce((x,y)=>Math.abs(y[0])>Math.abs(x[0])?y:x,[0,0])
    rows.push({m,n:D.length,axes,mean:D.length?D.reduce((s,x)=>s+x[0],0)/D.length:0,top,A,B})
  }
  let rest=0;for(let i=0;i<a.length;i++)if(!seen[i]&&a[i]!==b[i])rest++
  return{rows,rest}
}
const sign=(v,d)=>(v>0?'+':'')+v.toFixed(d)
async function take(m,from){ // a table together with its breakpoints, in pieces the ECU link accepts
  const a=m.addr-calStart-headLen(m),b=m.addr-calStart+cells(m)*step(m)
  for(let i=a;i<b;i+=512){const j=Math.min(b,i+512),x=cal.slice(i,j),y=from.slice(i,j);if(x.some((v,k)=>v!==y[k]))takeCal(await api('write',{addr:calStart+i,expected:hex(x),next:hex(y)}))}
  toast('Взято из '+target()[0]+': '+m.title)
}
function compared(){
  const[name,b]=target(),{rows,rest}=compare(cal,b),kinds=rows.filter(r=>!r.m.const&&r.m.id<=100).length
  $('cmpSum').textContent=rows.length||rest?`Отличий от ${name}: таблиц ${kinds}, констант ${rows.length-kinds}${rest?`, байт с неизвестным назначением ${rest}`:''}${other&&$('cmpWith').value==='other'&&other.passport.code?`. Код программы там не стоковый: ${other.passport.code} байт`:''}.`:`Калибровки такие же, как у ${name}.`
  $('cmpTable').replaceChildren(...rows.length?[el('tr',{},...['Карта','Ячеек','В среднем','Сильнее всего: там → здесь',''].map((t,i)=>el('th',{textContent:t,className:i>0&&i<4?'n':''}))),...rows.map(({m,n,axes,mean,top,A,B})=>{
    const s=scaleOf(m,top[1]),one=cells(m)===1,d=Math.max(s.dec,1)
    return el('tr',{},el('td',{},el('button',{className:'link',textContent:m.title,onclick:()=>{pick(m);go('tune')}}),...axes?[el('div',{className:'warnText',textContent:n?'Отличаются и точки осей':'Отличаются только точки осей'})]:[]),el('td',{className:'n',textContent:one||!n?'':n}),el('td',{className:'n',textContent:one||!n?'':sign(mean,d)+' '+s.unit}),el('td',{className:'n',textContent:n?`${show(m,B[top[1]],top[1])} → ${show(m,A[top[1]],top[1])} ${s.unit}`:''}),el('td',{},el('button',{textContent:'Взять оттуда',title:'Заменить эту карту значениями из '+name,onclick:act(()=>take(m,b))})))})]:[])
}
async function passport(){
  const x=await api('passport'),ok=x.sumStored===x.sumReal
  $('passport').replaceChildren(...[['Файл',state.file?.name||''],['Блок Bosch',x.hw],['Программа Bosch',x.sw],['База BMW',x.bmw],['Номер ZB',x.zb||'—'],['Номер TYP',x.typ||'—'],['Номер программы BMW',x.swNr||'—'],['AM-код',x.am||'—'],['VIN',x.vin&&x.vin!=='WBA0000000AA00000'?x.vin:'не вписан'],['Номер дилера',x.dealer||'—'],['Поправка CO',x.co===null?'нет':String(x.co)],
    ['Контрольная сумма',ok?x.sumReal+', сходится':`в файле ${x.sumStored}, по содержимому ${x.sumReal}. При сохранении программа её исправит`],['Код программы',x.code?`отличается от стока: ${x.code} байт`:'стоковый 7951']].map(([a,b])=>el('tr',{},el('td',{textContent:a}),el('td',{textContent:b,className:a==='Контрольная сумма'?ok?'good':'warnText':''}))))
}
fileShown=()=>{compared();act(passport)()}
function compareWith(r,name,label){other={name,cal:bytes(r.data),passport:r.passport};let o=$('cmpWith').querySelector('[value=other]');if(!o)$('cmpWith').append(o=el('option',{value:'other'}));o.textContent=label;$('cmpWith').value='other';compared()}
compareCar=async()=>{const r=await api('car/cal');go('file');compareWith(r,'ЭБУ в машине','ЭБУ в машине')}
$('cmpWith').onchange=compared;$('cmpOpen').onclick=()=>$('cmpFile').click()
$('cmpFile').onchange=act(async e=>{const f=e.target.files[0];e.target.value='';if(!f)return;if(f.size>65536)throw Error('Это не прошивка 7951: файл слишком большой.');compareWith(await api('other?name='+encodeURIComponent(f.name),await f.arrayBuffer(),true),'файла '+f.name,'файлом '+f.name)})
})()
