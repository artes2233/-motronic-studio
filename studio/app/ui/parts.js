'use strict';(()=>{
// Another MAF sensor and other injectors in one step. The unit of the curve is known for M3.1 and for the relatives of 413 and 404: 4 counts = 1 kg/h (their stock curves are the same numbers).
// The programs of 413, 506, 404 and 484 take 0-5 V straight from the sensor and have no plain multiplier of the fuel, so there only the sensor is changed here.
// ZL01: Denso 197400-2010. 129 points of g/s, 0.039 V apart, read out of the program of a 2010 Mazda 3 2.0 (LFAREB0WZ01, address CBDCC);
// start, step and number of points are taken from the code that looks the table up.
const ZL01=[0.0,0.0,0.0,0.0,0.0,0.0004,0.0044,0.0128,0.0257,0.0434,0.0662,0.0942,0.1277,0.167,0.2122,0.2637,0.3217,0.3865,0.4582,0.5373,0.6238,0.7182,0.8207,0.9315,1.056,1.1854,1.3178,1.4576,1.6103,1.7816,1.9717,2.1817,2.4134,2.6718,2.9541,3.2321,3.5202,3.8664,4.2517,4.5967,5.0031,5.4858,5.9121,6.3435,6.8329,7.3356,7.8554,8.4176,8.9977,9.5925,10.2187,10.8737,11.5575,12.2719,13.0158,13.7933,14.6117,15.4816,16.4008,17.3673,18.382,19.443,20.5484,21.6972,22.8878,24.1182,25.3821,26.6757,28.0144,29.4075,30.8705,32.384,33.9391,35.5217,37.1442,38.8088,40.5174,42.2781,44.0875,45.9423,47.8416,49.7803,51.7537,53.7696,55.8291,57.9334,60.0837,62.281,64.5266,66.8217,69.174,71.5786,74.0348,76.5432,79.1043,81.7186,84.3866,87.1089,89.8782,92.6951,95.5687,98.5003,101.4916,104.544,107.6592,110.8386,114.0839,117.3964,120.7778,124.2149,127.7232,131.3061,134.9656,138.7042,142.524,146.4273,150.4164,154.4935,158.6609,162.9208,167.2755,171.7672,176.3682,181.057,185.8348,190.7025,195.6613,200.7123,205.8564]
// The same sensor in the tube of an RX-8 (volts, g/s; table of the program 60E32000, given by the owner). A tuner of these cars gives the tube as 3.375 in and the points 1.25 V = 6 g/s, 4.7 V = 370 g/s, and both agree
// (mazdamaniac.com, faq_maf). 75 mm, found in talks, does not fit: brought to 80 mm this curve then stands 30 % above the kit with the Toyota sensor for the 80 mm housing of the M50B25. From 86 mm it is within 3 % of it between 2.5 and 3.75 V.
const RX8=[[0.859375,1.9461],[0.977,2.8875],[1.016,3.247],[1.055,3.6292],[1.094,4.0526],[1.133,4.4704],[1.172,4.9214],[1.211,5.4547],[1.25,6.0029],[1.289,6.5943],[1.328,7.219],[1.367,7.8809],[1.406,8.6098],[1.484,10.1333],[1.563,11.7621],[1.641,13.5214],[1.719,15.4717],[1.797,17.7186],[1.875,20.166],[1.953,22.8269],[2.031,25.7607],[2.109,29.0282],[2.188,32.5807],[2.266,36.4956],[2.344,40.7778],[2.422,45.3903],[2.539,53.0407],[2.656,61.6061],[2.773,71.009],[2.891,81.2101],[3.008,92.1816],[3.125,103.903],[3.242,116.466],[3.359,129.913],[3.477,144.313],[3.594,159.741],[3.711,176.244],[3.828,193.911],[3.945,212.89],[4.063,233.339],[4.18,255.134],[4.297,278.118],[4.414,302.482],[4.492,319.536],[4.57,337.28],[4.609,346.413],[4.648,355.722],[4.688,365.211]],TUBE={zl01:'61',rx8:'86'}
// What the ADC sees. The factory input takes about 1.9 V off the signal (scale of the BMW diagnosis file). With the chip S254 removed the signal goes straight in.
const INPUT={direct:i=>(4*i+2)/1023*5,stock:i=>1.899+(4*i+2)*.003175}
const area=()=>(num($('paD2').value)/num($('paD1').value))**2
/** Pasted lines "volts, kg/h". */
function own(){const p=$('paOwn').value.trim().split(/\n+/).map(l=>l.trim().split(/[;\t ]+|,\s+/).map(num)).filter(r=>r.length>=2);if(p.length<4||p.some(r=>!r.slice(0,2).every(Number.isFinite)))throw Error('Нужны хотя бы 4 строки: вольты и кг/ч, каждая пара на своей строке.');p.sort((a,b)=>a[0]-b[0]);if(p.some((r,i)=>i&&(r[0]===p[i-1][0]||r[1]<p[i-1][1])))throw Error('Расход должен расти вместе с напряжением, а напряжения не повторяться.');return p}
function flow(){ // volts -> kg/h in the user's housing
  const mazda=$('paMaf').value;if(mazda==='zl01'||mazda==='rx8'){const k=area();if(!(k>.2&&k<6))throw Error('Проверьте диаметры корпусов.');const small=v=>{const x=Math.max(0,v)/.039,i=Math.min(127,Math.floor(x));return 3.6*k*(x>=128?ZL01[128]:ZL01[i]+(ZL01[i+1]-ZL01[i])*(x-i))};if(mazda==='zl01')return small
    const low=3.6*k*RX8[0][1]/small(RX8[0][0]);return v=>{if(v<=RX8[0][0])return small(v)*low;for(let i=1;i<RX8.length;i++)if(v<=RX8[i][0])return 3.6*k*(RX8[i-1][1]+(RX8[i][1]-RX8[i-1][1])*(v-RX8[i-1][0])/(RX8[i][0]-RX8[i-1][0]));return 3.6*k*RX8.at(-1)[1]}} // below its first point the shape of the other Mazda
  const p=own();return v=>{if(v<=p[0][0])return p[0][1];for(let i=1;i<p.length;i++)if(v<=p[i][0])return p[i-1][1]+(p[i][1]-p[i-1][1])*(v-p[i-1][0])/(p[i][0]-p[i-1][0]);return p[p.length-1][1]}}
const byId=i=>maps.find(m=>m.id===i),kg=x=>x<10?x.toFixed(1):x.toFixed(0)
const old=()=>m31(),AT=()=>old()?{curve:100,low:243,high:242}:{curve:1000,low:1102,high:1101},input=()=>INPUT[old()?$('paIn').value:'direct']
const words=f=>{const u=input();let top=0;return[...Array(256).keys()].map(i=>top=Math.max(top,Math.min(65535,Math.round(4*f(u(i))))))}
const ratio=()=>{const v=$('paInj').value;if(v==='keep'||!old())return 0;const r=v==='own'?num($('paRatio').value):+v;if(!(r>=.5&&r<=2.5))throw Error('Производительность форсунок: от 0,5 до 2,5 от штатных.');return r}
function plan(){const maf=$('paMaf').value!=='keep',f=maf?flow():null;return{f,curve:f?words(f):null,ratio:ratio()}}
function show(){
  $('paZl').hidden=!TUBE[$('paMaf').value];$('paOwnBox').hidden=$('paMaf').value!=='own';$('paInBox').hidden=$('paMaf').value==='keep'||!old();$('paInj').parentElement.hidden=!old();$('paRatioBox').hidden=$('paInj').value!=='own'||!old()
  let p;try{p=plan()}catch(e){$('paErr').textContent=e.message;$('paGo').disabled=$('paBench').disabled=true;$('paTable').replaceChildren();$('paNotes').replaceChildren();return}
  $('paErr').textContent='';$('paGo').disabled=$('paBench').disabled=!p.curve&&!p.ratio;const u=input(),notes=[];if(!old())notes.push(['muted','Форсунки здесь не меняются: у этого блока нет отдельного множителя топлива, а константа форсунок сдвигает и нагрузку, и угол. Их подбирает «Автонастройка».'])
  if(p.curve){const V=[1,1.25,1.5,2,2.5,3,3.5,4,4.5],near=v=>{let b=0;for(let i=1;i<256;i++)if(Math.abs(u(i)-v)<Math.abs(u(b)-v))b=i;return b},sees=v=>v>=u(0)-.01&&v<=u(255)+.01
    $('paTable').replaceChildren(el('tr',{},...['На датчике, В',...V.map(v=>String(v).replace('.',','))].map(t=>el('th',{textContent:t}))),el('tr',{},el('td',{textContent:'Воздух, кг/ч'}),...V.map(v=>el('td',{textContent:kg(p.f(v))}))),el('tr',{},el('td',{textContent:'ЭБУ прочитает'}),...V.map(v=>el('td',{textContent:sees(v)?kg(p.curve[near(v)]/4):'не видит',className:sees(v)?'':'warnText'}))))
    const blind=p.f(u(0));if(old()&&$('paIn').value==='stock'&&blind>6)notes.push(['warnText',`С заводским входом ЭБУ не видит сигнал ниже 1,9 В, а это всё до ${kg(blind)} кг/ч. На холостом мотору нужно 10–15 кг/ч, поэтому он не заработает. Нужна переделка входа.`])
    const low=rd(cal,byId(AT().low),0),i=p.curve.findIndex(x=>x>=low);if(i>0)notes.push(['muted',`Ниже ${u(i).toFixed(2).replace('.',',')} В (${kg(low/4)} кг/ч) ЭБУ запишет ошибку датчика. Это нужно, чтобы он замечал обрыв.`]);const hi=rd(cal,byId(AT().high),0);if(p.curve[255]>hi)notes.push(['muted',`Выше ${kg(hi/4)} кг/ч ЭБУ тоже видит ошибку. Атмосферному 2,5 нужно около 520.`])
    if($('paMaf').value==='rx8')notes.push(['muted','Внутренний диаметр трубы RX-8 точно не известен. Настройщик RX-8 называет 86 мм (3,375 дюйма), по корпусу комплекта Toyota выходит от 76 до 86. Если труба на самом деле 76, с 86 мотор получит на 22 % меньше топлива. Перед датчиком в заводской трубе стоит сетка, без неё показания на малом расходе гуляют.'])
    if(TUBE[$('paMaf').value])notes.push(['warnText','Корпус пересчитан по площади, это только грубое начало. На одной настоящей машине датчику понадобилась кривая в 1,3–2,3 раза выше такой, с расчётной мотор остался бы без топлива. Пускайте с широкополосным зондом и сразу проходите автонастройку «Кривая ДМРВ».'])
  }else $('paTable').replaceChildren()
  if(p.ratio){const now=rd(cal,byId(204),0)/32768;notes.push(['muted',`Общий множитель топлива: сейчас ${now.toFixed(3)}, станет ${(1/p.ratio).toFixed(3)}. Нагрузка и угол не сдвинутся.`],['warnText','Время открытия новых форсунок неизвестно. От него сильнее всего зависит холостой ход: возьмите его из их данных, карта «Время открытия форсунок».'])}
  $('paNotes').replaceChildren(...notes.map(([c,t])=>el('p',{className:c,textContent:t})))
}
async function write(){
  const p=plan(),e=[],put=(m,b)=>{const o=m.addr-calStart;e.push({addr:m.addr,expected:hex(cal.slice(o,o+b.length)),next:hex(b)})}
  if(p.curve)put(byId(AT().curve),Uint8Array.from(p.curve.flatMap(x=>[x&255,x>>8])));if(p.ratio){const v=Math.round(32768/p.ratio);put(byId(204),Uint8Array.from([v&255,v>>8]))}
  takeCal(await api('patch',e));if(p.curve){apply(await api('state'));if(old())store.set('mafin-'+state.file.project,$('paIn').value);table()}return p}
$('paGo').onclick=act(async()=>{await write();$('partsBox').close();pick(byId($('paMaf').value==='keep'?204:AT().curve));go('tune');toast('Записано одним шагом. Отмена: Ctrl+Z.')})
$('paBench').onclick=act(async()=>{const p=await write();if(p.curve)await api('bench/sensor',{name:$('paMaf').selectedOptions[0].textContent,curve:p.curve});if(p.ratio)await api('bench',{what:'injectors',value:p.ratio});$('partsBox').close();if(source!=='bench')await choose('bench');go('engine');toast('Карты записаны, такое же железо стоит на стенде. Запустите двигатель.')})
$('paMaf').onchange=()=>{const d=TUBE[$('paMaf').value];if(d)$('paD1').value=d;show()}
$('paClose').onclick=()=>$('partsBox').close();$('partsBox').oninput=show
let tube=true
parts=()=>{if(!m31()&&!(byId(1000)&&byId(1102)))return toast('Для этого блока мастер пока не сделан.');if(tube!==old()){tube=old();$('paD2').value=tube?'77':'';$('paD2').placeholder='измерьте'};$('partsTitle').textContent=old()?'Другой ДМРВ и форсунки':'Другой ДМРВ';show();$('partsBox').showModal()}
/** The sensor itself in the user's housing: volts -> kg/h, whatever the input of the ECU is. */
window.meterMazda=id=>{const was=[$('paMaf').value,$('paD1').value];$('paMaf').value=id;$('paD1').value=TUBE[id];try{return flow()}finally{[$('paMaf').value,$('paD1').value]=was}}
$('partsGo').onclick=$('partsGo2').onclick=()=>parts()
})()
