(function () {
  "use strict";
  const Parser=globalThis.MotronicLiveR3Parser;
  const $=id=>document.getElementById(id);
  const live=$("ms-live-section"), arch=$("ms-live-archive-section"), archiveButton=$("ms-live-mode-archive"),
    liveButton=$("ms-live-mode-current"), picker=$("ms-live-pick"), detach=$("ms-live-detach"), save=$("ms-live-export"),
    drop=$("ms-live-drop"), status=$("ms-live-status"), info=$("ms-live-info");
  if(!Parser||!live||!arch) return;
  const spec=[
    {key:"rpm",job:Parser.ORDER[0],title:"об/мин по PRG",unit:"об/мин",yMax:7200,color:"#235fb4"},
    {key:"lambda",job:Parser.ORDER[7],title:"В по PRG",unit:"В",yMax:1.28,color:"#037249"}
  ];
  const intervalMs=180,startLimitMs=90000,staleMs=8000;
  let active=null,clock=null,selectionVersion=0,reference=null;
  const pinA=$("ms-live-ab-pin-a"), clearA=$("ms-live-ab-clear"), abChannel=$("ms-live-ab-channel"), idleDock=$("ms-dock-idle");
  const now=()=>performance.now();
  function setup(tag,state,detail=""){
    live.dataset.state=tag;status.textContent=state;info.textContent=detail;
    const footer=$("ms-desktop-live-state");
    if(footer)footer.textContent=live.hidden?"Логгер: архивы":("R3: "+state+(active?.stream.start?" · "+active.stream.start.run_id:""));
  }
  function svg(parent,tag,attrs,text){
    const el=document.createElementNS("http://www.w3.org/2000/svg",tag);
    for(const k of Object.keys(attrs))el.setAttribute(k,String(attrs[k]));
    if(text!==undefined)el.textContent=text;
    parent.appendChild(el);
  }
  function overlay(r,tag){
    const plot=$("ms-live-ab-chart"), label=$("ms-live-ab-info");
    plot.replaceChildren();
    const locked=tag==="CLOSED"&&r&&r.validCsv!==null;
    pinA.disabled=!locked;
    clearA.disabled=!reference;
    const v=spec.find(q=>q.key===abChannel.value)||spec[0];
    const a=reference?.run_id||null;
    const b=(tag==="RUNNING"||tag==="CLOSED")&&r?.stream.start?.run_id!==a?r?.stream.start?.run_id:null;
    plot.dataset.a=a||"";plot.dataset.b=b||"";
    if(!a){label.textContent="После штатного закрытия закрепи сеанс A. Затем подключи другой файл как B.";return;}
    label.textContent="A "+a+" · "+(b?"B "+b:"ожидаю отдельный сеанс B")+" · "+v.title;
    const plotSeries=(rows,color,dash,label)=>{
      const p=rows.filter(q=>q.job===v.job);
      const t=q=>[48+((q.response_tick-Parser.T0)/(Parser.COUNT*Parser.STEP))*694,
        83-Math.max(0,Math.min(1,Number(q.diagnostic_display)/v.yMax))*67];
      if(!p.length)return;
      svg(plot,"polyline",{points:p.map(q=>t(q).map(x=>x.toFixed(2)).join(",")).join(" "),fill:"none",stroke:color,
        "stroke-width":2.8,"stroke-dasharray":dash,"data-ab-series":label});
    };
    for(const f of [0,.5,1]){
      const x=48+694*f;svg(plot,"line",{x1:x,x2:x,y1:11,y2:88,stroke:"#dbe2ec"});
      svg(plot,"text",{x,y:106,"text-anchor":"middle",fill:"#506780","font-size":14},
          String(Math.round((Parser.COUNT*Parser.STEP*f)/1000000))+"M");
    }
    plotSeries(reference.points,"#b26805","5 4","A");
    if(b)plotSeries(r.stream.points,v.color,"none","B");
  }
  function graph(r,tag){
    const all=r?r.stream.points:[];
    const historical=tag==="UNKNOWN"||tag==="STALE"||tag==="WAITING_GROWTH"||tag==="VERIFYING";
    for(const c of spec) {
      const plot=$("ms-live-"+c.key+"-svg"), current=$("ms-live-"+c.key+"-current");
      const xs=all.filter(p=>p.job===c.job);
      plot.replaceChildren();
      const left=58,right=741,top=14,bottom=112,tLo=Parser.T0,tHi=Parser.T0+Parser.COUNT*Parser.STEP;
      const px=p=>left+((p.response_tick-tLo)/(tHi-tLo))*(right-left);
      const py=p=>bottom-Math.max(0,Math.min(1,Number(p.diagnostic_display)/c.yMax))*(bottom-top);
      for(const f of [0,.5,1]){
        const y=bottom-(bottom-top)*f;
        svg(plot,"line",{x1:left,y1:y,x2:right,y2:y,stroke:"#dbe2ec"});
        svg(plot,"text",{x:left-7,y:y+4,fill:"#546780","text-anchor":"end","font-size":16},String(c.yMax*f));
      }
      for(const f of [0,.5,1]){
        const x=left+(right-left)*f;
        svg(plot,"line",{x1:x,y1:top,x2:x,y2:bottom,stroke:"#dbe2ec"});
        svg(plot,"text",{x:x,y:bottom+19,fill:"#546780","text-anchor":"middle","font-size":16},String(Math.round((tLo+(tHi-tLo)*f)/1000000))+"M");
      }
      if(xs.length){
        const tint=historical?"#7b8897":c.color;
        svg(plot,"polyline",{points:xs.map(p=>px(p).toFixed(3)+","+py(p).toFixed(3)).join(" "),fill:"none",stroke:tint,
          "stroke-width":3,"stroke-linejoin":"round","stroke-dasharray":historical?"5 3":"none","data-role":"history"});
        for(const p of xs){
          svg(plot,"circle",{cx:px(p),cy:py(p),r:2.6,fill:tint,"data-role":"sample","data-tick":p.response_tick});
        }
        const currentIsValid=tag==="RUNNING"||tag==="CLOSED";
        const p=xs[xs.length-1];
        if(currentIsValid)
          svg(plot,"circle",{cx:px(p),cy:py(p),r:5.5,fill:tint,"data-role":tag==="CLOSED"?"final":"current","data-tick":p.response_tick});
        current.textContent=currentIsValid?p.diagnostic_display+" "+c.title+" · RAW "+p.raw:"—";
      }else current.textContent="—";
      plot.dataset.points=String(xs.length);
      plot.dataset.run=r&&r.stream.start?r.stream.start.run_id:"";
    }
    overlay(r,tag);
  }
  function facts(r,suffix=""){
    let s=r.stream, p=s.points.at(-1);
    return (s.start?"run_id "+s.start.run_id+" · ":"")+"Принято "+s.points.length+"/120 · "+r.handle.name+(p?" · такт "+p.response_tick:"")+
      (suffix?" · "+suffix:"");
  }
  function paint(r){
    if(r!==active)return;
    if(r.fatal){
      setup("UNKNOWN","Не подтверждено · UNKNOWN",facts(r,r.fatal)+" · старые точки только история");
      graph(r,"UNKNOWN");save.disabled=true;return;
    }
    const a=r.stream;
    if(a.end?.event==="UNKNOWN"){
      setup("UNKNOWN","Не подтверждено · UNKNOWN",facts(r,a.end.reason)+" · старые точки только история, CSV не выдаётся");
      graph(r,"UNKNOWN");save.disabled=true;return;
    }
    if(a.end?.event==="CLOSED"){
      if(r.validCsv!==null){
        setup("CLOSED","Виртуальный сеанс штатно закрыт",facts(r,"CLOSED на "+a.end.native_close_tick+" · показаны итоговые значения"));
        graph(r,"CLOSED");save.disabled=false;
      } else {
        setup("VERIFYING","Сверяю контрольную сумму CSV",facts(r,"CLOSED получен, CSV ещё не выдан"));
        graph(r,"VERIFYING");save.disabled=true;
      }
      return;
    }
    if(r.readProblem){
      setup("STALE","Нет свежего чтения файла",facts(r,"текущее значение снято"));graph(r,"STALE");return;
    }
    if(a.points.length&&r.sawNewPoint){
      const age=now()-r.lastNewPoint;
      const isOld=age>staleMs;
      setup(isOld?"STALE":"RUNNING",isOld?"Давно нет новых кадров":"Виртуальный сеанс идёт",
        facts(r,isOld?"не показываю старое как текущее":"полные ответы получены до CLOSED"));
      graph(r,isOld?"STALE":"RUNNING");
    }else if(a.start||a.points.length){
      setup("WAITING_GROWTH",a.points.length?"Ожидаю новые строки в выбранном файле":"Модель запускается · ожидание полного ответа",
        facts(r,"архивные точки не помечаются как текущие"));graph(r,"WAITING_GROWTH");
    }else{
      setup("WAITING","Файл подключён · ожидаю STARTING",facts(r));graph(r,"WAITING");
    }
  }
  function failure(r,reason){
    if(r!==active)return;
    r.validCsv=null;r.fatal=reason;paint(r);
  }
  async function verifyClose(r){
    if(r.closedCheck||r!==active||r.fatal)return;
    r.closedCheck=true;
    try{
      if(!globalThis.crypto?.subtle)throw new Error("SHA256 недоступен");
      const csv=r.stream.csv();
      const actual=Array.from(new Uint8Array(await globalThis.crypto.subtle.digest("SHA-256",new TextEncoder().encode(csv))),
        x=>x.toString(16).padStart(2,"0")).join("");
      if(r!==active||r.fatal)return;
      if(actual!==r.stream.end.csv_sha256)throw new Error("Контрольная сумма CSV не совпала");
      r.validCsv=csv;paint(r);
    }catch(e){failure(r,"CSV не подтверждён ("+e.message+").");}
  }
  async function poll(r){
    if(r!==active||r.pending||r.fatal)return;
    r.pending=true;
    try{
      let file,text;
      try{file=await r.handle.getFile();if(file.size<=Parser.MAX_BYTES)text=await file.text();}
      catch(_){
        if(r!==active)return;
        if(!r.stream.end&&now()-r.lastRead>1400)r.readProblem=true;
        if(!r.stream.end&&now()-r.lastRead>startLimitMs)failure(r,"Потеря доступа к локальному потоку.");
        else paint(r);
        return;
      }
      if(r!==active)return;
      if(file.size>Parser.MAX_BYTES)throw new Error("Файл больше допустимого размера.");
      r.readProblem=false;r.lastRead=now();
      const n=r.stream.read(text);
      if(!r.firstRead&&n){r.sawNewPoint=true;r.lastNewPoint=now();}
      r.firstRead=false;
      if(!r.stream.end&&!r.stream.points.length&&now()-r.attachedAt>startLimitMs)
        failure(r,"За 90 секунд не получено подтверждённых ответов.");
      else{
        paint(r);
        if(r.stream.end?.event==="CLOSED")void verifyClose(r);
      }
    }catch(e){
      failure(r,"Поток повреждён, заменён или не соответствует профилю R3 ("+e.message+").");
    }finally{r.pending=false;}
  }
  function unlink(){
    active=null;selectionVersion++;
    if(clock!==null){clearInterval(clock);clock=null;}
    detach.disabled=true;save.disabled=true;
    setup("DISCONNECTED","Файл не выбран.");graph(null,"DISCONNECTED");
  }
  async function choose(promise){
    const ver=++selectionVersion;
    let h;
    try{h=await promise;}
    catch(e){if(ver===selectionVersion&&e?.name!=="AbortError"){
      unlink();setup("UNAVAILABLE","Не удалось открыть локальный файл","Используй Chrome или Edge с доступом к локальному файлу. Архивы доступны отдельно.");
    }return;}
    if(ver!==selectionVersion)return;
    if(!h||h.kind!=="file"||typeof h.getFile!=="function"||!/\.(?:jsonl|ndjson)$/i.test(h.name)){
      unlink();setup("UNAVAILABLE","Нужен доступ к растущему файлу events.jsonl",
      "Выбери файл через кнопку Chrome/Edge или перетащи его из проводника.");return;
    }
    unlink();
    const a=now();
    const r={handle:h,stream:new Parser.Stream(),attachedAt:a,lastRead:a,lastNewPoint:a,
      firstRead:true,pending:false,sawNewPoint:false,readProblem:false,closedCheck:false,validCsv:null,fatal:null};
    active=r;detach.disabled=false;paint(r);clock=setInterval(()=>void poll(r),intervalMs);void poll(r);
  }
  function mode(on){
    live.hidden=!on;arch.hidden=on;if(idleDock)idleDock.hidden=on;
    liveButton.setAttribute("aria-pressed",String(on));archiveButton.setAttribute("aria-pressed",String(!on));
    if(!on)unlink();
  }
  picker.addEventListener("click",()=>{
    if(typeof globalThis.showOpenFilePicker!=="function"){
      unlink();setup("UNAVAILABLE","Кнопка выбора файла недоступна в этом браузере","Попробуй перетащить events.jsonl или открыть Studio в Chrome/Edge.");return;
    }
    const options={id:"motronic-r3-local-stream",multiple:false,types:[{description:"Локальный поток R3 (JSONL)",accept:{"application/json":[".jsonl",".ndjson"]}}]};
    try{void choose(globalThis.showOpenFilePicker(options).then(xs=>xs[0]));}
    catch(e){void choose(Promise.reject(e));}
  });
  drop.addEventListener("dragover",e=>{e.preventDefault();drop.dataset.hover="true";});
  drop.addEventListener("dragleave",()=>{drop.dataset.hover="false";});
  drop.addEventListener("drop",e=>{
    e.preventDefault();drop.dataset.hover="false";
    const it=Array.from(e.dataTransfer?.items||[]).find(x=>x.kind==="file");
    // Start requesting the handle while the current native drop is still live.
    if(it&&typeof it.getAsFileSystemHandle==="function"){
      try{void choose(it.getAsFileSystemHandle());return;}
      catch(e1){void choose(Promise.reject(e1));return;}
    }
    unlink();setup("UNAVAILABLE","Браузер не передал доступ к растущему файлу","Используй «Выбрать events.jsonl» в Chrome/Edge.");
  });
  detach.addEventListener("click",unlink);
  archiveButton.addEventListener("click",()=>mode(false));
  liveButton.addEventListener("click",()=>mode(true));
  pinA.addEventListener("click",()=>{
    if(active&&active.validCsv!==null&&active.stream.end?.event==="CLOSED"){
      reference=Object.freeze({run_id:active.stream.start.run_id,points:Object.freeze(active.stream.points.slice())});
      paint(active);
    }
  });
  clearA.addEventListener("click",()=>{reference=null;if(active)paint(active);else graph(null,"DISCONNECTED");});
  abChannel.addEventListener("change",()=>{if(active)paint(active);else graph(null,"DISCONNECTED");});
  save.addEventListener("click",()=>{
    const r=active;
    if(!r||r.fatal||r.validCsv===null||r.stream.end?.event!=="CLOSED")return;
    const url=URL.createObjectURL(new Blob([r.validCsv],{type:"text/csv;charset=utf-8"}));
    const a=document.createElement("a");a.href=url;a.download="motronic-r3-"+r.stream.start.run_id+".csv";
    document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);
  });
  graph(null,"DISCONNECTED");
})();
