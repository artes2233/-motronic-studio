'use strict';
(() => {
  const $=id=>document.getElementById(id);
  const text=(id,x)=>{$(id).textContent=x;};
  const token=document.querySelector('meta[name="m405-local-token"]')?.content;
  const allowLocal=/^[A-Za-z0-9_-]{43}$/.test(token||'')&&/^http:\/\/127\.0\.0\.1:\d+$/.test(location.origin);
  const recipes=Object.freeze({
    F20A:Object.freeze({key:'F20A',name:'F20A',contract:F20ALessonContract,
      scope:'F20A / F22C [2,3] · один исходный байт частной VM: RAW 85 → 86 → 85. Вызов 33. Сценарий закреплён. Возврат байта не откатывает RAM или всю VM.',
      returned:'Возвращён исходный байт F22C. Это не откат состояния RAM или всей VM.',
      labels:{cell:'Чтения F22C',q8:'R48 Q8.8','4663':'4663 RAW','44cc':'C356: запись 44CC',
        fallback:'E0B6: чтение 44CC',r8c:'E0C1: запись R8C',markers:'Применение / возврат байта'}}),
    F8CA:Object.freeze({key:'F8CA',name:'F8C4 / F8CA',contract:F8CALessonContract,
      scope:'F8C4 / F8CA [0,0] · слот F994 · PC 935B / дескриптор 82CA · вызов 3 при C9=3. Временное представление ровно одного чтения RAW 37 → 38 → 37; ноль изменённых байтов ROM.',
      returned:'Снято частное представление F8CA: следующее чтение снова RAW 37, R54 Q8.8 = 9472. Цифровая история W4526 не откатывалась.',
      labels:{cell:'Чтения F8CA',q8:'R54 Q8.8',filter_input:'Вход W4526 RAW',filter_out:'Выход W4526 RAW',
              markers:'Установка / снятие представления'}})
  });
  const ask=(driver,part,data)=>fetch(driver.contract.ROOT+part,{method:'POST',mode:'same-origin',
    credentials:'omit',redirect:'error',cache:'no-store',
    headers:{'Content-Type':'application/json','X-Bench-Token':token},body:JSON.stringify(data)});
  async function json(driver,part,data){
    const r=await ask(driver,part,data), s=await r.text();
    if(s.length>512*1024)throw Error('Слишком большой ответ.');
    const x=M405.parse(s);
    if(!r.ok)throw Error(x.error||'Запрос отклонён.');
    return x;
  }
  function save(name,b,type){
    const a=document.createElement('a'), u=URL.createObjectURL(new Blob([b],{type}));
    a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);
  }

  let driver=recipes.F20A, mapContext=null, active=null, generation=0, pending=null, ownSwitch=false, coords=[[],[]];
  const PA=['lessonPointA','lessonPointB'],canvases=['lessonGraphA','lessonGraphB'];
  function qualified(recipe=driver){
    return allowLocal&&!!recipe&&ExperimentEvidence.bound(ExperimentEvidence.descriptor(recipe.key),mapContext);
  }
  const label=i=>i===0?'A · архивный контроль':'B · новый запуск';
  function idle(){
    if(!driver)return 'Опыт вне закреплённого списка. Запуск запрещён.';
    if(!allowLocal)return 'Запуск доступен только из существующего локального стенда.';
    return qualified()?'B25 и '+driver.name+' подтверждены. Доступен только закреплённый опыт.':
        'Выберите проверенный B25 и '+(driver.key==='F8CA'?'карту #99 F8C4':'F20A')+' в таблице.';
  }
  function release(known){
    if(allowLocal&&known?.ids)ask(known.driver,'release',known.ids).catch(()=>{});
  }
  function buttons(){
    $('lessonRun').hidden=!driver;
    $('lessonRun').disabled=!qualified()||!!pending;
    $('lessonRelease').hidden=!driver;
    $('lessonRelease').disabled=!active&&!pending;
    const on=!!active?.graph;
    $('lessonZip').disabled=!on;$('lessonReceipt').disabled=!on;$('lessonSeries').disabled=!on;
  }
  function clear(){
    $('lessonResult').hidden=true;
    for(const k of ['lessonIdentity','lessonDetails'])text(k,'');
    for(let i=0;i<2;i++){
      $(PA[i]).replaceChildren();$(PA[i]).disabled=true;
      const cv=$(canvases[i]);cv.getContext('2d')?.clearRect(0,0,cv.width,cv.height);
    }
    coords=[[],[]];buttons();
  }
  function invalidate(why){
    const former=active;
    generation++;active=null;clear();text('lessonStatus',why);
    if(former)release(former);
  }
  function renderRecipe(){
    const f=driver?.key==='F8CA';
    $('lessonArchiveCard').hidden=!f;$('lessonArchiveCard').open=!!f;
    text('lessonArchiveEvidence',f?ExperimentEvidence.show():'');
    text('lessonScope',driver?.scope||'Опыт вне закреплённого списка.');
    const select=$('lessonSeries');select.replaceChildren();
    if(driver){
      for(const key of [...driver.contract.SERIES,'markers']){
        const o=document.createElement('option');o.value=key;o.textContent=driver.labels[key];select.append(o);
      }
    }
    select.value='q8';buttons();
  }
  function points(g,l,series){return series==='markers'?g.lanes[l].markers:g.lanes[l].series[series];}
  function sourcePath(l,member){
    return l===0?member.replace(/^observed\//,'evidence/A/'):member;
  }
  function descriptions(a,l,p){
    const out=[sourcePath(l,p.source_member)+' : строка '+p.source_line+
     ' ('+(l===0?'архивный контроль, не новый B':'точка в ZIP текущего B')+')',
     'SHA-256 источника: '+p.source_sha256,JSON.stringify(p.native_row)];
    if(a.driver.key==='F20A'){
      if(p.partner_native_row)out.push('Соседний байт · строка '+p.partner_source_line+' · атомарность UNKNOWN',
        JSON.stringify(p.partner_native_row));
      else if(p.before_raw!==undefined)
        out.push('В частной VM: '+p.before_raw+' → '+p.after_raw+' · отличающихся байтов '+p.rom_delta_bytes);
    }else if(p.before_raw!==undefined){
      out.push('Частное представление: '+p.before_raw+' → '+p.after_raw+' · ROM VM не менялся.');
    }
    // F8CA protocol optionally supplies independently bound byte witnesses to
    // accompany a reconstructed word. Do not call this atomic or a 32-bit store.
    if(a.driver.key==='F8CA'&&Array.isArray(p.native_byte_sources)){
      for(const q of p.native_byte_sources)out.push(sourcePath(l,q.source_member)+' : '+q.source_line,JSON.stringify(q.native_row));
    }
    return out;
  }
  function selectPoint(l,i){
    const a=active,g=a?.graph,series=$('lessonSeries').value;
    if(!g||![...a.driver.contract.SERIES,'markers'].includes(series)||!Number.isSafeInteger(i)||i<0)return;
    const p=points(g,l,series)[i];if(!p)return;
    $(PA[l]).value=String(i);$(PA[1-l]).value='';
    text('lessonDetails',[label(l)+' · '+g.lanes[l].lane_id,
      'Такт '+p.cycle+' MODEL_CYCLES · PC '+p.pc+' · RAW '+p.raw+' · '+p.role,
      ...descriptions(a,l,p)].join('\n'));
  }
  function paint(){
    const a=active,g=a?.graph,series=$('lessonSeries').value;
    text('lessonDetails','');
    if(!g||![...a.driver.contract.SERIES,'markers'].includes(series))return;
    for(let i=0;i<2;i++){
      const ps=points(g,i,series), select=$(PA[i]), cv=$(canvases[i]), ctx=cv.getContext('2d');
      select.replaceChildren();
      const blank=document.createElement('option');blank.value='';blank.textContent=ps.length?'Выберите исходную точку '+(i?'B':'A'):'Нет точек в этой полосе';
      select.append(blank);select.value='';select.disabled=!ps.length;
      for(let k=0;k<ps.length;k++){
        const p=ps[k],opt=document.createElement('option');opt.value=String(k);
        opt.textContent=p.cycle+' · PC '+p.pc+' · RAW '+p.raw+' · '+p.role;select.append(opt);
      }
      coords[i]=[];
      if(!ctx)continue;
      ctx.clearRect(0,0,cv.width,cv.height);ctx.font='13px sans-serif';ctx.fillStyle='#173949';
      if(!ps.length){ctx.fillText('Нет событий в этой полосе.',16,26);continue;}
      const x0=Math.min(...ps.map(p=>p.cycle)),x1=Math.max(...ps.map(p=>p.cycle));
      const lo=Math.min(...ps.map(p=>p.raw)),hi=Math.max(...ps.map(p=>p.raw));
      const left=94,right=cv.width-76,top=24,bottom=cv.height-30;
      ctx.strokeStyle='#a7bbc6';ctx.beginPath();ctx.moveTo(left,top);ctx.lineTo(left,bottom);ctx.lineTo(right,bottom);ctx.stroke();
      ctx.fillText('RAW '+hi,12,top+2);if(hi!==lo)ctx.fillText('RAW '+lo,12,bottom);
      ctx.fillText(String(x0),left,bottom+18);if(x1!==x0)ctx.fillText(String(x1),right-55,bottom+18);
      ps.forEach((p,k)=>{
        const x=x1===x0?(left+right)/2:left+(right-left)*(p.cycle-x0)/(x1-x0);
        const y=hi===lo?(top+bottom)/2:bottom-(bottom-top)*(p.raw-lo)/(hi-lo);
        ctx.beginPath();ctx.fillStyle=i===0?'#425d76':'#9a4813';ctx.arc(x,y,5,0,Math.PI*2);ctx.fill();
        coords[i].push({x,y,k});
      });
    }
  }
  $('lessonSeries').onchange=paint;
  for(let i=0;i<2;i++){
    $(PA[i]).onchange=()=>{const v=$(PA[i]).value;if(/^\d+$/.test(v))selectPoint(i,Number(v));};
    $(canvases[i]).onclick=e=>{
      if(!coords[i].length)return;
      const cv=$(canvases[i]),r=cv.getBoundingClientRect();if(!(r.width>0&&r.height>0))return;
      const x=(e.clientX-r.left)*cv.width/r.width,y=(e.clientY-r.top)*cv.height/r.height;
      const n=coords[i].map(p=>({...p,d:(x-p.x)**2+(y-p.y)**2})).sort((a,b)=>a.d-b.d)[0];
      if(n.d<=144)selectPoint(i,n.k);
    };
  }
  async function run(){
    const d=driver;
    if(!qualified(d)||pending)return;
    invalidate('Проверяю закреплённый опыт '+d.name+' и запускаю автономную VM…');
    const ticket={driver:d,epoch:generation};pending=ticket;buttons();
    const live=()=>ticket.epoch===generation&&driver===d;
    let hinted=null;
    try{
      const random=crypto.getRandomValues(new Uint8Array(16)),api=d.contract;
      const nonce=Array.from(random,x=>x.toString(16).padStart(2,'0')).join('');
      const req=api.request(nonce);
      ownSwitch=true;
      try{
        window.dispatchEvent(new Event('m405-lesson-starting'));
        globalThis.MotronicNativeFresh.begin();
        text('nativeStatus','Результат опыта '+d.name+' показывается отдельно ниже, не в ADC03.');
      }finally{ownSwitch=false;}
      const rsp=await json(d,'run',req);
      if(api.receiptShape(rsp,nonce))hinted={driver:d,ids:api.id(rsp)};
      if(!live()){release(hinted);return;}
      const accepted=await api.acceptReceipt(rsp,req,M405.sha,M405.parse);
      const result={...accepted,driver:d,graph:null};
      if(!live()){release(result);return;}
      active=result;
      const gp=await json(d,'graph',result.ids);
      if(!live()||active!==result)return;
      const graph=await api.acceptGraph(gp,result,M405.sha,M405.parse);
      if(!live()||active!==result)return;
      result.graph=graph;
      $('lessonResult').hidden=false;$('lessonArchiveCard').open=false;$('lessonSeries').value='q8';
      const m=result.manifest,t=m.terminal;
      const line=d.key==='F20A'
        ? t.input_events+' одинаковых входов · '+t.observer_events+' новых наблюдений B · '+t.trace_rows+' снимков'
        : 'Фиксированный вход M8, один вызов под представлением, RAW и модельные такты.';
      text('lessonIdentity',['Новый B: '+result.ids.run_id,'Архивный A: '+graph.lanes[0].lane_id,line,d.returned].join('\n'));
      text('lessonStatus','Фиксированный опыт завершён. Выберите RAW ряд и точку A или B.');
      paint();buttons();
    }catch(e){
      if(live()){
        if(!active)release(hinted);
        invalidate('Урок не подтверждён: '+e.message);
      }else if(hinted&&!active)release(hinted);
    }finally{
      if(pending===ticket)pending=null;
      buttons();
    }
  }
  $('lessonExperiment').value='F20A';
  $('lessonExperiment').onchange=()=>{
    const x=$('lessonExperiment').value;
    const nxt=Object.hasOwn(recipes,x)?recipes[x]:null;
    if(nxt===driver)return;
    driver=nxt;invalidate(idle());renderRecipe();
  };
  $('lessonRun').onclick=run;
  $('lessonRelease').onclick=()=>invalidate(pending?'Результат снят; ожидающий ответ будет отброшен.':idle());
  $('lessonZip').onclick=async()=>{
    const a=active;if(!a?.graph)return;
    try{
      const r=await ask(a.driver,'export',a.ids);if(!r.ok)throw Error('Сеанс экспорта снят.');
      const b=new Uint8Array(await r.arrayBuffer());
      if(b.byteLength>8*1024*1024||await M405.sha(b)!==a.receipt.export_sha256)throw Error('SHA ZIP не совпадает.');
      if(a===active)save('motronic-'+a.ids.run_id+'.zip',b,'application/zip');
    }catch(e){if(a===active)text('lessonStatus','Экспорт отклонён: '+e.message);}
  };
  $('lessonReceipt').onclick=()=>{
    const a=active;
    if(a?.graph)save('launcher-receipt-'+a.ids.run_id+'.json',JSON.stringify(a.receipt,null,2)+'\n','application/json');
  };
  document.addEventListener('m405-semantic-map',e=>{
    mapContext=e.detail;
    if(!ownSwitch&&(active||pending))invalidate('Контекст карты изменён. Результат опыта снят.');
    if(!active&&!pending)text('lessonStatus',idle());
    buttons();
  });
  for(const [e,why] of [['m405-archive-selected','Открывается архив. Активный опыт снят.'],
                        ['m405-stock-starting','Начат штатный прогон. Активный опыт снят.']])
    window.addEventListener(e,()=>{
      mapContext=null;if(active||pending)invalidate(why);else buttons();
    });
  $('lessonPanel').hidden=false;renderRecipe();text('lessonStatus',idle());clear();
})();
