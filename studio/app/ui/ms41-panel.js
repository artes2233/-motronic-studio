'use strict';
(()=>{
  const by=id=>document.getElementById(id);
  const M=window.MS41Telemetry;
  const dlg=by('ms41Box'), open=by('ms41Open'), choice=by('ms41Profile'), file=by('ms41File');
  if(!M||!dlg||!open||!choice||!file)return;
  const status=by('ms41Status'), table=by('ms41Rows'), plot=by('ms41Plot'), channel=by('ms41Channel');
  const fmt=(x,d=2)=>typeof x==='number'?x.toFixed(d):'—';
  const cell=(tag,txt)=>{const t=document.createElement(tag);t.textContent=txt;return t};
  let report=null, ticket=0;
  function clear(message){report=null;table.replaceChildren();channel.replaceChildren();plot.replaceChildren();status.textContent=message;}
  function show(session,name){
    report=session;const r=session.summary();
    status.textContent='Архив (OFFLINE_CSV), профиль выбран вручную: '+r.profile+' · '+name+' · '+r.count+' кадров · '+fmt(r.duration_s,2)+' с · '+fmt(r.average_hz)+' Гц (средняя), '+fmt(r.median_hz)+' Гц (медиана), макс. пауза '+fmt(r.max_gap_s)+' с. Подключение к ЭБУ: НЕТ.';
    const tr=document.createElement('tr');for(const h of ['Канал','Ед.','Есть','Последнее','Мин.','Среднее','Макс.'])tr.append(cell('th',h));table.replaceChildren(tr);
    for(const c of M.CHANNELS){const x=r.stats[c.key], row=document.createElement('tr');
      for(const t of [c.label,c.unit,x.count+'/'+r.count,fmt(x.last),fmt(x.min),fmt(x.mean),fmt(x.max)])row.append(cell('td',t));
      table.append(row);
      if(x.count){const op=cell('option',c.label+' ('+c.unit+')');op.value=c.key;channel.append(op)}
    }
    draw();
  }
  function draw(){
    plot.replaceChildren();if(!report||!channel.value)return;
    const r=report.summary(), c=channel.value, info=r.stats[c], rows=report.rows;
    if(!info?.count)return;
    const ns='http://www.w3.org/2000/svg', add=(tag,attrs,txt)=>{const el=document.createElementNS(ns,tag);Object.entries(attrs).forEach(([k,v])=>el.setAttribute(k,String(v)));if(txt!==undefined)el.textContent=txt;plot.append(el);return el};
    const t0=rows[0].time_s, span=r.duration_s||1, low=info.min, range=info.max-low||1;
    const X=t=>62+580*(t-t0)/span, Y=v=>134-108*(v-low)/range;
    add('line',{x1:62,y1:134,x2:642,y2:134,stroke:'currentColor',opacity:.5});
    add('line',{x1:62,y1:20,x2:62,y2:134,stroke:'currentColor',opacity:.5});
    add('text',{x:5,y:23,fill:'currentColor','font-size':12},fmt(info.max));
    add('text',{x:5,y:132,fill:'currentColor','font-size':12},fmt(info.min));
    add('text',{x:62,y:156,fill:'currentColor','font-size':12},'0 с');
    add('text',{x:642,y:156,fill:'currentColor','font-size':12,'text-anchor':'end'},fmt(span)+' с');
    // Draw points only, not an interpolated line: absent channels or irregular
    // sample gaps must not suggest valid measurements between samples.
    // Min/max bins are retained for large files; source statistics stay exact.
    const bins=new Map();
    for(const row of rows){const v=row.values[c];if(v===null)continue;const bx=Math.round(X(row.time_s)), b=bins.get(bx);
      if(b){b[0]=Math.min(b[0],v);b[1]=Math.max(b[1],v)}else bins.set(bx,[v,v]);
    }
    for(const [x,[lo,hi]] of bins){
      add('line',{x1:x,y1:Y(lo),x2:x,y2:Y(hi)-.5,stroke:'#53bde7','stroke-width':2});
    }
  }
  open.onclick=()=>{dlg.showModal()};
  by('ms41Close').onclick=()=>dlg.close();
  by('ms41Clear').onclick=()=>{ticket++;file.value='';clear('Нет данных. ЭБУ не подключён.')};
  choice.onchange=by('ms41Clear').onclick;
  channel.onchange=draw;
  file.onchange=async()=>{
    const current=++ticket, f=file.files?.[0], which=choice.value; file.value='';
    if(!f){clear('Нет данных. ЭБУ не подключён.');return}
    clear('Чтение архива; ЭБУ не подключён.');
    try {
      if(f.size>10*1024*1024)throw Error('CSV слишком большой (10 МБ).');
      const data=await f.text();if(current!==ticket||which!==choice.value)return;
      show(M.importCsv(data,{profile:which,sessionId:'import-'+current,providerId:f.name}),f.name);
    } catch(e){if(current===ticket)clear('Ошибка: '+e.message+' ЭБУ не подключён.')}
  };
})();
