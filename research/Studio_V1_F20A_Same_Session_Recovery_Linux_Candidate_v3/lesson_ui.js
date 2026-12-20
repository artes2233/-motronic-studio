'use strict';
(() => {
  const $=id=>document.getElementById(id);
  const text=(id,x)=>{$(id).textContent=x;};
  const api=F20ALessonContract;
  const token=document.querySelector('meta[name="m405-local-token"]')?.content;
  if(!/^[A-Za-z0-9_-]{43}$/.test(token||'')||!/^http:\/\/127\.0\.0\.1:\d+$/.test(location.origin))return;

  const ask=(part,data)=>fetch(api.ROOT+part,{method:'POST',mode:'same-origin',credentials:'omit',
    redirect:'error',cache:'no-store',headers:{'Content-Type':'application/json','X-Bench-Token':token},
    body:JSON.stringify(data)});
  async function json(part,data){
    const r=await ask(part,data), s=await r.text();
    if(s.length>256*1024)throw Error('Слишком большой ответ.');
    const x=M405.parse(s);
    if(!r.ok)throw Error(x.error||'Запрос отклонён.');
    return x;
  }
  function save(name,b,type){
    const a=document.createElement('a'), u=URL.createObjectURL(new Blob([b],{type}));
    a.href=u; a.download=name; a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);
  }

  let eligibility=false, active=null, generation=0, pending=false, ownSwitch=false, coords=[[],[]];
  const suffix=['A','B'];
  const PA=['lessonPointA','lessonPointB'];
  const canvases=['lessonGraphA','lessonGraphB'];
  const qualified=sel=>!!sel&&sel.rom_sha256===M405.ROM&&sel.mask_sha256===M405.MASK&&
    sel.map_id===M405.ROM+':33'&&sel.header_cpu==='F20A'&&sel.body_cpu==='F21B'&&sel.slot_cpu==='F910';
  function release(ids){if(ids)ask('release',ids).catch(()=>{});}
  function buttons(){
    $('lessonRun').disabled=!eligibility||pending;
    $('lessonRelease').disabled=!active&&!pending;
    const on=!!active?.graph;
    $('lessonZip').disabled=!on; $('lessonReceipt').disabled=!on; $('lessonSeries').disabled=!on;
  }
  function clear(){
    $('lessonResult').hidden=true;
    for(const name of ['lessonIdentity','lessonDetails'])text(name,'');
    for(let i=0;i<2;i++){
      $(PA[i]).replaceChildren();$(PA[i]).disabled=true;
      const cv=$(canvases[i]);cv.getContext('2d')?.clearRect(0,0,cv.width,cv.height);
    }
    coords=[[],[]];buttons();
  }
  function invalidate(why){
    const former=active;
    generation++;active=null;clear();text('lessonStatus',why);
    if(former)release(former.ids);
  }
  function points(g,l,series){return series==='markers'?g.lanes[l].markers:g.lanes[l].series[series];}
  function labels(l){return l===0?'A · архивный контроль':'B · новый запуск';}

  function selectPoint(l,i){
    const a=active, g=a?.graph, series=$('lessonSeries').value;
    if(!g||!Number.isSafeInteger(i)||i<0)return;
    const chosen=points(g,l,series)[i];
    if(!chosen)return;
    const lane=g.lanes[l], side=l===0?'архивный контроль, не ZIP нового B':'файл в ZIP текущего B';
    const selected=$(PA[l]);
    selected.value=String(i);
    $(PA[1-l]).value='';
    const member=l===0?chosen.source_member.replace(/^observed\//,'evidence/A/'):chosen.source_member;
    const extra=chosen.partner_native_row?[
      'Соседний байт · строка '+chosen.partner_source_line+' · аппаратная атомарность UNKNOWN',
      JSON.stringify(chosen.partner_native_row)
    ]:chosen.before_raw!==undefined?[
      'В частной VM: '+chosen.before_raw+' → '+chosen.after_raw+' · отличающихся байтов '+chosen.rom_delta_bytes
    ]:[];
    text('lessonDetails',[
      labels(l)+' · '+lane.lane_id,
      'Такт '+chosen.cycle+' MODEL_CYCLES · PC '+chosen.pc+' · RAW '+chosen.raw+' · '+chosen.role,
      member+' : строка '+chosen.source_line+' ('+side+')',
      'SHA-256 источника: '+chosen.source_sha256,
      JSON.stringify(chosen.native_row),...extra
    ].join('\n'));
  }

  function paint(){
    const g=active?.graph, series=$('lessonSeries').value;
    text('lessonDetails','');
    if(!g||![...api.SERIES,'markers'].includes(series))return;
    for(let i=0;i<2;i++){
      const ps=points(g,i,series), select=$(PA[i]), cv=$(canvases[i]), ctx=cv.getContext('2d');
      select.replaceChildren();
      const blank=document.createElement('option');
      blank.value='';blank.textContent=ps.length?'Выберите исходную точку '+suffix[i]:'Нет точек в этой полосе';
      select.append(blank);select.value='';select.disabled=!ps.length;
      for(let k=0;k<ps.length;k++){
        const p=ps[k], option=document.createElement('option');
        option.value=String(k);option.textContent=p.cycle+' · PC '+p.pc+' · RAW '+p.raw+' · '+p.role;
        select.append(option);
      }
      coords[i]=[];
      if(!ctx)continue;
      ctx.clearRect(0,0,cv.width,cv.height);
      ctx.font='13px sans-serif';ctx.fillStyle='#173949';
      if(!ps.length){ctx.fillText('Нет событий в этой полосе.',16,26);continue;}
      const x0=Math.min(...ps.map(p=>p.cycle)), x1=Math.max(...ps.map(p=>p.cycle));
      const lo=Math.min(...ps.map(p=>p.raw)), hi=Math.max(...ps.map(p=>p.raw));
      const left=94, right=cv.width-76, top=24, bottom=cv.height-30;
      ctx.strokeStyle='#a7bbc6';ctx.beginPath();ctx.moveTo(left,top);ctx.lineTo(left,bottom);ctx.lineTo(right,bottom);ctx.stroke();
      ctx.fillText('RAW '+hi,12,top+2);
      if(hi!==lo)ctx.fillText('RAW '+lo,12,bottom);
      ctx.fillText(String(x0),left,bottom+18);
      if(x1!==x0)ctx.fillText(String(x1),right-55,bottom+18);
      ps.forEach((p,k)=>{
        const x=x1===x0?(left+right)/2:left+(right-left)*(p.cycle-x0)/(x1-x0);
        const y=hi===lo?(top+bottom)/2:bottom-(bottom-top)*(p.raw-lo)/(hi-lo);
        ctx.beginPath();ctx.fillStyle=i===0?'#425d76':'#9a4813';ctx.arc(x,y,5,0,Math.PI*2);ctx.fill();
        coords[i].push({x,y,k});
      });
    }
  }
  $('lessonSeries').onchange=paint;
  for(let l=0;l<2;l++){
    $(PA[l]).onchange=()=>{const v=$(PA[l]).value;if(/^\d+$/.test(v))selectPoint(l,Number(v));};
    $(canvases[l]).onclick=event=>{
      if(!coords[l].length)return;
      const cv=$(canvases[l]), r=cv.getBoundingClientRect();
      if(!(r.width>0&&r.height>0))return;
      const x=(event.clientX-r.left)*cv.width/r.width, y=(event.clientY-r.top)*cv.height/r.height;
      const closest=coords[l].map(p=>({...p,d:(p.x-x)**2+(p.y-y)**2})).sort((a,b)=>a.d-b.d)[0];
      if(closest.d<=144)selectPoint(l,closest.k);
    };
  }

  async function run(){
    if(!eligibility||pending)return;
    invalidate('Проверяю фиксированный B25 урок и запускаю автономную VM…');
    const mine=generation;
    pending=true;eligibility=false;buttons();
    let hinted=null;
    try {
      const random=crypto.getRandomValues(new Uint8Array(16));
      const nonce=Array.from(random,x=>x.toString(16).padStart(2,'0')).join('');
      const body=api.request(nonce);
      ownSwitch=true;
      try {
        window.dispatchEvent(new Event('m405-lesson-starting'));
        globalThis.MotronicNativeFresh.begin();
        text('nativeStatus','Результат урока F20A показывается отдельно ниже, не в ADC03.');
      } finally {ownSwitch=false;}
      const answer=await json('run',body);
      if(api.receiptShape(answer,nonce))hinted=api.id(answer);
      if(mine!==generation){release(hinted);return;}
      const receipt=await api.acceptReceipt(answer,body,M405.sha,M405.parse);
      if(mine!==generation){release(receipt.ids);return;}
      active=receipt;
      const graphResponse=await json('graph',receipt.ids);
      if(active!==receipt||mine!==generation)return;
      const graph=await api.acceptGraph(graphResponse,receipt,M405.sha,M405.parse);
      if(active!==receipt||mine!==generation)return;
      receipt.graph=graph;
      const t=receipt.manifest.terminal;
      $('lessonResult').hidden=false;$('lessonSeries').value='q8';
      text('lessonIdentity',[
        'Новый B: '+receipt.ids.run_id,'Архивный A: '+graph.lanes[0].lane_id,
        t.input_events+' одинаковых входов · '+t.observer_events+' новых наблюдений B · '+t.trace_rows+' снимков',
        'Возвращён исходный байт F22C. Это не откат состояния RAM или всей VM.',
      ].join('\n'));
      text('lessonStatus','Фиксированный опыт завершён. Выберите RAW ряд и точку A или B.');
      paint();buttons();
    } catch(e) {
      if(mine===generation){
        if(!active)release(hinted);
        invalidate('Урок не подтверждён: '+e.message);
      } else if(hinted&&!active)release(hinted);
    } finally {pending=false;buttons();}
  }
  $('lessonRun').onclick=run;
  $('lessonRelease').onclick=()=>invalidate(pending
    ?'Результат снят. Если VM ещё выполняется, её ответ будет отброшен.'
    :'Результат урока снят. Открыть архив или начать штатный прогон можно выше.');
  $('lessonZip').onclick=async()=>{
    const a=active;
    if(!a?.graph)return;
    try{
      const r=await ask('export',a.ids);
      if(!r.ok)throw Error('Сеанс экспорта снят.');
      const b=new Uint8Array(await r.arrayBuffer());
      if(b.byteLength>8*1024*1024||await M405.sha(b)!==a.receipt.export_sha256)throw Error('SHA ZIP не совпадает.');
      if(a===active)save('motronic-'+a.ids.run_id+'.zip',b,'application/zip');
    }catch(e){if(a===active)text('lessonStatus','Экспорт отклонён: '+e.message);}
  };
  $('lessonReceipt').onclick=()=>{
    const a=active;
    if(a?.graph)save('launcher-receipt-'+a.ids.run_id+'.json',JSON.stringify(a.receipt,null,2)+'\n','application/json');
  };
  document.addEventListener('m405-semantic-map',event=>{
    eligibility=qualified(event.detail);
    if(!ownSwitch&&(active||pending))invalidate('Контекст карты изменён. Результат урока снят.');
    if(!pending&&!active&&eligibility)text('lessonStatus','B25 и F20A подтверждены. Доступен только закреплённый опыт.');
    buttons();
  });
  for(const [event,why] of [
    ['m405-archive-selected','Открывается архив. Активный урок снят.'],
    ['m405-stock-starting','Начат штатный виртуальный прогон. Активный урок снят.']
  ])window.addEventListener(event,()=>{
    eligibility=false;if(active||pending)invalidate(why);else buttons();
  });
  $('lessonPanel').hidden=false;
  clear();
})();
