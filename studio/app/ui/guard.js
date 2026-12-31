'use strict';(()=>{
// Edits that can hurt the engine, against the opened file. The thresholds are this program's rule of thumb, not a BMW limit:
// nobody here can hear the engine knock. Nothing is forbidden, the user is told before the file goes to the chip.
const SPARK=/^Угол зажигания(: (обычная езда|полный газ)|$|, VANOS)/,WOT=/^Топливо: полный газ/,PART=/^Топливо: (обычная езда|время впрыска)/
const f1=(x,d=1)=>(x>0?'+':'−')+Math.abs(x).toFixed(d).replace('.',','),pc=x=>Math.abs((x-1)*100).toFixed(0)+'%'
let found=[],byCell=new Map,key='',stops=''
/** Load of a cell in ms, null when the table does not know it. Siemens counts milligrams: full load of the two-litre engine, 385 mg, stands for the 7.7 ms of the others. */
function loadOf(m,i){const x=loadIn(m,i);return x===null||!mass()?x:x/50}
function loadIn(m,i){const k=m.axes.findIndex(a=>ax(a).t.startsWith('Нагрузка'));if(k<0)return null;return+ax(m.axes[k]).f(m.axes[k].raw[k===0?m.cols>1?Math.floor(i/m.cols):i:i%m.cols])}
function near(v,d,m,i){const r=Math.floor(i/m.cols),c=i%m.cols,l=[];for(const[y,x]of[[r-1,c],[r+1,c],[r,c-1],[r,c+1]])if(y>=0&&y<m.rows&&x>=0&&x<m.cols)l.push(v(d,y*m.cols+x));return l.reduce((s,v)=>s+v,0)/l.length}
function check(){
  found=[];byCell=new Map
  for(const m of maps){
    if(!m.main||!m.scale||m.scale.per)continue;const spark=SPARK.test(m.title),wot=WOT.test(m.title),part=PART.test(m.title),limit=/^Отсечка( по оборотам(, копия \d)?( \(|$)|: (мягкая|жёсткая))/.test(m.title);if(!spark&&!wot&&!part&&!limit)continue
    const pct=m.scale.unit==='%',v=(d,i)=>{const x=rd(d,m,i);return m.scale.inv?m.scale.inv/Math.max(x,1):pct?1+(x*m.scale.k+m.scale.b)/100:x*m.scale.k+m.scale.b};let worst=null,jump=null,n=0
    const hit=(i,stop,x)=>{n++;byCell.set(m.id+':'+i,stop?2:1);if(!worst||stop>worst.stop||stop===worst.stop&&Math.abs(x)>Math.abs(worst.x))worst={i,stop,x}}
    for(let i=0;i<cells(m);i++){const a=v(cal,i),b=v(orig,i);if(a===b)continue;const load=loadOf(m,i),high=load===null||load>=4
      if(spark){const d=a-b;if(d>(high?6:12))hit(i,true,d);else if(d>(high?3:8))hit(i,false,d)}
      else if(limit){if(a-b>700)hit(i,true,a-b);else if(a-b>300)hit(i,false,a-b)}
      else if(b>0){const k=a/b;if(wot||load===null||load>=6){if(k<(wot?.92:.9))hit(i,true,k-1);else if(k<(wot?.97:.95))hit(i,false,k-1)}}
      if(!limit&&m.rows*m.cols>5){const lim=spark?6:mass()&&!pct?.12*b:.12,s=Math.abs(a-near(v,cal,m,i))-Math.abs(b-near(v,orig,m,i));if(s>lim&&(!jump||s>jump.s))jump={i,s,a}}}
    if(worst){const k=worst.x,more=n>1?` Ячеек: ${n}.`:''
      found.push({m,i:worst.i,stop:worst.stop,text:spark?`Искра раньше на ${f1(k).slice(1)}° против открытого файла.${more} Слишком ранняя искра под нагрузкой вызывает детонацию, она разрушает поршни.`:limit?`Отсечка выше на ${k.toFixed(0)} об/мин. На таких оборотах растёт нагрузка на шатуны и клапаны.`:`Топлива меньше на ${pc(1+k)}${wot?' на полном газу':' под большой нагрузкой'}.${more} Бедная смесь под нагрузкой перегревает поршни и клапаны. Если стоят более производительные форсунки, лучше менять одно число «Константа форсунок», а не карту.`})}
    if(jump){if(!byCell.has(m.id+':'+jump.i))byCell.set(m.id+':'+jump.i,1);found.push({m,i:jump.i,stop:false,text:`Одна ячейка резко отличается от соседей: ${show(m,rd(cal,m,jump.i),jump.i)}. Похоже на опечатку.`})}
  }
  // More volts always mean more air. A step down is a mistake whoever made it, so the opened file is not taken on trust here.
  const c=maps.find(m=>named(m,'Характеристика ДМРВ'));if(c){const drop=[];for(let i=1;i<cells(c);i++)if(rd(cal,c,i)<rd(cal,c,i-1))drop.push(i)
    if(drop.length){const w=drop.reduce((a,i)=>rd(cal,c,i)/rd(cal,c,i-1)<rd(cal,c,a)/rd(cal,c,a-1)?i:a);for(const i of drop)byCell.set(c.id+':'+i,1)
      found.push({m:c,i:w,stop:false,text:`Кривая датчика местами идёт вниз: напряжение растёт, а воздуха становится меньше. Мест: ${drop.length}, самое заметное ${show(c,rd(cal,c,w-1),w-1)} → ${show(c,rd(cal,c,w),w)}. На таком месте смесь скачет, участок надо сгладить.`})}}
  found.sort((a,b)=>b.stop-a.stop)
  const bad=found.filter(x=>x.stop).map(x=>x.m.id).join();if(bad&&bad!==stops&&stops!==null)toast('Осторожно. '+found[0].m.title+': '+found[0].text);stops=bad
  $('risk').hidden=!found.length;$('risk').textContent='⚠ '+found.length;$('risk').classList.toggle('stop',!!bad);$('risk').title='Что может навредить мотору';paint()
}
function paint(){panes.forEach((p,n)=>inPane(n,()=>{if(map)for(const td of p.grid.querySelectorAll('td')){const k=byCell.get(map.id+':'+V.idx(+td.dataset.r,+td.dataset.c));td.classList.toggle('risk1',k===1);td.classList.toggle('risk2',k===2)}}))}
const cards=()=>found.map(x=>el('div',{className:'riskCard'+(x.stop?' stop':'')},el('button',{className:'link',textContent:x.m.title,onclick:()=>{$('riskBox').close();look(x)}}),el('p',{textContent:x.text})))
function look(x){pick(x.m);go('tune');for(let r=0;r<V.R;r++)for(let c=0;c<V.C;c++)if(V.idx(r,c)===x.i)sel={r0:r,c0:c,r1:r,c1:c};paintSel();$('gridWrap').focus()}
function dialog(save){
  $('riskList').replaceChildren(...cards());$('riskTitle').textContent=save?'Перед сохранением проверьте правки':'Что может навредить мотору';$('riskSave').hidden=!save;$('riskSave').onclick=()=>{$('riskBox').close();save()};$('riskBox').showModal()}
$('risk').onclick=()=>dialog(null);$('riskClose').onclick=()=>$('riskBox').close()
/** Everything that writes a file for the chip goes through here. */
guard=save=>{if(found.some(x=>x.stop))dialog(save);else save()}
guardCal=fresh=>{if(fresh)stops=null;check();if(fresh&&stops===null)stops=''};guardPaint=paint
guardCell=(m,i)=>found.find(x=>x.m===m&&x.i===i)?.text||(byCell.has(m.id+':'+i)?'Эта правка может навредить мотору, подробности по значку ⚠ вверху.':'')
})()
