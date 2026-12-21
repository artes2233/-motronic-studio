'use strict';
const logger=window.MotronicOfflineLogger;
const get=id=>document.getElementById(id), make=(tag,txt)=>{
  const n=document.createElement(tag);if(txt!==undefined)n.textContent=txt;return n;
};
const ids=['A','B'],runs={A:null,B:null}, selected={A:0,B:0};
const colors={A:'#64e4d8', B:'#ffbc65'};
const cursor=get('cursor'),channel=get('channel'),play=get('play');
let current=0, duration=0, animation=null, epoch=0;
function seriesKey(spec){return JSON.stringify([spec.key,spec.unit,spec.layer]);}
function stop(){if(animation!==null)cancelAnimationFrame(animation);animation=null;play.textContent='Пуск';}
function options(){
  const was=channel.value, opts=new Map();
  for(const id of ids)for(const spec of runs[id]?.channels??[])opts.set(seriesKey(spec),spec);
  channel.replaceChildren(...Array.from(opts,([key,spec])=>{
    const o=make('option',spec.layer+' · '+spec.title+' ['+spec.unit+']');o.value=key;return o;
  }));
  channel.disabled=opts.size===0;
  if(opts.has(was)) channel.value=was;
}
function launchers(){
  duration=Math.max(0,...ids.map(i=>runs[i]?.duration??0));current=Math.min(current,duration);
  cursor.max=String(Math.ceil(duration*1000)/1000);cursor.disabled=play.disabled=duration<=0;
  const a=runs.A,b=runs.B;
  get('comparison-note').textContent=a&&b&&a.run===b.run?'A и B имеют одинаковый run. Это один заезд, а не независимое сравнение.':'';
}
function svgNode(tag,attrs={},label){
  const n=document.createElementNS('http://www.w3.org/2000/svg',tag);
  Object.entries(attrs).forEach(([key,val])=>n.setAttribute(key,String(val)));
  if(label)n.textContent=label;return n;
}
let activeSeries=[], cursorLine=null;
const x=t=>50+725*t/(duration||1);
function redraw(){
  activeSeries=ids.map(id=>({id,run:runs[id],spec:runs[id]?.channels.find(s=>seriesKey(s)===channel.value)}));
  const prepared=activeSeries.map(x=>({...x,lines:x.spec?logger.segments(x.run,x.spec.key):[]}));
  const svg=get('chart');
  let min=Infinity,max=-Infinity;
  for(const s of prepared)for(const line of s.lines)for(const [,v] of line){ min=Math.min(min,v);max=Math.max(max,v); }
  if(!Number.isFinite(min)){min=0;max=1;}
  if(min===max){min-=1;max+=1;}
  const y=v=>180-151*(v-min)/(max-min);
  const out=[svgNode('path',{d:'M50 20V180H775',stroke:'#718ca2',fill:'none'}),
    svgNode('text',{x:8,y:34,fill:'#bacbd7','font-size':12},max.toPrecision(4)),
    svgNode('text',{x:8,y:180,fill:'#bacbd7','font-size':12},min.toPrecision(4))];
  for(const s of prepared)for(const l of s.lines){
    if(l.length===1)out.push(svgNode('circle',{cx:x(l[0][0]),cy:y(l[0][1]),r:2,fill:colors[s.id]}));
    else out.push(svgNode('polyline',{points:l.map(([t,v])=>x(t)+','+y(v)).join(' '),fill:'none',stroke:colors[s.id],'stroke-width':2,'data-run':s.id}));
  }
  cursorLine=svgNode('line',{y1:20,y2:185,stroke:'#e4eef7','stroke-dasharray':'3 3','data-role':'cursor'});
  svg.replaceChildren(...out,cursorLine); render();
}
function render(){
  get('stamp').textContent=current.toFixed(3)+' с';cursor.value=String(current);
  cursorLine.setAttribute('x1',String(x(current)));cursorLine.setAttribute('x2',String(x(current)));
  get('values').replaceChildren(...activeSeries.map(({id,run,spec})=>{
    const point=logger.at(run,current), v=spec&&point?.vals[spec.key];
    const el=make('p',id+': '+(!run?'файл не выбран':!spec?'канал недоступен / другой источник или единицы':
      Number.isFinite(v)?v.toLocaleString('ru',{maximumFractionDigits:4})+' '+spec.unit+' · окно '+point.slot:'нет данных в этой точке'));
    el.className=id;el.id='value'+id;return el;
  }));
}
function heat(){
  const blocks=ids.map(id=>{
    const run=runs[id],block=make('article');block.append(make('h3','Заезд '+id));
    if(!run?.counts){block.append(make('p',run?'Недоступно: в экспорте нет адресов чтений. Нужен F0FC JSON пары VM.':'Файл не выбран.'));return block;}
    for(const k of ['control','trial']){
      const counts=run.counts[k],grid=make('div');grid.className='visits';grid.dataset.side=k;
      const max=Math.max(1,...counts);
      block.append(make('p',(k==='control'?'Контроль':'Опыт')+' · '+counts.reduce((a,b)=>a+b,0)+' окон с чтением'));
      for(let i=0;i<counts.length;i++){
        const cell=make('span',String(counts[i])), addr=(logger.F0FC.base+i).toString(16).toUpperCase();
        cell.title='CPU '+addr+' · '+counts[i]+' окон';cell.dataset.address=addr;
        if(counts[i])cell.style.background='rgba(26, 189, 170, '+(.25+.65*counts[i]/max)+')';
        grid.append(cell);
      }
      block.append(grid);
    }
    return block;
  });
  get('histograms').replaceChildren(...blocks);
}
for(const id of ids)get('file'+id).onchange=async e=>{
  const token=++selected[id], f=e.target.files[0],meta=get('meta'+id);
  stop();runs[id]=null;options();launchers();redraw();heat();meta.className='wrap';
  if(!f){meta.textContent='';return;}
  meta.textContent='Читаю '+f.name;
  try{
    if(f.size>logger.MAX_SIZE)throw Error('Файл слишком большой (макс. 8 МиБ)');
    const imported=logger.parse(await f.text());
    if(token!==selected[id])return;
    runs[id]=imported;meta.textContent=imported.schema+' · '+imported.source+' · run '+imported.run+' · '+imported.samples.length+' окон';
  }catch(err){if(token!==selected[id])return;meta.classList.add('error');meta.textContent=String(err.message??err);}
  options();launchers();redraw();heat();
};
cursor.oninput=()=>{stop();current=Math.min(duration,Number(cursor.value));render();};
channel.onchange=redraw;
play.onclick=()=>{
  if(animation!==null){stop();return;}
  if(current>=duration)current=0;epoch=performance.now()-current*1000;
  play.textContent='Пауза';
  const step=now=>{
    current=Math.min(duration,(now-epoch)/1000);render();
    if(current>=duration)stop();else animation=requestAnimationFrame(step);
  };
  animation=requestAnimationFrame(step);
};
redraw();heat();


